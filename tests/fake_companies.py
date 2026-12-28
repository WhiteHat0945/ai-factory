"""Stand-ins for Grok, OpenAI, Gemini, Claude and Groq, used only for testing.

They follow each company's documented format. The model name decides what happens:
"good" answers, and the others each go wrong in one way.
"""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GOOD_KEY = "test-key-that-works-123"
SEEN = []  # (company, model, body) of each request for an answer
LIMITED = set()  # companies that have already said "slow down" once

NAMES = [
    "good", "slowdown", "limit", "cuts-off", "long", "declines", "no-temperature",
    "repeats-key", "breaks", "no-credit", "down",
]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):
        pass

    def send(self, code, body, **headers):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(raw)

    def fail(self, company, code, message, kind="invalid_request_error", **headers):
        if company == "claude":
            body = {"type": "error", "error": {"type": kind, "message": message}}
        elif company == "gemini":
            body = {"error": {"code": code, "message": message, "status": kind}}
            if headers:  # Gemini says how long to wait inside the answer
                body["error"]["details"] = [{"retryDelay": f"{headers.pop('retry_after')}s"}]
        elif company == "grok":
            body = {"code": kind, "error": message}
        else:
            body = {"error": {"message": message, "type": kind, "code": kind}}
        self.send(code, body, **headers)

    def allowed(self, company):
        if company == "gemini":
            key = self.headers.get("x-goog-api-key", "")
        else:
            key = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if key == GOOD_KEY:
            return True
        if company == "gemini":
            self.fail(company, 400, f"API key not valid: {key}", "INVALID_ARGUMENT")
        elif company == "grok":
            self.fail(company, 400, f"Incorrect API key provided: {key[:4]}***. Get one at console.x.ai")
        else:
            self.fail(company, 401, f"Incorrect API key provided: {key}", "authentication_error")
        return False

    def do_GET(self):
        company = self.path.split("/")[1]
        if not self.allowed(company):
            return
        if company == "gemini":
            return self.send(200, {"models": [
                *({"name": f"models/{n}", "displayName": f"Gemini {n}",
                   "supportedGenerationMethods": ["generateContent"]} for n in NAMES),
                {"name": "models/embedding-1", "supportedGenerationMethods": ["embedContent"]},
            ]})
        if company == "claude":
            return self.send(200, {"data": [
                {"type": "model", "id": n, "display_name": f"Claude {n}",
                 "created_at": "2026-01-01T00:00:00Z"} for n in NAMES
            ], "has_more": False, "first_id": None, "last_id": None})
        if company == "grok":
            return self.send(200, {"models": [
                *({"id": n, "input_modalities": ["text"] + ["image"] * (n == "good"), "output_modalities": ["text"]}
                  for n in NAMES),
                {"id": "draws-image", "input_modalities": ["text"], "output_modalities": ["image"]}]})
        prefix = "gpt-" if company == "openai" else ""
        extra = ["gpt-image-1", "text-embedding-3"] if company == "openai" else ["whisper-large-v3"]
        self.send(200, {"object": "list", "data": [
            {"id": n, "object": "model", "created": 1, "active": True}
            for n in [prefix + n for n in NAMES] + extra
        ]})

    def do_POST(self):
        company = self.path.split("/")[1]
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.allowed(company):
            return
        model = body.get("model") or re.search(r"/models/(.+):stream", self.path).group(1)
        SEEN.append((company, model, body))
        name = model.removeprefix("gpt-")
        if name == "slowdown" and company not in LIMITED:
            LIMITED.add(company)
            return self.fail(company, 429, "Slow down", "rate_limit_error", retry_after="0.2")
        if name == "limit":
            return self.fail(company, 429, "Too many requests", "rate_limit_error")
        if name == "no-credit":
            kind = "billing_error" if company == "claude" else "insufficient_quota"
            return self.fail(company, 402 if company == "claude" else 429, "Pay up", kind)
        if name == "down":
            return self.fail(company, 503, "Overloaded", "api_error")
        if name == "repeats-key":
            return self.fail(company, 400, f"Bad request made with {GOOD_KEY}")
        if name == "no-temperature" and '"temperature"' in json.dumps(body):
            return self.fail(company, 400, "Unsupported parameter: 'temperature' is not supported")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        getattr(self, company)(name)

    def event(self, body):
        if "type" in body:
            self.wfile.write(f"event: {body['type']}\n".encode())
        self.wfile.write(b"data: " + json.dumps(body).encode() + b"\n\n")
        self.wfile.flush()

    def groq(self, name):
        def chunk(delta, why=None):
            self.event({"choices": [{"index": 0, "delta": delta, "finish_reason": why}]})
        chunk({"role": "assistant", "reasoning": "secret thoughts"})
        chunk({"content": "Hello "})
        if name == "cuts-off":
            return
        if name == "breaks":
            return self.event({"error": {"message": "It broke"}})
        chunk({"content": "from Groq"})
        chunk({}, {"long": "length", "declines": "content_filter"}.get(name, "stop"))
        self.wfile.write(b"data: [DONE]\n\n")

    def grok(self, name):
        self.openai(name, "Grok")

    def openai(self, name, shown="OpenAI"):
        self.event({"type": "response.created", "response": {}})
        self.event({"type": "response.reasoning_summary_text.delta", "delta": "secret thoughts"})
        self.event({"type": "response.output_text.delta", "delta": "Hello "})
        if name == "cuts-off":
            return
        if name == "breaks":
            return self.event({"type": "response.failed", "response": {
                "error": {"code": "server_error", "message": "It broke"}}})
        if name == "declines":
            return self.event({"type": "response.refusal.delta", "delta": "No"})
        self.event({"type": "response.output_text.delta", "delta": f"from {shown}"})
        if name == "long":
            return self.event({"type": "response.incomplete", "response": {
                "incomplete_details": {"reason": "max_output_tokens"}}})
        self.event({"type": "response.completed", "response": {"status": "completed"}})

    def gemini(self, name):
        def chunk(text, why=None, **part):
            candidate = {"content": {"role": "model", "parts": [{"text": text, **part}]}}
            self.event({"candidates": [{**candidate, **({"finishReason": why} if why else {})}]})
        chunk("secret thoughts", thought=True)
        chunk("Hello ")
        if name == "cuts-off":
            return
        if name == "breaks":
            return self.event({"error": {"code": 500, "message": "It broke"}})
        chunk("from Gemini", {"long": "MAX_TOKENS", "declines": "SAFETY"}.get(name, "STOP"))

    def claude(self, name):
        self.event({"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": name, "content": [],
            "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}}})
        self.event({"type": "content_block_start", "index": 0,
                    "content_block": {"type": "thinking", "thinking": "", "signature": ""}})
        self.event({"type": "content_block_delta", "index": 0,
                    "delta": {"type": "thinking_delta", "thinking": "secret thoughts"}})
        self.event({"type": "content_block_stop", "index": 0})
        self.event({"type": "content_block_start", "index": 1,
                    "content_block": {"type": "text", "text": ""}})
        self.event({"type": "content_block_delta", "index": 1,
                    "delta": {"type": "text_delta", "text": "Hello "}})
        if name == "cuts-off":
            return
        if name == "breaks":
            return self.event({"type": "error", "error": {"type": "api_error", "message": "It broke"}})
        self.event({"type": "content_block_delta", "index": 1,
                    "delta": {"type": "text_delta", "text": "from Claude"}})
        self.event({"type": "content_block_stop", "index": 1})
        why = {"long": "max_tokens", "declines": "refusal"}.get(name, "end_turn")
        self.event({"type": "message_delta", "delta": {"stop_reason": why, "stop_sequence": None},
                    "usage": {"output_tokens": 5}})
        self.event({"type": "message_stop"})


def serve(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 21500
    print(f"Pretend companies on http://127.0.0.1:{port}")
    serve(port).serve_forever()
