"""Tests the built-in lines, and adding them to a factory that already has its own."""

import tempfile
import unittest
from pathlib import Path

from backend import starter
from backend.store import Store

ALL = [name for name, _ in starter.LINES]

# The lines that versions 1 and 2 started with. Their workers haven't changed since.
OLD_LINES = [
    ("Write and polish", ["planner", "writer", "editor"]),
    ("Shorten a long text", ["summarizer", "editor"]),
]


class TestStarters(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "factory.db")
        self.addCleanup(lambda: self.store.db.close())

    def names(self, kind):
        return [x["name"] for x in self.store.all(kind)]

    def make_old(self):
        """Turn this into a factory as an earlier version left it."""
        for kind in ("line", "worker"):
            for item in self.store.all(kind):
                self.store.delete(kind, item["id"])
        ids = {}
        for key in ("planner", "writer", "editor", "summarizer"):
            ids[key] = self.store.add("worker", {"model": "", **starter.WORKERS[key]})["id"]
        for name, keys in OLD_LINES:
            self.store.add("line", {"name": name, "worker_ids": [ids[k] for k in keys]})
        return ids

    def everything(self):
        return {(k, x["id"]): x for k in ("worker", "line", "run") for x in self.store.all(k)}

    def add_and_check_nothing_changed(self):
        before = self.everything()
        added = starter.add_missing(self.store)
        after = self.everything()
        self.assertEqual({key: after.get(key) for key in before}, before)
        self.assertEqual(starter.missing_lines(self.store), [])
        self.assertEqual(starter.add_missing(self.store), [])  # pressing twice adds nothing
        self.assertEqual(self.everything(), after)
        return [line["name"] for line in added]

    def test_new_factory(self):
        self.assertEqual(self.names("line"), ALL)
        self.assertEqual(sorted(self.names("worker")), sorted(w["name"] for w in starter.WORKERS.values()))
        self.assertEqual(starter.missing_lines(self.store), [])

    def test_instructions_are_short_and_forbid_inventing(self):
        for worker in starter.WORKERS.values():
            self.assertLess(len(worker["instructions"].split()), 90, worker["name"])
            if "writer" in worker["name"].lower():
                self.assertRegex(worker["instructions"], "Use only facts|Do not invent facts")

    def test_untouched_old_factory(self):
        self.make_old()
        self.store.add("run", {"job": "old", "status": "done", "steps": []})
        added = self.add_and_check_nothing_changed()
        self.assertEqual(added, ["Social post", "Email", "Product description"])
        self.assertEqual(self.names("worker").count("Editor"), 1)  # shared, not copied

    def test_changed_workers_are_left_alone(self):
        ids = self.make_old()
        self.store.put("worker", {**self.store.get("worker", ids["editor"]), "instructions": "Mine"})
        self.store.add("worker", {"model": "", "name": "email writer", "instructions": "Mine too", "temperature": 1})
        self.assertIn("Email", self.add_and_check_nothing_changed())
        self.assertEqual(self.names("worker").count("Editor (built-in)"), 1)
        self.assertIn("Email writer (built-in)", self.names("worker"))
        email = next(l for l in self.store.all("line") if l["name"] == "Email")
        self.assertNotIn(ids["editor"], email["worker_ids"])

    def test_worker_with_its_own_model_is_left_alone(self):
        ids = self.make_old()
        self.store.put("worker", {**self.store.get("worker", ids["editor"]), "model": "groq::x"})
        self.add_and_check_nothing_changed()
        email = next(l for l in self.store.all("line") if l["name"] == "Email")
        self.assertNotIn(ids["editor"], email["worker_ids"])

    def test_own_line_with_the_same_name(self):
        ids = self.make_old()
        mine = self.store.add("line", {"name": "EMAIL", "worker_ids": [ids["writer"]]})
        self.assertNotIn("Email", self.add_and_check_nothing_changed())
        self.assertEqual(self.store.get("line", mine["id"]), mine)

    def test_nothing_comes_back_by_itself(self):
        for line in self.store.all("line"):
            self.store.delete("line", line["id"])
        again = Store(Path(self.temp.name) / "factory.db")
        self.assertEqual(again.all("line"), [])
        self.assertEqual([name for name, _ in starter.missing_lines(again)], ALL)
        again.db.close()


if __name__ == "__main__":
    unittest.main()
