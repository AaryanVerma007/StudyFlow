"""Only server-created, pending proposals can be approved by their owner."""

from datetime import datetime, timezone
from flask import abort, g, jsonify
from werkzeug.exceptions import HTTPException
from . import coach


def install(app, database, writes, body, one, field, day, clock, minutes, choice, task_values, generate):
    @app.post("/api/tutor/<identity>")
    def teach(identity):
        db = database()
        result = coach.teach(db, g.owner, g.profile, identity, body())
        db.conversations.update_one(
            {**g.owner, "messages.tutor.id": identity}, {"$set": {"messages.$.tutor": result}}
        )
        return jsonify(result)

    @app.post("/api/feedback/<identity>")
    def feedback(identity):
        db = database()
        data = body()
        rating = choice(data, "rating", ("helpful", "unhelpful"))
        record = one(db.conversations, identity)
        index = data.get("index")
        if type(index) != int or not 0 <= index < len(record["messages"]):
            abort(400, "Unknown exchange.")
        db.conversations.update_one(
            {**g.owner, "_id": identity}, {"$set": {f"messages.{index}.rating": rating}}
        )
        return jsonify(ok=True)

    @app.post("/api/proposals/<identity>")
    def approve(identity):
        data = body()
        db = database()
        action = choice(data, "action", ("approve", "reject", "retry"))
        key = {**g.owner, "_id": identity}
        with writes:
            record = one(db.proposals, identity)
            if action == "reject" and record["status"] == "pending":
                db.proposals.update_one(key, {"$set": {"status": "rejected"}})
                return jsonify(coach.public(one(db.proposals, identity)))
            if (
                action == "approve"
                and record["status"] != "pending"
                or action == "retry"
                and record["status"] != "partial"
                or action == "reject"
            ):
                abort(409, "This proposal has already been processed. Reopen the conversation.")
            if not g.profile.get("privacy", {}).get("personalize", True) and record["rows"]:
                abort(403, "Enable personalization to approve schedule changes.")
            allowed = g.profile.get("privacy", {}).get("documents")
            for doc, version in record["versions"].items():
                if (allowed is not None and doc not in allowed) or not db.documents.find_one(
                    {**g.owner, "_id": doc, "created": version}, {"_id": 1}
                ):
                    abort(409, "A source changed or is no longer authorized. Regenerate the proposal.")
            material = record["material"] if action == "retry" else data.get("material", record["material"])
            if not isinstance(material, list) or any(t not in record["material"] for t in material):
                abort(400, "Invalid materials.")
            items = data.get("rows", record["rows"]) if action == "approve" else record["rows"]
            if not isinstance(items, list) or len(items) != len(record["rows"]):
                abort(400, "Please reopen the proposal.")
            rows = []
            for src, changes in zip(record["rows"], items):
                if not isinstance(changes, dict):
                    abort(400)
                row = dict(src)
                kind = src["kind"]
                if src["course"]:
                    one(db.courses, src["course"])
                if kind != "priority":
                    row["title"] = field(changes, "title", 140)
                if kind in ("session", "reschedule"):
                    row.update(
                        planned=day(changes, "planned"),
                        start=clock(changes, "start"),
                        minutes=minutes(changes, "minutes", 240),
                    )
                    if action == "approve" and (
                        not row["planned"]
                        or datetime.fromisoformat(row["planned"] + "T" + row["start"])
                        < datetime.now().replace(second=0, microsecond=0)
                    ):
                        abort(400, "Choose a future study time.")
                    if kind == "reschedule":
                        one(db.sessions, row["target"])
                if kind in ("task", "priority"):
                    row["priority"] = choice(changes, "priority", ("low", "medium", "high"))
                    if kind == "priority":
                        one(db.tasks, row["target"])
                    else:
                        row.update(due=day(changes, "due"), time=clock(changes, "time", True))
                        if row["time"] and not row["due"]:
                            abort(400, "Choose a due date for the time.")
                rows.append(row)
            if action == "approve":
                exclude = [r["target"] for r in rows if r["kind"] == "reschedule"]
                coach.conflicts(
                    rows,
                    list(
                        db.sessions.find(
                            {
                                **g.owner,
                                "done": False,
                                "_id": {"$nin": exclude},
                                "proposal": {"$ne": identity},
                            }
                        )
                    ),
                )
                if not rows and not material:
                    abort(400, "Choose something to save.")
                stamp = datetime.now(timezone.utc).isoformat()
                for i, row in enumerate(rows):
                    kind = row["kind"]
                    values = {k: v for k, v in row.items() if k not in ("kind", "target")}
                    if kind == "reschedule":
                        db.sessions.update_one({**g.owner, "_id": row["target"]}, {"$set": values})
                    elif kind == "priority":
                        db.tasks.update_one(
                            {**g.owner, "_id": row["target"]}, {"$set": {"priority": row["priority"]}}
                        )
                    else:
                        target = db.sessions
                        if kind == "task":
                            target = db.tasks
                            values = task_values(
                                dict(**values, done=False, reminder=g.profile["defaultReminder"])
                            )
                            values["source"] = None
                        target.update_one(
                            {**g.owner, "_id": identity + "-" + str(i)},
                            {
                                "$setOnInsert": {
                                    **values,
                                    "proposal": identity,
                                    "created": stamp,
                                    "done": False,
                                }
                            },
                            upsert=True,
                        )
            db.proposals.update_one(key, {"$set": dict(status="generating", rows=rows, material=material)})
        results = [r for r in record["results"] if r.get("id")]
        docs = record["documents"]
        for kind in material:
            if any(r["kind"] == kind for r in results):
                continue
            params = dict(
                course=record["course"],
                documents=docs,
                topic=record["focus"],
                kind=kind,
                mode="cards",
                count=min(50, max(5, len(docs))),
                minutes=30,
                revision=True,
                formats=["cards", "questions", "hints", "explain"],
            )
            if kind in ("exam", "quiz") and not g.profile.get("learning", {}).get("types"):
                params["types"] = (
                    ["scenario", "concept", "application", "short", "boolean", "mcq"]
                    if kind == "exam"
                    else ["mcq", "short", "concept", "boolean", "application"]
                )
            try:
                response = generate[kind](params)
                row = (response[0] if isinstance(response, tuple) else response).get_json()
                results.append(dict(kind=kind, id=row["_id"], notice=row.get("notice", "")))
            except HTTPException as error:
                results.append(dict(kind=kind, error=error.description))
            except Exception:
                app.logger.exception("Could not prepare an approved study resource")
                results.append(
                    dict(
                        kind=kind, error="The resource failed to save. Retry after checking the local model."
                    )
                )
            db.proposals.update_one(key, {"$set": {"results": results}})
        status = "partial" if any(r.get("error") for r in results) else "approved"
        db.proposals.update_one(key, {"$set": dict(status=status, results=results)})
        return jsonify(coach.public(one(db.proposals, identity)))
