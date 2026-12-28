"""The built-in workers and lines, made for written content.

A new factory starts with all of them. A factory that already has lines of its own gets
them only when someone presses "Add built-in lines", and nothing that exists is changed.

Keep instructions short and plain: small models on a home computer have to follow them.
"""

from . import config

NO_INVENTING = (
    "Use only facts, names and numbers from the job. If something important is missing, "
    "leave a short note in [square brackets] where it belongs."
)

WORKERS = {
    "planner": {
        "name": "Planner",
        "instructions": "Turn the job into a short outline. List three to six points in the order "
        "they should appear, with one sentence each on what to cover. Do not write the full piece.",
        "temperature": 0.5,
    },
    "writer": {
        "name": "Writer",
        "instructions": "Write the full piece, following the outline you are given. Use short "
        "paragraphs and everyday words. Do not invent facts, names or numbers that are not in the job.",
        "temperature": 0.8,
    },
    "social": {
        "name": "Social writer",
        "instructions": "Write one social media post for the job. Put the most interesting point "
        "in the first line. Stay under 80 words, and end with what the reader should do next. "
        "Add hashtags only if the job asks for them. " + NO_INVENTING,
        "temperature": 0.8,
    },
    "email": {
        "name": "Email writer",
        "instructions": "Write one email for the job. Start with a line that says Subject: and a "
        "short subject. Give the reason for writing in the first sentence, keep it under 150 "
        "words, and make one clear request. " + NO_INVENTING,
        "temperature": 0.6,
    },
    "product": {
        "name": "Product writer",
        "instructions": "Write a product description for the job. Start with one sentence on what "
        "it is and who it is for. Then write one short paragraph on how it helps, and a list of "
        "its main features. Do not make claims the job does not support. " + NO_INVENTING,
        "temperature": 0.7,
    },
    "editor": {
        "name": "Editor",
        "instructions": "Improve the text you are given. Fix mistakes, cut repetition and make "
        "sure it does what the job asked for. Return only the finished text.",
        "temperature": 0.3,
    },
    "summarizer": {
        "name": "Summarizer",
        "instructions": "Shorten the text to its main points. Keep every name, date and number "
        "that matters. Aim for a fifth of the original length.",
        "temperature": 0.2,
    },
}

LINES = [
    ("Blog post", ["planner", "writer", "editor"]),
    ("Social post", ["social", "editor"]),
    ("Email", ["email", "editor"]),
    ("Product description", ["product", "editor"]),
    ("Shorten a long text", ["summarizer", "editor"]),
]

if config.DEVICE == "phone":
    # Every worker takes a while on a phone, so the first choice there is a line with only one.
    WORKERS["assistant"] = {
        "name": "Assistant",
        "instructions": "Answer the person's message directly, in a few clear sentences. When they "
        "attached a file or linked to a page, answer from what it says.",
        "temperature": 0.5,
    }
    LINES.insert(0, ("Quick answer", ["assistant"]))


def same_worker(mine, builtin):
    return not mine["model"] and all(mine[field] == value for field, value in builtin.items())


def missing_lines(store):
    """The built-in lines this factory doesn't have.

    A line counts as there when one has the same name, or the same built-in workers in the
    same order under another name.
    """
    workers = {w["id"]: w for w in store.all("worker")}
    lines = store.all("line")
    names = {line["name"].casefold() for line in lines}

    def already_there(name, keys):
        return name.casefold() in names or any(
            len(line["worker_ids"]) == len(keys)
            and all(
                i in workers and same_worker(workers[i], WORKERS[key])
                for i, key in zip(line["worker_ids"], keys)
            )
            for line in lines
        )

    return [(name, keys) for name, keys in LINES if not already_there(name, keys)]


def add_missing(store):
    """Add those lines and the workers they need. Returns the new lines."""
    workers = store.all("worker")
    ids = {}

    def worker_id(key):
        if key not in ids:
            builtin = WORKERS[key]
            found = next((w for w in workers if same_worker(w, {**builtin, "name": w["name"]})
                          and w["name"] in (builtin["name"], f"{builtin['name']} (built-in)")), None)
            if found is None:
                # Someone's own worker may have this name. Leave it alone and use another.
                taken = any(w["name"].casefold() == builtin["name"].casefold() for w in workers)
                name = f"{builtin['name']} (built-in)" if taken else builtin["name"]
                found = store.add("worker", {"model": "", **builtin, "name": name})
            ids[key] = found["id"]
        return ids[key]

    return [
        store.add("line", {"name": name, "worker_ids": [worker_id(k) for k in keys]})
        for name, keys in missing_lines(store)
    ]
