"""Saves workers, lines, runs and settings in one SQLite file: data/factory.db."""

import json
import sqlite3
import time
import uuid

from . import config, starter


class Store:
    def __init__(self, path=None):
        if path is None:
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            path = config.DATA_DIR / "factory.db"
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS items ("
            "kind TEXT, id TEXT, created REAL, body TEXT, PRIMARY KEY (kind, id))"
        )
        self.db.commit()
        if self.get("settings", "main") is None:
            self._fill()
        self._close_interrupted_runs()

    def _fill(self):
        starter.add_missing(self)
        self.put("settings", {"id": "main", "default_model": config.DEFAULT_MODEL})

    def _close_interrupted_runs(self):
        """A run can't continue after the app was closed, so say so instead of hanging."""
        for run in self.all("run"):
            if run["status"] in ("queued", "running"):
                run["status"] = "failed"
                run["error"] = "The app was closed before this job finished. Run it again."
                for source in run.get("sources") or []:
                    if source["status"] != "done":
                        source["status"] = "failed"
                for step in run["steps"]:
                    if step["status"] == "running":
                        step["status"] = "failed"
                self.put("run", run)

    def all(self, kind, newest_first=False, limit=-1):
        order = "DESC" if newest_first else "ASC"
        rows = self.db.execute(
            f"SELECT body FROM items WHERE kind = ? ORDER BY created {order}, rowid {order} LIMIT ?",
            (kind, limit),
        )
        return [json.loads(body) for (body,) in rows]

    def get(self, kind, item_id):
        row = self.db.execute(
            "SELECT body FROM items WHERE kind = ? AND id = ?", (kind, item_id)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def add(self, kind, body):
        return self.put(kind, {"id": uuid.uuid4().hex[:12], **body})

    def put(self, kind, body):
        self.db.execute(
            "INSERT INTO items VALUES (?, ?, ?, ?) "
            "ON CONFLICT (kind, id) DO UPDATE SET body = excluded.body",
            (kind, body["id"], time.time(), json.dumps(body)),
        )
        self.db.commit()
        return body

    def delete(self, kind, item_id):
        done = self.db.execute("DELETE FROM items WHERE kind = ? AND id = ?", (kind, item_id))
        self.db.commit()
        return done.rowcount > 0
