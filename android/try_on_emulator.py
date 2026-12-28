"""Starts an emulator, installs the app and uses it like a person would, against a real factory
on this computer with a stand-in for Ollama. Made for GitHub's Linux machines.

python android/try_on_emulator.py path/to/file.apk folder-for-results
Needs ANDROID_HOME, an emulator called "phone" and the packages in requirements.txt.
"""

import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import fake_ollama  # noqa: E402
from tests.test_app import Factory  # noqa: E402

SDK = Path(os.environ.get("ANDROID_HOME", ""))
ADB = os.environ.get("ADB") or str(SDK / "platform-tools" / "adb")
APP = "app.aifactory.phone"
PORT = 8443
COMPUTER = f"10.0.2.2:{PORT}"  # what every emulator calls the computer it runs on
ANSWER = "The whole street smells of bread"  # how the stand-in's finished text starts
MESSAGE = "the message box"
FILE_WORDS = "Rye is 5 dollars"


def adb(*words, check=True, timeout=60):
    done = subprocess.run([ADB, *words], capture_output=True, timeout=timeout)
    if check and done.returncode:
        raise RuntimeError(f"adb {' '.join(words)}: {(done.stderr or done.stdout).decode(errors='replace')[:500]}")
    return done.stdout


def shell(*words, **more):
    return adb("shell", *words, **more).decode(errors="replace")


# ---- Reading and pressing the screen ----

def screen():
    """Everything on the screen, or nothing while it is still moving."""
    adb("shell", "rm", "-f", "/sdcard/screen.xml", check=False)
    adb("shell", "uiautomator", "dump", "/sdcard/screen.xml", check=False)
    try:
        return list(ET.fromstring(adb("exec-out", "cat", "/sdcard/screen.xml", check=False)).iter("node"))
    except ET.ParseError:
        return []


def matches(node, words):
    """By the id of an Android view ("#connect"), as the message box, by exact words ("=Send"),
    or by words that are shown or read out. The page's own ids don't reach Android."""
    if words == MESSAGE:
        return node.get("class") == "android.widget.EditText" and not node.get("resource-id")
    if words.startswith("#"):
        return node.get("resource-id", "").split("/")[-1] == words[1:]
    if words.startswith("="):
        return words[1:] in (node.get("text"), node.get("content-desc"))
    return any(words in node.get(k, "") for k in ("text", "content-desc", "hint"))


def seen(nodes, words):
    return next((n for n in nodes if matches(n, words)), None)


def wait_for(*choices, seconds=40):
    """The first of these to show up, as (words, node)."""
    until = time.monotonic() + seconds
    while True:
        nodes = screen()
        for words in choices:
            node = seen(nodes, words)
            if node is not None:
                return words, node
        if time.monotonic() > until:
            shown = [n.get("text") or n.get("content-desc") for n in nodes]
            raise AssertionError(f"Didn't see {choices}. On the screen: {[s for s in shown if s][:25]}")
        time.sleep(0.5)


def press(*choices, **more):
    _, node = wait_for(*choices, **more)
    left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
    shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
    time.sleep(0.5)


def write(place, words):
    press(place)
    shell("input", "keyevent", "KEYCODE_MOVE_END")
    shell("input", "keyevent", *["KEYCODE_DEL"] * 40)
    shell("input", "text", words.replace(" ", "%s"))


def close_app():
    shell("am", "force-stop", APP)


def open_app():
    shell("am", "start", "-W", "-n", f"{APP}/.MainActivity")


# ---- The checks, in order. Each one starts where the one before it stopped. ----

