"""Owner-scoped passage index with lexical matching and local MiniLM embeddings."""

from pathlib import Path
from collections import defaultdict
from itertools import zip_longest
import logging, json, threading, re, unicodedata
import numpy as np
from flask import abort
from .material import study_text, DUE, DATES

ROOT = Path(__file__).resolve().parents[1] / "local-ai" / "search"
encoder = None
lock = threading.Lock()
STOP = set(
    "what how where why when which about topic explain simply with from and the are was into can could please tell give create document pdf this these notes show practice questions quiz test based chapter material want only generate teach would have help need more summarize summary review learn understanding describe does using works study everything learn basics guide flashcards".split()
)
ALIASES = [
    ("ai", "artificial intelligence"),
    ("ml", "machine learning"),
    ("cpu", "central processing unit"),
    ("ram", "random access memory"),
    ("os", "operating system"),
    ("dbms", "database management system"),
    ("fifo", "first in first out"),
    ("lifo", "last in first out"),
    ("nlp", "natural language processing"),
    ("vm", "virtual machine"),
    ("iot", "internet of things"),
    ("nn", "neural network"),
]


def terms(text):
    raw = re.findall(r"[^\W_]+", text.casefold())
    return {
        w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is")) else w
        for w in raw
        if (len(w) > 2 or w in {"ai", "ml", "os", "vm", "nn"} or w.isdigit()) and w not in STOP
    }


def expand(text):
    text = text.casefold()
    for short, long in ALIASES:
        if re.search(r"\b" + short + r"\b", text):
            text += " " + long
        elif long in text:
            text += " " + short
    return text


class Encoder:
    def __init__(self):
        import onnxruntime as ort

        self.vocab = json.loads((ROOT / "tokenizer.json").read_text("utf-8"))["model"]["vocab"]
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 3
        self.model = ort.InferenceSession(
            str(ROOT / "model_quint8_avx2.onnx"), opts, providers=["CPUExecutionProvider"]
        )

    def ids(self, text):
        # Uncased BERT WordPiece with the model's own vocabulary.
        text = "".join(
            c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn"
        )
        ids = []
        for token in re.findall(r"[^\W_]+|[^\w\s]|_", text):
            start = 0
            parts = []
            while start < len(token):
                end = min(start + 100, len(token))
                while (
                    end > start
                    and (piece := self.vocab.get(("##" if start else "") + token[start:end])) is None
                ):
                    end -= 1
                if end == start:
                    parts = [self.vocab["[UNK]"]]
                    break
                parts.append(piece)
                start = end
                if len(parts) > 190:
                    break
            ids.extend(parts)
            if len(ids) >= 190:
                break
        return [self.vocab["[CLS]"], *ids[:190], self.vocab["[SEP]"]]

    def encode(self, strings):
        rows = [self.ids(s) for s in strings]
        x = np.zeros((len(rows), max(map(len, rows))), dtype=np.int64)
        for i, row in enumerate(rows):
            x[i, : len(row)] = row
        mask = (x != 0).astype(np.int64)
        data = {"input_ids": x, "attention_mask": mask, "token_type_ids": np.zeros_like(x)}
        hidden = self.model.run(None, {i.name: data[i.name] for i in self.model.get_inputs()})[0]
        pooled = (hidden * mask[:, :, None]).sum(1)
        return (pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)).astype("f")


def vectors(strings):
    global encoder
    if not strings or not (ROOT / "model_quint8_avx2.onnx").exists():
        return None
    with lock:
        if encoder is False:
            return None
        try:
            if encoder is None:
                encoder = Encoder()
            return np.concatenate([encoder.encode(strings[i : i + 16]) for i in range(0, len(strings), 16)])
        except Exception:
            # A damaged optional model must not leave a successful upload looking like a failure.
            logging.getLogger(__name__).exception("MiniLM failed. Using keyword search until restart.")
            encoder = False
            return None


def split(doc):
    for page, text in enumerate(doc.get("pages", []), 1):
        text = study_text(text)
        current = ""
        for part in re.split(r"(?<=[.!?।])\s+|\n\s*\n|\n(?=•|\d+[.)] |\w[\w ]{2,45}:)", text):
            # Keep slide and page headings visible in citations without making
            # them the subject of the first definition on the page.
            lines = [" ".join(line.split()) for line in part.splitlines() if line.strip()]
            body = []
            for i, line in enumerate(lines):
                body.append(line)
                if i + 1 < len(lines):
                    heading = (
                        len(line.split()) <= 5
                        and len(line) < 70
                        and not line.endswith(("-", ","))
                        and (line.isupper() or line[:1].isupper())
                        and lines[i + 1][:1].isupper()
                    )
                    body.append("\n\n" if heading else " ")
            part = "".join(body)
            while len(part) > 700:
                k = part.rfind(" ", 250, 700)
                if k < 0:
                    k = 700
                if current:
                    yield page, current
                yield page, part[:k]
                current, part = "", part[k:].strip()
            if current and len(current) + len(part) > 490:
                yield page, current
                current = ""
            current = (current + " " + part).strip()
        if current:
            yield page, current


