"""Runs the whole factory inside the Android app, with no computer.

The app calls start() once. It starts Ollama, which the app carries with it, and then the same
web server as on a computer. Both only answer on the phone itself. Other apps on the phone could
still knock there, so every request to the factory needs a secret that is made anew at each start.
"""

import asyncio
import hmac
import json
import os
import secrets
import signal
import socket
import subprocess
import threading
import time
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

COOKIE = "factory"
ROOMY = 7_000_000_000  # bytes of memory in a phone sold with 8 GB
_running = {}


def loopback():
    """A free port, that only this phone can reach."""
    door = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    door.bind(("127.0.0.1", 0))
    return door


def settings(files, page, port, memory):
    """What is different from a computer. A computer keeps config.py's own values."""
    return {
        "FACTORY_DEVICE": "phone",
        "FACTORY_DATA": str(files / "data"),
        "FACTORY_FRONTEND": str(page),
        "FACTORY_OLLAMA_URL": f"http://127.0.0.1:{port}",
        "OLLAMA_MODELS": str(files / "models"),
        "FACTORY_MODEL": "qwen3.5:2b-q4_K_M" if memory >= ROOMY else "qwen3:0.6b",
        # A phone reads a few hundred words a second at best, so long pages would take minutes.
        "FACTORY_CONTEXT": "8192" if memory >= ROOMY else "4096",
        "FACTORY_MAX_OUTPUT": "2000",
        "FACTORY_PAGE_LETTERS": "6000",
        "FACTORY_HISTORY": "2000",
    }


class Ollama:
    """Ollama as a second program, started again if it stops by itself."""

    def __init__(self, programs, files, port):
        self.programs, self.files, self.port = Path(programs), files, port
        self.note = files / "ollama.pid"
        self.process = None

    def environment(self):
        kept = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "PYTHON"))}
        return {
            **kept,
            "HOME": str(self.files),
            "TMPDIR": os.environ.get("TMPDIR", str(self.files)),
            "LD_LIBRARY_PATH": str(self.programs),
            "OLLAMA_HOST": f"127.0.0.1:{self.port}",
            "OLLAMA_MODELS": str(self.files / "models"),
            "OLLAMA_NO_CLOUD": "1",  # nothing leaves the phone through Ollama's own servers
            "OLLAMA_NUM_PARALLEL": "1",
            "OLLAMA_MAX_LOADED_MODELS": "1",
        }

    def stop_the_last_one(self):
        """Android can close the app and leave Ollama running. Its port would be unknown."""
        try:
            pid = int(self.note.read_text())
            if b"libollama.so" in Path(f"/proc/{pid}/cmdline").read_bytes():
                os.kill(pid, signal.SIGKILL)
        except (OSError, ValueError):
            pass

    def run(self):
        (self.files / "models").mkdir(parents=True, exist_ok=True)
        self.stop_the_last_one()
        waits = 0
        while True:
            started = time.monotonic()
            with open(self.files / "ollama.log", "wb") as log:  # its own notes, never the messages
                try:
                    self.process = subprocess.Popen(
                        [str(self.programs / "libollama.so"), "serve"],
                        env=self.environment(), cwd=self.files,
                        stdin=subprocess.DEVNULL, stdout=log, stderr=log)
                except OSError as problem:
                    print(f"Ollama didn't start: {problem}", flush=True)
                    return
                self.note.write_text(str(self.process.pid))
                code = self.process.wait()
            waits = 0 if time.monotonic() - started > 60 else waits + 1
            print(f"Ollama stopped with code {code}", flush=True)
            if waits > 5:
                return
            time.sleep(min(2 ** waits, 20))


def gate(app, secret):
    """Let nothing in without the secret, which only this app's own page has."""
    async def guarded(scope, receive, send):
        if scope["type"] == "http":
            cookies = SimpleCookie()
            try:
                cookies.load(dict(scope["headers"]).get(b"cookie", b"").decode("latin-1"))
            except CookieError:
                pass
            shown = cookies[COOKIE].value if COOKIE in cookies else ""
            if not hmac.compare_digest(shown.encode(), secret.encode()):
                from .phone import answer

                return await answer(send, 401, "Only the Agentic AI 102 app can open this.")
        await app(scope, receive, send)
    return guarded


def start(files, programs, memory=0):
    """Start everything, and return {"port", "secret"} as JSON for the app."""
    if _running:
        return _running["door"]
    files = Path(files)
    (files / "data").mkdir(parents=True, exist_ok=True)
    with loopback() as spare:
        ollama_port = spare.getsockname()[1]
    # The app packs the page inside this folder. In the project it stands beside it.
    page = Path(__file__).parent / "page"
    if not page.is_dir():
        page = Path(__file__).parent.parent / "frontend"
    os.environ.update(settings(files, page, ollama_port, int(memory)))

    # Only now, because these read the settings when they are loaded.
    import uvicorn

    from .app import app
    from .phone import QuietServer

    ollama = Ollama(programs, files, ollama_port)
    threading.Thread(target=ollama.run, name="ollama", daemon=True).start()

    secret = secrets.token_urlsafe(32)
    door = loopback()
    server = QuietServer(uvicorn.Config(
        gate(app, secret), log_level="error", access_log=False, server_header=False, lifespan="on"))
    thread = threading.Thread(
        target=lambda: asyncio.run(server.serve(sockets=[door])), name="factory", daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError("The factory didn't start")
        time.sleep(0.02)
    _running.update(app=app, ollama=ollama, server=server, door=json.dumps(
        {"port": door.getsockname()[1], "secret": secret}))
    return _running["door"]


def busy():
    """Is something running that should go on while the person looks at another app?"""
    if not _running:
        return False
    state = _running["app"].state
    return bool(state.runner.live or state.downloads.live)
