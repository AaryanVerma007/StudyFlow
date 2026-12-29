"""Conservative, local PDF review and extractive study aids."""

import calendar
from datetime import date
from io import BytesIO
import re

from pypdf import PdfReader

MAX_FILE = 10 * 1024 * 1024
MAX_PAGES = 120
MAX_CHARS = 500_000
MONTHS = {
    s.lower(): n for names in (calendar.month_name, calendar.month_abbr) for n, s in enumerate(names) if n
}
MONTHS["sept"] = 9
MONTH = r"(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
DATES = re.compile(
    rf"\b(?:\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}}|"
    rf"\d{{1,2}}[/-]\d{{1,2}}(?:[/-]\d{{2,4}})?|"
    rf"{MONTH}\s+{DAY}(?:,?\s+\d{{4}})?|{DAY}\s+{MONTH}(?:,?\s+\d{{4}})?)\b",
    re.I,
)
TASK = re.compile(
    r"\b(?:assignment|homework|quiz|exam|project|essay|paper|midterm|"
    r"report|test|presentation|problem set|worksheet|lab|exercise|submission|"
    r"reflection|dissertation|finals?)\b",
    re.I,
)
DUE = re.compile(
    r"\b(?:due(?:\s+(?:date|on|by|at))?|deadline|submit(?:\s+by)?|"
    r"hand in|turn in|due by|submission date)\b",
    re.I,
)
CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2})\s*([ap]\.?m\.?)?|\s*([ap]\.?m\.?))(?=\W|$)", re.I)
TRIM = " •·:-–—|,.;\t"


def read_pdf(content):
    if not content or not content.startswith(b"%PDF-"):
        raise ValueError("Choose a valid PDF file.")
    if len(content) > MAX_FILE:
        raise ValueError("This PDF exceeds the 10 MB upload limit.")
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise ValueError("Remove the PDF password before uploading.")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError("Please split the document into PDFs of 120 pages or fewer.")
        pages = []
        size = 0
        for pg in reader.pages:
            text = (pg.extract_text() or "").replace("\x00", "").strip()
            size += len(text)
            if size > MAX_CHARS:
                raise ValueError("Too much text. Upload a shorter section of this PDF.")
            pages.append(text)
    except ValueError as exc:
        if str(exc).startswith(("Remove the PDF", "Please split", "Too much text")):
            raise
        raise ValueError("Unable to read this PDF. Try exporting a fresh copy.") from None
    except Exception:
        raise ValueError("Unable to read this PDF. Try exporting a fresh copy.") from None
    if any(len(page.strip()) < 15 for page in pages):
        from .uploads import ocr_pdf

        pages = ocr_pdf(content, pages)
    if not any(re.search(r"\w{2,}", p) for p in pages):
        raise ValueError("No readable text found. Run OCR on scanned pages and try again.")
    return pages


def explicit_date(raw):
    """Never infer a year or choose between two plausible numeric conventions."""
    parts = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", raw.lower())
    a = re.findall(r"[a-z]+|\d+", parts)
    if len(a) != 3:
        return ""
    try:
        if len(a[0]) == 4 and a[0].isdigit():
            y, m, d = map(int, a)
        elif len(a[2]) == 4:
            y = int(a[2])
            if a[0] in MONTHS:
                m, d = MONTHS[a[0]], int(a[1])
            elif a[1] in MONTHS:
                m, d = MONTHS[a[1]], int(a[0])
            else:
                m, d = map(int, a[:2])
                if m <= 12 and d <= 12 and m != d:
                    return ""
                if m > 12:
                    m, d = d, m
        else:
            return ""
        return date(y, m, d).isoformat()
    except ValueError:
        return ""


