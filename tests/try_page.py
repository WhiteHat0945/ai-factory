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

from tests import fake_companies, fake_ollama
from tests.samples import pdf, red_circle
from tests.test_app import Factory
from tests.test_companies import company_urls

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

    def welcomes_once(self):
        page = self.page
        expect(page.locator("#welcome-title")).to_have_text("Welcome to Agentic AI 102")
        expect(page.locator("#welcome-name")).to_be_focused()
        self.fits()
        self.picture("0-welcome")
        page.locator("#welcome-name").fill("Von <b>")
        page.keyboard.press("Enter")
        expect(page.locator("#welcome")).to_be_hidden()
        page.reload()
        expect(page.locator("html[data-ready]")).to_be_attached()
        expect(page.locator("#welcome")).to_be_hidden()

    def greets_by_name_and_time(self):
        page = self.page
        said = []
        for _ in range(12):
            page.locator("#new-chat").click()
            said.append(page.locator("#greeting").inner_text())
        assert all(", Von <b>" in words for words in said), said
        assert all(one != other for one, other in zip(said, said[1:])), f"The same greeting twice: {said}"
        assert len(set(said)) > 3, said
        by_hour = page.evaluate("import('/js/greeting.js').then(m => [8, 13, 20, 2].map(h => [m.greetings(h, 'Ana')[0], ...m.greetings(h)]))")
        assert [words[0] for words in by_hour] == [
            "Good morning, Ana!", "Good afternoon, Ana!", "Good evening, Ana!", "Good evening, Ana!"], by_hour
        assert all("," not in text.split(".")[0] and "{" not in text and "undefined" not in text for text in sum((w[1:] for w in by_hour), [])), by_hour

    def starts_ready_to_type(self):
        page = self.page
        expect(page.locator("#greeting")).to_be_visible()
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

    def has_a_manual(self):
        page = self.page
        page.locator("#new-here a").click()
        expect(page.locator("#page-name")).to_have_text("Manual")
        parts = page.locator(".manual-part")
        expect(parts.first).to_be_visible()
        assert parts.count() > 12, "Parts of the manual are missing"
        for part in parts.all():  # each one opens, fits and shows no leftover signs
            part.locator("summary").click()
            expect(part.locator("[data-text]")).to_be_visible()
            words = part.inner_text()
            assert "**" not in words and "| " not in words and len(words) > 150, words
            self.fits()
        parts.nth(1).locator("summary").click()
        page.evaluate("scrollTo(0, 0)")
        self.picture("2-manual")
        parts.filter(has_text="When something goes wrong").locator("summary").click()
        self.picture("2-manual-table")
        page.locator("#chat-link").click()
        self.side()
        page.locator("#manual-link").click()
        expect(page.locator("#view-manual")).to_be_visible()
        expect(page.locator("#side")).to_be_hidden()
        assert page.evaluate("factoryBack()") is True
        expect(page.locator("#greeting")).to_be_visible()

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

    def shows_each_kind_its_own_way(self):
        page = self.page
        page.locator("#new-chat").click()
        turn = self.ask("Write an e-mail to my landlord")
        card = turn.locator(".artifact")
        expect(card.locator("h3").first).to_have_text("Email")
        expect(card.locator("[data-subject]")).to_have_text("Leaking kitchen tap")
        expect(turn.locator(".answer > p").first).to_have_text("Here's an email you could send:")
        expect(turn.locator(".answer > p").last).to_contain_text("more formal")
        card.get_by_role("button", name="Copy draft").click()
        time.sleep(0.2)
        copied = page.evaluate("navigator.clipboard.readText()")
        assert copied.startswith("Hi Sam,") and "**" not in copied and "formal" not in copied, copied
        self.picture("d-email")
        card.get_by_role("button", name="Edit").click()
        card.locator("textarea").fill("Hi Sam, please call me.")
        card.get_by_role("button", name="Done").click()
        expect(card.locator("[data-body]")).to_have_text("Hi Sam, please call me.")
        card.get_by_role("button", name="Copy draft").click()
        time.sleep(0.2)
        assert page.evaluate("navigator.clipboard.readText()") == "Hi Sam, please call me."
        turn = self.ask("Write an invitation for Saturday")
        expect(turn.locator(".artifact h3").first).to_have_text("Draft")
        turn = self.ask("Write a report on rye")
        expect(turn.locator(".artifact h3").first).to_have_text("Document")
        expect(turn.locator(".artifact-body h4")).to_have_count(2)
        self.fits()
        self.picture("e-document")
        turn = self.ask("What is on my packing list?")
        expect(turn.locator("li.check")).to_have_count(2)
        expect(turn.locator("li.check[data-done=true]")).to_contain_text("Passport")
        expect(turn.locator(".code[data-kind=terminal] [data-language]")).to_have_text("Terminal")
        expect(turn.locator("[data-check]:visible")).to_have_text("Not valid JSON")
        turn.get_by_role("button", name="Copy the commands").click()
        time.sleep(0.2)
        assert page.evaluate("navigator.clipboard.readText()").startswith("pip install")
        assert turn.locator(".answer img, .answer a[href^=javascript]").count() == 0, "Something was loaded or can run"
        expect(turn.get_by_role("link", name="Picture: A map")).to_have_count(1)
        expect(turn).to_contain_text("<img src=x")
        self.fits()
        self.picture("f-kinds")
        page.locator("#side-open").click()
        page.get_by_role("link", name="Weekend bread class").last.click()  # the oldest one
        expect(page.locator("#turns > li")).to_have_count(2)

    def colors_code_and_survives_half_answers(self):
        """The same text in one go and letter by letter has to look the same."""
        texts = [
            ['```python app.py\ndef f(x):\n    """Doc\n    more"""\n    return x  # yes\n```\nDone', ""],
            ["Here is it:\n\nSubject: Hi\n\nDear Ana,\n\nThanks\n\nBest", "email"],
            ["| a | b |\n|---|--:|\n| 1 | 2 |\n| 3 |\n\n- [ ] x\n  - y\n\n```js\nlet a = `x", ""],
            ["Who is it for?", "write"],
        ]
        same = self.page.evaluate("""async (texts) => {
          const { answerBox } = await import('/js/render.js');
          const make = () => Object.assign(document.createElement('div'), { className: 'answer' });
          return texts.map(([text, kind]) => {
            const one = make(), two = make();
            answerBox(one).set(text, false, kind);
            const slow = answerBox(two);
            for (let i = 1; i <= text.length; i += 1) slow.set(text.slice(0, i), true, kind);
            slow.set(text, false, kind);
            const alike = one.childNodes.length === two.childNodes.length && [...one.childNodes].every((node, i) => node.isEqualNode(two.childNodes[i]));
            return [alike, one.innerHTML];
          });
        }""", texts)
        for fits, html in same:
            assert fits, f"Growing gave something else than: {html}"
        python = same[0][1]
        assert "tok-word" in python and "tok-note" in python and "app.py" in python, python
        assert "artifact" in same[1][1] and "artifact" not in same[3][1], "A question back isn't a draft"

    def chooses_models(self):
        page = self.page
        page.locator("#new-chat").click()
        button, menu = page.locator("#model-button"), page.locator("#model-menu")
        expect(button).to_have_text("qwen3.5 4b")
        button.click()
        expect(menu.locator("#model-local [data-model]")).to_have_count(8)
        expect(menu.locator("[aria-current]")).to_contain_text("qwen3.5 4b")
        for name in ("Grok", "OpenAI", "Gemini", "Claude"):
            row = menu.locator(f"[data-provider={name.lower()}]")
            expect(row).to_contain_text("API key required")
            assert row.locator("[data-model]").count() == 0, f"{name} can be chosen without a key"
        assert menu.locator("[data-provider=groq]").count() == 0
        self.picture("g-models")
        self.fits()
        menu.get_by_role("button", name="Add a Grok key").click()
        expect(page.locator("#key-grok")).to_be_visible()
        page.locator("#key-grok").fill("wrong-key-000000")
        page.get_by_role("button", name="Save Grok key").click()
        expect(page.locator("#ai-message")).to_contain_text("Grok didn't accept")
        for company in ("grok", "claude"):
            if not page.locator(f"#key-{company}").is_visible():
                page.locator("#company-list summary").filter(has_text="Grok" if company == "grok" else "Claude").first.click()
            page.locator(f"#key-{company}").fill(fake_companies.GOOD_KEY)
            page.locator("form").filter(has=page.locator(f"#key-{company}")).get_by_role("button", name="Save").click()
            expect(page.locator("#ai-next")).to_contain_text("key saved")
        assert fake_companies.GOOD_KEY not in page.content()
        page.locator("#chat-link").click()
        self.ask("A secret for this device only")
        button.click()
        menu.locator("[data-provider=claude] summary").click()
        self.picture("h-models-online")
        menu.locator("[data-model='claude::good']").click()
        expect(page.locator("#confirm-title")).to_have_text("Use Claude in this chat?")
        page.locator("#confirm-no").click()
        expect(button).to_have_text("qwen3.5 4b")
        assert not fake_companies.SEEN, "Something went to a company before that was chosen"
        button.click()
        if not menu.locator("[data-provider=claude][open]").count():
            menu.locator("[data-provider=claude] summary").click()
        menu.locator("[data-model='claude::good']").click()
        page.locator("#confirm-yes").click()
        expect(button).to_have_text("Claude good")
        expect(page.locator("#chat-where")).to_contain_text("Earlier messages of this chat go along")
        self.picture("i-online")
        turn = self.ask("And now?")
        expect(turn.locator(".answer")).to_have_text("Hello from Claude")
        page.locator("#new-chat").click()
        page.reload()
        expect(button).to_have_text("Claude good")  # kept for the next chat and the next time
        fake_companies.NAMES.remove("good")
        button.click()
        page.keyboard.press("Escape")
        fake_companies.NAMES.append("good")
        expect(button).to_be_focused()
        button.click()
        menu.locator("[data-model='qwen3.5:4b']").click()
        expect(button).to_have_text("qwen3.5 4b")
        expect(menu).to_be_hidden()
        page.locator("#side-open").click()
        page.get_by_role("link", name="Weekend bread class").last.click()  # the oldest one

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
        chats = page.locator("#chat-list a").count()
        page.get_by_role("button", name="Rename or delete Plans for the café").click()
        page.locator("#chat-delete").click()
        self.picture("9-delete")
        page.locator("#confirm-yes").click()
        self.side()
        expect(page.locator("#chat-list a")).to_have_count(chats - 1)
        page.keyboard.press("Escape")

    def keeps_everything(self):
        self.page.reload()
        expect(self.page.locator("#title-words")).to_have_text("Weekend bread class")
        expect(self.page.locator("#turns > li")).to_have_count(2)

    def settings_are_simple(self):
        self.side()
        self.page.locator("#settings-link").click()
        expect(self.page.locator("#view-general")).to_be_visible()
        self.picture("9-general")
        self.page.locator("#name").fill("")
        self.page.get_by_role("button", name="Save", exact=True).click()
        expect(self.page.locator("#toast")).to_contain_text("Saved")
        self.page.get_by_role("link", name="AI models", exact=True).click()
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
        expect(page.locator("#turns .answer")).to_have_text("Answer to: Hello from the keyboard")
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
        # The key that was wrong on purpose is a "400" in the browser's own notes.
        troubles = [text for text in self.troubles if "400 (Bad Request)" not in text]
        assert not troubles, troubles

    CHECKS = [welcomes_once, starts_ready_to_type, sky_moves_and_rests, has_a_manual, answers_with_markdown, titles_itself,
              copies_code_and_answers, greets_by_name_and_time, shows_each_kind_its_own_way,
              colors_code_and_survives_half_answers, chooses_models,
              edits_and_answers_again, takes_files, renames_searches_and_deletes, keeps_everything,
              settings_are_simple, works_with_the_keyboard, nothing_went_wrong_in_the_page]


def main(folder):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    ollama = fake_ollama.serve()
    threading.Thread(target=ollama.serve_forever, daemon=True).start()
    failed = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data, sync_playwright() as player:
        companies = fake_companies.serve()
        threading.Thread(target=companies.serve_forever, daemon=True).start()
        os.environ.update(company_urls(companies.server_port))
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
