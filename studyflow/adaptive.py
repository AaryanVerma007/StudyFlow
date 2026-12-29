"""Diversity, performance and learning controls shared across study tools."""

import re
from collections import defaultdict
from flask import abort
from . import retrieval

TYPES = {
    "mcq": "multiple-choice recall with a specific term as answer",
    "boolean": "identify a key term in a verifiable statement. Return that exact term as the answer. The app builds true or false options",
    "short": "short answer with a clear question that targets one exact term",
    "concept": "conceptual understanding of how or why two ideas are related",
    "application": "apply a rule in the passage to a concrete problem",
    "scenario": "a brief realistic scenario. Ask which concept fits the situation",
    "numeric": "find the numerical value given for a specific quantity in the passage",
}
LEVELS = ("Easy", "Medium", "Hard", "Mixed")


def validate_types(types):
    if (
        not isinstance(types, list)
        or not types
        or any(not isinstance(t, str) or t not in TYPES for t in types)
    ):
        abort(400, "Choose at least one supported question type.")
    return list(dict.fromkeys(types))


def preferences(profile):
    return profile.get("learning", {}) if profile.get("privacy", {}).get("personalize", True) else {}


def performance(db, owner, documents=None):
    from .assessments import correct

    totals = defaultdict(lambda: dict(right=0, total=0, unsure=0, documents=[]))
    for row in db.attempts.find({**owner, "status": "finished"}).sort("submitted", -1).limit(60):
        for i, (item, answer) in enumerate(zip(row["items"], row["answers"])):
            doc = item["document"]
            if documents is not None and doc not in documents:
                continue
            label = (
                item.get("concept")
                or row.get("topic")
                or retrieval.topic_label(item["context"])
                or item["filename"]
            )
            if label.endswith("?") or len(label.split()) > 7:
                label = retrieval.topic_label(item["context"]) or label
            entry = totals[label]
            entry["total"] += 1
            entry["right"] += int(correct(item, answer))
            entry["unsure"] += int(row.get("confidence", {}).get(str(i)) == "low")
            if doc not in entry["documents"]:
                entry["documents"].append(doc)
    result = []
    for topic, stats in totals.items():
        ratio = stats["right"] / stats["total"]
        status = (
            "Review"
            if ratio < 0.7 or stats["unsure"]
            else "Strong"
            if ratio >= 0.85 and stats["total"] >= 2
            else "Developing"
        )
        result.append(dict(topic=topic, **stats, status=status))
    return sorted(result, key=lambda t: (t["status"] != "Review", t["right"] / t["total"], -t["total"]))


def normalized(s):
    return " ".join(re.findall(r"\w+", s.casefold()))


def settings(db, owner, profile, data, docs):
    prefs = preferences(profile)
    types = validate_types(data.get("types", prefs.get("types", ["mcq"])))
    difficulty = data.get("difficulty", prefs.get("difficulty", "Mixed"))
    if difficulty not in LEVELS:
        abort(400, "Choose Easy, Medium, Hard or Mixed.")
    ids = [d["_id"] for d in docs]
    recent = []
    if not data.get("revision"):
        for collection in (db.practice, db.attempts):
            for row in (
                collection.find({**owner, "documents": {"$in": ids}}, {"items": 1})
                .sort("created", -1)
                .limit(8)
            ):
                recent.extend(i for i in row.get("items", []) if i.get("document") in ids)
    stats = performance(db, owner, ids) if profile.get("privacy", {}).get("personalize", True) else []
    total = sum(t["total"] for t in stats)
    ratio = sum(t["right"] for t in stats) / max(1, total)
    sequence = (
        ["Easy", "Medium", "Hard"]
        if not total
        else ["Easy", "Easy", "Medium"]
        if ratio < 0.6
        else ["Medium", "Hard", "Hard"]
        if ratio >= 0.85
        else ["Medium", "Easy", "Hard"]
    )
    if difficulty != "Mixed":
        sequence = [difficulty]
    return dict(
        types=types, levels=sequence, history=recent, stats=stats, revision=bool(data.get("revision"))
    )


class Diversity:
    def __init__(self, config):
        self.contexts = set()
        self.prompts = []
        self.vectors = []
        self.labels = set()
        for item in config.get("history", []):
            self.add(item)
        previous = retrieval.vectors(self.prompts[-180:])
        if previous is not None:
            self.vectors = list(previous)

    def blocked(self, text):
        line = normalized(text)
        return any(
            line == c or min(len(line), len(c)) >= 36 and (line in c or c in line) for c in self.contexts
        )

    def add(self, item):
        context = item.get("context") if item.get("sourceAI", True) else item.get("explanation")
        if context:
            self.contexts.add(normalized(context))
        self.prompts.append(item["prompt"])
        if context:
            self.labels.add(normalized(retrieval.topic_label(context)))

    def fresh(self, item):
        prompt = item["prompt"]
        terms = retrieval.terms(prompt)
        if any(
            normalized(prompt) == normalized(old)
            or terms
            and len(terms & retrieval.terms(old)) / len(terms | retrieval.terms(old)) >= 0.82
            for old in self.prompts
        ):
            return False
        encoded = retrieval.vectors([prompt])
        if encoded is not None:
            if any(float(encoded[0] @ prior) > 0.9 for prior in self.vectors):
                return False
            self.vectors.append(encoded[0])
        self.add(item)
        return True


def strategy(config, offset, line):
    types = config.get("types", ["mcq"])
    order = types[offset % len(types) :] + types[: offset % len(types)]
    numeric = bool(re.search(r"\b\d+(?:\.\d+)?\b", line))
    kind = next((t for t in order if t != "numeric" or numeric), None)
    levels = config.get("levels", ["Medium"])
    return kind, levels[offset % len(levels)]


def instructions(batch, config, offset):
    targets = {k: strategy(config, offset + i, v[2]) for i, (k, v) in enumerate(batch.items())}
    assignment = {k: level + " · " + TYPES[kind] for k, (kind, level) in targets.items() if kind}
    return targets, assignment


def annotate(row, kind, level):
    row.update(type=kind, difficulty=level, sourceAI=True)
    if kind == "numeric":
        number = re.search(r"\b\d+(?:\.\d+)?\b", row["context"])
        if not number:
            return False
        answer = number[0]
        prompt = "Which value completes the statement? " + re.sub(
            r"\b" + re.escape(answer) + r"\b", "____", row["context"]
        )
        row.update(
            prompt=prompt,
            answer=answer,
            front=prompt,
            explanation=row["context"],
            hints=["Identify the quantity and its unit.", "Look for the value in the cited definition."],
        )
    return True
