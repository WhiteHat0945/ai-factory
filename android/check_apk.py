"""Looks inside a built APK and stops with an error when something isn't as it should be.

python3 android/check_apk.py path/to/file.apk arm64-v8a     (needs ANDROID_HOME)
"""

import hashlib
import io
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

PERMISSIONS = {f"android.permission.{name}" for name in (
    "INTERNET", "ACCESS_NETWORK_STATE", "FOREGROUND_SERVICE", "FOREGROUND_SERVICE_DATA_SYNC")}
# The made-up address shown as a hint, and one that backend/phone.py uses without sending to it.
EXAMPLES = {b"192.168.1.20", b"10.255.255.255"}
SECRETS = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE KEY|\bsk-[A-Za-z0-9_-]{16,}|\bgsk_[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_-]{30,}"
    rb"|AKIA[A-Z0-9]{16}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}")
PRIVATE = re.compile(
    rb"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")


def leaks(data):
    """Keys and home addresses in some bytes. Android also keeps texts with two bytes a letter."""
    found = set()
    for text in (data, data[::2], data[1::2]):
        found |= set(SECRETS.findall(text)) | (set(PRIVATE.findall(text)) - EXAMPLES)
    return found


def look_inside(data, name=""):
    """Every file, also in the packed Python parts."""
    with zipfile.ZipFile(io.BytesIO(data)) as inside:
        for entry in inside.namelist():
            content = inside.read(entry)
            if entry.endswith((".imy", ".zip", ".jar")):
                yield from look_inside(content, f"{name}{entry}/")
            else:
                yield f"{name}{entry}", content


def main(apk, processor):
    tools = Path(os.environ["ANDROID_HOME"], "build-tools", "36.0.0")

    def run(tool, *words):
        return subprocess.run([str(tools / tool), *words, apk], check=True, capture_output=True, text=True).stdout

    about = run("aapt2", "dump", "badging")
    signature = run("apksigner", "verify", "--verbose", "--print-certs")

    def one(pattern):
        found = re.search(pattern, about)
        return found and found.group(1)

    permissions = set(re.findall(r"^uses-permission[^:]*: name='([^']+)'", about, re.M))
    found = set()
    programs = set()
    for name, content in look_inside(Path(apk).read_bytes()):
        # Only this app's own files. Python's and Ollama's hold examples of such things.
        if name.startswith("assets/chaquopy/app") or not name.startswith(("lib/", "assets/chaquopy/")):
            found |= {(name, leak[:15]) for leak in leaks(content)}
        if name.startswith("lib/"):
            programs.add(name)
    needed = {f"lib/{processor}/{name}" for name in ("libollama.so", "libllama-server.so", "libggml-base.so")}

    checks = [
        ("Signed", "yes" if "Verified using v2 scheme (APK Signature Scheme v2): true" in signature else "no", "yes"),
        ("Package", one(r"package: name='([^']+)'"), "app.agenticai102.chat"),
        ("Oldest Android (API)", one(r"(?:minSdkVersion|sdkVersion):'(\d+)'"), "26"),
        ("Made for Android (API)", one(r"targetSdkVersion:'(\d+)'"), "35"),
        ("Permissions", ", ".join(sorted(permissions)), ", ".join(sorted(PERMISSIONS))),
        ("Processors", ", ".join(sorted({name.split("/")[1] for name in programs})), processor),
        ("Ollama inside", "yes" if needed <= programs else "no", "yes"),
        ("Keys or home addresses inside", str(sorted(found)) if found else "none", "none"),
    ]
    print("### The APK\n\n| Check | Found | Right |\n|---|---|---|")
    for name, value, wanted in checks:
        print(f"| {name} | {value} | {'yes' if value == wanted else 'NO, expected ' + wanted} |")
    print(f"\nSize: {Path(apk).stat().st_size:,} bytes")
    print(f"\nSHA-256: `{hashlib.sha256(Path(apk).read_bytes()).hexdigest()}`")
    return all(value == wanted for _, value, wanted in checks)


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1], sys.argv[2]) else 1)
