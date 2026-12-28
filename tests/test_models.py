"""Tests downloading local models, with a stand-in for Ollama that follows its pull API.

Run it like the other tests: python -m unittest tests.test_models
"""

import tempfile
import threading
import time
import unittest

from backend.downloads import model_name
from backend.errors import AIError
from tests import fake_ollama, test_app, test_chats
from tests.test_app import Factory


class TestNames(unittest.TestCase):
    def test_names(self):
        for typed, name in {
            "qwen3.5:4b": "qwen3.5:4b", " llama3.2 ": "llama3.2", "someone/their-model:q4_K_M": "someone/their-model:q4_K_M",
            "https://ollama.com/library/qwen3.5:2b": "qwen3.5:2b", "ollama.com/someone/x": "someone/x",
        }.items():
            self.assertEqual(model_name(typed), name)
        for bad in (
            "", "a b", "x; rm -rf /", "$(reboot)", "`id`", "../../etc/passwd", "a/../b", "-flag", "a|b", "a&&b",
            "evil.example/x/y", "http://evil.example/x", "a:b:c", "x\ny", "x" * 81, "big:cloud", "big:31b-cloud", "é",
        ):
            with self.subTest(bad), self.assertRaises(AIError):
                model_name(bad)


class TestDownloads(unittest.TestCase):
    worker, line, follow, wait = (
        test_app.TestFactory.worker, test_app.TestFactory.line, test_app.TestFactory.follow,
        test_chats.TestChats.wait)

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

    def start(self, name):
        reply = self.http.post("/api/models/downloads", json={"model": name})
        self.assertEqual(reply.status_code, 202, reply.text)
        return reply.json()["id"]

    def look(self, item_id):
        return next(d for d in self.http.get("/api/models/downloads").json() if d["id"] == item_id)

    def finish(self, name):
        item_id, shares = self.start(name), []
        for _ in range(400):
            item = self.look(item_id)
            if item["total"]:
                shares.append(item["done"] / item["total"])
            if item["status"] in ("done", "failed", "stopped"):
                return item, shares
            time.sleep(0.02)
        self.fail("The download never ended")

    def installed(self):
        return {m["name"]: m for m in self.http.get("/api/status").json()["models"]}

    def test_download_select_use_and_delete(self):
        self.assertNotIn("tiny:1b", self.installed())
        item, shares = self.finish("tiny:1b")
        self.assertEqual((item["status"], item["done"], item["total"]), ("done", 1050, 1050))
        self.assertGreater(len(set(shares)), 3)  # it moved along, and never backwards
        self.assertEqual(shares[:-1], sorted(shares[:-1]))
        self.assertEqual(self.installed()["tiny:1b"]["parameters"], "1B")
        self.http.put("/api/settings", json={"default_model": "tiny:1b"})
        fake_ollama.SEEN.clear()
        chat = self.wait(self.http.post("/api/chats", json={"line_id": self.line(self.worker())["id"], "text": "Hi"}))
        self.assertEqual(chat["turns"][0]["run"]["status"], "done")
        self.assertEqual(fake_ollama.SEEN[0]["model"], "tiny:1b")
        self.assertEqual(self.http.post("/api/models/remove", json={"model": "tiny:1b"}).status_code, 204)
        self.assertNotIn("tiny:1b", self.installed())
        self.assertEqual(self.http.post("/api/models/remove", json={"model": "tiny:1b"}).status_code, 404)

    def test_what_can_go_wrong(self):
        for name, words in {
            "not-in-library": "no model called", "disk-full": "disk is full", "too-new": "newer version",
            "offline": "internet connection", "enormous": "enough room",
        }.items():
            with self.subTest(name):
                item, _ = self.finish(name)
                self.assertEqual(item["status"], "failed")
                self.assertIn(words, item["error"])
                self.assertNotIn(f"{name}:latest", self.installed())

    def test_broken_off_download_goes_on(self):
        item, _ = self.finish("breaks-off")
        self.assertIn("broke off", item["error"])
        item, shares = self.finish("breaks-off")
        self.assertEqual(item["status"], "done")
        self.assertGreaterEqual(shares[0], 0.5)
        self.assertEqual(len([d for d in self.http.get("/api/models/downloads").json() if d["model"] == "breaks-off:latest"]), 1)

    def test_stop_twice_and_restart(self):
        item_id = self.start("slow-pull")
        self.assertEqual(self.start("slow-pull"), item_id)  # one download, however often it is pressed
        self.http.delete(f"/api/models/downloads/{item_id}")
        self.assertEqual(self.look(item_id)["status"], "stopped")
        self.http.delete(f"/api/models/downloads/{item_id}")
        self.assertNotIn(item_id, [d["id"] for d in self.http.get("/api/models/downloads").json()])
        item_id = self.start("slow-pull")
        self.app.kill()
        type(self).app = Factory(self.ollama.server_port, self.temp.name)
        type(self).http = self.app.http
        self.assertIn("app was closed", self.look(item_id)["error"])

    def test_bad_names_never_reach_ollama(self):
        fake_ollama.PULLS.clear()
        for bad in ("x; rm -rf /", "../x", "evil.example/a/b", "big:cloud"):
            self.assertEqual(self.http.post("/api/models/downloads", json={"model": bad}).status_code, 503)
        self.assertEqual(fake_ollama.PULLS, [])

    def test_ollama_not_running(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            lonely = Factory(1, data)
            try:
                reply = lonely.http.post("/api/models/downloads", json={"model": "tiny:1b"})
                self.assertEqual(reply.status_code, 503)
                self.assertIn("Ollama isn't answering", reply.json()["detail"])
            finally:
                lonely.kill()


if __name__ == "__main__":
    unittest.main()