def deadline(line):
    found = list(dict.fromkeys(DATES.findall(line)))
    times = list(CLOCK.finditer(line))
    if (
        len(found) > 1
        or len(times) > 1
        or re.search(r"\b(?:TBD|TBA|postponed|tentative|cancelled|canceled)\b", line, re.I)
    ):
        return "", "", "Conflicting or tentative deadline. Check the source."
    if not found:
        return "", "", "No complete date found. Check the source."
    if re.search(r"\b(?:released?|issued|assigned|posted|available|opens?)\b", line, re.I):
        return "", "", "This may be a release date. Confirm the deadline."
    day = explicit_date(found[0])
    if not day:
        return "", "", "Ambiguous date, invalid date or missing year."
    if re.search(r"\b(?:PST|PDT|EST|EDT|GMT|UTC|IST|CET|CEST|CST|CDT|MST|MDT|BST)\b", line):
        return day, "", "Convert the source time to your local time zone."
    if not times:
        return day, "", ""
    h, minutes, am, pm = times[0].groups()
    h, m, suffix = int(h), int(minutes or 0), (am or pm or "").lower()
    if (suffix and not 1 <= h <= 12) or h > 23 or m > 59:
        return day, "", "Check the time."
    if suffix:
        h = h % 12 + (12 if suffix.startswith("p") else 0)
    return day, f"{h:02d}:{m:02d}", ""


def suggestions(pages):
    result, seen = [], {}
    for page, text in enumerate(pages, 1):
        lines = [" ".join(s.split()).strip(TRIM) for s in text.splitlines() if s.strip()]
        i = 0
        while i < len(lines):
            line = lines[i]
            i += 1
            if not (TASK.search(line) or DUE.search(line)) or len(line) < 3:
                continue
            if not DATES.search(line) and i < len(lines) and (DUE.match(lines[i]) or DATES.match(lines[i])):
                line += " " + lines[i]
                i += 1
            if not DUE.search(line) and not DATES.search(line) and len(line.split()) > 14:
                continue
            if DUE.match(line) and i >= 2 and not (DUE.search(lines[i - 2]) or TASK.search(lines[i - 2])):
                line = lines[i - 2] + " " + line
            title = DUE.split(line, 1)[0]
            title = DATES.split(title, 1)[0].strip(TRIM)
            if len(title) < 3:
                title = DATES.sub("", DUE.sub("", line)).strip(TRIM)
            title = re.sub(r"\s+(?:by|on|at|is)$", "", title, flags=re.I).strip(TRIM)
            if (
                not title
                or title.lower() in ("assignment", "homework", "submission", "exam")
                and not DATES.search(line)
            ):
                continue
            day, time, warning = deadline(line)
            if len(line) > 600:
                day, time, warning = "", "", "Long passage. Verify the deadline in the document."
            item = dict(title=title[:140], due=day, time=time, page=page, excerpt=line[:600], warning=warning)
            key = title.casefold()
            if key in seen:
                other = seen[key]
                if (other["due"], other["time"]) == (day, time) and other["excerpt"] == item["excerpt"]:
                    continue
                for candidate in (other, item):
                    candidate.update(
                        due="", time="", warning="Repeated title with different details. Verify the deadline."
                    )
            seen[key] = item
            result.append(item)
            if len(result) >= 100:
                return result
    return result


DEFINITION = re.compile(
    r"^(.{2,70}?)\s+(is defined as|refers to|can be defined as|means|describes|"
    r"is|are|was|were|uses|stores|helps|allows|measures|occurs when|involves|"
    r"converts|represents|contains|requires|consists of|explains|enables|assigns)\s+(.{10,})$",
    re.I,
)
GLOSSARY = re.compile(r"^([\w ()'-]{2,50}?)\s*(:|–|—|\s-)\s+(.{10,})$")
STOP = set(
    "about above after again also among before being below between could every first from "
    "have into more most only other over some such than that their there these they this "
    "those through under using very when where which while will with would what does".split()
)


def study_text(text):
    """Reassemble PDFs that put each word on its own line, including older uploads."""
    lines = [line.strip() for line in text.replace("\u00ad", "").splitlines() if line.strip()]
    if len(lines) < 6 or sum(len(line.split()) == 1 for line in lines) < len(lines) * 0.6:
        return text
    joined = []
    for line in lines:
        if joined and re.search(r"[a-zA-Z]{3}-$", joined[-1]) and line[0].islower():
            joined[-1] = joined[-1][:-1] + line
        else:
            joined.append(line)
    body = re.sub(r"\s+([.,?!:;%)])", r"\1", " ".join(joined))
    body = re.sub(r"(?<=[.!?])\s+(?=[A-Z0-9•])", "\n", body)
    return re.sub(r"\s+(?=•|(?:Q(?:uestion)?\s*)?\d{1,2}[.)]\s+[A-Z])", "\n", body)


