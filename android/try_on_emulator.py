"""Starts an emulator, installs the app and uses it like a person would. Made for GitHub's Linux
machines. First with no computer: a real model is downloaded and answers on the emulator itself,
also without internet. Then with a real factory on this computer and a stand-in for its Ollama.

python android/try_on_emulator.py path/to/file.apk folder-for-results
Needs ANDROID_HOME, an emulator called "phone" and the packages in requirements.txt.
"""

import base64
import io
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
from tests.samples import pdf, red_circle  # noqa: E402
from tests.test_app import Factory  # noqa: E402

SDK = Path(os.environ.get("ANDROID_HOME", ""))
ADB = os.environ.get("ADB") or str(SDK / "platform-tools" / "adb")
APP = "app.agenticai102.chat"
PORT = 8443
COMPUTER = f"10.0.2.2:{PORT}"  # what every emulator calls the computer it runs on
ANSWER = "Answer to: "  # how the stand-in's text starts
START = "Your message stays on this"  # only the empty start page says so
MESSAGE = "the message box"
FILE_WORDS = "Rye is 5 dollars"
MODEL = "qwen3.5:2b-q4_K_M"  # a real one, 1.9 GB, and the one that phones with 8 GB or more start with
KEY = "the key box"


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
    if words == KEY:
        return node.get("password") == "true"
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
    """Press the first of these, after moving the page up or down to where it is."""
    for turn in range(12):
        _, node = wait_for(*choices, **more)
        left, top, right, bottom = map(int, re.findall(r"-?\d+", node.get("bounds")))
        if right - left > 8 and bottom - top > 8:
            break
        start, end = (1500, 900) if turn < 8 else (700, 1700)
        shell("input", "swipe", "540", str(start), "540", str(end), "300")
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
    shell("am", "start", "-W", "-n", f"{APP}/app.aifactory.phone.MainActivity")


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
        self.factory.http.put("/api/settings", json={"welcomed": True}).raise_for_status()

    def code(self):
        return self.factory.http.post("/api/phone/code").raise_for_status().json()["code"]

    # ---- With no computer ----

    def settings(self, part):
        if seen(screen(), "Back to chat") is None:
            press("=Chats and settings")
            press("=Settings")
        press(f"={part}")

    def ask(self, words, new=False, seconds=900):
        """Send a message, and return what the answer and all under it says once it is finished."""
        if new and seen(screen(), START) is None:
            press("=New chat")
            wait_for(START)
        write(MESSAGE, words)
        press("=Send")
        return self.answer(seconds)

    def answer(self, seconds=900):
        wait_for("=Stop", "=Answer again", seconds=20)
        until = time.monotonic() + seconds
        while True:
            nodes = screen()
            if nodes and seen(nodes, "=Stop") is None and (
                    seen(nodes, "=Answer again") is not None or seen(nodes, "=Send") is not None):
                break
            assert time.monotonic() < until, "The answer never finished"
            time.sleep(2)
        shown = [text for text in (n.get("text") or n.get("content-desc") for n in nodes) if text]
        print("  On the screen: " + " | ".join(shown)[:1500], flush=True)
        assert seen(nodes, "=Answer again") is not None, f"No answer: {shown}"
        return " ".join(shown).split("Edit your message")[-1]

    def titles(self):
        """The chats in the list."""
        press("=Chats and settings")
        wait_for("Rename or delete")
        found = [n.get("text") or n.get("content-desc") for n in screen()]
        return sorted({text for text in found if text and text.startswith("Rename or delete ")})

    def opens_with_no_computer(self):
        shell("cmd", "uimode", "night", "yes")
        shell("am", "start", "-n", f"{APP}/app.aifactory.phone.MainActivity")
        for moment in ("a", "b", "c"):
            self.picture(f"00-splash-{moment}")
        wait_for("Welcome to Agentic AI 102", seconds=180)
        self.picture("01-welcome")
        write(MESSAGE, "Von")  # the only field on that screen
        press("=Continue")
        wait_for(START)
        wait_for(", Von")  # one of the greetings, with the name in it
        assert seen(screen(), "Connect to your computer") is None
        wait_for("needs an AI model")

    def shows_a_light_splash_too(self):
        close_app()
        shell("cmd", "uimode", "night", "no")
        shell("am", "start", "-n", f"{APP}/app.aifactory.phone.MainActivity")
        self.picture("00-splash-light-a")
        self.picture("00-splash-light-b")
        wait_for(START, seconds=60)

    def shows_the_icon(self):
        """Android's own list of apps, with the icon in the shape that this phone uses."""
        shell("input", "keyevent", "KEYCODE_HOME")
        time.sleep(1)
        shell("input", "swipe", "540", "1900", "540", "500", "300")
        self.picture("02-icon")
        open_app()
        wait_for(START)

    def has_a_manual_without_internet(self):
        try:
            shell("svc", "wifi", "disable")
            shell("svc", "data", "disable")
            press("New here? Read the manual")
            wait_for("is one chat for anything")
            press("=Get started")
            wait_for("depending on your phone")
            self.picture("03-manual")
            shell("input", "keyevent", "KEYCODE_BACK")
            wait_for(START)
        finally:
            shell("svc", "wifi", "enable")
            shell("svc", "data", "enable")
            time.sleep(5)

    def downloads_a_real_model(self):
        press("=Download it")
        wait_for("Getting the AI model", seconds=60)
        until = time.monotonic() + 1200
        while True:
            nodes = screen()
            if nodes and seen(nodes, "Getting the AI model") is None and seen(nodes, "Checking the download") is None:
                break
            assert time.monotonic() < until, "The download never finished"
            time.sleep(3)
        assert seen(nodes, "needs an AI model") is None, "The download failed"

    def shows_the_models(self):
        """The list beside Send has the real model, and the companies without a key can't be used."""
        press("Model: qwen3.5 2b")
        wait_for("API key required")
        nodes = screen()
        for words in ("=On this phone", "=Online", "=Grok", "=OpenAI", "=Gemini", "=Claude", "Add a Grok key"):
            assert seen(nodes, words) is not None, f"{words} isn't in the list"
        assert seen(nodes, "=Groq") is None, "Groq shows without a key"
        self.picture("19-models")
        shell("input", "keyevent", "KEYCODE_BACK")
        wait_for(START)

    def writes_an_email(self):
        shown = self.ask("Write an email to my landlord about a leaking tap", new=True)
        assert "Copy draft" in shown and "Subject" in shown, "The email didn't get a card of its own"
        self.picture("21-email")
        shown = self.ask("Write a python function that adds two numbers", new=True)
        assert "Python" in shown and "Copy the code" in shown, "The code didn't get a panel of its own"

    def answers_plain_questions(self):
        assert "26" in self.ask("How many letter in the alphabet", new=True)
        assert "Manila" in self.ask("What is the capital of the Philippines", new=True)

    def remembers_what_was_said(self):
        self.ask("My bakery opens at 8 on Saturday", new=True)
        assert "8" in self.ask("When does it open")

    def answers_without_internet(self):
        try:
            shell("svc", "wifi", "disable")
            shell("svc", "data", "disable")
            time.sleep(3)
            assert "Paris" in self.ask("Name the capital city of France", new=True)
        finally:
            shell("svc", "wifi", "enable")
            shell("svc", "data", "enable")
            time.sleep(5)

    def goes_on_in_the_background(self):
        press("=New chat")
        # Long enough that it can't be finished before the app is in the background.
        write(MESSAGE, "Write a long story about a bread class")
        press("=Send")
        wait_for("=Stop", seconds=20)
        shell("input", "keyevent", "KEYCODE_HOME")
        time.sleep(4)
        assert "WorkService" in shell("dumpsys", "activity", "services", APP), "Nothing keeps it going"
        time.sleep(20)
        open_app()
        shown = self.answer()
        assert len(shown) > 600, "The story is too short to have gone on in the background"

    def pick(self, name):
        """Choose a file in Android's own screen."""
        words, _ = wait_for(f"={name}", "Show roots")
        if words == "Show roots":
            press("Show roots")
            press("Downloads")
        press(f"={name}")  # not the small button beside it, which only shows the file

    def put_file(self, name, content):
        (self.out / name).write_bytes(content if isinstance(content, bytes) else content.encode())
        adb("push", str(self.out / name), f"/sdcard/Download/{name}")
        shell("content", "call", "--uri", "content://media", "--method", "scan_volume",
              "--arg", "external_primary", check=False)

    def add_file(self, name, content):
        self.put_file(name, content)
        press("=New chat")
        press("Add a file or skill", "Add a photo or file")
        words, _ = wait_for("=Photo or file", "Show roots", f"={name}")  # a menu, when there is a skill
        if words == "=Photo or file":
            press("=Photo or file")
        self.pick(name)
        wait_for(f"Take out {name.rpartition('.')[0]}")

    def reads_a_file(self):
        self.add_file("prices.txt", FILE_WORDS)
        assert "5" in self.ask("What does rye cost"), "The answer isn't what the file says"

    def reads_a_pdf(self):
        self.add_file("plan.pdf", pdf("Plan for the bread class", "The class starts at 10 in the big kitchen."))
        assert "10" in self.ask("When does the class start"), "The answer isn't what the PDF says"

    def looks_at_a_picture(self):
        self.add_file("shape.png", red_circle(1600, 1200))
        shown = self.ask("What shape and color is this").lower()
        assert "red" in shown and "circle" in shown, "It didn't see the picture"

    def opens_a_real_page(self):
        shown = self.ask("Who runs these domains https://www.iana.org/help/example-domains", new=True)
        assert "words read" in shown, "The page wasn't read"

    def keeps_a_skill(self):
        self.put_file("tone.md", "Write in a kind tone")
        self.settings("Skills")
        press("=Upload skill")
        self.pick("tone.md")
        wait_for("tone is saved")
        shell("rm", "-f", "/sdcard/Download/tone.md")  # so that only a new copy can be found
        press("Markdown file")
        press("=Download")
        wait_for("#button1")  # Save, in Android's own screen, which first has to find its folder
        for _ in range(20):
            nodes = screen()
            if nodes and seen(nodes, "#button1") is None:
                break
            print("  Android shows: " + " | ".join(filter(None, (n.get("text") for n in nodes)))[:300])
            press("#button1")
            time.sleep(1.5)
        time.sleep(3)
        saved = shell("find", "/sdcard/", "-name", "'tone*'", check=False)
        assert "tone" in saved, "The skill wasn't saved to the phone"
        assert "kind tone" in shell("cat", f"'{saved.splitlines()[0]}'"), "The saved skill is empty"
        press("=Cancel")

    def reaches_an_outside_company(self):
        """With a key that is wrong on purpose. No real key is used in any test."""
        self.settings("AI models")
        for name in ("Grok", "Groq"):
            press(f"={name}")
            write(KEY, "this-is-not-a-real-key")
            press(f"Save {name} key")
            wait_for(f"{name} didn't accept your API key", seconds=40)
            press(f"={name}")  # closes it again, so that one key box is left at a time
        press("Back to chat")

    def keeps_everything_after_an_update(self):
        """The same app is installed over itself, as a new version signed with the same key would be."""
        before = self.titles()
        print(f"  The chats: {before}")
        close_app()
        adb("install", "-r", self.apk, timeout=180)
        open_app()
        wait_for(START, seconds=120)
        assert len(before) > 3 and self.titles() == before, "The chats changed"
        press("=Settings")
        press("=AI models")
        wait_for("Delete " + MODEL, MODEL)
        press("=General")
        wait_for("Von")

    def can_use_a_computer_instead(self):
        self.settings("AI models")
        press("=Use a computer")
        wait_for("Connect to your computer")

    def comes_back_to_the_phone(self):
        press("=Use this phone alone", "=USE THIS PHONE ALONE")
        wait_for(START, seconds=60)

    # ---- With a computer ----

    def installs(self):
        adb("install", "-r", self.apk, timeout=180)
        assert APP in shell("pm", "list", "packages", APP)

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
        wait_for("stays on this computer", seconds=90)
        assert len(self.factory.http.get("/api/phone").json()["phones"]) == 1

    def arrives(self, words):
        """About once in 60 switches, the tool that reads the screen keeps an old copy, while a picture
        shows the whole page. Opening the app again gives it a new one, and the place has to be the same."""
        try:
            wait_for(words)
        except AssertionError:
            print(f"  The screen couldn't be read, so the app was opened again to look for: {words}")
            close_app()
            open_app()
            wait_for(words)

    def switches_back_and_forth(self):
        for _ in range(6):
            self.settings("AI models")
            press("=Use this phone alone")
            self.arrives("stays on this phone")
            self.settings("AI models")
            press("=Use a computer")
            self.arrives("stays on this computer")
        log = adb("logcat", "-d", "-s", "AgenticAI:W", check=False).decode(errors="replace")
        print(f"  The page had to be loaded again {log.count('loaded again')} times in 12 switches.")

    def chats(self):
        write(MESSAGE, "Write about our bread class")
        press("=Send")
        wait_for(ANSWER, seconds=60)

    def attaches_a_file(self):
        self.add_file("prices.txt", FILE_WORDS)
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

    # The quick ones first, and the ones that need the model at the end.
    CHECKS = [
        installs, opens_with_no_computer, shows_a_light_splash_too, shows_the_icon,
        has_a_manual_without_internet, keeps_a_skill, reaches_an_outside_company,
        can_use_a_computer_instead, refuses_another_computer, pairs, switches_back_and_forth, chats, attaches_a_file,
        stays_paired_after_a_restart, notices_the_factory_is_off, comes_back_when_the_network_does,
        asks_again_when_removed, comes_back_to_the_phone,
        downloads_a_real_model, shows_the_models, answers_plain_questions, writes_an_email, remembers_what_was_said, answers_without_internet,
        goes_on_in_the_background, reads_a_file, reads_a_pdf, looks_at_a_picture, opens_a_real_page,
        keeps_everything_after_an_update,
    ]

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
                size = len(adb("exec-out", "screencap", "-p", check=False))
                print(f"  The picture has {size:,} bytes. An empty page has far fewer than a full one.")
                shell("input", "keyevent", "KEYCODE_HOME")
                time.sleep(2)
                open_app()
                time.sleep(3)
                print("  After leaving and coming back: " + " | ".join(
                    filter(None, (n.get("text") or n.get("content-desc") for n in screen())))[:400])
                size = len(adb("exec-out", "screencap", "-p", check=False))
                print(f"  That picture has {size:,} bytes.")
                chrome = adb("logcat", "-d", "-s", "chromium:*", "cr_*:*", check=False)
                print("  The browser part said: " + chrome.decode(errors="replace")[-9000:])
                notes = adb("shell", "run-as", APP, "tail", "-c", "3000", "files/ollama.log", check=False)
                print("  Ollama's own notes: " + notes.decode(errors="replace"), flush=True)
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
         "-no-snapshot", "-gpu", "swiftshader_indirect", "-memory", "8192",
         "-cores", "4", "-partition-size", "8192"],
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
    if os.environ.get("PRINT_PICTURES"):  # small, to look at from the log
        from PIL import Image
        for path in sorted(out.glob("*.png")):
            if path.name[:2].isdigit():
                small = io.BytesIO()
                try:
                    Image.open(path).convert("RGB").resize((540, 1200)).save(small, "JPEG", quality=60)
                except OSError:
                    continue
                text = base64.b64encode(small.getvalue()).decode()
                print(f"PICTURE {path.stem}.jpg " + " ".join(text[i:i + 4000] for i in range(0, len(text), 4000)))
    for line in re.findall(r"^.*(?:Agentic AI 102|python\.std|FATAL).*$",
                           (out / "log.txt").read_text(errors="replace"), re.M)[-60:]:
        print(line[:300])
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
