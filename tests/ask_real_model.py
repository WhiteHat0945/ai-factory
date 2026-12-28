"""Asks a real model a varied set of everyday questions, through the app as it runs on a phone.

This needs Ollama with the model installed, and takes some minutes, so it isn't one of the
ordinary tests. GitHub runs it on every change (see .github/workflows/android.yml).

  python -m tests.ask_real_model [model] [address of Ollama]
"""

import os
import re
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

from backend.on_phone import settings
from tests.test_app import Factory

# (what is asked, what a right answer has in it). A list is one chat, asked in that order.
QUESTIONS = [
    ("How many letter in the alphabet?", r"\b26\b|twenty[- ]six"),
    ("hi", r"\w"),
    ("What is the capital of the Philippines?", r"Manila"),
    ("how many days are in a leap year", r"\b366\b"),
    ("Who wrote Romeo and Juliet?", r"Shakespeare"),
    ("What is the boiling point of water in celsius?", r"\b100\b"),
    ("which planet is closest to the sun", r"Mercury"),
    ("What color do you get when you mix blue and yellow?", r"green"),
    ("Is a tomato a fruit or a vegetable?", r"fruit"),
    ("Why is the sky blue?", r"scatter"),
    ("Explain photosynthesis to a 10 year old", r"(?s)(?=.*(sun|light))(?=.*(plant|lea))"),
    ("What's the difference between weather and climate?", r"(?s)(?=.*(long|years|decades))(?=.*(short|day))"),
    ("What is 15% of 200?", r"\b30\b"),
    ("12 x 12", r"\b144\b"),
    ("If a shirt costs 500 pesos and is 20% off, how much do I pay?", r"\b400\b"),
    ("Translate to Tagalog: Good morning", r"(?i)magandang umaga"),
    ("How do you say thank you in Japanese?", r"(?i)arigat|ありがとう"),
    ("Ano ang kabisera ng Pilipinas?", r"Maynila|Manila"),
    ("Write a python function that adds two numbers", r"(?s)```.*def .*return"),
    ("how do I center a div in css", r"(?s)(flex|grid|margin).*(center|auto)"),
    ("Fix this code: prnt('hello')", r"print\("),
    ("Write a short birthday message for my mom", r"(?i)birthday"),
    ("Write a one sentence email asking my boss for Friday off", r"(?i)friday"),
    ("Give me 3 business name ideas for a coffee shop", r"(?i)(brew|coffee|bean|cup|roast|caf|grind|mug|java|sip)"),
    ("What can I cook with eggs and rice?", r"(?i)fried rice|omelet|omurice|bowl|egg"),
    ("Suggest a good hobby for someone who likes the outdoors", r"(?i)hik|garden|camp|bird|cycl|fish|climb|photo|kayak"),
    ("Summarize this: The meeting moved from Monday to Thursday at 3 PM because the room is being painted. "
     "Bring your laptop and the sales report.", r"Thursday"),
    ("What day comes after Friday?", r"Saturday"),
    ("How many hours are in 3 days?", r"\b72\b"),
    ("Name three countries in Southeast Asia", r"Philippines|Vietnam|Thailand|Indonesia|Malaysia|Singapore|Cambodia|Laos"),
    ("What does CPU stand for?", r"(?i)central processing unit"),
    ("I feel stressed about my exams, any advice?", r"(?i)break|breath|sleep|study|plan|rest"),
    [("My name is Ana and I have two cats, Miso and Tofu.", r"(?i)miso|tofu|ana|cat"),
     ("What are my cats called?", r"(?s)(?=.*Miso)(?=.*Tofu)"),
     ("Write a haiku about them", r"\n")],
    [("Give me a recipe for pancakes", r"(?i)flour"),
     ("make it shorter", r"(?i)flour|milk|egg"),
     ("now for 10 people", r"(?i)flour|milk|egg")],
]
MUST = "How many letter in the alphabet?"
ENOUGH = 0.85

HANDBOOK = "\n\n".join(
    [f"Section {n}. This part describes routine number {n} of the garden club in ordinary words. Members water "
     "the beds, sweep the paths and put the tools back in the shed when they are finished." for n in range(1, 160)]
    + ["Section 160. The greenhouse key hangs behind the blue clock in the kitchen."]
    + [f"Section {n}. Another part about routine number {n}, with nothing special in it." for n in range(161, 220)])


