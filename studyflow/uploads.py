"""Extract only document text. No Office macros, embedded links or remote OCR."""

from io import BytesIO
import os
from pathlib import Path
import re
from struct import unpack_from
import subprocess
import tempfile
from zipfile import ZipFile

from defusedxml import ElementTree
import olefile
from PIL import Image, ImageOps
from .material import MAX_CHARS, MAX_PAGES, read_pdf

TYPES = {"pdf", "doc", "docx", "jpg", "jpeg", "png"}
ALLOWED = "Choose a PDF, DOC, DOCX, JPG, JPEG or PNG file. Audio and video are not supported."


def docx_text(content):
    with ZipFile(BytesIO(content)) as archive:
        files = archive.infolist()
        if (
            len(files) > 2000
            or sum(f.file_size for f in files) > 64 * 1024 * 1024
            or any(f.filename.lower().endswith("vbaproject.bin") for f in files)
        ):
            raise ValueError("This Word file is too complex or includes macros. Export a plain PDF.")
        if archive.getinfo("word/document.xml").file_size > 12 * 1024 * 1024:
            raise ValueError("Split the Word document into smaller files.")
        xml = ElementTree.fromstring(archive.read("word/document.xml"))
        if not xml.tag.endswith("}document"):
            raise ValueError("This file is not a Word document.")
        parts = []
        for node in xml.iter():
            kind = node.tag.split("}")[-1]
            if kind == "t":
                parts.append(node.text or "")
            elif kind in ("p", "tab", "br", "cr"):
                parts.append("\n" if kind != "tab" else " ")
        return "".join(parts)


def doc_text(content):
    """Read the main story of a Word 97–2003 binary document via its piece table."""
    with olefile.OleFileIO(BytesIO(content)) as file:
        if any(part.lower() in ("vba", "macros") for path in file.listdir() for part in path):
            raise ValueError("Macro-enabled documents aren’t supported. Save a plain copy.")
        doc = file.openstream("WordDocument").read()
        if doc[:2] != b"\xec\xa5":
            raise ValueError("This DOC version is unsupported. Export a DOCX or PDF.")
        flags = unpack_from("<H", doc, 10)[0]
        if flags & 0x8100:
            raise ValueError("Remove Word password protection before uploading.")
        table = file.openstream("1Table" if flags & 0x200 else "0Table").read()
        length = unpack_from("<I", doc, 76)[0]
        offset, size = unpack_from("<II", doc, 418)
        clx = table[offset : offset + size]
        pos = 0
        while clx[pos] == 1:
            pos += 3 + unpack_from("<H", clx, pos + 1)[0]
        if clx[pos] != 2:
            raise ValueError("Couldn’t locate the document text. Export it to DOCX.")
        count = (unpack_from("<I", clx, pos + 1)[0] - 4) // 12
        pos += 5
        if count < 1 or count > 100000 or length > MAX_CHARS:
            raise ValueError("Split this DOC into shorter sections and try again.")
        parts = []
        for n in range(count):
            first, last = unpack_from("<II", clx, pos + n * 4)
            if first >= length:
                break
            address = unpack_from("<I", clx, pos + 4 * (count + 1) + n * 8 + 2)[0]
            compressed = bool(address & (1 << 30))
            start = (address & 0x3FFFFFFF) // (2 if compressed else 1)
            stop = start + (min(last, length) - first) * (1 if compressed else 2)
            if last < first or stop > len(doc):
                raise ValueError("Invalid Word text boundaries. Export a new copy.")
            parts.append(doc[start:stop].decode("cp1252" if compressed else "utf-16le", "replace"))
        raw = re.sub(r"\x13[^\x14\x15]*[\x14\x15]", "", "".join(parts))
        return raw.replace("\r", "\n").replace("\x07", "\n")


