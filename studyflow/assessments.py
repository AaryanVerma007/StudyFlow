"""Server-owned practice and exam attempts. Answer keys stay here until review."""

import random
import re
import time

from flask import abort

rng = random.SystemRandom()


def integer(data, key, maximum, label, default=None):
    value = data.get(key, default)
    if type(value) is not int or not 1 <= value <= maximum:
        abort(400, f"Choose a whole number from 1 to {maximum} for {label}.")
    return value


def questions(items):
    pool = [row["answer"] for row in items]
    result = []
    for i, row in enumerate(items):
        others = pool[:i] + pool[i + 1 :]
        options = []
        prompt = row["prompt"]
        kind = row.get("type", "mcq")
        if kind == "boolean":
            truth = not others or rng.choice([True, False])
            sentence = row["context"]
            if not truth:
                replacement = rng.choice(others)
                sentence = re.sub(
                    re.escape(row["answer"]), lambda _: replacement, sentence, count=1, flags=re.I
                )
            prompt = "True or false? " + sentence
            options = ["True", "False"]
            row = {**row, "answer": "True" if truth else "False"}
        elif kind in ("short", "numeric"):
            if kind == "short":
                prompt += " Answer with the exact term or phrase in your notes."
        elif others:
            # Prefer alternatives from the same material before mixing subjects.
            near = [r["answer"] for j, r in enumerate(items) if j != i and r["document"] == row["document"]]
            choices = rng.sample(near, min(3, len(near)))
            remaining = [answer for answer in others if answer not in choices]
            choices.extend(rng.sample(remaining, min(3 - len(choices), len(remaining))))
            options = [row["answer"], *choices]
            rng.shuffle(options)
        elif kind in ("concept", "application", "scenario"):
            prompt += " Use the exact answer phrase from the text."
        else:
            # A single source cannot supply plausible alternative answers.
            row = {**row, "type": "short"}
            prompt = "Type the missing phrase exactly as it appears in the source. " + re.sub(
                re.escape(row["answer"]), "____", row["context"], flags=re.I
            )
        result.append({**row, "prompt": prompt, "options": options})
    return result


def correct(item, value):
    if value is None:
        return False
    if item["options"]:
        return item["options"][value] == item["answer"]

    def clean(s):
        return " ".join(s.split()).casefold().strip(" .!?")

    return clean(value) == clean(item["answer"])


def finish(db, owner, row, expired=False):
    if row["status"] != "active":
        return
    score = sum(correct(q, a) for q, a in zip(row["items"], row["answers"]))
    values = dict(status="finished", score=score, submitted=time.time(), expired=expired)
    db.attempts.update_one({**owner, "_id": row["_id"], "status": "active"}, {"$set": values})
    row.update(values)


def expire(db, owner):
    for row in db.attempts.find({**owner, "kind": "exam", "status": "active", "ends": {"$lte": time.time()}}):
        finish(db, owner, row, True)


def update(db, owner, row, data):
    now = time.time()
    query = {**owner, "_id": row["_id"]}
    if row["status"] == "active" and row.get("ends") and now >= row["ends"]:
        finish(db, owner, row, True)
    if not data or row["status"] == "finished":
        return
    action = data.get("action")
    if action == "start" and row["status"] == "ready":
        start = {"status": "active", "ends": now + 60 * row["minutes"]}
        db.attempts.update_one(query, {"$set": start})
        row.update(start)
        return
    if row["status"] != "active":
        abort(409, "Start the exam before answering.")
    if action == "submit" and row["kind"] == "exam":
        finish(db, owner, row)
        return
    if action != "answer":
        abort(400, "Choose an answer or submit your exam.")
    index = data.get("index")
    if type(index) is not int or not 0 <= index < len(row["items"]):
        abort(400, "Unknown question.")
    if row["kind"] == "quiz" and index != next((i for i, v in enumerate(row["answers"]) if v is None), None):
        abort(409, "This answer is already saved. Reopen the session to continue.")
    options = row["items"][index]["options"]
    value = data.get("value")
    if options:
        if type(value) is not int or not 0 <= value < len(options):
            abort(400, "Select one of the listed options.")
    elif not isinstance(value, str) or not value.strip() or len(value) > 600:
        abort(400, "Enter the missing phrase.")
    changes = {f"answers.{index}": value}
    if data.get("confidence") in ("low", "medium", "high"):
        changes[f"confidence.{index}"] = data["confidence"]
        row.setdefault("confidence", {})[str(index)] = data["confidence"]
    db.attempts.update_one(query, {"$set": changes})
    row["answers"][index] = value
    if row["kind"] == "quiz" and None not in row["answers"]:
        finish(db, owner, row)


def present(row):
    visible = {k: v for k, v in row.items() if k not in ("user", "items")}
    visible.update(serverTime=time.time(), items=[])
    if row["status"] == "ready":
        return visible
    for item, value in zip(row["items"], row["answers"]):
        out = {"prompt": item["prompt"], "options": item["options"]}
        out.update({k: item.get(k, "") for k in ("type", "difficulty")})
        if row["status"] == "finished" or row["kind"] == "quiz" and value is not None:
            out.update({k: item.get(k, "") for k in ("courseName", "unit", "concept")})
            out.update(
                {k: item[k] for k in ("answer", "explanation", "context", "filename", "page", "document")}
            )
            out["correct"] = correct(item, value)
        visible["items"].append(out)
    return visible