def passages(text):
    # Keep separate short headings out of sentences while joining line-wrapped prose.
    lines = [s.strip().lstrip("•· ") for s in study_text(text).splitlines()]
    block = ""
    for i, line in enumerate(lines):
        if (
            not line
            or TASK.search(line)
            and (DATES.search(line) or len(line.split()) < 5)
            or DUE.search(line)
        ):
            block = ""
            continue
        if (
            not block
            and len(line.split()) < 5
            and not re.search(r"[:.!?]$", line)
            and not GLOSSARY.match(line)
        ):
            continue
        block = (block + " " + line).strip()
        if (
            re.search(r"[.!?]$", line)
            or i == len(lines) - 1
            or not lines[i + 1]
            or len(block) > 450
            or DUE.search(lines[i + 1])
            or GLOSSARY.match(lines[i + 1])
        ):
            yield from re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", block)
            block = ""


def generate(documents, topic, limit=10):
    """Create checkable prompts from actual sentences. No network or LLM calls."""
    words = set(re.findall(r"\w+", topic.casefold())) - STOP
    if topic and not words:
        return []
    items, used = [], set()
    for doc in documents:
        for page, text in enumerate(doc["pages"], 1):
            sources = list(passages(text))
            for pos, sentence in enumerate(sources):
                match = DEFINITION.match(sentence.rstrip(".!")) or GLOSSARY.match(sentence.rstrip(".!"))
                if not (4 if match else 6) <= len(sentence.split()) <= 70 or len(sentence) > 480:
                    continue
                if DUE.search(sentence) or DATES.search(sentence) or sentence.endswith("?"):
                    continue
                if not sentence.endswith((".", "!")) and not match:
                    continue
                tokens = set(re.findall(r"\w+", sentence.casefold()))
                if not words.issubset(tokens):
                    continue
                if match:
                    term, verb, detail = match.groups()
                    subject = term[:1].lower() + term[1:] if term.startswith(("A ", "An ", "The ")) else term
                    prompt = f"How does the text describe {subject}?"
                    if verb.lower() in {"is", "are"}:
                        prompt = f"What {verb.lower()} {subject}?"
                    elif verb.lower() in {"means", "refers to", "is defined as", ":", "–", "—", " -"}:
                        prompt = f"What does “{term}” mean in this material?"
                    answer = detail[0].upper() + detail[1:] + "."
                    front = term
                    clue = detail.split()
                    hints = [
                        f"Look for a connection with “{max(clue, key=len).strip('.,')}”.",
                        f"The source begins “{term} {verb} {' '.join(clue[: min(3, len(clue) - 1)])} …”",
                    ]
                else:
                    candidates = [
                        w for w in re.findall(r"\b[A-Za-z]{4,}\b", sentence) if w.lower() not in STOP
                    ]
                    if not candidates:
                        continue
                    term = max(candidates, key=len)
                    front = re.sub(rf"\b{re.escape(term)}\b", "____", sentence, flags=re.I)
                    prompt = "Fill in the blank. " + front
                    answer = term
                    hints = [f"The missing word has {len(term)} letters.", f"It starts with “{term[:2]}”."]
                if term.casefold() in used:
                    continue
                used.add(term.casefold())
                # Include an adjacent, related sentence only when it shares a content word.
                context = ""
                keywords = {w for w in tokens - STOP if len(w) >= 5}
                for neighbor in (pos + 1, pos - 1):
                    if not 0 <= neighbor < len(sources):
                        continue
                    extra = sources[neighbor]
                    if (
                        extra.endswith(".")
                        and len(extra) < 380
                        and not DATES.search(extra)
                        and keywords.intersection(re.findall(r"\w+", extra.casefold()))
                    ):
                        context = extra
                        break
                items.append(
                    dict(
                        prompt=prompt,
                        front=front,
                        answer=answer,
                        hints=hints,
                        explanation=sentence,
                        context=context,
                        page=page,
                        document=doc["_id"],
                        filename=doc["name"],
                    )
                )
                if len(items) == limit:
                    return items
    return items