class Trial:
    def __init__(self, apk, out):
        self.apk, self.out = apk, out
        self.data = tempfile.mkdtemp()
        self.ollama = fake_ollama.serve()
        threading.Thread(target=self.ollama.serve_forever, daemon=True).start()
        self.start_factory()
        self.factory.http.put("/api/phone/on").raise_for_status()

    def start_factory(self):
        self.factory = Factory(self.ollama.server_port, self.data, FACTORY_PHONE_PORT=str(PORT))

    def code(self):
        return self.factory.http.post("/api/phone/code").raise_for_status().json()["code"]

    def installs(self):
        adb("install", "-r", self.apk, timeout=180)
        assert APP in shell("pm", "list", "packages", APP)

    def opens(self):
        open_app()
        wait_for("Connect to your computer", seconds=60)

    def refuses_another_computer(self):
        code = self.code()
        wrong = ("1" if code[0] != "1" else "2") + code[1:]
        write("#address", COMPUTER)
        write("#code", wrong)
        press("#connect")
        wait_for("doesn't belong to the computer")

    def pairs(self):
        write("#code", self.code())
        press("#connect")
        wait_for("What should we write?", seconds=90)
        assert len(self.factory.http.get("/api/phone").json()["phones"]) == 1

    def chats(self):
        write(MESSAGE, "Write about our bread class")
        press("=Send")
        wait_for(ANSWER, seconds=60)

    def attaches_a_file(self):
        note = self.out / "prices.txt"
        note.write_text(FILE_WORDS)
        adb("push", str(note), "/sdcard/Download/prices.txt")
        shell("content", "call", "--uri", "content://media", "--method", "scan_volume",
              "--arg", "external_primary", check=False)
        press("Attach a file")
        words, _ = wait_for("prices.txt", "Show roots")
        if words == "Show roots":
            press("Show roots")
            press("Downloads")
        press("prices.txt")
        wait_for(MESSAGE)
        wait_for("prices.txt")
        fake_ollama.SEEN.clear()
        write(MESSAGE, "What does rye cost")
        press("=Send")
        until = time.monotonic() + 40
        while not any(FILE_WORDS in str(asked["messages"]) for asked in list(fake_ollama.SEEN)):
            assert time.monotonic() < until, "The model never got the file's text"
            time.sleep(0.5)

    def stays_paired_after_a_restart(self):
        close_app()
        open_app()
        words, _ = wait_for(MESSAGE, "Connect to your computer")
        assert words == MESSAGE, "It asked to connect again"

    def notices_the_factory_is_off(self):
        close_app()
        self.factory.kill()
        open_app()
        wait_for("Your computer isn't answering")
        self.start_factory()
        press("#retry")
        wait_for(MESSAGE)

    def comes_back_when_the_network_does(self):
        close_app()
        try:
            shell("svc", "wifi", "disable")
            shell("svc", "data", "disable")
            time.sleep(3)
            open_app()
            wait_for("Your computer isn't answering")
        finally:
            shell("svc", "wifi", "enable")
            shell("svc", "data", "enable")
        wait_for(MESSAGE, seconds=90)  # by itself, with nothing pressed

    def asks_again_when_removed(self):
        for phone in self.factory.http.get("/api/phone").json()["phones"]:
            self.factory.http.delete(f"/api/phone/phones/{phone['id']}")
        close_app()
        open_app()
        wait_for("This phone was removed on the computer")

    def never_crashed(self):
        crashes = adb("logcat", "-b", "crash", "-d").decode(errors="replace")
        assert APP not in crashes, crashes[-3000:]
        assert f"ANR in {APP}" not in adb("logcat", "-d").decode(errors="replace"), "It stopped answering"

    CHECKS = [installs, opens, refuses_another_computer, pairs, chats, attaches_a_file,
              stays_paired_after_a_restart, notices_the_factory_is_off,
              comes_back_when_the_network_does, asks_again_when_removed]

    def picture(self, name):
        (self.out / f"{name}.png").write_bytes(adb("exec-out", "screencap", "-p", check=False))

    def run(self):
        rows, stopped = [], False
        for number, check in enumerate([*self.CHECKS, Trial.never_crashed], 1):
            name = check.__name__.replace("_", " ")
            # The rest can't be judged after a failure, apart from the log, which always can.
            if stopped and check is not Trial.never_crashed:
                rows.append((name, "not run"))
                continue
            try:
                check(self)
                rows.append((name, "passed"))
            except Exception as problem:
                stopped = True
                rows.append((name, f"FAILED: {problem}"))
            self.picture(f"{number:02}-{check.__name__}")
            print(f"{rows[-1][0]}: {rows[-1][1]}", flush=True)
        return rows

    def close(self):
        self.factory.kill()
        self.ollama.shutdown()


def start_emulator(out):
    log = open(out / "emulator.txt", "wb")
    process = subprocess.Popen(
        [str(SDK / "emulator" / "emulator"), "-avd", "phone", "-no-window", "-no-audio", "-no-boot-anim",
         "-no-snapshot", "-gpu", "swiftshader_indirect", "-memory", "3072"],
        stdout=log, stderr=log)
    until = time.monotonic() + 420
    while shell("getprop", "sys.boot_completed", check=False).strip() != "1":
        if process.poll() is not None or time.monotonic() > until:
            process.kill()
            raise SystemExit("The emulator didn't start.\n" + (out / "emulator.txt").read_text(errors="replace")[-3000:])
        time.sleep(2)
    # Nothing moving, and no keyboard over the buttons.
    for name in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
        shell("settings", "put", "global", name, "0")
    shell("settings", "put", "secure", "show_ime_with_hard_keyboard", "0")
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    return process


def main(apk, folder):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    emulator = None if os.environ.get("ADB") else start_emulator(out)
    webview = re.search(r"Current WebView package.*", shell("dumpsys", "webviewupdate", check=False))
    trial = Trial(apk, out)
    try:
        rows = trial.run()
    finally:
        (out / "log.txt").write_bytes(adb("logcat", "-d", check=False))
        trial.close()
        if emulator:
            adb("emu", "kill", check=False)
    text = "### On the emulator, Android 15\n\n| Check | Result |\n|---|---|\n" + "".join(
        f"| {name} | {' '.join(result.split())[:2000].replace('|', '/')} |\n" for name, result in rows)
    text += f"\n{webview.group() if webview else 'WebView version not found'}\n"
    (out / "results.md").write_text(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(text)
    return all(result == "passed" for _, result in rows)


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1], sys.argv[2]) else 1)