def image_text(content, extension):
    with Image.open(BytesIO(content)) as img:
        if img.format != ("PNG" if extension == "png" else "JPEG") or getattr(img, "n_frames", 1) != 1:
            raise ValueError("Use a single JPG or PNG image that matches its filename.")
        if img.width * img.height > 32000000:
            raise ValueError("The image is too large to read. Resize it to 32 megapixels or less.")
        if os.name != "nt":
            raise ValueError("Windows OCR is unavailable. Upload a searchable PDF or Word file.")
        image = ImageOps.exif_transpose(img).convert("RGBA")
        image.thumbnail((5000, 5000))
        clean = Image.new("RGB", image.size, "white")
        clean.paste(image, mask=image.getchannel("A"))
    with tempfile.TemporaryDirectory() as folder:
        bitmap = Path(folder) / "page.png"
        clean.save(bitmap)
        try:
            result = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-File",
                    str(Path(__file__).with_name("ocr.ps1")),
                    str(bitmap),
                ],
                capture_output=True,
                timeout=45,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired):
            result = None
        if not result or result.returncode:
            raise ValueError(
                "Windows OCR couldn’t read the image. Check the installed OCR language or upload a searchable PDF."
            )
        return result.stdout.decode("utf-8-sig", "replace")


def extract(content, name):
    ext = Path(name).suffix.lower().lstrip(".")
    if ext not in TYPES:
        raise ValueError(ALLOWED)
    if not content:
        raise ValueError("This file is empty. Choose a file containing readable text.")
    if ext == "pdf":
        return read_pdf(content)
    try:
        raw = (
            doc_text(content)
            if ext == "doc"
            else docx_text(content)
            if ext == "docx"
            else image_text(content, ext)
        )
    except ValueError as exc:
        if str(exc).startswith(
            (
                "This ",
                "Split ",
                "Use ",
                "Remove ",
                "Windows ",
                "The image",
                "Macro-",
                "Couldn’t ",
                "Invalid Word",
            )
        ):
            raise
        raise ValueError("The file does not match its type. Export a new copy and try again.") from None
    except Exception:
        raise ValueError("Couldn’t read this file. Check the format or export a new copy.") from None
    raw = re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", "", raw).strip()
    if not re.search(r"\w{2,}", raw):
        raise ValueError(
            "No readable text was found. Try a clearer image or a document with selectable text."
        )
    if len(raw) > MAX_CHARS:
        raise ValueError("Too much text. Upload a shorter section.")
    pages = []
    for part in raw.split("\f"):
        while part.strip():
            stop = part.rfind("\n", 2500, 5000) if len(part) > 5000 else len(part)
            if stop < 0:
                stop = part.rfind(" ", 2500, 5000)
            stop = stop if stop > 0 else 5000
            pages.append(part[:stop].strip())
            part = part[stop:].strip()
    if len(pages) > MAX_PAGES:
        raise ValueError("Please split the document into smaller files.")
    return pages


def ocr_pdf(content, pages):
    """Render pages without usable text in bounded groups. Keep physical page numbers."""
    import pypdfium2 as pdfium
    import json

    if os.name != "nt":
        return pages
    targets = [i for i, p in enumerate(pages) if len(p.strip()) < 15]
    try:
        with pdfium.PdfDocument(content) as pdf:
            for offset in range(0, len(targets), 8):
                with tempfile.TemporaryDirectory() as folder:
                    batch = targets[offset : offset + 8]
                    for i in batch:
                        page = pdf[i]
                        size = max(page.get_size())
                        bitmap = page.render(scale=min(3.0, 2300 / max(1, size)))
                        bitmap.to_pil().save(Path(folder) / f"{i}.png")
                        bitmap.close()
                        page.close()
                    result = subprocess.run(
                        [
                            "powershell.exe",
                            "-NoProfile",
                            "-NonInteractive",
                            "-File",
                            str(Path(__file__).with_name("ocr.ps1")),
                            folder,
                        ],
                        capture_output=True,
                        timeout=100,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                    if result.returncode:
                        raise ValueError
                    for line in result.stdout.decode("utf-8-sig").splitlines():
                        row = json.loads(line)
                        if row["page"] in batch and len(row["text"]) > len(pages[row["page"]]):
                            pages[row["page"]] = row["text"]
                    if sum(map(len, pages)) > MAX_CHARS:
                        raise OverflowError
    except OverflowError:
        raise ValueError("Too much text after OCR. Split the PDF into smaller files.") from None
    except Exception:
        if not any(p.strip() for p in pages):
            raise ValueError(
                "Windows OCR couldn’t read these scanned pages. Check the OCR language or upload a searchable PDF."
            ) from None
    return pages
