"""Works out what an attached file is, from its contents, and gets the text or picture out of it.

Nothing in a file is ever run. Text is only read, a PDF gives up its words, and a picture is
passed on as it is after its first bytes and its size were checked.
"""

import io
import re
import struct
import time
import zipfile
from xml.etree import ElementTree

from .errors import FileError

PICTURE_BYTES = 6_000_000
DOCUMENT_BYTES = 10_000_000
TEXT_BYTES = 1_000_000
BIGGEST = max(PICTURE_BYTES, DOCUMENT_BYTES, TEXT_BYTES)

MOST_PAGES = 300
MOST_LETTERS = 400_000  # of one document. A model never reads more than a part of that at once.
MOST_SECONDS = 25
MOST_PIXELS = 40_000_000

TEXT_TYPES = set(
    "txt md markdown csv tsv json jsonl yaml yml toml ini cfg conf log xml html htm css js mjs ts tsx jsx "
    "py java kt kts c h cpp hpp cs go rs rb php swift sh bat ps1 sql r lua dart gradle properties srt vtt tex rst"
    .split())
PICTURES = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
LOCKED = "That PDF is locked with a password. Save a copy without one, and attach that."
ALLOWED = "Pictures, PDFs, Word files (.docx) and text files can be used."


def sniff(raw):
    """"jpeg", "png", "webp", "gif", "pdf", "zip" or None, by the first bytes and not the name."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if b"%PDF-" in raw[:1024]:
        return "pdf"
    if raw.startswith(b"PK\x03\x04"):
        return "zip"
    return None


def picture_size(raw, kind):
    """Width and height, or None when the picture is damaged."""
    try:
        if kind == "png":
            return struct.unpack(">II", raw[16:24])
        if kind == "gif":
            return struct.unpack("<HH", raw[6:10])
        if kind == "webp":
            if raw[12:16] == b"VP8X":
                return tuple(1 + int.from_bytes(raw[at:at + 3], "little") for at in (24, 27))
            if raw[12:16] == b"VP8L":
                bits = int.from_bytes(raw[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            return tuple(size & 0x3FFF for size in struct.unpack("<HH", raw[26:30]))
        at = 2
        while at < len(raw) - 9:
            if raw[at] != 0xFF:
                return None
            mark = raw[at + 1]
            if mark == 0xFF:
                at += 1
            elif 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", raw[at + 5:at + 9])
                return width, height
            else:
                at += 2 + struct.unpack(">H", raw[at + 2:at + 4])[0]
    except struct.error:
        pass
    return None


def read_picture(raw, kind):
    if len(raw) > PICTURE_BYTES:
        raise FileError("That picture is too big. The limit is 6 MB.", 413)
    size = picture_size(raw, kind)
    if not size or not all(size):
        raise FileError("That picture is damaged, so it can't be opened.")
    if size[0] * size[1] > MOST_PIXELS:
        raise FileError("That picture has too many pixels. Make it smaller first.", 413)
    return {"media": PICTURES[kind], "width": size[0], "height": size[1]}


def tidy(text):
    """Text out of a document, without marks that can't be seen and without gaps."""
    text = "".join(c if c in "\n\t" or c.isprintable() else " " for c in text.replace("\r", "\n"))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{2,}", " ", text)).strip()


def read_pdf(raw):
    """The words of a PDF. This can take a while, so call it in a thread."""
    from pypdf import PdfReader  # only when it's needed, so that the app starts sooner
    from pypdf.errors import DependencyError

    until = time.monotonic() + MOST_SECONDS
    pieces, letters, read = [], 0, 0
    try:
        document = PdfReader(io.BytesIO(raw))
        if document.is_encrypted and not document.decrypt(""):
            raise FileError(LOCKED)
        pages = len(document.pages)
        for page in document.pages[:MOST_PAGES]:
            text = tidy(page.extract_text() or "")
            read += 1
            if text:
                pieces.append(f"[Page {read}]\n{text}")
                letters += len(text)
            if letters > MOST_LETTERS or time.monotonic() > until:
                break
    except (FileError, DependencyError) as problem:
        raise problem if isinstance(problem, FileError) else FileError(LOCKED) from None
    except Exception:  # a broken PDF can fail in many ways, and none may stop the app
        raise FileError("That PDF is damaged or of an unusual kind, so its text can't be read.") from None
    if letters < 10:
        raise FileError(
            "That PDF holds no text, only pictures of pages. Attach a photo or screenshot of the page instead.")
    return {"text": "\n\n".join(pieces), "pages": pages, "part": read < pages}


WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def read_word(raw):
    """The words of a .docx file, which is a zip with XML inside."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as inside:
            entry = inside.getinfo("word/document.xml")
            if entry.file_size > 30_000_000:
                raise FileError("That Word file is too big.", 413)
            with inside.open(entry) as file:
                body = file.read(30_000_001)
        if b"<!DOCTYPE" in body[:2000] or b"<!ENTITY" in body:
            raise FileError("That Word file can't be read safely.")
        lines = []
        for paragraph in ElementTree.fromstring(body).iter(f"{WORD}p"):
            lines.append("".join(
                (piece.text or "") if piece.tag == f"{WORD}t" else "\t" if piece.tag == f"{WORD}tab" else "\n"
                for piece in paragraph.iter() if piece.tag in (f"{WORD}t", f"{WORD}tab", f"{WORD}br")))
    except KeyError:
        raise FileError(f"That kind of file can't be used. {ALLOWED}", 415) from None
    except (zipfile.BadZipFile, ElementTree.ParseError, NotImplementedError, RuntimeError, OSError, EOFError):
        raise FileError("That Word file is damaged, so its text can't be read.") from None
    text = tidy("\n".join(lines))
    if not text:
        raise FileError("That Word file holds no text.")
    return {"text": text[:MOST_LETTERS], "part": len(text) > MOST_LETTERS}
