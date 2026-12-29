"""Account-scoped Flask API and server-side Professor requests."""

from datetime import date, datetime, timezone
from io import BytesIO
import os
import re
import time
from pathlib import Path
from threading import Lock, Timer
from uuid import uuid4

from dotenv import dotenv_values
from flask import Flask, abort, g, jsonify, render_template, request, send_file
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.exceptions import HTTPException

from .demo import initialize, remove_examples, sample_pdf
from .exports import filename, practice_pdf, explanation_pdf
from .desktop import status as desktop_online
from .local_ai import installed, MODEL_NAME
from .professor import respond
from .material import study_text, suggestions, MAX_FILE
from .practice import build as build_practice
from . import conversations, assessments, guides
from .uploads import extract, ALLOWED, TYPES

from . import accounts, retrieval, adaptive, workflow, coach

REMINDERS = (-1, 0, 60, 180, 1440, 2880, 10080)
COLORS = ("violet", "blue", "orange", "green", "pink", "indigo", "red", "teal")


def uid():
    return uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat()


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Expected a JSON object.")
    return data


def field(data, key, length=100, optional=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > length or (not optional and not value.strip()):
        abort(400, f"Enter a valid {key} (up to {length} characters).")
    return value.strip()


def choice(data, key, allowed):
    value = data.get(key)
    if type(value) is not type(allowed[0]) or value not in allowed:
        abort(400, f"Choose a valid {key}.")
    return value


def minutes(data, key, limit):
    value = data.get(key)
    if type(value) is not int or not 1 <= value <= limit:
        abort(400, f"Study time must be between 1 and {limit} minutes.")
    return value


def day(data, key):
    value = field(data, key, 10, True)
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            abort(400, "Choose a valid calendar date.")
    return value


def clock(data, key, optional=False):
    value = field(data, key, 5, optional)
    if value and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        abort(400, "Choose a valid time.")
    return value


def create_app(config=None):
    app = Flask(__name__, static_folder="../static", template_folder="../templates")
    app.config.update(
        MONGO_URI=os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017/"),
        STUDYFLOW_AI=os.getenv("STUDYFLOW_AI", ""),
        OPENAI_API_KEY=os.getenv("OPENAI_API_KEY", "").strip(),
        OPENAI_MODEL=os.getenv("OPENAI_MODEL", "").strip(),
        MONGO_DB=os.getenv("MONGO_DB", "studyflow"),
        DEMO_DATA=os.getenv("DEMO_DATA", "true").lower() in ("true", "yes", "1"),
        MAX_CONTENT_LENGTH=MAX_FILE + 128 * 1024,
        TRUSTED_HOSTS=["127.0.0.1", "localhost", "[::1]"],
    )
    app.config.update(config or {})
    db, lock, writes = None, Lock(), Lock()

    # Keep time on the PC even when no browser tab is displaying the exam.
    # A single timer wakes for the nearest deadline. State/attempt reads also
    # enforce the stored deadline after sleep, restarts or a database outage.
    timer = None

    def schedule_expiry():
        nonlocal timer
        if app.testing:
            return
        if timer:
            timer.cancel()
        active = db.attempts.find_one({"status": "active", "kind": "exam"}, {"ends": 1}, sort=[("ends", 1)])
        if active:
            timer = Timer(max(0.05, active["ends"] - time.time()), expire_exams)
            timer.daemon = True
            timer.start()

    def expire_exams():
        with writes:
            try:
                assessments.expire(db, {})
                schedule_expiry()
            except PyMongoError:
                app.logger.warning("Database offline. Exams will be checked on next access.")

    accounts.install(app, lambda: db, body)

    def provider_config():
        env = {} if app.testing else dotenv_values(Path(app.root_path).parent / ".env")
        mode = (app.config["STUDYFLOW_AI"] or env.get("STUDYFLOW_AI") or "local").strip().lower()
        if g.profile.get("privacy", {}).get("localOnly", True) and mode == "openai":
            mode = "local"
        key = app.config["OPENAI_API_KEY"] or (env.get("OPENAI_API_KEY") or "").strip()
        # A saved cloud credential is never permission to fall back to paid requests.
        if mode == "local" and installed():
            return {"provider": "local", "name": MODEL_NAME}
        if mode != "openai" or not key:
            return {"provider": "tools", "reason": mode}
        return {
            "provider": "openai",
            "OPENAI_API_KEY": key,
            "OPENAI_MODEL": app.config["OPENAI_MODEL"]
            or (env.get("OPENAI_MODEL") or "").strip()
            or "gpt-5.4-mini",
        }

    @app.before_request
    def connect():
        nonlocal db
        if not request.path.startswith("/api/"):
            return
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-StudyFlow") != "1":
            abort(403, "Please use the StudyFlow app to make changes.")
        if request.endpoint == "health":
            return
        if db is None:
            with lock:
                if db is None:
                    try:
                        client = MongoClient(
                            app.config["MONGO_URI"],
                            serverSelectionTimeoutMS=4000,
                            connectTimeoutMS=4000,
                            tz_aware=True,
                        )
                        database = client[app.config["MONGO_DB"]]
                        initialize(database, app.config["DEMO_DATA"])
                        accounts.indexes(database)
                        # This desktop server has a single process. Resume interrupted packs on demand.
                        database.proposals.update_many(
                            {"status": "generating"}, {"$set": {"status": "partial"}}
                        )
                        db = database
                        app.extensions["mongo"] = client
                        schedule_expiry()
                    except (PyMongoError, ValueError, TypeError):
                        abort(
                            503,
                            "Could not connect to MongoDB. Check that the service is running and verify MONGO_URI and MONGO_DB in .env.",
                        )
        if request.path not in ("/api/auth/login", "/api/auth/register", "/api/auth/recover"):
            accounts.authenticate(db)
        # A standalone MongoDB server has no multi-collection transactions. Keep writes
        # serialized in this desktop server so an import cannot race course removal.
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.endpoint not in (
            "professor",
            "practice",
            "make_guide",
            "create_attempt",
            "approve",
        ):
            writes.acquire()
            g.writing = True

    @app.teardown_request
    def release_write_lock(_error):
        if g.pop("writing", False):
            writes.release()

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'self'; style-src 'self' 'unsafe-inline'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(Exception)
    def on_error(error):
        if isinstance(error, HTTPException):
            message = (
                "This file exceeds the 10 MB limit. Reduce its size and upload it again."
                if error.code == 413
                else error.description
            )
            return jsonify(error=message), error.code
        if isinstance(error, DuplicateKeyError):
            return jsonify(error="This course name is already in use."), 409
        if isinstance(error, PyMongoError):
            return jsonify(error="Database unavailable. Check MongoDB and try again."), 503
        app.logger.error("Unexpected failure in %s (%s)", request.endpoint, type(error).__name__)
        if app.testing:
            raise error
        return jsonify(error="Something went wrong. Refresh and try again."), 500

    def one(collection, identity, projection=None):
        item = collection.find_one({**g.owner, "_id": identity}, projection)
        if not item:
            abort(404, "That item no longer exists. Refresh and try again.")
        return item

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify(app="StudyFlow")

    @app.get("/api/state")
    def state():
        with writes:
            assessments.expire(db, g.owner)
        provider = provider_config()
        public = {k: provider[k] for k in ("provider", "name", "reason") if k in provider}
        return jsonify(
            profile={**g.profile, "email": g.email},
            uploadLimit=MAX_FILE,
            insights=adaptive.performance(db, g.owner)[:20],
            professorReady=provider["provider"] != "tools",
            professor=public,
            desktopOnline=desktop_online(db, g.owner["user"]),
            courses=list(db.courses.find(g.owner)),
            sessions=list(db.sessions.find(g.owner).sort("created", 1)),
            tasks=list(db.tasks.find(g.owner).sort("created", -1)),
            documents=list(db.documents.find(g.owner, {"pages": 0, "content": 0}).sort("created", -1)),
            attempts=list(db.attempts.find(g.owner, {"items": 0, "answers": 0}).sort("created", -1)),
            guides=list(db.guides.find(g.owner, {"sections": 0}).sort("created", -1).limit(30)),
            practice=list(db.practice.find(g.owner, {"items": 0}).sort("created", -1).limit(30)),
        )

    @app.get("/api/reminders")
    def upcoming_reminders():
        # Use the current saved status even if a different tab finished a task.
        profile = db.users.find_one({"_id": g.owner["user"]}, {"reminders": 1, "desktop": 1})
        online = desktop_online(db, g.owner["user"])
        if not profile.get("reminders"):
            return jsonify(tasks=[], desktopOnline=online, desktopActive=False)
        query = {**g.owner, "done": False, "reminder": {"$gte": 0}, "due": {"$ne": ""}}
        return jsonify(
            tasks=list(db.tasks.find(query, {"title": 1, "due": 1, "time": 1})),
            desktopOnline=online,
            desktopActive=online and profile.get("desktop", True),
        )

    @app.put("/api/theme")
    def theme():
        selected = choice(body(), "theme", ("light", "dark"))
        db.users.update_one({"_id": g.owner["user"]}, {"$set": {"theme": selected}})
        return jsonify(theme=selected)

    @app.post("/api/desktop/test")
    def test_desktop():
        profile = db.users.find_one({"_id": g.owner["user"]})
        if not profile["reminders"] or not profile.get("desktop", True):
            abort(409, "Enable and save desktop reminders first.")
        if not desktop_online(db, g.owner["user"]):
            abort(503, "The Windows reminder process is offline. Check the setup in README.md.")
        db.desktop.update_one(
            {"_id": "local", "active": g.owner["user"]}, {"$set": {"testUntil": time.time() + 20}}
        )
        return jsonify(ok=True)

    @app.post("/api/professor")
    def professor():
        data = body()
        message = field(data, "message", 2000)
        course = field(data, "course", optional=True)
        document = field(data, "document", optional=True)
        practice_id = field(data, "practice", optional=True)
        identity = field(data, "conversation", optional=True)
        index = data.get("index", 0)
        if type(index) is not int or index < 0:
            abort(400, "Choose a valid practice question.")
        scope = dict(course=course, document=document, practice=practice_id, index=index)
        config = provider_config()

        owner = g.owner
        config["profile"] = g.profile
        data["local"] = config["provider"] == "local"
        data.pop("history", None)

        def generate_reply(selected, emit):
            return respond(
                db,
                owner,
                {**config, "emit": emit},
                data,
                message,
                selected["course"],
                selected["document"],
                selected["practice"],
            )

        def run(emit=None):
            return conversations.exchange(
                db, owner, writes, identity, scope, message, data, generate_reply, emit
            )

        if request.headers.get("Accept") == "application/x-ndjson":
            return conversations.stream(run)
        return jsonify(run())

    @app.get("/api/conversations")
    def chat_list():
        return jsonify(conversations.listing(db, g.owner))

    @app.route("/api/conversations/<identity>", methods=["GET", "DELETE"])
    def chat(identity):
        record = one(db.conversations, identity)
        if request.method == "DELETE":
            conversations.cleanup(db, g.owner, [record])
            db.conversations.delete_one({**g.owner, "_id": identity})
            return jsonify(ok=True)
        scope = record["scope"]
        if scope["practice"]:
            practice = db.practice.find_one({**g.owner, "_id": scope["practice"]})
            if practice and scope["index"] < len(practice["items"]):
                scope["prompt"] = practice["items"][scope["index"]]["prompt"]
        for message in record["messages"]:
            if "proposal" in message:
                saved = db.proposals.find_one({**g.owner, "_id": message["proposal"]["_id"]})
                if saved:
                    message["proposal"] = coach.public(saved)
        return jsonify(record)

    @app.put("/api/profile")
    def profile():
        data = body()
        updates = dict(
            name=field(data, "name", 50),
            start=clock(data, "start"),
            dailyMinutes=minutes(data, "dailyMinutes", 720),
            reminders=choice(data, "reminders", (True, False)),
            defaultReminder=choice(data, "defaultReminder", REMINDERS),
        )
        if "desktop" in data:
            updates["desktop"] = choice(data, "desktop", (True, False))
        db.users.update_one({"_id": g.owner["user"]}, {"$set": updates})
        return jsonify(ok=True)

    @app.post("/api/courses")
    @app.put("/api/courses/<identity>")
    def save_course(identity=None):
        data = body()
        name = field(data, "name", 60)
        values = dict(name=name, color=choice(data, "color", COLORS), key=name.casefold())
        if identity:
            one(db.courses, identity)
            db.courses.update_one({**g.owner, "_id": identity}, {"$set": values})
        else:
            identity = uid()
            db.courses.insert_one({**g.owner, **values, "_id": identity})
        return jsonify(id=identity)

    @app.delete("/api/courses/<identity>")
    def delete_course(identity):
        course = one(db.courses, identity)
        confirmation = request.get_json(silent=True)
        if not isinstance(confirmation, dict) or confirmation.get("confirm") != course["name"]:
            abort(409, "Confirm the current course name before removing it. Refresh if the name changed.")
        related = {**g.owner, "course": identity}
        sources = [d["_id"] for d in db.documents.find(related, {"_id": 1})]
        # Remove references first. Keep the course until the end so a failed removal
        # can be retried. A task moved to a different course keeps its own content.
        for collection in (db.practice, db.attempts, db.guides):
            collection.delete_many(
                {**g.owner, "$or": [{"course": identity}, {"documents": {"$in": sources}}]}
            )
        db.tasks.delete_many(related)
        db.sessions.delete_many(related)
        db.tasks.update_many({**g.owner, "source.document": {"$in": sources}}, {"$set": {"source": None}})
        db.tutors.delete_many({**g.owner, "items.document": {"$in": sources}})
        db.users.update_one(
            {"_id": g.owner["user"], "privacy.documents": {"$type": "array"}},
            {"$pull": {"privacy.documents": {"$in": sources}}},
        )
        db.previews.delete_many(g.owner)
        db.chunks.delete_many(related)
        db.documents.delete_many(related)
        db.courses.delete_one({**g.owner, "_id": identity})
        return jsonify(ok=True)

    @app.route("/api/sessions", methods=["POST"])
    @app.route("/api/sessions/<identity>", methods=["PUT", "PATCH", "DELETE"])
    def study_session(identity=None):
        if identity:
            one(db.sessions, identity)
        query = {**g.owner, "_id": identity}
        if request.method == "DELETE":
            db.sessions.delete_one(query)
            return jsonify(ok=True)
        data = body()
        if request.method == "PATCH":
            if not choice(data, "done", (True, False)):
                previous = one(db.sessions, identity)
                coach.conflicts(
                    [{**previous, "done": False}],
                    db.sessions.find({**g.owner, "_id": {"$ne": identity}, "done": False}),
                )
            db.sessions.update_one(query, {"$set": {"done": data["done"]}})
            return jsonify(ok=True)
        course = field(data, "course", optional=True)
        if course:
            one(db.courses, course)
        start = clock(data, "start")
        planned = day(data, "planned")
        if not planned:
            abort(400, "Choose a day in the planner first.")
        values = dict(
            course=course,
            title=field(data, "title", 140),
            planned=planned,
            start=start,
            minutes=minutes(data, "minutes", 1440),
        )
        if not (identity and one(db.sessions, identity).get("done")):
            coach.conflicts([values], db.sessions.find({**g.owner, "_id": {"$ne": identity}, "done": False}))
        if identity:
            db.sessions.update_one(query, {"$set": values})
            return jsonify(id=identity)
        identity = uid()
        db.sessions.insert_one({**g.owner, **values, "_id": identity, "created": now(), "done": False})
        return jsonify(id=identity), 201

    def task_values(data, previous=None):
        previous = previous or {}
        course = field(data, "course")
        one(db.courses, course)
        due = day(data, "due")
        time = clock(data, "time", True)
        if time and not due:
            abort(400, "Choose a due date before adding a deadline time.")
        return dict(
            title=field(data, "title", 140),
            course=course,
            due=due,
            time=time,
            planned=day(data, "planned") if "planned" in data else previous.get("planned", ""),
            priority=choice(data, "priority", ("low", "medium", "high")),
            minutes=minutes(data, "minutes", 1440) if "minutes" in data else previous.get("minutes", 30),
            reminder=choice(data, "reminder", REMINDERS),
            done=choice(data, "done", (True, False)),
        )

    @app.post("/api/tasks")
    def add_task():
        task = {**g.owner, **task_values(body()), "_id": uid(), "created": now(), "source": None}
        db.tasks.insert_one(task)
        return jsonify(id=task["_id"]), 201

    @app.route("/api/tasks/<identity>", methods=["PUT", "PATCH", "DELETE"])
    def change_task(identity):
        previous = one(db.tasks, identity)
        query = {**g.owner, "_id": identity}
        if request.method == "DELETE":
            db.tasks.delete_one(query)
        else:
            data = body()
            updates = (
                {"done": choice(data, "done", (True, False))}
                if request.method == "PATCH"
                else task_values(data, previous)
            )
            db.tasks.update_one(query, {"$set": updates})
        return jsonify(ok=True)

    @app.get("/api/sample.pdf")
    def handout():
        return send_file(
            BytesIO(sample_pdf()),
            mimetype="application/pdf",
            as_attachment=True,
            download_name="Networks and Graphs.pdf",
        )

    @app.delete("/api/demo/examples")
    def clear_demo():
        if g.owner["user"] != "local":
            abort(404, "No sample records in this workspace.")
        db.chunks.delete_many(
            {
                **g.owner,
                "document": {
                    "$in": [
                        d["_id"]
                        for d in db.documents.find(
                            {**g.owner, "_id": {"$regex": "^notes-"}, "hasOriginal": {"$ne": True}},
                            {"_id": 1},
                        )
                    ]
                },
            }
        )
        remove_examples(db)
        return jsonify(ok=True)

    @app.post("/api/documents")
    @app.put("/api/documents/<identity>")
    def upload(identity=None):
        course = field(request.form, "course")
        one(db.courses, course)
        previous = one(db.documents, identity, {"content": 0, "pages": 0}) if identity else None
        kind = choice({"kind": request.form.get("kind", "material")}, "kind", ("material", "syllabus"))
        if previous and (course != previous["course"] or kind != previous.get("kind", "material")):
            abort(400, "Replace a file in its original course and category.")
        if (
            kind == "syllabus"
            and not previous
            and db.documents.find_one({**g.owner, "course": course, "kind": kind}, {"_id": 1})
        ):
            abort(409, "This course already has a syllabus. Choose Replace on the current syllabus.")
        file = request.files.get("file")
        if not file or not file.filename:
            abort(400, ALLOWED)
        name = re.split(r"[\\/]", file.filename)[-1]
        if Path(name).suffix.lower().lstrip(".") not in TYPES:
            abort(400, ALLOWED)
        if len(name) > 180 or any(ord(c) < 32 for c in name):
            abort(400, "Shorten the filename and remove control characters.")
        title = field(request.form, "title", 100, True) or name
        unit = (field(request.form, "unit", 60, True) or "General") if kind == "material" else ""
        content = file.stream.read(MAX_FILE + 1)
        if len(content) > MAX_FILE:
            abort(413)
        try:
            pages = extract(content, name)
        except ValueError as exc:
            abort(422, str(exc))
        if not identity:
            # Legacy imports are identified by matching extracted pages. Named
            # uploads also preserve visually different originals with the same text.
            same = {"content": content} if "title" in request.form else {"pages": pages}
            existing = db.documents.find_one(
                {
                    **g.owner,
                    "name": name,
                    "course": course,
                    "kind": kind,
                    "unit": unit,
                    "title": title,
                    **same,
                },
                {"_id": 1},
            )
            if existing:
                return jsonify(id=existing["_id"])
        doc = dict(
            course=course,
            kind=kind,
            unit=unit,
            title=title,
            name=name,
            fileType=Path(name).suffix[1:].upper(),
            content=content,
            hasOriginal=True,
            created=now(),
            pages=pages,
            count=len(pages),
            suggestions=suggestions(pages),
        )
        if identity:
            doc["revision"] = uid()
            db.documents.update_one({**g.owner, "_id": identity}, {"$set": doc})
            clear_linked(identity)
            retrieval.index(db, g.owner, {**doc, "_id": identity})
            return jsonify(id=identity)
        identity = uid()
        db.documents.insert_one({**doc, **g.owner, "_id": identity})
        retrieval.index(db, g.owner, {**doc, "_id": identity})
        return jsonify(id=identity), 201

    def clear_linked(identity):
        db.chunks.delete_many({**g.owner, "document": identity})
        db.tutors.delete_many({**g.owner, "items.document": identity})
        for collection in (db.practice, db.attempts, db.guides):
            collection.delete_many({**g.owner, "documents": identity})
        # Keep previously saved deadline evidence but never attach it to a different version.
        db.tasks.update_many({**g.owner, "source.document": identity}, {"$unset": {"source.document": ""}})
        db.conversations.update_many(
            {**g.owner, "scope.document": identity}, {"$set": {"scope.archived": True}}
        )

    @app.patch("/api/documents/<identity>")
    def rename_document(identity):
        doc = one(db.documents, identity, {"kind": 1})
        data = body()
        changes = {"title": field(data, "title", 100)}
        if doc.get("kind") != "syllabus" and "unit" in data:
            changes["unit"] = field(data, "unit", 60)
        db.documents.update_one({**g.owner, "_id": identity}, {"$set": changes})
        if "unit" in changes:
            db.chunks.update_many({**g.owner, "document": identity}, {"$set": {"unit": changes["unit"]}})
        return jsonify(id=identity)

    @app.get("/api/documents/<identity>/file")
    def original_document(identity):
        doc = one(db.documents, identity, {"content": 1, "name": 1})
        if not doc.get("content"):
            abort(404, "Only the extracted text is available for this earlier upload.")
        return send_file(
            BytesIO(doc["content"]),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=doc["name"],
        )

    @app.get("/api/documents/<identity>")
    def document(identity):
        doc = one(db.documents, identity, {"content": 0})
        doc["pages"] = [study_text(page) for page in doc["pages"]]
        return jsonify(doc)

    @app.delete("/api/documents/<identity>")
    def delete_document(identity):
        one(db.documents, identity, {"_id": 1})
        clear_linked(identity)
        db.documents.delete_one({**g.owner, "_id": identity})
        db.users.update_one(
            {"_id": g.owner["user"], "privacy.documents": {"$type": "array"}},
            {"$pull": {"privacy.documents": identity}},
        )
        db.previews.delete_many(g.owner)
        return jsonify(ok=True)

    @app.post("/api/documents/<identity>/review")
    def review(identity):
        doc = one(db.documents, identity, {"pages": 0, "content": 0})
        rows = body().get("tasks")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
            abort(400, "Select at least one suggestion.")
        pending = {}
        for row in rows:
            if not isinstance(row, dict):
                abort(400, "Invalid suggestion.")
            idx = row.get("index")
            if type(idx) is not int or not 0 <= idx < len(doc["suggestions"]):
                abort(400, "Unknown suggestion.")
            item = doc["suggestions"][idx]
            values = task_values({**row, "course": doc["course"], "done": False})
            source = dict(
                document=identity, index=idx, name=doc["name"], page=item["page"], excerpt=item["excerpt"]
            )
            # Deterministic IDs make a repeated review request safe to retry.
            key = f"{doc.get('revision', identity)}-{idx}"
            pending[key] = {**g.owner, **values, "source": source, "created": now()}
        saved = 0
        for key, task in pending.items():
            write = db.tasks.update_one({**g.owner, "_id": key}, {"$setOnInsert": task}, upsert=True)
            saved += int(write.upserted_id is not None)
        return jsonify(saved=saved)

    def selected_material(data, many=False):
        course = field(data, "course", optional=True)
        topic = field(data, "topic", 80, True)
        document = field(data, "document", optional=True)
        ids = data.get("documents", [document] if document else [])
        if (
            not isinstance(ids, list)
            or len(ids) > 100
            or any(not isinstance(i, str) or not i or len(i) > 100 for i in ids)
        ):
            abort(400, "Choose up to 100 valid documents.")
        ids = list(dict.fromkeys(ids))
        if many and not ids:
            abort(400, "Select at least one document.")
        if not (course or ids or topic):
            abort(400, "Choose a course, document or topic first.")
        query = dict(g.owner)
        if course:
            one(db.courses, course)
            query["course"] = course
        if ids:
            query["_id"] = {"$in": ids}
        docs = list(
            db.documents.find(
                query, {"name": 1, "pages": 1, "course": 1, "title": 1, "unit": 1, "kind": 1, "created": 1}
            ).sort("created", -1)
        )
        if len(docs) < len(ids):
            abort(404, "A selected document is missing or belongs to a different course.")
        if not docs:
            abort(422, "Upload a readable document to this course first.")
        if ids:
            order = {value: i for i, value in enumerate(ids)}
            docs.sort(key=lambda d: order[d["_id"]])
        names = {c["_id"]: c["name"] for c in db.courses.find(g.owner)}
        for doc in docs:
            doc["courseName"] = names.get(doc["course"], "")
        return course, topic, retrieval.select(db, g.owner, docs, topic)

    def save_generation(docs, collection, record):
        with writes:
            for doc in docs:
                if not db.documents.find_one(
                    {**g.owner, "_id": doc["_id"], "created": doc.get("created")}, {"_id": 1}
                ):
                    abort(409, "A source changed during generation. Refresh and try again.")
            collection.insert_one(record)

    @app.post("/api/guides")
    def make_guide(data=None):
        data = data if data is not None else body()
        course, topic, docs = selected_material(data, True)
        if not course:
            abort(400, "Choose a course for the explanation.")
        if provider_config()["provider"] != "local":
            abort(503, "Explanations need the local model. Run Setup Free AI.bat and enable local mode.")
        sections = guides.sections(docs, topic)
        units = list(dict.fromkeys(d.get("unit") or d.get("title") or Path(d["name"]).stem for d in docs))
        title = topic or (" · ".join(units) if len(units) < 4 else "Course revision")
        guide = dict(
            _id=uid(),
            **g.owner,
            course=course,
            title=title,
            created=now(),
            courseName=one(db.courses, course)["name"],
            sections=sections,
            documents=[d["_id"] for d in docs],
            sources=[d["name"] for d in docs],
        )
        covered = {s["document"] for s in sections}
        skipped = [d["name"] for d in docs if d["_id"] not in covered]
        if skipped:
            guide["notice"] = "No verified passages for this topic in " + ", ".join(skipped) + "."
            guide["sources"] = [d["name"] for d in docs if d["_id"] in covered]
        save_generation(docs, db.guides, guide)
        return jsonify({k: v for k, v in guide.items() if k != "user"}), 201

    @app.route("/api/guides/<identity>", methods=["GET", "DELETE"])
    def guide_record(identity):
        guide = one(db.guides, identity, {"user": 0})
        if request.method == "DELETE":
            db.guides.delete_one({**g.owner, "_id": identity})
            return jsonify(ok=True)
        return jsonify(guide)

    @app.get("/api/guides/<identity>/pdf")
    def guide_pdf(identity):
        file, name = explanation_pdf(one(db.guides, identity))
        return send_file(file, mimetype="application/pdf", as_attachment=True, download_name=name)

    @app.post("/api/attempts")
    def create_attempt(data=None):
        data = data if data is not None else body()
        kind = choice(data, "kind", ("quiz", "exam"))
        course, topic, docs = selected_material(data, True)
        if kind == "quiz" and not course:
            abort(400, "Choose a course to practice.")
        count = assessments.integer(data, "count", 50, "the question count")
        duration = assessments.integer(data, "minutes", 240, "the exam duration") if kind == "exam" else 0
        if len(docs) > count:
            abort(400, "Choose at least one question per document or select fewer documents.")
        items, method, notice = build_practice(
            docs,
            topic,
            provider_config()["provider"] == "local",
            count,
            True,
            adaptive.settings(db, g.owner, g.profile, data, docs),
        )
        covered = {row["document"] for row in items}
        skipped = [d["name"] for d in docs if d["_id"] not in covered]
        if skipped:
            notice = (notice + " No verified questions from " + ", ".join(skipped) + ".").strip()
        course_names = db.courses.distinct("name", {**g.owner, "_id": {"$in": [d["course"] for d in docs]}})
        row = dict(
            _id=uid(),
            **g.owner,
            created=now(),
            course=course,
            topic=topic,
            title=topic or " · ".join(sorted(course_names)),
            kind=kind,
            minutes=duration,
            status="ready" if duration else "active",
            documents=[d["_id"] for d in docs],
            answers=[None] * len(items),
            items=assessments.questions(items),
            count=len(items),
            notice=notice,
        )
        save_generation(docs, db.attempts, row)
        return jsonify(assessments.present(row)), 201

    @app.route("/api/attempts/<identity>", methods=["GET", "PATCH", "DELETE"])
    def attempt_record(identity):
        def read():
            row = one(db.attempts, identity)
            if request.method == "DELETE":
                db.attempts.delete_one({**g.owner, "_id": identity})
                return jsonify(ok=True)
            before = row["status"]
            assessments.update(db, g.owner, row, body() if request.method == "PATCH" else None)
            if row["kind"] == "exam" and row["status"] != before:
                schedule_expiry()
            return jsonify(assessments.present(row))

        if request.method in ("GET", "HEAD"):
            with writes:
                return read()
        return read()

    @app.post("/api/practice")
    def practice(data=None):
        data = data if data is not None else body()
        count = assessments.integer(data, "count", 50, "the practice count", 10)
        supported = ("questions", "cards", "explain", "hints")
        mode = choice(data, "mode", supported)
        formats = data.get("formats", [mode])
        if (
            not isinstance(formats, list)
            or not 1 <= len(formats) <= len(supported)
            or mode not in formats
            or any(f not in supported for f in formats)
        ):
            abort(400, "Choose at least one valid practice format.")
        course, topic, docs = selected_material(data)
        items, method, notice = build_practice(
            docs,
            topic,
            provider_config()["provider"] == "local",
            count,
            False,
            adaptive.settings(db, g.owner, g.profile, data, docs),
        )
        session = dict(
            _id=uid(),
            **g.owner,
            course=course,
            topic=topic,
            mode=mode,
            formats=list(dict.fromkeys(formats)),
            created=now(),
            documents=list(dict.fromkeys(x["document"] for x in items)),
            items=items,
            count=len(items),
            method=method,
            notice=notice,
        )
        save_generation(docs, db.practice, session)
        return jsonify(session), 201

    @app.get("/api/practice/<identity>")
    def get_practice(identity):
        return jsonify(one(db.practice, identity))

    @app.get("/api/practice/<identity>/pdf")
    def download_practice(identity):
        session = one(db.practice, identity)
        items = session["items"]
        if "items" in request.args:
            tokens = request.args["items"].split(",")
            if not all(re.fullmatch(r"[0-9]{1,3}", token) for token in tokens):
                abort(400, "Select at least one valid item to download.")
            indices = sorted(set(map(int, tokens)))
            if indices[-1] >= len(items):
                abort(400, "Unknown practice item. Reopen the set and try again.")
            items = [items[index] for index in indices]
        if not items:
            abort(422, "This practice set is empty.")
        documents = {item["document"] for item in items}
        courses = db.documents.distinct("course", {**g.owner, "_id": {"$in": list(documents)}})
        labels = sorted(db.courses.distinct("name", {**g.owner, "_id": {"$in": courses}}))
        course = " + ".join(labels) or "StudyFlow"
        topic = session["topic"] or (
            os.path.splitext(items[0]["filename"])[0] if len(documents) == 1 else "Course review"
        )
        return send_file(
            practice_pdf(course, topic, items),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename(course, topic),
        )

    @app.delete("/api/practice/<identity>")
    def remove_practice(identity):
        one(db.practice, identity)
        db.practice.delete_one({**g.owner, "_id": identity})
        return jsonify(ok=True)

    workflow.install(
        app,
        lambda: db,
        writes,
        body,
        one,
        field,
        day,
        clock,
        minutes,
        choice,
        task_values,
        {"quiz": create_attempt, "exam": create_attempt, "guide": make_guide, "cards": practice},
    )
    return app
