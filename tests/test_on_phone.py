"""Tests the factory as it runs inside the Android app, with a stand-in for Ollama's program.

Run it like the other tests: python -m unittest tests.test_on_phone
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent

# What the Android app does, and then waits so that the tests can use it.
APP = """
import sys, time
from backend import on_phone
print(on_phone.start(sys.argv[1], sys.argv[2], int(sys.argv[3])), flush=True)
for line in sys.stdin:
    print(on_phone.busy(), flush=True)
"""

PROGRAM = """#!{python}
import os, sys
sys.path.insert(0, {root!r})
assert sys.argv[1] == "serve"
assert not any(name.startswith("FACTORY_") for name in os.environ)
from tests import fake_ollama
fake_ollama.serve(int(os.environ["OLLAMA_HOST"].split(":")[1])).serve_forever()
"""


class TestOnPhone(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.files = Path(temp.name) / "files"
        self.programs = Path(temp.name) / "lib"
        self.files.mkdir()
        self.programs.mkdir()
        program = self.programs / "libollama.so"
        program.write_text(PROGRAM.format(python=sys.executable, root=str(ROOT)))
        program.chmod(0o755)

    def start(self, memory=12_000_000_000):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        self.process = subprocess.Popen(
            [sys.executable, "-c", APP, str(self.files), str(self.programs), str(memory)],
            cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        door = json.loads(self.process.stdout.readline())
        self.secret, self.url = door["secret"], f"http://127.0.0.1:{door['port']}"
        self.http = self.client(self.secret)
        for _ in range(100):
            if self.http.get("/api/status").json()["running"]:
                return
            time.sleep(0.1)
        self.fail("Ollama never answered")

    def client(self, secret):
        cookies = {"factory": secret} if secret else {}
        http = httpx.Client(base_url=self.url, trust_env=False, timeout=20, cookies=cookies)
        self.addCleanup(http.close)
        return http

    def stop(self):
        self.process.kill()
        self.process.communicate()
        try:  # Android closes the app's second program too
            os.kill(int((self.files / "ollama.pid").read_text()), 9)
        except (OSError, ValueError):
            pass

    def test_chats_without_a_computer(self):
        self.start()
        self.assertEqual(self.http.get("/api/phone").json(), {"here": False, "alone": True})
        self.assertEqual(self.http.put("/api/phone/on").status_code, 404)
        self.assertEqual(self.http.post("/api/phone/code").status_code, 404)
        self.http.put("/api/settings", json={"default_model": "qwen3.5:4b"})
        lines = self.http.get("/api/lines").json()
        self.assertEqual((lines[0]["name"], len(lines[0]["worker_ids"])), ("Quick answer", 1))
        line = lines[0]["id"]
        chat = self.http.post("/api/chats", json={"line_id": line, "text": "Hi"}).json()
        run = chat["turns"][0]["run"]["id"]
        with self.http.stream("GET", f"/api/runs/{run}/events") as events:
            self.assertIn("event: run", "".join(events.iter_text()))
        self.assertEqual(self.http.get(f"/api/runs/{run}").json()["status"], "done")
        self.process.stdin.write("busy?\n")
        self.process.stdin.flush()
        self.assertEqual(self.process.stdout.readline().strip(), "False")

    def test_other_apps_are_kept_out(self):
        self.start()
        for secret in (None, "wrong", self.secret + "x", '"; DROP'):
            for path in ("/", "/api/chats", "/api/companies", "/js/main.js"):
                with self.subTest(f"{secret} {path}"):
                    self.assertEqual(self.client(secret).get(path).status_code, 401)
        self.assertEqual(self.http.get("/api/chats", headers={"Host": "evil.example"}).status_code, 400)

    def test_a_model_that_fits_the_phone(self):
        self.start(memory=4_000_000_000)
        self.assertEqual(self.http.get("/api/status").json()["default_model"], "qwen3:0.6b")
        problem = self.http.put("/api/companies/groq/key", json={"key": "short"})
        self.assertEqual(problem.status_code, 422)  # keys are added on the phone itself

    def test_starts_again_with_the_same_chats(self):
        self.start()
        first = int((self.files / "ollama.pid").read_text())
        self.http.post("/api/skills?filename=tone.md", content=b"Be kind").raise_for_status()
        self.process.kill()
        self.process.communicate()
        os.kill(first, 0)  # the second program was left behind
        self.start()
        self.assertEqual([s["name"] for s in self.http.get("/api/skills").json()], ["tone"])
        self.assertNotEqual(int((self.files / "ollama.pid").read_text()), first)

    def test_ollama_is_started_again(self):
        self.start()
        os.kill(int((self.files / "ollama.pid").read_text()), 9)
        for _ in range(100):
            time.sleep(0.1)
            if self.http.get("/api/status").json()["running"]:
                return
        self.fail("Ollama didn't come back")


if __name__ == "__main__":
    unittest.main()
