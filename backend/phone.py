"""Lets the Android app use this factory over the home network, and nobody else.

It is off until the person turns it on, on this computer. Then a second, encrypted address
(https, port 8443) opens beside the normal one, which stays on this computer only.

A phone is let in once with a code from this computer's screen. The code has two parts:
- The first 10 letters are worked out from this computer's certificate. The app checks them
  against the computer that answered, so another computer on the network can't pose as it.
- The last 6 letters are a secret that works once, for ten minutes and for five tries.
The phone then gets a long random token of its own, kept here only as a hash. Without it,
nothing but pairing answers.
"""

import asyncio
import contextlib
import datetime
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import time
from http.cookies import SimpleCookie

import uvicorn

from . import config

COOKIE = "__Host-factory"
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O or U, which are easily misread
CODE_LASTS = 600  # seconds
TRIES = 5
MOST_PHONES = 10

# Even a paired phone leaves these to the computer: company keys, and letting phones in.
COMPUTER_ONLY = re.compile(r"/api/(companies/[^/]+/key|phone(/.*)?)/?")


class PhoneError(Exception):
    """Something about phone access that can't be done, in plain words."""


def as_letters(raw, count):
    number = int.from_bytes(raw, "big")
    return "".join(LETTERS[(number >> (5 * i)) & 31] for i in range(count))


def tidy_code(code):
    code = re.sub(r"[\s-]", "", code.upper())
    return code.replace("O", "0").replace("I", "1").replace("L", "1")


def certificate_letters(certificate):
    """Ten letters that stand for a certificate. Made slow on purpose, so that nobody can
    search for another certificate with the same ones. The app does the same sum."""
    fingerprint = hashlib.sha256(certificate).hexdigest().encode()
    return as_letters(hashlib.pbkdf2_hmac("sha256", fingerprint, b"ai-factory-pair-v1", 200_000), 10)


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()


def home_addresses():
    """This computer's addresses on the home network."""
    found = []
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("10.255.255.255", 1))  # picks the network card, and sends nothing
        found.append(probe.getsockname()[0])
    with contextlib.suppress(OSError):
        found += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    return [a for a in dict.fromkeys(found) if not ipaddress.ip_address(a).is_loopback]