def png(width, height, color_at):
    """A picture made from a function, without any library."""
    rows = b"".join(b"\0" + b"".join(bytes(color_at(x, y)) for x in range(width)) for y in range(height))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def red_circle(x, y):
    return (220, 30, 30) if (x - 256) ** 2 + (y - 192) ** 2 < 120 ** 2 else (255, 255, 255)


class Asker:
    def __init__(self, http):
        self.http = http
        self.rows = []

    def finish(self, reply):
        reply.raise_for_status()
        chat = reply.json()
        run = chat["turns"][-1]["run"]["id"]
        while True:
            now = self.http.get(f"/api/runs/{run}").json()
            if now["status"] in ("done", "failed", "cancelled"):
                return chat["id"], now
            time.sleep(0.2)

    def ask(self, words, right, chat=None, **more):
        path = f"/api/chats/{chat}/messages" if chat else "/api/chats"
        chat, run = self.finish(self.http.post(path, json={"text": words, **more}))
        answer = run["steps"][-1]["output"] or f"({run['error']})"
        good = bool(re.search(right, answer))
        self.rows.append((words, good))
        print(f"\n[{'right' if good else 'WRONG'}] {words}   ({run.get('kind')}, {run['steps'][-1]['seconds']} s)")
        print("    " + answer.replace("\n", "\n    ")[:900], flush=True)
        return chat

    def title(self, chat):
        for _ in range(60):
            found = next(c for c in self.http.get("/api/chats").json() if c["id"] == chat)
            if not found["naming"]:
                break
            time.sleep(0.5)
        print(f"    Title: {found['title']}", flush=True)

    def attach(self, name, raw):
        reply = self.http.post("/api/files", params={"filename": name}, content=raw)
        reply.raise_for_status()
        return reply.json()["id"]


def main(model="qwen3.5:2b-q4_K_M", ollama="http://127.0.0.1:11434"):
    phone = settings(Path("unused"), "unused", 0, 12_000_000_000)
    phone = {name: phone[name] for name in phone if name in (
        "FACTORY_CONTEXT", "FACTORY_MAX_OUTPUT", "FACTORY_PAGE_LETTERS", "FACTORY_HISTORY")}
    os.environ["FACTORY_MODEL"] = model
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        app = Factory(int(ollama.rpartition(":")[2]), data, **phone)
        app.http.timeout = 600
        try:
            asker = Asker(app.http)
            old = app.http.post("/api/workers", json={"name": "Old", "temperature": 0.5, "instructions":
                "Answer the person's message directly, in a few clear sentences. When they attached a file or "
                "linked to a page, answer from what it says."}).json()  # TEMPORARY: version 2.0's way
            line = app.http.post("/api/lines", json={"name": "Old way", "worker_ids": [old["id"]]}).json()
            for words, right in [QUESTIONS[i] for i in (0, 0, 0, 2, 0, 3, 0, 11, 0, 27, 0, 28, 0)]:
                asker.ask(words, right, line_id=line["id"])
            asker.rows.clear()
            print("---- The new way ----")
            for item in QUESTIONS:
                chat = None
                for words, right in item if isinstance(item, list) else [item]:
                    chat = asker.ask(words, right, chat)
                asker.title(chat)
            note = asker.attach("handbook.txt", HANDBOOK.encode())
            chat = asker.ask("Where is the greenhouse key?", r"(?i)clock", files=[note])
            asker.ask("What color is it?", r"(?i)blue", chat)
            sees = next(m for m in app.http.get("/api/status").json()["models"] if m["name"] == model)["vision"]
            print(f"\n{model} can look at pictures: {sees}")
            if sees:
                asker.ask("What shape and color is this?", r"(?is)(?=.*red)(?=.*circle)",
                          files=[asker.attach("shape.png", png(512, 384, red_circle))])
        finally:
            app.kill()
    right = sum(good for _, good in asker.rows)
    print(f"\n{model}: {right} of {len(asker.rows)} right")
    for words, good in asker.rows:
        if not good:
            print(f"  Wrong: {words}")
    return right >= ENOUGH * len(asker.rows) and dict(asker.rows)[MUST]


if __name__ == "__main__":
    sys.exit(0 if main(*sys.argv[1:]) else 1)
