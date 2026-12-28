"""Tests the outside AI companies against stand-ins. No real company is contacted.

Run it like the other tests: python -m unittest tests.test_companies
"""

import json
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path

from tests import fake_companies, fake_ollama, test_app
from tests.fake_companies import GOOD_KEY, SEEN
from tests.samples import red_circle
from tests.test_app import Factory, free_port

COMPANIES = {"grok": "Grok", "openai": "OpenAI", "gemini": "Gemini", "claude": "Claude", "groq": "Groq"}


def company_urls(port):
    return {f"FACTORY_{c.upper()}_URL": f"http://127.0.0.1:{port}/{c}" for c in COMPANIES}


class TestCompanies(unittest.TestCase):
    worker, line, start, follow, finish = (
        test_app.TestFactory.worker, test_app.TestFactory.line, test_app.TestFactory.start, test_app.TestFactory.follow, test_app.TestFactory.finish
    )

    @classmethod
    def setUpClass(cls):
        cls.servers = [fake_companies.serve(), fake_ollama.serve()]
        for server in cls.servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        # A stray key in the environment must not be used or mixed in.
        stray = {"ANTHROPIC_API_KEY": "stray", "ANTHROPIC_BASE_URL": "http://127.0.0.1:1"}
        os.environ.update(company_urls(cls.servers[0].server_port) | stray)
        try:
            cls.app = Factory(cls.servers[1].server_port, cls.temp.name)
        finally:
            for name in [*company_urls(0), *stray]:
                os.environ.pop(name)
        cls.http = cls.app.http

    @classmethod
    def tearDownClass(cls):
        cls.app.kill()
        for server in cls.servers:
            server.shutdown()
            server.server_close()
        cls.temp.cleanup()

    def setUp(self):
        for company in COMPANIES:
            r = self.http.put(f"/api/companies/{company}/key", json={"key": f" {GOOD_KEY}\n"})
            self.assertEqual(r.status_code, 204, r.text)

    def model(self, company, name):
        return f"{company}::{'gpt-' if company == 'openai' else ''}{name}"

    def each(self, name):
        """Run a two-worker line on this model at every company."""
        for company, shown in COMPANIES.items():
            worker = self.worker(model=self.model(company, name))
            yield company, shown, self.finish(worker, worker)

    def assertFails(self, name, *words):
        for _, shown, run in self.each(name):
            self.assertEqual(run["status"], "failed")
            for word in words:
                self.assertIn(word.format(shown), run["error"])
            self.assertNotIn(GOOD_KEY, json.dumps(run))

    def test_list_shows_models_but_never_keys(self):
        r = self.http.get("/api/companies?refresh=true")
        self.assertNotIn(GOOD_KEY, r.text)
        self.assertEqual([c["name"] for c in r.json()], list(COMPANIES.values()))
        for company in r.json():
            self.assertEqual(set(company), {"id", "name", "keys_page", "key_set", "models", "error"})
            self.assertTrue(company["key_set"])
            ids = [m["id"] for m in company["models"]]
            self.assertIn(self.model(company["id"], "good"), ids)
            self.assertFalse([i for i in ids if "image" in i or "embed" in i or "whisper" in i])

    def test_a_good_answer(self):
        for company, shown, run in self.each("good"):
            self.assertEqual(run["status"], "done", run["error"])
            self.assertEqual(run["steps"][0]["output"], f"Hello from {shown}")
            self.assertNotIn("secret", json.dumps(run))  # private reasoning stays out
            _, _, body = [s for s in SEEN if s[0] == company][-1]
            self.assertIn("Work from the previous worker", json.dumps(body))
        self.assertNotIn("temperature", next(b for c, _, b in SEEN if c == "claude"))
        for company in ("openai", "grok"):
            self.assertIs(next(b for c, _, b in SEEN if c == company)["store"], False)
        self.assertEqual(next(b for c, _, b in SEEN if c == "grok")["input"][0]["role"], "system")

    def test_choosing_a_model(self):
        """Only what can be used is taken, and the last one of each company is remembered."""
        def choose(model):
            return self.http.put("/api/settings", json={"default_model": model})
        before = self.http.get("/api/settings").json()["default_model"]
        self.assertEqual(choose("grok::good").json()["default_model"], "grok::good")
        self.assertEqual(choose("claude::long").json()["last_models"]["grok"], "grok::good")
        self.assertIn("doesn't offer made-up", choose("claude::made-up").json()["detail"])
        self.http.delete("/api/companies/gemini/key")
        refused = choose("gemini::good")
        self.assertEqual(refused.status_code, 503)
        self.assertIn("needs an API key", refused.json()["detail"])
        self.assertEqual(self.http.get("/api/status").json()["default_model"], "claude::long")
        self.assertEqual(choose(before).status_code, 200)

    def test_pictures_only_go_where_they_can_be_seen(self):
        self.http.get("/api/companies?refresh=true")
        file = self.http.post("/api/files?filename=a.png", content=red_circle()).json()
        for model, status in (("grok::long", 409), ("grok::good", 201)):
            self.http.put("/api/settings", json={"default_model": model})
            r = self.http.post("/api/chats", json={"text": "What is it?", "files": [file["id"]]})
            self.assertEqual(r.status_code, status, r.text)
        self.http.put("/api/settings", json={"default_model": "qwen3.5:4b"})

    def test_wrong_key_is_not_saved(self):
        for company, shown in COMPANIES.items():
            with self.subTest(company):
                r = self.http.put(f"/api/companies/{company}/key", json={"key": "wrong-key-999999"})
                self.assertEqual(r.status_code, 400)
                self.assertIn(f"{shown} didn't accept", r.json()["detail"])
                self.assertNotIn("wrong-key", r.text)
        self.assertNotIn("wrong-key", (Path(self.temp.name) / "keys.json").read_text())

    def test_key_that_stops_working(self):
        """The key was fine when saved, and was cancelled at the company later."""
        real, fake_companies.GOOD_KEY = fake_companies.GOOD_KEY, "something-else"
        try:
            self.assertFails("good", "{} didn't accept your API key")
        finally:
            fake_companies.GOOD_KEY = real

    def test_missing_key(self):
        for company, shown in COMPANIES.items():
            with self.subTest(company):
                self.assertEqual(self.http.delete(f"/api/companies/{company}/key").status_code, 204)
                line = self.line(self.worker(model=self.model(company, "good")))
                before = len(SEEN)
                r = self.http.post("/api/runs", json={"line_id": line["id"], "job": "x"})
                self.assertEqual(r.status_code, 503)
                self.assertIn(f"{shown} needs an API key", r.json()["detail"])
                self.assertEqual(len(SEEN), before)
        self.assertFalse(any(c["key_set"] for c in self.http.get("/api/companies").json()))

    def test_odd_keys_and_companies(self):
        for bad in ("", "short", "has a space in it", "kéy-with-accents-123"):
            r = self.http.put("/api/companies/groq/key", json={"key": bad})
            self.assertEqual(r.status_code, 422)
            self.assertNotIn(bad or "\0", r.text)
        self.assertEqual(self.http.put("/api/companies/x/key", json={"key": GOOD_KEY}).status_code, 404)
        line = self.line(self.worker(model="nobody::model"))
        r = self.http.post("/api/runs", json={"line_id": line["id"], "job": "x"})
        self.assertIn("doesn't know the AI company", r.json()["detail"])

    def test_rate_limit_waits_when_told_how_long(self):
        fake_companies.LIMITED.clear()
        for company in COMPANIES:
            with self.subTest(company):
                run_id = self.start(self.line(self.worker(model=self.model(company, "slowdown"))))
                events = self.follow(run_id)
                self.assertEqual(events[-1][1]["status"], "done", events[-1][1]["error"])
                # The wait may have started before or after we began to listen.
                waits = [data for name, data in events if name == "waiting"]
                waits += [d["steps"][0]["waiting"] for n, d in events if n == "run" and "waiting" in d["steps"][0]]
                self.assertEqual([(w["company"], w["seconds"]) for w in waits], [(COMPANIES[company], 1)])
                self.assertNotIn("waiting", events[-1][1]["steps"][0])

    def test_rate_limit_without_a_time(self):
        self.assertFails("limit", "You've reached {}'s usage limit")

    def test_no_credit(self):
        for company, shown, run in self.each("no-credit"):
            self.assertIn("usage limit" if company == "gemini" else "no credit left", run["error"])

    def test_answer_that_breaks_off(self):
        self.assertFails("cuts-off", "{}'s answer broke off")

    def test_error_in_the_middle(self):
        for company, shown, run in self.each("breaks"):
            self.assertEqual(run["status"], "failed")
            self.assertIn(shown, run["error"])
            self.assertEqual(run["steps"][0]["output"].strip(), "Hello")

    def test_company_is_down(self):
        self.assertFails("down", "{} is having trouble")

    def test_declined(self):
        self.assertFails("declines", "{} declined to answer")

    def test_key_is_cut_out_of_errors(self):
        self.assertFails("repeats-key", "Bad request made with [key]")

    def test_length_limit(self):
        for _, _, run in self.each("long"):
            self.assertIn("length limit", run["steps"][0]["note"])

    def test_model_that_refuses_the_temperature(self):
        for _, _, run in self.each("no-temperature"):
            self.assertEqual(run["status"], "done", run["error"])

    def test_local_and_company_on_one_line(self):
        run = self.finish(self.worker(), self.worker(model="groq::good"))
        self.assertEqual([s["model"] for s in run["steps"]], ["qwen3.5:4b", "groq::good"])
        self.assertEqual(run["status"], "done")

    def test_key_file(self):
        path = Path(self.temp.name) / "keys.json"
        self.assertEqual(set(json.loads(path.read_text())), set(COMPANIES))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertNotIn(GOOD_KEY.encode(), (Path(self.temp.name) / "factory.db").read_bytes())
        self.assertEqual(self.http.get("/data/keys.json").status_code, 404)
        self.assertEqual(self.http.get("/..%2fdata/keys.json").status_code, 404)


class TestNoSwitching(unittest.TestCase):
    start, follow = test_app.TestFactory.start, test_app.TestFactory.follow

    def test_ollama_off(self):
        """Local work never moves to a company by itself, and companies don't need Ollama."""
        server = fake_companies.serve()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            os.environ.update(company_urls(server.server_port))
            try:
                app = Factory(free_port(), data)
            finally:
                for name in company_urls(0):
                    os.environ.pop(name)
            try:
                self.http = app.http
                app.http.put("/api/companies/groq/key", json={"key": GOOD_KEY})
                line = app.http.get("/api/lines").json()[0]
                before = len(SEEN)
                r = app.http.post("/api/runs", json={"line_id": line["id"], "job": "x"})
                self.assertEqual(r.status_code, 503)
                self.assertIn("ollama serve", r.json()["detail"])
                self.assertEqual(len(SEEN), before)
                app.http.put("/api/settings", json={"default_model": "groq::good"})
                self.assertEqual(self.follow(self.start(line))[-1][1]["status"], "done")
            finally:
                app.kill()
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