def make_certificate(folder):
    """This computer's own certificate, made once and kept in the data folder."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    cert_file, key_file = folder / "phone-cert.pem", folder / "phone-key.pem"
    if not (cert_file.exists() and key_file.exists()):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Agentic AI 102")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("ai-factory.local")]), False)
            .sign(key, hashes.SHA256())
        )
        for path, raw in (
            (key_file, key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption())),
            (cert_file, cert.public_bytes(serialization.Encoding.PEM)),
        ):
            path.unlink(missing_ok=True)
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
                file.write(raw)
    cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
    return cert_file, key_file, cert.public_bytes(serialization.Encoding.DER)


class QuietServer(uvicorn.Server):
    """A second server in the same program, so it leaves Ctrl+C to the first one."""

    @contextlib.contextmanager
    def capture_signals(self):
        yield


class Phones:
    def __init__(self, app, store):
        self.app = app
        self.store = store
        self.server = self.task = None
        self.letters = ""
        self.code = None  # {"secret", "until", "tries"}

    # ---- Turning it on and off ----

    async def open_if_wanted(self):
        if (self.store.get("phone", "main") or {}).get("on"):
            with contextlib.suppress(PhoneError):
                await self.turn_on()

    async def turn_on(self):
        if not self.server:
            cert_file, key_file, raw = await asyncio.to_thread(make_certificate, config.DATA_DIR)
            self.letters = await asyncio.to_thread(certificate_letters, raw)
            door = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":
                door.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                door.bind(("0.0.0.0", config.PHONE_PORT))
            except OSError:
                door.close()
                raise PhoneError(
                    f"Port {config.PHONE_PORT} is already in use on this computer. Close the other "
                    "program, or set FACTORY_PHONE_PORT to another number."
                ) from None
            self.server = QuietServer(uvicorn.Config(
                self.gate, interface="asgi3", lifespan="off", log_level="error", access_log=False, server_header=False,
                ssl_certfile=str(cert_file), ssl_keyfile=str(key_file), timeout_graceful_shutdown=2,
                limit_concurrency=100, timeout_keep_alive=20,
            ))
            self.task = asyncio.create_task(self.server.serve(sockets=[door]))
        self.store.put("phone", {"id": "main", "on": True})

    async def turn_off(self):
        self.store.put("phone", {"id": "main", "on": False})
        await self.close()

    async def close(self):
        self.code = None
        if self.server:
            self.server.should_exit = True
            await asyncio.gather(self.task, return_exceptions=True)
            self.server = self.task = None

    def status(self):
        return {
            "on": bool(self.server), "port": config.PHONE_PORT,
            "addresses": home_addresses() if self.server else [],
            "phones": [{k: d[k] for k in ("id", "name", "added", "seen")}
                       for d in self.store.all("device")],
        }

    # ---- Pairing ----

    def new_code(self):
        if not self.server:
            raise PhoneError("Turn on phone access first.")
        if len(self.store.all("device")) >= MOST_PHONES:
            raise PhoneError(f"There is room for {MOST_PHONES} phones. Remove one first.")
        secret = as_letters(secrets.token_bytes(8), 6)
        self.code = {"secret": secret, "until": time.monotonic() + CODE_LASTS, "tries": TRIES}
        whole = self.letters + secret
        return {"code": "-".join(whole[i:i + 4] for i in range(0, 16, 4)), "seconds": CODE_LASTS}

    def pair(self, secret, name):
        """Trade the secret for a token of the phone's own."""
        code = self.code
        if not code or time.monotonic() > code["until"]:
            self.code = None
            raise PhoneError("There is no code waiting, or it ran out. Make a new one on the computer.")
        if not hmac.compare_digest(tidy_code(secret).encode(), code["secret"].encode()):
            code["tries"] -= 1
            if code["tries"] <= 0:
                self.code = None
                raise PhoneError("That code was wrong too often. Make a new one on the computer.")
            raise PhoneError("That code isn't right. Check the last letters.")
        self.code = None
        token = secrets.token_urlsafe(32)
        name = " ".join("".join(c for c in name if c.isprintable()).split())[:60] or "Phone"
        self.store.add("device", {
            "name": name, "token": hashed(token), "added": time.time(), "seen": time.time()})
        return token

    def remove(self, device_id):
        self.store.delete("device", device_id)

    def known(self, headers):
        """The paired phone that sent this, or None."""
        cookie = SimpleCookie()
        with contextlib.suppress(Exception):
            cookie.load(headers.get(b"cookie", b"").decode("latin-1"))
        token = cookie[COOKIE].value if COOKIE in cookie else ""
        if not token:
            return None
        wanted = hashed(token)
        for device in self.store.all("device"):
            if hmac.compare_digest(device["token"], wanted):
                if time.time() - device["seen"] > 60:
                    self.store.put("device", {**device, "seen": time.time()})
                return device
        return None

    # ---- The door ----

    async def gate(self, scope, receive, send):
        """Everything that arrives at the phone address passes here first."""
        if scope["type"] != "http":
            return
        path = scope["path"]
        if path == "/api/pair" and scope["method"] == "POST":
            return await self._pair(receive, send)
        device = self.known(dict(scope["headers"]))
        if not device:
            return await answer(send, 401, "This phone isn't connected to the factory.")
        if COMPUTER_ONLY.fullmatch(path) and scope["method"] != "GET":
            return await answer(send, 403, "Do this on the computer that runs the factory.")
        await self.app({**scope, "phone": device["id"]}, receive, send)

    async def _pair(self, receive, send):
        body = b""
        while True:
            part = await receive()
            if part["type"] != "http.request":
                return
            body += part.get("body", b"")
            if len(body) > 1000:
                return await answer(send, 413, "That is too much.")
            if not part.get("more_body"):
                break
        try:
            asked = json.loads(body)
            secret, name = str(asked["code"]), str(asked.get("name") or "")
        except (ValueError, KeyError, TypeError, AttributeError):
            return await answer(send, 422, "Send the code.")
        try:
            token = self.pair(secret, name)
        except PhoneError as problem:
            return await answer(send, 403, str(problem))
        await answer(send, 200, None, {"token": token, "cookie": COOKIE})


async def answer(send, status, detail, body=None):
    raw = json.dumps(body if body is not None else {"detail": detail}).encode()
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode()),
        (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
    ]})
    await send({"type": "http.response.body", "body": raw})
