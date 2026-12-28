"""Starts the real server next to a stand-in for Ollama and calls every API route.

Run from the project folder, after `python start.py` has set things up once:
  .venv/bin/python -m unittest -v tests.test_app        (Mac, Linux)
  .venv\\Scripts\\python -m unittest -v tests.test_app    (Windows)
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import httpx

from tests import fake_ollama

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Factory:
    """The real app in its own process, with its own empty database."""

    def __init__(self, ollama_port, data, module="backend", **extra):
        self.port = free_port()
        env = {
            **os.environ,
            "FACTORY_PORT": str(self.port),
            "FACTORY_DATA": data,
            "FACTORY_OLLAMA_URL": f"http://127.0.0.1:{ollama_port}",
            **extra,
        }
        self.process = subprocess.Popen([sys.executable, "-m", module], cwd=ROOT, env=env)
        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{self.port}", trust_env=False, timeout=20
        )
        for _ in range(100):
            try:
                self.http.get("/api/workers")
                return
            except httpx.ConnectError:
                time.sleep(0.1)
        raise RuntimeError("The app did not start")

    def kill(self):
        self.process.kill()
        self.process.wait()
        self.http.close()


class TestFactory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ollama = fake_ollama.serve()
        threading.Thread(target=cls.ollama.serve_forever, daemon=True).start()
        cls.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.app = Factory(cls.ollama.server_port, cls.temp.name)
        cls.http = cls.app.http

    @classmethod
    def tearDownClass(cls):
        cls.app.kill()
        cls.ollama.shutdown()
        cls.ollama.server_close()
        cls.temp.cleanup()

    def worker(self, name="Tester", model="", instructions="Do it"):
        r = self.http.post("/api/workers", json={
            "name": name, "instructions": instructions, "model": model, "temperature": 0.1})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def line(self, *workers):
        r = self.http.post("/api/lines", json={
            "name": "Test line", "worker_ids": [w["id"] for w in workers]})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def start(self, line, job="Announce the class"):
        r = self.http.post("/api/runs", json={"line_id": line["id"], "job": job})
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()["id"]

    def follow(self, run_id):
        """Read live events to the end, as the page does."""
        events, name = [], None
        with self.http.stream("GET", f"/api/runs/{run_id}/events") as reply:
            self.assertIn("text/event-stream", reply.headers["content-type"])
            for row in reply.iter_lines():
                if row.startswith("event: "):
                    name = row[7:]
                elif row.startswith("data: "):
                    events.append((name, json.loads(row[6:])))
        return events

    def finish(self, *workers):
        return self.follow(self.start(self.line(*workers)))[-1][1]

    def test_page_and_files(self):
        page = self.http.get("/")
        self.assertIn("Agentic AI 102", page.text)
        for path in ("/css/app.css", "/js/main.js"):
            self.assertEqual(self.http.get(path).status_code, 200, path)
        self.assertEqual(self.http.get("/../backend/config.py").status_code, 404)

    def test_status_hides_cloud_models(self):
        status = self.http.get("/api/status").json()
        self.assertTrue(status["running"])
        names = [m["name"] for m in status["models"]]
        self.assertIn("qwen3.5:4b", names)
        self.assertNotIn("big:cloud", names)

    def test_settings(self):
        def put(**changes):
            return self.http.put("/api/settings", json=changes)
        before = self.http.get("/api/settings").json()["default_model"]
        self.assertEqual(put(default_model="slow:latest").status_code, 200)
        self.assertEqual(self.http.get("/api/status").json()["default_model"], "slow:latest")
        self.assertIn("isn't installed", put(default_model="x").json()["detail"])
        self.assertEqual(put(default_model=" ").status_code, 422)
        self.assertEqual(self.http.get("/api/status").json()["default_model"], "slow:latest")
        self.assertEqual(put(default_model=before).status_code, 200)

    def test_name(self):
        """The name is kept beside the other settings, and never given to the AI."""
        self.assertFalse(self.http.get("/api/settings").json()["welcomed"])
        saved = self.http.put("/api/settings", json={"name": "  Ana\n María  <b>\u0000 ", "welcomed": True}).json()
        self.assertEqual((saved["name"], saved["welcomed"]), ("Ana María <b>", True))
        self.assertEqual(saved["default_model"], self.http.get("/api/status").json()["default_model"])
        self.assertEqual(len(self.http.put("/api/settings", json={"name": "x" * 90}).json()["name"]), 40)
        self.http.put("/api/settings", json={"name": "Ana María"})
        fake_ollama.SEEN.clear()
        self.finish(self.worker())
        self.assertNotIn("Ana", json.dumps(fake_ollama.SEEN, ensure_ascii=False))
        self.assertEqual(self.http.put("/api/settings", json={"name": ""}).json()["name"], "")

    def test_worker_routes(self):
        w = self.worker()
        changed = {**w, "name": "New name"}
        self.assertEqual(self.http.put(f"/api/workers/{w['id']}", json=changed).json()["name"], "New name")
        self.assertIn("New name", [x["name"] for x in self.http.get("/api/workers").json()])
        line = self.line(w)
        self.assertEqual(self.http.delete(f"/api/workers/{w['id']}").status_code, 409)
        self.http.delete(f"/api/lines/{line['id']}")
        self.assertEqual(self.http.delete(f"/api/workers/{w['id']}").status_code, 204)
        self.assertEqual(self.http.delete(f"/api/workers/{w['id']}").status_code, 404)
        for bad in ({"name": "", "instructions": "x"}, {"name": "x"},
                    {"name": "x", "instructions": "x", "temperature": 9}):
            r = self.http.post("/api/workers", json=bad)
            self.assertEqual(r.status_code, 422)
            self.assertIsInstance(r.json()["detail"], str)

    def test_line_routes(self):
        w = self.worker()
        line = self.line(w)
        r = self.http.put(f"/api/lines/{line['id']}", json={"name": "Two", "worker_ids": [w["id"]] * 2})
        self.assertEqual(len(r.json()["worker_ids"]), 2)
        self.assertEqual(self.http.post("/api/lines", json={"name": "x", "worker_ids": []}).status_code, 422)
        self.assertEqual(self.http.post("/api/lines", json={"name": "x", "worker_ids": ["no"]}).status_code, 404)
        self.assertEqual(self.http.delete(f"/api/lines/{line['id']}").status_code, 204)
        self.assertNotIn(line["id"], [x["id"] for x in self.http.get("/api/lines").json()])

    def test_starter_line_passes_work_along(self):
        line = next(x for x in self.http.get("/api/lines").json() if x["name"] == "Blog post")
        fake_ollama.SEEN.clear()
        events = self.follow(self.start(line))
        run = events[-1][1]
        self.assertEqual(run["status"], "done")
        self.assertEqual([s["status"] for s in run["steps"]], ["done"] * 3)
        streamed = "".join(d["text"] for n, d in events if n == "text" and d["step"] == 2)
        self.assertEqual(streamed.strip(), run["steps"][2]["output"])
        first, second, third = fake_ollama.SEEN
        self.assertNotIn("previous worker", first["messages"][1]["content"])
        self.assertIn(run["steps"][0]["output"], second["messages"][1]["content"])
        self.assertIn(run["steps"][1]["output"], third["messages"][1]["content"])
        self.assertIn("Announce the class", third["messages"][1]["content"])
        self.assertEqual(first["options"]["num_ctx"], 8192)
        self.assertEqual(self.http.get(f"/api/runs/{run['id']}").json(), run)

    def test_starter_routes(self):
        self.assertEqual(self.http.get("/api/starters").json(), {"missing": []})
        email = next(x for x in self.http.get("/api/lines").json() if x["name"] == "Email")
        self.http.delete(f"/api/lines/{email['id']}")
        self.assertEqual(self.http.get("/api/starters").json(), {"missing": ["Email"]})
        r = self.http.post("/api/starters")
        self.assertEqual((r.status_code, [x["name"] for x in r.json()]), (201, ["Email"]))
        self.assertEqual(r.json()[0]["worker_ids"], email["worker_ids"])
        self.assertEqual(self.http.post("/api/starters").json(), [])

    def test_problems_are_explained(self):
        cases = {
            "broken": "out of memory",
            "silent": "returned no text",
            "refuses": "more system memory",
            "cuts-out": "before the answer was finished",
        }
        for model, words in cases.items():
            with self.subTest(model):
                run = self.finish(self.worker(), self.worker(model=model), self.worker())
                self.assertEqual(run["status"], "failed")
                self.assertIn(words, run["error"])
                self.assertEqual([s["status"] for s in run["steps"]], ["done", "failed", "waiting"])

    def test_length_note(self):
        self.assertIn("length limit", self.finish(self.worker(model="chatty"))["steps"][0]["note"])

    def test_missing_and_cloud_models_are_refused(self):
        for model, words in (("not-here:1b", "ollama pull not-here:1b"), ("big:cloud", "cloud")):
            line = self.line(self.worker(model=model))
            r = self.http.post("/api/runs", json={"line_id": line["id"], "job": "x"})
            self.assertEqual(r.status_code, 503)
            self.assertIn(words, r.json()["detail"])

    def test_queue_cancel_and_delete(self):
        slow = self.line(self.worker(model="slow", instructions="many words " * 40))
        first, second = self.start(slow), self.start(slow)
        time.sleep(0.8)
        self.assertEqual(self.http.get(f"/api/runs/{first}").json()["status"], "running")
        self.assertEqual(self.http.get(f"/api/runs/{second}").json()["status"], "queued")
        self.assertEqual(self.http.delete(f"/api/runs/{first}").status_code, 409)
        self.assertEqual(self.http.post(f"/api/runs/{second}/cancel").json()["status"], "cancelled")
        stopped = self.http.post(f"/api/runs/{first}/cancel").json()
        self.assertEqual(stopped["status"], "cancelled")
        self.assertTrue(stopped["steps"][0]["output"])
        self.assertIn(first, [r["id"] for r in self.http.get("/api/runs").json()])
        self.assertEqual(self.http.delete(f"/api/runs/{first}").status_code, 204)
        self.assertEqual(self.http.get(f"/api/runs/{first}").status_code, 404)

    def test_other_sites_and_unknown_routes(self):
        r = self.http.post("/api/workers", json={}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.http.get("/api/workers", headers={"Host": "evil.example"}).status_code, 400)
        self.assertEqual(self.http.get("/api/nothing").status_code, 404)
        self.assertEqual(self.http.post("/api/runs", json={"line_id": "no", "job": "x"}).status_code, 404)


class TestTrouble(unittest.TestCase):
    def test_ollama_not_running(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            app = Factory(free_port(), data)
            try:
                status = app.http.get("/api/status").json()
                self.assertFalse(status["running"])
                line = app.http.get("/api/lines").json()[0]
                r = app.http.post("/api/runs", json={"line_id": line["id"], "job": "x"})
                self.assertEqual(r.status_code, 503)
                self.assertIn("ollama serve", r.json()["detail"])
            finally:
                app.kill()

    def test_app_closed_mid_job(self):
        ollama = fake_ollama.serve()
        threading.Thread(target=ollama.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            app = Factory(ollama.server_port, data)
            app.http.put("/api/settings", json={"default_model": "slow"})
            line = app.http.get("/api/lines").json()[0]
            run = app.http.post("/api/runs", json={"line_id": line["id"], "job": "x"}).json()
            time.sleep(0.5)
            app.kill()
            app = Factory(ollama.server_port, data)
            try:
                again = app.http.get(f"/api/runs/{run['id']}").json()
                self.assertEqual(again["status"], "failed")
                self.assertIn("closed", again["error"])
                self.assertEqual(app.http.get("/api/status").json()["default_model"], "slow")
            finally:
                app.kill()
                ollama.shutdown()
                ollama.server_close()


if __name__ == "__main__":
    unittest.main()
