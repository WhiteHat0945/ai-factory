"""A stand-in for Ollama, used only for testing. It speaks the same /api/tags and
/api/chat format but returns canned text, so the app can be tested without a model.

Run it with: python tests/fake_ollama.py [port]
"""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEEN = []  # every chat request, so tests can check what the app sent
DELAY = 0.0

MODELS = [
    {"name": "qwen3.5:4b", "size": 3_400_000_000},
    {"name": "broken:latest", "size": 1},
    {"name": "silent:latest", "size": 1},
    {"name": "chatty:latest", "size": 1},
    {"name": "refuses:latest", "size": 1},
    {"name": "cuts-out:latest", "size": 1},
    {"name": "slow:latest", "size": 1},
    {"name": "small-memory:latest", "size": 1},
    {"name": "big:cloud", "size": 1, "remote_host": "https://ollama.com", "remote_model": "big"},
]

REPLIES = {
    "Turn the job": "1. Open with the smell of fresh bread at six in the morning.\n"
    "2. Say what is new: a sourdough class every Saturday.\n"
    "3. Explain who it is for: beginners, no equipment needed.\n"
    "4. Close with how to book a place.",
    "Write the full": "By six in the morning, the whole street smells of bread.\n\n"
    "Now you can learn how we make it. Every Saturday we run a sourdough class for beginners. "
    "Bring yourself and an apron, and we will bring everything else.\n\n"
    "You go home with a loaf you shaped yourself and a jar of starter to keep it going.\n\n"
    "Places are limited, so stop by the counter to book yours.",
    "Improve": "The whole street smells of bread by six in the morning. Now you can learn how we make it.\n\n"
    "Our sourdough class runs every Saturday and is made for beginners. Bring an apron, and we "
    "will bring the rest. You go home with a loaf you shaped yourself and a jar of starter.\n\n"
    "Places are limited. Stop by the counter to book yours.",
}


# What the stand-in says as the assistant when a message has these words in it.
ANSWERS = {
    "name this conversation": "Weekend bread class",
    "sourdough": """Sourdough rises without yeast from a packet. **Wild yeast** in the starter does the work.

## What you need

1. A lively starter, fed the night before
2. Flour, water and salt
   - Bread flour gives the best rise
   - Use about 2% salt
3. Time, because it rests for *12 hours*

| Step | How long |
|---|---|
| Mix and rest | 1 hour |
| First rise | 4 hours |

More at https://example.com/bread.""",
    "loaves": """This works out how many loaves you can bake:

```python
def loaves(flour, each=500):
    \"\"\"How many loaves this much flour makes.\"\"\"
    return flour // each

print(loaves(2000))  # 4
```

Change `each` when your loaves are bigger.""",
}

ANSWERS.update({
    "mail to my landlord": """Here's an email you could send:

Subject: **Leaking kitchen tap**

Hi Sam,

The kitchen tap has been leaking since Monday. Could someone look at it **this week**?

Thanks,
Ana

---

Let me know if you'd like it more formal.""",
    "invitation": """Come and bake with us this Saturday at ten. We bring the flour, the starter and the aprons, and you
bring your friends and an empty stomach.

Everyone takes a warm loaf home, so tell us by Thursday how many of you are coming.""",
    "packing": """- [x] Passport
- [ ] Charger

```bash
$ pip install packing-list
$ python pack.py  # makes the list
```

```json
{"bags": 2, "heavy": true,}
```

> Travel light.

![A map](https://example.com/map.png) and [a trap](javascript:alert(1)) <img src=x onerror=alert(1)>""",
    "report on rye": """# Rye in short

Rye is a hardy grain.

## Where it grows

It grows in poor soil and cold places, where wheat gives up.

## What to bake

Dense, dark loaves that keep for days.""",
})

INSTALLED = []  # models that were downloaded during a test
PULLS = []  # the name of every download that was asked for
KEPT = {}  # how much of a broken-off download is already here
CONTEXTS = {"small-memory:latest": 2048}

