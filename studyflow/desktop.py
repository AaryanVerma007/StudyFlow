"""Windows reminder policy. All timestamps in tasks are local calendar values."""

from datetime import datetime, timedelta
import time

from datetime import timezone

HEARTBEAT_TTL = 25


def status(db, user):
    row = db.desktop.find_one({"_id": "local"}) or {}
    return row.get("active") == user and time.time() - row.get("heartbeat", 0) < HEARTBEAT_TTL


def deadline(task):
    if not task.get("due") or task.get("done") or task.get("reminder", -1) < 0:
        return None
    try:
        return datetime.fromisoformat(task["due"] + "T" + (task.get("time") or "23:59:59.999"))
    except (ValueError, TypeError):
        return None


def event(task, now):
    """One notification at the configured lead time, one in the final ten minutes."""
    due = deadline(task)
    if not due or now >= due:
        return None
    lead = task["reminder"]
    start = due - timedelta(minutes=lead) if lead else due.replace(hour=0, minute=0, second=0, microsecond=0)
    if due - now < timedelta(minutes=10):
        kind = "urgent"
    elif now >= start:
        kind = f"lead-{lead}"
    else:
        return None
    key = due.isoformat() + "/" + kind
    if task.get("desktopSent") == key:
        return None
    return {
        "key": key,
        "urgent": kind == "urgent",
        "title": task["title"],
        "due": due,
        "when": due.strftime("%b %d at %I:%M %p"),
    }


def poll(db, show, now=None):
    """Reserve alerts atomically so duplicate launches and reconnects cannot double-beep."""
    now = now or datetime.now()
    db.desktop.update_one({"_id": "local"}, {"$set": {"heartbeat": time.time()}}, upsert=True)
    device = db.desktop.find_one({"_id": "local"})
    user = device.get("active")
    if not user or not db.logins.find_one(
        {"_id": device.get("token"), "user": user, "expires": {"$gt": datetime.now(timezone.utc)}}
    ):
        return 0
    owner = {"user": user}
    profile = db.users.find_one({"_id": user}, {"reminders": 1, "desktop": 1, "theme": 1}) or {}
    if not profile.get("reminders") or not profile.get("desktop", True):
        return 0
    theme = profile.get("theme", "light")
    test = db.desktop.find_one_and_update(
        {"_id": "local", "active": user, "testUntil": {"$gt": time.time()}}, {"$unset": {"testUntil": ""}}
    )
    if test:
        show([{"title": "Desktop reminders are working", "when": "Test alert", "urgent": False}], theme)
        db.desktop.update_one({"_id": "local"}, {"$set": {"lastTest": time.time()}})
    pending = []
    query = {**owner, "done": False, "due": {"$gte": now.date().isoformat()}, "reminder": {"$gte": 0}}
    fields = {"title": 1, "due": 1, "time": 1, "reminder": 1, "desktopSent": 1}
    for task in db.tasks.find(query, fields).sort("due", 1):
        notice = event(task, now)
        if not notice:
            continue
        match = {
            **owner,
            "_id": task["_id"],
            "done": False,
            "due": task["due"],
            "time": task.get("time", ""),
            "reminder": task["reminder"],
            "desktopSent": {"$ne": notice["key"]},
        }
        if db.tasks.update_one(match, {"$set": {"desktopSent": notice["key"]}}).modified_count:
            pending.append((task, notice))
    if pending:
        try:
            if not db.desktop.find_one({"_id": "local", "active": user, "token": device["token"]}):
                return 0
            show(sorted((n for _, n in pending), key=lambda n: n["due"]), theme)
        except Exception:
            for task, notice in pending:
                db.tasks.update_one(
                    {**owner, "_id": task["_id"], "desktopSent": notice["key"]},
                    {"$unset": {"desktopSent": ""}},
                )
            raise
    return len(pending)
