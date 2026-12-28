"""Uses the page in a real browser, the way a person would, with a stand-in for Ollama.

GitHub runs it on every change. It needs Google Chrome and `pip install playwright`:

  python -m tests.try_page folder-for-pictures
"""

import base64
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from tests import fake_ollama
from tests.samples import pdf, red_circle
from tests.test_app import Factory

BIG = "What should I know about sourdough?"


class Trial:
    def __init__(self, browser, address, out):
        self.browser, self.address, self.out = browser, address, out
        self.troubles = []
        self.context = browser.new_context(
            viewport={"width": 412, "height": 880}, device_scale_factor=2, has_touch=True, is_mobile=True,
            color_scheme="dark", permissions=["clipboard-read", "clipboard-write"])
        self.page = self.open(self.context)

    def open(self, context):
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on("console", lambda said: said.type == "error" and self.troubles.append(said.text))
        page.on("pageerror", lambda problem: self.troubles.append(str(problem)))
        page.goto(self.address)
        try:
            expect(page.locator("html[data-ready]")).to_be_attached()
        except AssertionError:
            raise AssertionError(f"The page never got ready: {self.troubles}") from None
        return page

    def picture(self, name, page=None):
        time.sleep(0.4)
        (page or self.page).screenshot(path=self.out / f"{name}.jpg", type="jpeg", quality=62, scale="device")

    def fits(self, page=None):
        wide = (page or self.page).evaluate("document.documentElement.scrollWidth - innerWidth")
        assert wide <= 0, f"The page is {wide} dots too wide"

    def ask(self, words):
        page = self.page
        count = page.locator("#turns > li").count()
        page.locator("#chat-text").fill(words)
        page.locator("#chat-send").click()
        expect(page.locator("#turns > li")).to_have_count(count + 1)
        self.answered()
        return page.locator("#turns > li").last

    def answered(self):
        expect(self.page.locator("#chat-send")).to_be_visible(timeout=20000)

    def side(self):
        if not self.page.locator("#side:popover-open").count():
            self.page.locator("#side-open").click()

    # ---- The checks ----

    def starts_ready_to_type(self):
        page = self.page
        expect(page.get_by_role("heading", name="What can I help with?")).to_be_visible()
        expect(page.locator("#chat-text")).to_be_visible()
        for gone in ("Blog post", "Quick answer", "Lines"):
            assert page.get_by_text(gone, exact=True).count() == 0, f"{gone} is still there"
        self.fits()
        self.picture("1-start-dark")
        page.locator("#theme-button").click()
        assert page.evaluate("document.documentElement.dataset.theme") == "light"
        time.sleep(4.5)  # for the first birds
        self.picture("2-start-light")
        page.locator("#theme-button").click()

    def sky_moves_and_rests(self):
        page = self.page
        look = "document.getElementById('sky').toDataURL().length + ':' + document.getElementById('sky').toDataURL().slice(-9000)"

        def changes(seconds):
            before = page.evaluate(look)
            time.sleep(seconds)
            return page.evaluate(look) != before

        assert any(changes(1.5) for _ in range(6)), "The stars never twinkle"
        page.emulate_media(reduced_motion="reduce")
        time.sleep(0.5)
        assert not changes(3), "The stars move although less motion was asked for"
        page.emulate_media(reduced_motion="no-preference")

    def answers_with_markdown(self):
        turn = self.ask(BIG)
        expect(turn.locator(".answer h4")).to_have_text("What you need")
        expect(turn.locator(".answer > ol > li")).to_have_count(3)
        expect(turn.locator(".answer li li")).to_have_count(2)
        expect(turn.locator(".answer td")).to_have_count(4)
        expect(turn.locator(".answer strong")).to_have_text("Wild yeast")
        assert turn.locator(".answer a").get_attribute("href") == "https://example.com/bread"
        self.fits()
        self.picture("3-answer")

    def titles_itself(self):
        expect(self.page.locator("#title-words")).to_have_text("Weekend bread class", timeout=10000)

    def copies_code_and_answers(self):
        turn = self.ask("Write python for my loaves")
        turn.get_by_role("button", name="Copy the code").click()
        expect(self.page.locator("#toast")).to_have_text("Copied")
        copied = self.page.evaluate("navigator.clipboard.readText()")
        assert copied.startswith("def loaves(") and "```" not in copied
        self.picture("4-code")
        turn.get_by_role("button", name="Copy the answer").click()
        time.sleep(0.2)
        assert "```python" in self.page.evaluate("navigator.clipboard.readText()")

    def edits_and_answers_again(self):
        page = self.page
        first = page.locator("#turns > li").first
        first.get_by_role("button", name="Edit your message").click()
        box = first.locator("[data-edit-text]")
        expect(box).to_have_value(BIG)
        box.fill("What about rye?")
        self.picture("5-edit")
        first.get_by_role("button", name="Send").click()
        expect(page.locator("#turns > li")).to_have_count(1)  # the later message stays with the old one
        self.answered()
        first = page.locator("#turns > li").first
        expect(first.locator(".answer")).to_have_text("Answer to: What about rye?")
        expect(first.locator("[data-version]")).to_have_text("2 of 2")
        first.get_by_role("button", name="Earlier version").click()
        expect(page.locator("#turns > li")).to_have_count(2)
        expect(page.locator("#turns > li").first.locator("[data-text]")).to_have_text(BIG)
        last = page.locator("#turns > li").last
        last.get_by_role("button", name="Answer again").click()
        expect(last.locator("[data-version]")).to_have_text("2 of 2")
        self.answered()

    def takes_files(self):
        page = self.page
        page.locator("[data-new-chat]:visible").first.click()
        page.locator("#attach-input").set_input_files([
            {"name": "IMG_0001.png", "mimeType": "image/png", "buffer": red_circle(1600, 1200)},
            {"name": "Class plan.pdf", "mimeType": "application/pdf", "buffer": pdf("The class starts at ten.", "Bring an apron.")},
        ])
        expect(page.locator("#chat-files [data-about]").last).to_have_text("PDF, 2 pages")
        expect(page.locator("#chat-files progress:visible")).to_have_count(0)
        self.picture("6-files")
        page.locator("#attach-input").set_input_files({"name": "song.mp3", "mimeType": "audio/mpeg", "buffer": b"ID3"})
        expect(page.locator("#chat-error")).to_contain_text("can't be used")
        fake_ollama.SEEN.clear()
        turn = self.ask("When does it start?")
        picture = turn.locator("[data-files] img:visible")
        expect(picture).to_have_count(1)
        assert picture.evaluate("i => i.naturalWidth") == 1024, "The picture wasn't made smaller"
        sent = fake_ollama.SEEN[0]["messages"][-1]
        assert len(sent["images"]) == 1 and "The class starts at ten." in sent["content"]
        self.fits()

    def renames_searches_and_deletes(self):
        page = self.page
        page.locator("#page-title").click()
        page.get_by_role("button", name="Rename", exact=True).click()
        page.locator("#rename-title").fill("Plans for the café")
        page.locator("#rename-dialog").get_by_role("button", name="Rename").click()
        expect(page.locator("#title-words")).to_have_text("Plans for the café")
        self.side()
        self.picture("7-chats")
        page.locator("#find-chat").fill("cafe")
        expect(page.locator("#chat-list mark")).to_have_text("café")
        page.locator("#find-chat").fill("wild")
        expect(page.locator("#chat-list [data-text] mark")).to_have_text("Wild")
        page.locator("#find-chat").fill("wild yeast")
        expect(page.locator("#chat-list [data-text] mark")).to_have_count(3)
        self.picture("8-search")
        page.locator("#chat-list a").first.click()
        expect(page.locator("#title-words")).to_have_text("Weekend bread class")
        self.side()
        page.locator("#find-chat").fill("zebra")
        expect(page.locator("#chat-list")).to_contain_text("No chat has")
        page.locator("#find-chat").fill("")
        page.get_by_role("button", name="Rename or delete Plans for the café").click()
        page.locator("#chat-delete").click()
        page.locator("#confirm-no").click()
        self.side()
        expect(page.locator("#chat-list a")).to_have_count(2)
        page.get_by_role("button", name="Rename or delete Plans for the café").click()
        page.locator("#chat-delete").click()
        self.picture("9-delete")
        page.locator("#confirm-yes").click()
        self.side()
        expect(page.locator("#chat-list a")).to_have_count(1)
        page.keyboard.press("Escape")

    def keeps_everything(self):
        self.page.reload()
        expect(self.page.locator("#title-words")).to_have_text("Weekend bread class")
        expect(self.page.locator("#turns > li")).to_have_count(2)

    def settings_are_simple(self):
        self.side()
        self.page.locator("#settings-link").click()
        expect(self.page.locator("#view-ai")).to_be_visible()
        assert self.page.get_by_role("link", name="Workers").count() == 0
        self.fits()
        self.picture("a-settings")
        self.page.locator("#chat-link").click()

    def works_with_the_keyboard(self):
        context = self.browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="light")
        page = self.open(context)
        page.locator("#chat-text").focus()
        page.keyboard.type("Hello from the keyboard")
        page.keyboard.press("Enter")
        expect(page.locator(".answer")).to_have_text("Answer to: Hello from the keyboard")
        page.locator("#page-title").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#chat-rename")).to_be_focused()
        page.keyboard.press("Escape")
        expect(page.locator("#page-title")).to_be_focused()
        self.picture("b-computer", page)
        page.goto(f"{self.address}/#chat")
        expect(page.locator("#chat-empty")).to_be_visible()
        self.picture("c-computer-start", page)
        self.fits(page)
        context.close()

    def nothing_went_wrong_in_the_page(self):
        assert not self.troubles, self.troubles

    CHECKS = [starts_ready_to_type, sky_moves_and_rests, answers_with_markdown, titles_itself, copies_code_and_answers,
              edits_and_answers_again, takes_files, renames_searches_and_deletes, keeps_everything,
              settings_are_simple, works_with_the_keyboard, nothing_went_wrong_in_the_page]


def main(folder):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    ollama = fake_ollama.serve()
    threading.Thread(target=ollama.serve_forever, daemon=True).start()
    failed = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data, sync_playwright() as player:
        app = Factory(ollama.server_port, data)
        browser = player.chromium.launch(channel="chrome")
        try:
            trial = Trial(browser, f"http://127.0.0.1:{app.port}", out)
            for check in Trial.CHECKS:
                name = check.__name__.replace("_", " ")
                try:
                    check(trial)
                    print(f"{name}: passed", flush=True)
                except Exception as problem:  # go on, because most checks don't need the one before
                    failed += 1
                    print(f"{name}: FAILED\n{str(problem)[:1500]}", flush=True)
                    trial.picture(f"failed-{check.__name__}")
        finally:
            browser.close()
            app.kill()
    if os.environ.get("PRINT_PICTURES"):
        for path in sorted(out.glob("*.jpg")):
            text = base64.b64encode(path.read_bytes()).decode()
            print(f"PICTURE {path.name} " + " ".join(text[i:i + 4000] for i in range(0, len(text), 4000)))
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) else 1)