# What goes wrong with a download, by model name.
PULL_ERRORS = {
    "not-in-library:latest": "pull model manifest: file does not exist",
    "disk-full:latest": "write /models/blobs/x: no space left on device",
    "too-new:latest": "pull model manifest: 412: this model requires a newer version of Ollama",
    "offline:latest": 'pull model manifest: Get "https://registry.ollama.ai": dial tcp: lookup: no such host',
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/api/tags":
            return self.send_json(200, {"models": MODELS + INSTALLED})
        self.send_json(404, {"error": "not found"})

    def do_DELETE(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        for models in (MODELS, INSTALLED):
            models[:] = [m for m in models if m["name"] != body["model"]]
        self.send_json(200, {})

    def pull(self, model):
        PULLS.append(model)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()

        def tell(**event):
            self.wfile.write(json.dumps(event).encode() + b"\n")
            self.wfile.flush()

        try:
            tell(status="pulling manifest")
            if model in PULL_ERRORS and model != "disk-full:latest":
                return tell(error=PULL_ERRORS[model])
            total = 10**16 if model == "enormous:latest" else 1000
            for done in range(KEPT.get(model, 0), total + 1, 100 if total == 1000 else total):
                tell(status="pulling abc", digest="sha256:abc", total=total, completed=done)
                time.sleep(0.3 if model == "slow-pull:latest" else max(DELAY * 3, 0.02))
                if done == 500 and model == "disk-full:latest":
                    return tell(error=PULL_ERRORS[model])
                if done == 500 and model == "breaks-off:latest" and model not in KEPT:
                    KEPT[model] = done
                    return
            tell(status="pulling def", digest="sha256:def", total=50, completed=50)
            tell(status="verifying sha256 digest")
            tell(status="writing manifest")
            INSTALLED.append({"name": model, "size": 1050, "details": {
                "parameter_size": "1B", "quantization_level": "Q4_K_M"}})
            tell(status="success")
        except (BrokenPipeError, ConnectionResetError):
            pass  # the app stopped the download

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            return self.send_json(200, {"capabilities": ["completion"] + ["vision"] * body["model"].startswith("qwen"),
                                        "model_info": {
                "general.architecture": "fake", "fake.context_length": CONTEXTS.get(body["model"], 131072)}})
        if self.path == "/api/pull":
            return self.pull(body["model"])
        SEEN.append(body)
        model = body["model"] if ":" in body["model"] else body["model"] + ":latest"
        if model == "refuses:latest":
            return self.send_json(500, {"error": "model requires more system memory"})
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()

        def chunk(content="", **extra):
            line = {"model": model, "message": {"role": "assistant", "content": content}, "done": False}
            line.update(extra)
            self.wfile.write(json.dumps(line).encode() + b"\n")
            self.wfile.flush()

        system = body["messages"][0]["content"].split("Your step:\n")[-1]
        text = next((r for key, r in REPLIES.items() if key in system), f"Result of: {system}")
        if "You are a helpful" in system:  # the assistant, who gets the chat itself
            asked = body["messages"][-1]["content"]
            text = next((r for key, r in ANSWERS.items() if key in asked), f"Answer to: {asked.split(chr(10) * 2)[-1]}")
        try:
            chunk(message={"role": "assistant", "content": "", "thinking": "hmm"})
            time.sleep(DELAY * 5)
            if model == "silent:latest":
                return chunk(done=True, done_reason="stop")
            for word in text.split(" "):
                chunk(word + " ")
                time.sleep(0.3 if model == "slow:latest" else DELAY)
                if model == "broken:latest":
                    self.wfile.write(b'{"error": "out of memory"}\n')
                    return
                if model == "cuts-out:latest":
                    return
            chunk(done=True, done_reason="length" if model == "chatty:latest" else "stop")
        except (BrokenPipeError, ConnectionResetError):
            pass  # the app cancelled


def serve(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    DELAY = 0.04
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 11434
    print(f"Pretend Ollama on http://127.0.0.1:{port}")
    serve(port).serve_forever()
