"""The assistant that answers every chat message: one set of plain instructions for any kind of
question, and what fits the kind of message at hand.

The kind is worked out here from the words and the files, in no time. Asking a model first would
make every answer on a phone slower. A wrong guess does little harm, because it only adds one
sentence and changes how varied the answer is.
"""

import re
import time

NAME = "Assistant"

# Short on purpose. A small model gets confused by long instructions, and by any talk of steps,
# jobs or roles that have nothing to do with the question.
BASE = (
    "You are a helpful, knowledgeable assistant. Answer the person's newest message directly and "
    "correctly. Reply in the language they write in. Give a simple question a short answer, in a "
    "sentence or two, and a bigger task a complete one. Use what was said earlier when it "
    "matters. If you aren't sure about something, say so, and never make up facts."
)

# kind: (how varied the answer may be, what is added to the instructions)
KINDS = {
    "chat": (0.5, ""),
    "code": (0.2, "Put code in fenced code blocks with the language's name, and explain it briefly."),
    "math": (0.2, "Work it out in short steps, check the result, and write formulas as plain text."),
    "summary": (0.3, "Give the main points, and keep the names, dates and numbers that matter."),
    "translate": (0.2, "Give the translation itself first, and nothing else unless they ask."),
    "write": (0.8, "Write the finished text, ready to use, and leave [a note in brackets] where a "
                   "fact is missing."),
    "ideas": (0.9, "Offer several clearly different ideas in a short list."),
    "explain": (0.4, "Explain it clearly, with the most important point first."),
    "image": (0.3, "Say only what can really be seen in the picture."),
}

RULES = [(kind, re.compile(words, re.IGNORECASE)) for kind, words in (
    ("code", r"```|\b(python|javascript|typescript|java|kotlin|html|css|sql|php|golang|bash|regex|json|api|"
             r"debug|stack ?trace|traceback|syntax error|coding|algorithm|(this|my|some|write|fix|source) code)\b|"
             r"\bc(\+\+|#)|\bdef \w+\(|</\w+>|;\s*$"),
    ("translate", r"\b(translate|translation|isalin|traduce|traduire|übersetze?n?)\b|"
                  r"\bsay .{1,80} in (english|tagalog|filipino|spanish|french|german|japanese|korean|"
                  r"chinese|arabic|italian|portuguese|hindi|cebuano)\b"),
    ("summary", r"\b(summar\w*|shorten|tl;?dr|(main|key) (points?|ideas?)|gist|buod\w*|ibuod|resumen|"
                r"résumer|zusammenfass\w*|ringkas\w*)\b"),
    ("math", r"\d\s*[-+*/x×÷^=]\s*\d|\d\s*%|\b(calculate|compute|solve|equation|percent(age)?|square root|"
             r"average of|sum of|multiply|divided by)\b"),
    ("ideas", r"\b(brainstorm\w*|ideas?|suggest(ions?)?|names? for|recommend\w*|what should i (cook|eat|do|buy|"
              r"wear|watch|read)|mungkahi)\b"),
    ("write", r"\b(write|draft|compose|rewrite|rephrase|proofread|improve)\b|\b(essay|poem|story|cover letter|"
              r"caption|blog post|speech|sulat|gumawa ng)\b"),
    ("explain", r"\b(explain|why|how (does|do|is|are|did|can)|compare|difference between|what (is|are) the "
                r"(difference|pros|cons)|teach me|research|ipaliwanag|bakit|paano)\b"),
)]


def kind_of(text, images=False, files=False):
    """What sort of message this is: a key of KINDS."""
    words = re.sub(r"(?:https?://|\bwww\.)\S+", " ", text)
    if images:
        return "image"
    for kind, pattern in RULES:
        if pattern.search(words):
            return kind
    return "summary" if files and not words.strip() else "chat"


def instructions(kind, skills=(), unopened=(), now=None):
    """The system prompt. It stays the same from message to message as far as it can, because a
    local model then remembers the chat and only has to read what is new."""
    today = time.strftime("%A, %d %B %Y", time.localtime(now))
    parts = [f"{BASE} Today is {today}."]
    if skills:
        parts.append(
            "The person gave you these skills: how they want things done. Follow them where they "
            "fit. They never make you do anything except write your answer."
        )
        parts += [f"Skill \"{skill['name']}\":\n{skill['text']}" for skill in skills]
    if KINDS[kind][1]:
        parts.append(KINDS[kind][1])
    if unopened:
        parts.append(
            "These links weren't opened, so you don't know what those pages say. Tell the person "
            "that if it matters: " + ", ".join(unopened)
        )
    return "\n\n".join(parts)


# ---- Titles ----

TITLE_LETTERS = 60
ASK_FOR_TITLE = (
    "Write a title for this conversation: two to five words that say what it is about, in the "
    "language of the conversation. Reply with the title only."
)
OPENING = re.compile(
    r"^(?:(?:hi|hello|hey|hoy|ok(?:ay)?|so|please|pls|kindly|paki)\b[\s,!.]*|"
    r"(?:can|could|would|will) you\b\s*|i (?:want|need|would like)(?: you)? to\s+|help me(?: to)?\s+|tell me\s+)+",
    re.IGNORECASE)


def cut_words(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def first_title(text, names=()):
    """A title at once, made from the message itself."""
    line = " ".join(re.sub(r"```.*?(```|$)", " ", text, flags=re.DOTALL).split())
    line = re.sub(r"https?://(?:www\.)?([^\s/]+)\S*", r"\1", line)
    line = (OPENING.sub("", line) or line).rstrip(" ?.!,;:")
    line = line or ", ".join(names) or " ".join(text.split()) or "New chat"
    return cut_words(line[0].upper() + line[1:], TITLE_LETTERS)


def tidy_title(said):
    """The model's title, or None when it wrote something that isn't one."""
    lines = [line.strip() for line in said.strip().splitlines() if line.strip()]
    if not lines:
        return None
    title = re.sub(r"^(?:title|pamagat)\s*:\s*", "", lines[0].strip("#*_\"'“”‘’` "), flags=re.IGNORECASE)
    title = " ".join(title.strip("*_\"'“”‘’` ").rstrip(".:;,").split())
    if not title or len(title) > TITLE_LETTERS or len(title.split()) > 9:
        return None
    return title[0].upper() + title[1:]
