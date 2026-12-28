"""Tests chats: follow-ups, correcting a step, rerunning only later steps, and versions.

Run it like the other tests: python -m unittest tests.test_chats
"""

import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from backend import chats
from tests import fake_ollama, test_app
from tests.test_app import Factory


class TestChats(unittest.TestCase):
    worker, line, follow = (
        test_app.TestFactory.worker, test_app.TestFactory.line, test_app.TestFactory.follow
    )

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

    def setUp(self):
        self.three = self.line(*(self.worker(name=n, instructions=f"Be {n}") for n in "ABC"))
        fake_ollama.SEEN.clear()

    def seen(self):
        """What each worker was sent, as (instructions, message), since the last look."""
        sent = [
            (b["messages"][0]["content"].split("Your step:\n")[-1], b["messages"][1]["content"])
            for b in fake_ollama.SEEN
        ]
        fake_ollama.SEEN.clear()
        return sent

    def wait(self, reply, status=201):
        """Wait until the newest reply is finished, and return the chat as it is then."""
        self.assertEqual(reply.status_code, status, reply.text)
        chat = reply.json()
        for turn in chat["turns"]:
            self.follow(turn["run"]["id"])
        return self.http.get(f"/api/chats/{chat['id']}").json()

    def send(self, text, chat=None, line=None):
        path = f"/api/chats/{chat['id']}/messages" if chat else "/api/chats"
        return self.http.post(path, json={"line_id": (line or self.three)["id"], "text": text})

    def redo(self, run, index, action, text=""):
        return self.http.post(
            f"/api/runs/{run['id']}/steps/{index}/redo", json={"action": action, "text": text})

    def test_line_answers_and_chat_is_saved(self):
        chat = self.wait(self.send("  Write about bread\nplease "))
        self.assertEqual(chat["title"], "Write about bread please")
        run = chat["turns"][0]["run"]
        self.assertEqual(run["status"], "done")
        self.assertEqual([s["output"] for s in run["steps"]], [f"Result of: Be {n}" for n in "ABC"])
        self.assertIn(chat["id"], [c["id"] for c in self.http.get("/api/chats").json()])
        self.assertNotIn(run["id"], [r["id"] for r in self.http.get("/api/runs").json()])
        self.assertEqual(self.http.delete(f"/api/runs/{run['id']}").status_code, 409)

    def test_edited_step_reruns_only_later_steps(self):
        old = self.wait(self.send("Topic"))["turns"][0]["run"]
        self.seen()
        turn = self.wait(self.redo(old, 1, "edit", "My own words"))["turns"][0]
        sent = self.seen()
        self.assertEqual([who for who, _ in sent], ["Be C"])
        self.assertIn("My own words", sent[0][1])
        self.assertNotIn("Result of: Be B", sent[0][1])
        steps = turn["run"]["steps"]
        self.assertEqual((steps[0]["kept"], steps[1]["edited"], steps[1]["output"]), (True, True, "My own words"))
        self.assertEqual(turn["run"]["status"], "done")
        # The earlier version is still there, word for word.
        self.assertEqual([v["id"] for v in turn["versions"]], [old["id"], turn["run"]["id"]])
        self.assertEqual(turn["versions"][1]["change"], {"step": 1, "worker": "B", "action": "edit"})
        self.assertEqual(self.http.get(f"/api/runs/{old['id']}").json(), old)

    def test_asking_a_worker_reruns_it_and_later_steps(self):
        old = self.wait(self.send("Topic"))["turns"][0]["run"]
        self.seen()
        run = self.wait(self.redo(old, 1, "ask", "Make it warmer"))["turns"][0]["run"]
        sent = self.seen()
        self.assertEqual([who for who, _ in sent], ["Be B", "Be C"])
        self.assertIn("- Make it warmer", sent[0][1])
        self.assertIn("earlier version of this step:\nResult of: Be B", sent[0][1])
        self.assertIn("Result of: Be A", sent[0][1])
        self.assertNotIn("Make it warmer", sent[1][1])
        # A later correction higher up keeps what was asked of B, without its old draft.
        self.wait(self.redo(run, 0, "edit", "New start"))
        sent = self.seen()
        self.assertEqual([who for who, _ in sent], ["Be B", "Be C"])
        self.assertIn("- Make it warmer", sent[0][1])
        self.assertNotIn("earlier version", sent[0][1])

    def test_editing_the_last_step_needs_no_ai(self):
        old = self.wait(self.send("Topic"))["turns"][0]["run"]
        self.seen()
        run = self.redo(old, 2, "edit", "Final words").json()["turns"][0]["run"]
        self.assertEqual((run["status"], run["steps"][2]["output"]), ("done", "Final words"))
        self.assertEqual(self.seen(), [])
        self.assertEqual(self.follow(run["id"])[-1][1], run)

    def test_follow_up_builds_on_the_version_shown(self):
        chat = self.wait(self.send("Fact: we open at 9"))
        first = chat["turns"][0]["run"]
        self.redo(first, 2, "edit", "Edited answer")
        self.seen()
        self.wait(self.send("Shorter please", chat))
        for _, message in self.seen():  # every worker knows what the chat is about
            self.assertIn("- Fact: we open at 9", message)
            self.assertIn("The latest finished answer:\nEdited answer", message)
            self.assertIn("new message:\nShorter please", message)
        # Go back to the first version of the first reply, and to no second answer.
        other = self.wait(self.send("Fact: we open at 9"))
        original = other["turns"][0]["run"]
        self.redo(original, 2, "edit", "Edited answer")
        path = f"/api/chats/{other['id']}/turns/{other['turns'][0]['id']}/version"
        r = self.http.put(path, json={"run_id": original["id"]})
        self.assertEqual(r.json()["turns"][0]["run"]["id"], original["id"])
        self.assertEqual(self.http.put(path, json={"run_id": "no"}).status_code, 409)
        self.seen()
        self.wait(self.send("Shorter please", other))
        self.assertIn("answer:\nResult of: Be C", self.seen()[0][1])

    def test_history_has_a_limit(self):
        """A long chat sends no more than a short one."""
        chat = self.wait(self.send("FIRST " + "x" * 5000))
        self.redo(chat["turns"][0]["run"], 2, "edit", "y" * 30000)
        for n in range(4):
            chat = self.wait(self.send(f"message {n} " + "z" * 700, chat))
        self.seen()
        chat = self.wait(self.send("last one", chat))
        message = self.seen()[0][1]
        limit = chats.LATEST_ANSWER + chats.EARLIER_MESSAGES
        self.assertLess(len(message), limit + 400)
        self.assertIn("FIRST", message)
        self.assertIn("message 3", message)
        self.assertNotIn("message 0", message)
        self.assertTrue(chat["turns"][-1]["run"]["history_cut"])

    def test_stop_during_a_rerun(self):
        slow = self.worker(name="Slow", model="slow", instructions="many words " * 40)
        line = self.line(self.worker(name="A", instructions="Be A"), slow)
        # Stop the first reply too, then finish it by hand so there is a good version.
        chat = self.send("Topic", line=line).json()
        run_id = chat["turns"][0]["run"]["id"]
        time.sleep(1)
        self.http.post(f"/api/runs/{run_id}/cancel")
        good = self.redo({"id": run_id}, 1, "edit", "Good answer").json()["turns"][0]["run"]
        again = self.redo(good, 0, "edit", "New start").json()["turns"][0]["run"]
        time.sleep(0.8)
        # Nothing else may start in this chat meanwhile.
        self.assertEqual(self.send("Next", chat, line).status_code, 409)
        self.assertEqual(self.redo(good, 0, "again").status_code, 409)
        self.assertEqual(self.http.delete(f"/api/chats/{chat['id']}").status_code, 409)
        stopped = self.http.post(f"/api/runs/{again['id']}/cancel").json()
        self.assertEqual(stopped["status"], "cancelled")
        self.assertEqual([s["status"] for s in stopped["steps"]], ["done", "cancelled"])
        turn = self.http.get(f"/api/chats/{chat['id']}").json()["turns"][0]
        self.assertEqual(len(turn["versions"]), 3)
        self.assertEqual(self.http.get(f"/api/runs/{good['id']}").json(), good)
        # A follow-up uses the last finished answer, not the half one.
        self.seen()
        self.wait(self.send("Next", chat))
        self.assertIn("answer:\nGood answer", self.seen()[0][1])

    def test_again_after_a_failure(self):
        line = self.line(self.worker(name="A", instructions="Be A"), self.worker(model="broken"))
        run = self.wait(self.send("Topic", line=line))["turns"][0]["run"]
        self.assertEqual(run["status"], "failed")
        self.seen()
        self.wait(self.redo(run, 1, "again"))
        self.assertEqual([who for who, _ in self.seen()], ["Do it"])

    def test_bad_corrections(self):
        run = self.wait(self.send("Topic"))["turns"][0]["run"]
        self.assertEqual(self.redo(run, 9, "again").status_code, 409)
        self.assertEqual(self.redo(run, 0, "edit", "  ").status_code, 409)
        self.assertEqual(self.redo(run, 0, "other").status_code, 422)
        self.assertEqual(self.redo({"id": "no"}, 0, "again").status_code, 404)
        self.assertEqual(self.send(" ").status_code, 422)
        self.assertEqual(self.http.get("/api/chats/no").status_code, 404)
        job = self.http.post("/api/runs", json={"line_id": self.three["id"], "job": "x"}).json()
        self.follow(job["id"])
        self.assertEqual(self.redo(job, 0, "again").status_code, 409)

    def test_two_messages_at_once(self):
        chat = self.wait(self.send("Topic"))
        codes = []
        both = [threading.Thread(target=lambda: codes.append(self.send("Next", chat).status_code)) for _ in "12"]
        [t.start() for t in both]
        [t.join() for t in both]
        chat = self.http.get(f"/api/chats/{chat['id']}").json()
        self.assertEqual(len(chat["turns"]), 1 + codes.count(201))
        self.follow(chat["turns"][-1]["run"]["id"])

    def test_delete(self):
        chat = self.wait(self.send("Topic"))
        self.assertEqual(self.http.delete(f"/api/chats/{chat['id']}").status_code, 204)
        self.assertEqual(self.http.get(f"/api/chats/{chat['id']}").status_code, 404)
        self.assertEqual(self.http.get(f"/api/runs/{chat['turns'][0]['run']['id']}").status_code, 404)

    def test_old_data_opens(self):
        """A database exactly as the first version wrote it, before chats and keys."""
        step = {"worker": "Editor", "instructions": "Edit", "model": "qwen3.5:4b", "temperature": 0.3,
                "status": "done", "output": "Old result", "seconds": 1.0, "note": None}
        old = {
            "worker": {"id": "w1", "model": "", "name": "Mine", "instructions": "Be mine", "temperature": 0.7},
            "line": {"id": "l1", "name": "My line", "worker_ids": ["w1"]},
            "run": {"id": "r1", "line_id": "l1", "line_name": "My line", "job": "Old job",
                    "status": "done", "error": None, "created": 1.0, "steps": [step]},
            "settings": {"id": "main", "default_model": "qwen3.5:4b"},
        }
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            db = sqlite3.connect(Path(data) / "factory.db")
            db.execute("CREATE TABLE items (kind TEXT, id TEXT, created REAL, body TEXT, PRIMARY KEY (kind, id))")
            for kind, body in old.items():
                db.execute("INSERT INTO items VALUES (?, ?, 1, ?)", (kind, body["id"], json.dumps(body)))
            db.commit()
            db.close()
            app = Factory(self.ollama.server_port, data)
            try:
                self.http = app.http
                self.assertEqual(app.http.get("/api/workers").json(), [old["worker"]])
                self.assertEqual(app.http.get("/api/lines").json(), [old["line"]])
                self.assertEqual(app.http.get("/api/runs/r1").json(), old["run"])
                self.assertEqual([r["id"] for r in app.http.get("/api/runs").json()], ["r1"])
                self.assertEqual(app.http.get("/api/chats").json(), [])
                chat = self.wait(self.send("Hello", line=old["line"]))
                self.assertEqual(chat["turns"][0]["run"]["status"], "done")
                chat = self.wait(self.redo(chat["turns"][0]["run"], 0, "ask", "Again"))
                self.assertEqual(len(chat["turns"][0]["versions"]), 2)
            finally:
                app.kill()


if __name__ == "__main__":
    unittest.main()
