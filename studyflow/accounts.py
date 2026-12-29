"""Local accounts. Only opaque random session tokens leave the server."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import re
from uuid import uuid4
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from flask import abort, jsonify, request, g
from pymongo.errors import DuplicateKeyError

COOKIE = "studyflow_login"
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())


def now():
    return datetime.now(timezone.utc)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def indexes(db):
    db.accounts.create_index("email", unique=True)
    for name in ("logins", "limits", "links", "previews"):
        db[name].create_index("expires", expireAfterSeconds=0)
    db.logins.create_index("user")
    db.chunks.create_index([("user", 1), ("document", 1), ("revision", 1)])
    db.proposals.create_index([("user", 1), ("created", -1)])


def legacy_code(db):
    if not db.users.find_one({"_id": "local"}) or db.accounts.find_one({"_id": "local"}):
        return "No unlinked workspace was found."
    code = secrets.token_hex(12)
    db.links.replace_one(
        {"_id": "local"}, dict(digest=digest(code), expires=now() + timedelta(minutes=15)), upsert=True
    )
    return (
        "Your private workspace code (valid for 15 minutes)\n\n"
        + code
        + "\n\nPaste this into Create account on this computer."
    )


def authenticate(db):
    key = digest(request.cookies.get(COOKIE, ""))
    session = db.logins.find_one({"_id": key, "expires": {"$gt": now()}})
    if not session:
        abort(401, "Sign in to continue.")
    account = db.accounts.find_one({"_id": session["user"], "version": session["version"]}, {"email": 1})
    if not account:
        abort(401, "This session expired. Sign in again.")
    if request.headers.get("X-Workspace", account["_id"]) != account["_id"]:
        abort(401, "The active account changed. Reload StudyFlow.")
    g.owner = {"user": account["_id"]}
    g.email = account["email"]
    g.profile = db.users.find_one({"_id": account["_id"]})
    g.token = key


def confirm(record, password):
    try:
        return hasher.verify(record["password"] if record else dummy, password) and bool(record)
    except VerificationError:
        return False


def text(data, k, limit=254):
    value = data.get(k, "")
    if not isinstance(value, str) or len(value) > limit:
        abort(400, "Check the length of your " + k + ".")
    return value


def new_password(data):
    pwd = text(data, "password")
    if len(pwd.strip()) < 12:
        abort(400, "Choose a password of at least 12 characters.")
    if pwd != data.get("confirm"):
        abort(400, "The two passwords do not match.")
    return hasher.hash(pwd)


def install(app, database, body):
    @app.post("/api/auth/<action>")
    def account(action):
        db = database()
        if action == "logout":
            db.logins.delete_one({"_id": g.token})
            db.desktop.update_one(
                {"_id": "local", "token": g.token}, {"$unset": {"active": "", "token": "", "testUntil": ""}}
            )
            response = jsonify(ok=True)
            response.delete_cookie(COOKIE, httponly=True, samesite="Strict")
            return response
        if action not in ("login", "register", "recover", "rotate"):
            abort(404)
        data = body()
        email = g.email if action == "rotate" else text(data, "email").strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            abort(400, "Enter a valid email address.")
        limit = digest(email + action)
        db.limits.delete_one({"_id": limit, "expires": {"$lte": now()}})
        row = db.limits.find_one_and_update(
            {"_id": limit},
            {"$inc": {"tries": 1}, "$setOnInsert": {"expires": now() + timedelta(minutes=10)}},
            upsert=True,
        )
        if row and row["tries"] >= 10:
            abort(429, "Too many attempts. Please try again in ten minutes.")
        user = db.accounts.find_one({"email": email})
        recovery = secrets.token_urlsafe(24)
        if action == "register":
            name = text(data, "name", 50).strip()
            if not name:
                abort(400, "Enter your name.")
            password = new_password(data)
            if user:
                abort(409, "That address is unavailable. Try signing in or recovering your account.")
            link = text(data, "link").strip().lower()
            identity = uuid4().hex
            if link:
                if not db.links.find_one({"_id": "local", "digest": digest(link), "expires": {"$gt": now()}}):
                    abort(
                        400,
                        "That workspace code is invalid or expired. Run Link Existing Workspace.bat for a new one.",
                    )
                identity = "local"
            user = dict(
                _id=identity,
                email=email,
                password=password,
                recovery=digest(recovery),
                version=1,
                created=now(),
            )
            try:
                db.accounts.insert_one(user)
            except DuplicateKeyError:
                abort(409, "This account or workspace is already registered.")
            if link:
                db.links.delete_one({"_id": "local"})
            db.users.update_one(
                {"_id": identity},
                {
                    "$set": {"name": name},
                    "$setOnInsert": dict(
                        start="16:00",
                        dailyMinutes=180,
                        defaultReminder=1440,
                        reminders=True,
                        desktop=False,
                        theme="light",
                        hasDemo=False,
                    ),
                },
                upsert=True,
            )
        elif action == "recover":
            password = new_password(data)
            code = text(data, "recovery").strip()
            result = db.accounts.find_one_and_update(
                {"email": email, "recovery": digest(code)},
                {"$set": {"password": password, "recovery": digest(recovery)}, "$inc": {"version": 1}},
            )
            if not result:
                abort(400, "Email or recovery code is incorrect.")
            identity = result["_id"]
            db.logins.delete_many({"user": identity})
            db.desktop.update_one(
                {"_id": "local", "active": identity}, {"$unset": {"active": "", "token": ""}}
            )
            db.limits.delete_many({"_id": {"$in": [limit, digest(email + "login")]}})
            return jsonify(recovery=recovery)
        else:
            if not confirm(user, text(data, "password")):
                abort(400, "Incorrect email or password.")
            identity = user["_id"]
            if action == "rotate":
                db.accounts.update_one({"_id": identity}, {"$set": {"recovery": digest(recovery)}})
                db.limits.delete_one({"_id": limit})
                return jsonify(recovery=recovery)
        db.limits.delete_one({"_id": limit})
        remember = data.get("remember") is True
        lifetime = timedelta(days=30) if remember else timedelta(hours=12)
        token = secrets.token_urlsafe(32)
        db.logins.delete_one({"_id": digest(request.cookies.get(COOKIE, ""))})
        db.logins.insert_one(
            dict(_id=digest(token), user=identity, version=user["version"], expires=now() + lifetime)
        )
        db.desktop.update_one(
            {"_id": "local"},
            {"$set": {"active": identity, "token": digest(token)}, "$unset": {"testUntil": ""}},
            upsert=True,
        )
        response = jsonify(ok=True, recovery=recovery if action == "register" else None)
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=request.is_secure,
            samesite="Strict",
            max_age=int(lifetime.total_seconds()) if remember else None,
        )
        return response

    @app.route("/api/learning", methods=["PUT", "DELETE"])
    def preferences():
        db = database()
        data = body() if request.method == "PUT" else {}
        changes = {}
        if request.method == "PUT":
            for key, options in dict(
                language=["English", "Hindi", "Hinglish"],
                length=["Short", "Detailed"],
                difficulty=["Easy", "Medium", "Hard", "Mixed"],
            ).items():
                if data.get(key) not in options:
                    abort(400, "Choose a valid " + key + ".")
                changes[key] = data[key]
            duration = data.get("duration")
            if type(duration) != int or not 10 <= duration <= 120:
                abort(400, "Choose a session length from 10 to 120 minutes.")
            for key in ("start", "end"):
                if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", text(data, key)):
                    abort(400, "Choose your preferred hours.")
            if data["start"] >= data["end"]:
                abort(400, "End time must be later than start time.")
            from .adaptive import validate_types

            changes.update(
                start=data["start"],
                end=data["end"],
                duration=duration,
                goals=text(data, "goals", 500),
                types=validate_types(data.get("types")),
            )
        db.users.update_one(
            {"_id": g.owner["user"]},
            {"$set": {"learning": changes}} if changes else {"$unset": {"learning": ""}},
        )
        return jsonify(ok=True)

    @app.put("/api/privacy")
    def privacy():
        db = database()
        data = body()
        ids = data.get("documents")
        if ids is not None:
            if (
                not isinstance(ids, list)
                or not all(isinstance(i, str) for i in ids)
                or db.documents.count_documents({**g.owner, "_id": {"$in": ids}}) != len(ids)
            ):
                abort(400, "Choose documents from your own library.")
        access = dict(
            documents=ids,
            personalize=data.get("personalize") is True,
            localOnly=data.get("localOnly") is not False,
        )
        db.users.update_one({"_id": g.owner["user"]}, {"$set": {"privacy": access}})
        db.previews.delete_many(g.owner)
        return jsonify(ok=True)
