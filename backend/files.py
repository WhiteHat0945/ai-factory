"""Skills and chat attachments: small .txt and .md files that are only ever read as text.

Nothing here is written to disk under a name that came from outside. The text goes into the
same database as everything else, so a file name can't point anywhere.
"""

import re
import time
import unicodedata
from urllib.parse import quote

TYPES = {"txt": "text/plain", "md": "text/markdown"}

SKILL_BYTES = 64_000
SKILL_LETTERS = 16_000
MOST_SKILLS = 100
SKILLS_PER_MESSAGE = 3

ATTACHMENT_BYTES = 1_000_000
FILES_PER_MESSAGE = 3
MOST_UNSENT = 20  # attachments that were picked and never sent
KEEP_UNSENT = 24 * 3600  # seconds


class FileError(Exception):
    """A file that can't be used, and why. `status` is the HTTP answer that fits."""

    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


async def read_body(request, limit):
    """The uploaded bytes. Stops reading as soon as there are too many."""
    too_big = FileError(f"That file is too big. The limit is {size_words(limit)}.", 413)
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > limit:
        raise too_big
    body = bytearray()
    async for piece in request.stream():
        body += piece
        if len(body) > limit:
            raise too_big
    return bytes(body)


def size_words(size):
    return f"{size // 1_000_000} MB" if size >= 1_000_000 else f"{size // 1000} KB"


def split_name(filename):
    """"C:\\notes\\My tone.MD" -> ("My tone", "md"). Refuses other kinds of files."""
    name = re.split(r"[/\\]", unicodedata.normalize("NFC", filename))[-1]
    name = "".join(letter for letter in name if letter.isprintable()).strip()
    stem, dot, kind = name.rpartition(".")
    kind = kind.lower()
    if not dot or kind not in TYPES:
        raise FileError("Only .txt and .md files can be used.", 415)
    stem = " ".join(re.sub(r'[<>:"|?*]', " ", stem).split()).strip(". ")
    if not stem:
        raise FileError("That file needs a name before the dot.")
    return stem[:60].rstrip(". "), kind


def to_text(raw):
    """Decode a text file. Anything that isn't readable text is refused, never guessed at."""
    if not raw.strip():
        raise FileError("That file is empty.")
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileError(
            "That file isn't readable text. It may be damaged, or saved in an old format. "
            "Save it again as UTF-8 text."
        ) from None
    return clean_text(text)


def clean_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if any(ord(letter) < 32 and letter not in "\n\t\f" for letter in text) or "\x7f" in text:
        raise FileError("That file isn't readable text. It holds data that isn't letters.")
    # Characters that can't be seen could hide something from the person who checks the file.
    text = "".join(
        letter for letter in text
        if letter in "\n\t\u200c\u200d" or unicodedata.category(letter) not in ("Cf", "Cc", "Co", "Cs")
    ).strip()
    if not text:
        raise FileError("That file is empty.")
    return text


def download_headers(name, kind):
    """Send a file as a download, with a name that is safe in a header."""
    plain = re.sub(r"[^A-Za-z0-9 _.-]", "_", name)
    return {
        "Content-Disposition":
            f"attachment; filename=\"{plain}.{kind}\"; filename*=UTF-8''{quote(f'{name}.{kind}', safe='')}",
        "Content-Type": f"{TYPES[kind]}; charset=utf-8",
        "Cache-Control": "no-store",
    }


class Skills:
    """Instructions the person wrote, kept until they delete them."""

    def __init__(self, store):
        self.store = store

    def list(self):
        skills = sorted(self.store.all("skill"), key=lambda s: s["name"].casefold())
        return [{k: s[k] for k in ("id", "name", "type", "letters", "updated")} for s in skills]

    def add(self, name, kind, text):
        if len(self.store.all("skill")) >= MOST_SKILLS:
            raise FileError(f"There is room for {MOST_SKILLS} skills. Delete one first.", 409)
        return self.store.add("skill", self._checked(name, kind, text))

    def save(self, skill, name, text):
        return self.store.put(
            "skill", {"id": skill["id"], **self._checked(name, skill["type"], text, skill["id"])}
        )

    def _checked(self, name, kind, text, own_id=None):
        name = " ".join(unicodedata.normalize("NFC", name).split())
        if not name or len(name) > 60:
            raise FileError("A skill's name needs 1 to 60 letters.")
        if re.search(r'[<>:"/\\|?*]', name) or not name.isprintable() or name != name.strip(". "):
            raise FileError('A skill\'s name can\'t start or end with a dot, or hold any of < > : " / \\ | ? *')
        if any(s["name"].casefold() == name.casefold() and s["id"] != own_id
               for s in self.store.all("skill")):
            raise FileError(f'There is already a skill called "{name}". Rename one of them.', 409)
        text = clean_text(text)
        if len(text) > SKILL_LETTERS:
            raise FileError(f"A skill can hold up to {SKILL_LETTERS:,} letters. This one has {len(text):,}.", 413)
        return {"name": name, "type": kind, "text": text, "letters": len(text), "updated": time.time()}


class Attachments:
    """Files for a chat message. One that is never sent is thrown away again."""

    def __init__(self, store):
        self.store = store
        self.tidy()

    def add(self, name, kind, text):
        self.tidy()
        return self.show(self.store.add("file", {
            "name": f"{name}.{kind}", "type": kind, "text": text, "words": len(text.split()),
            "added": time.time(), "sent": False,
        }))

    @staticmethod
    def show(item):
        return {k: item[k] for k in ("id", "name", "type", "words")}

    def remove(self, item):
        """Take back a file that wasn't sent. One in a chat goes when the chat goes."""
        if not item["sent"]:
            self.store.delete("file", item["id"])

    def tidy(self):
        unsent = [f for f in self.store.all("file") if not f["sent"]]
        for index, item in enumerate(reversed(unsent)):
            if index >= MOST_UNSENT - 1 or time.time() - item["added"] > KEEP_UNSENT:
                self.store.delete("file", item["id"])