def index(db, owner, doc):
    key = {**owner, "document": doc["_id"], "revision": doc.get("created", ""), "version": 3}
    found = list(db.chunks.find(key).sort("order", 1))
    if (
        found
        and found[0].get("total") == len(found)
        and (found[0].get("vector") or encoder is False or not (ROOT / "model_quint8_avx2.onnx").exists())
    ):
        return found
    parts = list(split(doc))
    enc = vectors([t for _, t in parts])
    rows = [
        dict(
            **key,
            page=p,
            order=i,
            course=doc["course"],
            name=doc["name"],
            unit=unit(doc),
            total=len(parts),
            text=t,
            vector=enc[i].tobytes() if enc is not None else b"",
        )
        for i, (p, t) in enumerate(parts)
    ]
    if db.documents.find_one({**owner, "_id": doc["_id"], "created": doc.get("created")}, {"_id": 1}):
        from pymongo import ReplaceOne

        if rows:
            db.chunks.bulk_write([ReplaceOne({**key, "order": r["order"]}, r, upsert=True) for r in rows])
    return rows


def unit(doc):
    return "Syllabus" if doc.get("kind") == "syllabus" else doc.get("unit") or "General"


def topic_label(text):
    text = re.sub(r"^[\W\d_]+", "", text.strip())
    match = re.search(
        r"(?:^|[.!?]\s+)((?:(?:A|The|An)\s+)?[\w-]+(?: [\w-]+){0,5})\s+(?:is|are|means|uses|refers to|describes|represents|measures|assigns|defines|allows|enables|provides|:)",
        text,
        re.I,
    )
    label = match[1] if match else " ".join(text.split()[:5])
    return re.sub(r"^(?:a|an|the) ", "", label, flags=re.I).strip(" .,:-")[:65]


def suggestions(docs):
    out = []
    for doc in docs:
        for _, part in split(doc):
            for line in re.split(r"(?<=[.!?])\s+|\n\n", part):
                if len(line.split()) < 3 or line.isupper():
                    continue
                if DATES.search(line) or DUE.search(line):
                    continue
                label = topic_label(line)
                if len(label) > 2 and label not in out:
                    out.append(label)
                if len(out) >= 5:
                    return out
    return out


def missing(docs):
    available = suggestions(docs)
    return "I couldn’t find that topic in the selected material. " + (
        "Try " + ", ".join(available) + "."
        if available
        else "Try another document or check the extracted text."
    )


def search(db, owner, docs, query="", limit=100):
    """Callers pass only authorized document records. Re-check ownership when reading cached chunks."""
    tokens = terms(query)
    expanded = terms(expand(query))
    target = vectors([query]) if tokens else None
    ranked = defaultdict(list)
    for doc in docs:
        if not any(t.strip() for t in doc.get("pages", [])):
            continue
        meta = terms(" ".join([doc["name"], doc.get("title", ""), unit(doc)]))
        for row in index(db, owner, doc):
            text = row["text"]
            words = terms(text)
            exact = len(tokens & words) / max(len(tokens), 1)
            alias = bool((expanded - tokens) & words) and len((expanded - tokens) & words) >= min(
                2, len(expanded - tokens)
            )
            semantic = (
                float(np.frombuffer(row["vector"], dtype="f") @ target[0])
                if target is not None and row["vector"]
                else 0
            )
            title = bool(tokens and tokens <= meta)
            if tokens and not (
                exact >= 0.45 or alias or title or semantic >= 0.49 or exact and semantic >= 0.32
            ):
                continue
            score = exact + max(semantic, 0) + 0.35 * alias + 0.25 * title
            ranked[doc["_id"]].append((score, doc, row["page"], text))
    for rows in ranked.values():
        rows.sort(key=lambda x: -x[0])
    if limit <= 8:
        return sorted([x for rows in ranked.values() for x in rows], key=lambda x: -x[0])[:limit]
    return [r for batch in zip_longest(*ranked.values()) for r in batch if r][:limit]


def select(db, owner, docs, topic):
    if not any(t.strip() for d in docs for t in d.get("pages", [])):
        abort(422, "No readable text. Check OCR or replace this document with a searchable copy.")
    hits = search(db, owner, docs, topic, 220)
    if topic and not hits:
        abort(422, missing(docs))
    for doc in docs:
        doc["_spans"] = [(page, text) for _, d, page, text in hits if d["_id"] == doc["_id"]]
    return docs


def citation(doc, page, text, courses):
    return dict(
        action="read",
        id=doc["_id"],
        page=page,
        label=f"{doc['name']} · p. {page}",
        course=courses.get(doc["course"], ""),
        unit=unit(doc),
        excerpt=text,
    )
