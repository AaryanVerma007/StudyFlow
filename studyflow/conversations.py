"""Student-owned Professor history and progressive answer delivery."""

from datetime import datetime, timezone
import json
from queue import Queue
from threading import Thread
from uuid import uuid4

from flask import Response, abort
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

LIMIT = 10


def listing(db, owner):
    return list(
        db.conversations.find(owner, {"title": 1, "created": 1, "updated": 1})
        .sort("created", -1)
        .limit(LIMIT)
    )


def exchange(db, owner, lock, identity, scope, message, data, generate, emit=None):
    """Use the stored context for continuations. Do not hold the write lock during inference."""
    if identity:
        record = db.conversations.find_one(
            {**owner, "_id": identity}, {"messages": {"$slice": -4}, "scope": 1}
        )
        if not record:
            abort(404, "This conversation is no longer available. Start a new chat.")
        scope = record["scope"]
        if scope.get("archived"):
            abort(409, "The original file was replaced or removed. Start a new chat to use current material.")
        data["history"] = record["messages"]
    data["index"] = scope["index"]
    result = generate(scope, emit)
    if result.get("preview"):
        return result
    timestamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    row = {"question": message, **result}
    try:
        with lock:
            if identity:
                saved = db.conversations.update_one(
                    {**owner, "_id": identity}, {"$push": {"messages": row}, "$set": {"updated": timestamp}}
                )
                if not saved.matched_count:
                    result["saveError"] = "This chat was deleted. This reply couldn’t be saved."
                    return result
            else:
                identity = uuid4().hex
                db.conversations.insert_one(
                    {
                        **owner,
                        "_id": identity,
                        "created": timestamp,
                        "updated": timestamp,
                        "title": " ".join(message.split())[:90],
                        "scope": scope,
                        "messages": [row],
                    }
                )
            result["conversation"] = identity
            if not data.get("conversation"):
                excess = list(
                    db.conversations.find(
                        owner, {"_id": 1, "messages.proposal._id": 1, "messages.tutor.id": 1}
                    )
                    .sort("created", -1)
                    .skip(LIMIT)
                )
                if excess:
                    cleanup(db, owner, excess)
                    db.conversations.delete_many({**owner, "_id": {"$in": [d["_id"] for d in excess]}})
    except PyMongoError:
        result["saveError"] = (
            "Couldn’t confirm saving this conversation. Check your history and MongoDB connection."
        )
    return result


def stream(run):
    """One JSON line per delta, followed by a validated answer and its saved ID."""
    events = Queue()

    def produce():
        try:
            events.put({"result": run(lambda text: events.put({"delta": text}))})
        except HTTPException as exc:
            events.put({"error": exc.description})
        except PyMongoError:
            events.put({"error": "Couldn’t load the conversation or study data. Check MongoDB and retry."})
        except Exception:
            events.put({"error": "Professor couldn’t complete this reply. Please try again."})
        finally:
            events.put(None)

    def lines():
        Thread(target=produce, daemon=True).start()
        for event in iter(events.get, None):
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return Response(lines(), mimetype="application/x-ndjson", headers={"X-Accel-Buffering": "no"})


def cleanup(db, owner, records):
    for record in records:
        for m in record.get("messages", []):
            if "tutor" in m:
                db.tutors.delete_one({**owner, "_id": m["tutor"]["id"]})
            if "proposal" in m:
                db.proposals.delete_one(
                    {**owner, "_id": m["proposal"]["_id"], "status": {"$ne": "generating"}}
                )
