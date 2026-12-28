"""Tests phone access: off at first, encrypted, and closed to every phone that isn't paired.

Here Python plays the part of the Android app and does the same sums as it.
Run it like the other tests: python -m unittest tests.test_phone
"""

import hashlib
import os
import socket
import ssl
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path

import httpx

from backend.phone import COOKIE, certificate_letters, tidy_code
from tests import fake_ollama
from tests.test_app import Factory, free_port


class TestPhone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ollama = fake_ollama.serve()
        threading.Thread(target=cls.ollama.serve_forever, daemon=True).start()
        cls.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.port = free_port()
        cls.start_app()

    @classmethod
    def start_app(cls):
        cls.app = Factory(cls.ollama.server_port, cls.temp.name, FACTORY_PHONE_PORT=str(cls.port))
        cls.http = cls.app.http

    @classmethod
    def tearDownClass(cls):
        cls.app.kill()
        cls.ollama.shutdown()
        cls.ollama.server_close()
        cls.temp.cleanup()

    def setUp(self):
        self.assertEqual(self.http.put("/api/phone/on").status_code, 200)
        for phone in self.http.get("/api/phone").json()["phones"]:
            self.http.delete(f"/api/phone/phones/{phone['id']}")

    def phone(self, token=None):
        """What the app does once it has checked the certificate."""
        client = httpx.Client(base_url=f"https://127.0.0.1:{self.port}", verify=False, trust_env=False,
                              timeout=20, headers={"Cookie": f"{COOKIE}={token}"} if token else {})
        self.addCleanup(client.close)
        return client

    def certificate(self):
        return ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate(("127.0.0.1", self.port)))

    def code(self):
        return tidy_code(self.http.post("/api/phone/code").json()["code"])

    def pair(self, name="My phone"):
        reply = self.phone().post("/api/pair", json={"code": self.code()[10:], "name": name})
        self.assertEqual(reply.status_code, 200, reply.text)
        return reply.json()["token"]

    def test_off_until_turned_on(self):
        self.http.put("/api/phone/off")
        self.assertFalse(self.http.get("/api/phone").json()["on"])
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), timeout=1)
        self.assertEqual(self.http.post("/api/phone/code").status_code, 409)

    def test_unpaired_reaches_nothing(self):
        for token in (None, "wrong", "x" * 5000, '"; DROP'):
            for method, path in (
                ("GET", "/"), ("GET", "/js/main.js"), ("GET", "/api/chats"), ("GET", "/api/status"), ("GET", "/docs"),
                ("POST", "/api/models/downloads"), ("POST", "/api/skills?filename=a.txt"), ("GET", "/api/pair"),
                ("GET", "/api/phone"), ("POST", "/api/phone/code"), ("GET", "//api/chats"),
            ):
                with self.subTest(f"{token} {path}"):
                    self.assertEqual(self.phone(token).request(method, path).status_code, 401)

    def test_plain_http_is_refused(self):
        with self.assertRaises(httpx.HTTPError):
            httpx.get(f"http://127.0.0.1:{self.port}/", trust_env=False, timeout=5)

    def test_code_names_this_computer(self):
        letters = certificate_letters(self.certificate())
        self.assertEqual(self.code()[:10], letters)
        self.assertNotEqual(certificate_letters(self.certificate() + b"x"), letters)
        # The same sum, written out as the Android app does it.
        raw = hashlib.pbkdf2_hmac("sha256", hashlib.sha256(self.certificate()).hexdigest().encode(), b"ai-factory-pair-v1", 200_000)
        number = int.from_bytes(raw, "big")
        self.assertEqual("".join("0123456789ABCDEFGHJKMNPQRSTVWXYZ"[(number >> (5 * i)) & 31] for i in range(10)), letters)

    def test_same_letters_as_the_android_app(self):
        # android/app/src/test/java/.../PairingTest.java works out the same example.
        self.assertEqual(certificate_letters(b"an example certificate"), "9QEVSM3F4N")

    def test_paired_phone_can_work(self):
        phone = self.phone(self.pair())
        self.assertIn("Agentic AI 102", phone.get("/").text)
        self.assertEqual(phone.get("/api/phone").json(), {"here": False, "paired": True})
        origin = {"Origin": f"https://127.0.0.1:{self.port}"}
        slow = phone.post("/api/workers", json={"name": "Slow", "instructions": "Go", "model": "slow:latest"}, headers=origin).json()
        line = phone.post("/api/lines", json={"name": "Slow line", "worker_ids": [slow["id"]]}, headers=origin).json()["id"]
        file = phone.post("/api/files?filename=notes.txt", content=b"Rye is 5 dollars", headers=origin).json()
        fake_ollama.SEEN.clear()
        chat = phone.post("/api/chats", json={"line_id": line, "text": "Hi", "files": [file["id"]]}, headers=origin).json()
        run_id = chat["turns"][0]["run"]["id"]
        with phone.stream("GET", f"/api/runs/{run_id}/events") as events:  # live updates get through
            self.assertIn("event: text", "".join(events.iter_text()))
        self.assertIn("Rye is 5 dollars", fake_ollama.SEEN[0]["messages"][1]["content"])
        self.assertEqual(phone.post("/api/chats", json={}, headers={"Origin": "https://evil.example"}).status_code, 403)

    def test_paired_phone_cannot_manage_keys_or_phones(self):
        phone = self.phone(self.pair())
        for method, path in (
            ("PUT", "/api/companies/groq/key"), ("DELETE", "/api/companies/groq/key"), ("POST", "/api/phone/code"),
            ("PUT", "/api/phone/off"), ("DELETE", "/api/phone/phones/x"), ("PUT", "/api/companies/groq/key/"),
        ):
            with self.subTest(path):
                self.assertEqual(phone.request(method, path, json={"key": "a-long-test-key"} if method == "PUT" else None).status_code, 403)

    def test_code_works_once(self):
        secret = self.code()[10:]
        self.assertEqual(self.phone().post("/api/pair", json={"code": secret}).status_code, 200)
        self.assertEqual(self.phone().post("/api/pair", json={"code": secret}).status_code, 403)

    def test_guessing_ends_the_code(self):
        secret = self.code()[10:]
        for _ in range(5):
            self.assertEqual(self.phone().post("/api/pair", json={"code": "000000"}).status_code, 403)
        self.assertEqual(self.phone().post("/api/pair", json={"code": secret}).status_code, 403)
        for body in (b"", b"[]", b"{}", b"x" * 5000):
            self.assertIn(self.phone().post("/api/pair", content=body).status_code, (413, 422))

    def test_removed_phone_is_out(self):
        token = self.pair("Old phone")
        phones = self.http.get("/api/phone").json()["phones"]
        self.assertEqual(phones[0]["name"], "Old phone")
        self.assertNotIn("token", phones[0])
        self.http.delete(f"/api/phone/phones/{phones[0]['id']}")
        self.assertEqual(self.phone(token).get("/api/chats").status_code, 401)

    def test_still_paired_after_a_restart(self):
        token, before = self.pair(), self.certificate()
        self.app.kill()
        type(self).start_app()
        for _ in range(50):  # it opens again by itself
            try:
                self.assertEqual(self.phone(token).get("/api/chats").status_code, 200)
                break
            except httpx.ConnectError:
                time.sleep(0.1)
        else:
            self.fail("Phone access didn't come back")
        self.assertEqual(self.certificate(), before)

    def test_secrets_are_kept_safely(self):
        token = self.pair()
        self.assertNotIn(token.encode(), (Path(self.temp.name) / "factory.db").read_bytes())
        if os.name != "nt":
            mode = stat.S_IMODE((Path(self.temp.name) / "phone-key.pem").stat().st_mode)
            self.assertEqual(mode, 0o600)

    def test_too_much_at_once(self):
        phone = self.phone(self.pair())
        self.assertEqual(phone.post("/api/files?filename=a.txt", content=b"x" * 2_000_001).status_code, 413)

        def endless():
            for _ in range(400):
                yield b"x" * 10_000
        self.assertIn(phone.post("/api/chats", content=endless()).status_code, (400, 413))


if __name__ == "__main__":
    unittest.main()
