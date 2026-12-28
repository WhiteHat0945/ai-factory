"""Tests the assistant: what it is told, the conversation it gets, editing, versions, titles,
search, and pictures and documents.

Run it like the other tests: python -m unittest tests.test_assistant
"""

import tempfile
import threading
import time
import unittest

from backend import assistant, conversation, readers
from backend.chats import marked
from backend.errors import FileError
from tests import fake_ollama, test_app
from tests.samples import docx, pdf, png, red_circle
from tests.test_app import Factory


class TestWords(unittest.TestCase):
    def test_kinds(self):
        for text, kind in {
            "How many letter in the alphabet?": "chat", "hi": "chat", "What are my cats called?": "chat",
            "Write a python function that adds two numbers": "code", "how do I center a div in css": "code",
            "Fix this code: prnt('hello')": "code", "What is my postal code?": "chat", "12 x 12": "math",
            "What is 15% of 200?": "math", "Translate to Tagalog: Good morning": "translate",
            "How do you say thank you in Japanese?": "translate", "Summarize this: it rained": "summary",
            "Write my resume": "write", "Give me 3 business name ideas": "ideas", "Why is the sky blue?": "explain",
            "Paano magluto ng adobo": "explain", "Write a short birthday message for my mom": "write",
            "Write an email to my landlord about the tap": "email", "help me reply to this email": "email",
            "Email to my boss: I am sick today": "email", "Summarize this email": "summary",
            "Write a python script that sends an email": "code", "Draft an announcement for the team": "write",
            "What is an email address?": "chat",
        }.items():
            with self.subTest(text):
                self.assertEqual(assistant.kind_of(text), kind)
        self.assertEqual(assistant.kind_of("What is this?", images=True), "image")
        self.assertEqual(assistant.kind_of("https://example.com/a", files=True), "summary")

    def test_instructions_have_no_talk_of_steps_or_jobs(self):
        """That talk made a small model answer "None of the steps provided are relevant"."""
        for kind in assistant.KINDS:
            told = assistant.instructions(kind)
            self.assertNotRegex(told.lower(), r"\b(steps?|job|worker|line|production)\b", kind)
            self.assertLess(len(told.split()), 80)
        self.assertNotIn("Today is", assistant.instructions("chat", asked="How many letters?"))
        self.assertIn("Today is Monday, 28 December 2026.", assistant.instructions(
            "chat", asked="What day is it today?", now=time.mktime((2026, 12, 28, 12, 0, 0, 0, 0, -1))))

    def test_titles(self):
        for text, title in {
            "can you please help me write a poem about rain?": "Write a poem about rain",
            "How many letter in the alphabet?": "How many letter in the alphabet",
            "Look at https://www.example.com/a/b?c=1": "Look at example.com", "hi": "Hi", "?": "?",
        }.items():
            self.assertEqual(assistant.first_title(text), title)
        self.assertEqual(assistant.first_title("", ["plan.pdf"]), "Plan.pdf")
        self.assertLessEqual(len(assistant.first_title("word " * 100)), assistant.TITLE_LETTERS + 1)
        for said, title in {
            '"Letters of the alphabet."': "Letters of the alphabet", "Title: **Rice recipes**\n\nMore": "Rice recipes",
            "Conversation": None, "": None, "A very short title": None, "word " * 12: None, "x" * 90: None,
        }.items():
            self.assertEqual(assistant.tidy_title(said), title)

    def test_marks(self):
        self.assertEqual(marked("Plans for the Café", ["cafe"]), [["Plans for the ", False], ["Café", True]])
        self.assertEqual(marked("a b", ["zz"]), [["a b", False]])
        found = marked("x " * 200 + "needle" + " y" * 200, ["needle"], 20)
        self.assertEqual((found[0][0][0], found[-1][0][-1]), ("…", "…"))
        self.assertLess(sum(len(text) for text, _ in found), 80)

    def test_the_best_parts_of_a_long_text(self):
        text = "Start. " + "Nothing here at all. " * 400 + "The key hangs behind the blue clock. " + "Or here. " * 400
        short = conversation.best_parts("Where is the key?")(text, 2500)
        self.assertLessEqual(len(short), 2500)
        self.assertTrue(short.startswith("Start."))
        self.assertIn("behind the blue clock", short)


class TestReaders(unittest.TestCase):
    def refused(self, words, call, *args):
        with self.assertRaises(FileError) as caught:
            call(*args)
        self.assertIn(words, str(caught.exception))

    def test_documents(self):
        found = readers.read_pdf(pdf("Opens at 9", "Closes at 5"))
        self.assertEqual((found["pages"], found["part"]), (2, False))
        self.assertIn("[Page 2]\nCloses at 5", found["text"])
        self.refused("only pictures of pages", readers.read_pdf, pdf("", ""))
        self.refused("damaged", readers.read_pdf, b"%PDF-1.4 and then nothing")
        self.assertEqual(readers.read_word(docx("One &amp; two", "Three"))["text"], "One & two\nThree")
        self.refused("damaged", readers.read_word, b"PK\x03\x04 nothing")

    def test_pictures(self):
        for raw, kind in ((red_circle(64, 48), "png"), (b"GIF89a\x40\x00\x30\x00", "gif")):
            self.assertEqual(readers.sniff(raw), kind)
            found = readers.read_picture(raw, kind)
            self.assertEqual((found["width"], found["height"]), (64, 48))
        jpeg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08\x00\x30\x00\x40" + bytes(20)
        self.assertEqual(readers.picture_size(jpeg, readers.sniff(jpeg)), (64, 48))
        self.refused("damaged", readers.read_picture, b"\xff\xd8\xff\xe0", "jpeg")
        huge = png(1, 1, lambda x, y: (0, 0, 0)).replace(b"\0\0\0\1\0\0\0\1", b"\0\0\xff\xff\0\0\xff\xff", 1)
        self.refused("too many pixels", readers.read_picture, huge, "png")


class TestAssistant(unittest.TestCase):
    follow = test_app.TestFactory.follow

    @classmethod
    def setUpClass(cls):
        cls.ollama = fake_ollama.serve()
        threading.Thread(target=cls.ollama.serve_forever, daemon=True).start()
        cls.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.app = Factory(cls.ollama.server_port, cls.temp.name)
        cls.http = cls.app.http

    @classmethod
    def tearDownClass(cls):
        cls.app.kill()
        cls.ollama.shutdown()
        cls.ollama.server_close()
        cls.temp.cleanup()

    def setUp(self):
        self.http.put("/api/settings", json={"default_model": "qwen3.5:4b"})
        fake_ollama.SEEN.clear()

    def wait(self, reply):
        self.assertEqual(reply.status_code, 201, reply.text)
        chat = reply.json()
        for turn in chat["turns"]:
            self.follow(turn["run"]["id"])
        for _ in range(100):  # also for the title
            if not next(c for c in self.http.get("/api/chats").json() if c["id"] == chat["id"])["naming"]:
                break
            time.sleep(0.05)
        return self.http.get(f"/api/chats/{chat['id']}").json()

    def say(self, text="", chat=None, **more):
        return self.wait(self.http.post(
            f"/api/chats/{chat['id']}/messages" if chat else "/api/chats", json={"text": text, **more}))

    def sent(self):
        """The conversations the model got, without the ones for a title."""
        asked = [body["messages"] for body in fake_ollama.SEEN]
        fake_ollama.SEEN.clear()
        return [messages for messages in asked if "name this conversation" not in messages[-1]["content"]]

    def upload(self, name, raw):
        return self.http.post("/api/files", params={"filename": name}, content=raw)

    def words(self, chat):
        return [(turn["text"], turn["run"]["steps"][-1]["output"]) for turn in chat["turns"]]

    def test_a_plain_question(self):
        chat = self.say("How many letters are there?")
        self.assertEqual(self.words(chat), [("How many letters are there?", "Answer to: How many letters are there?")])
        [messages] = self.sent()
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        self.assertEqual(messages[1]["content"], "How many letters are there?")  # and nothing around it

    def test_the_chat_goes_along_as_it_was(self):
        chat = self.say("We open at 9")
        chat = self.say("When?", chat)
        chat = self.say("And on Sunday?", chat)
        first, second, third = self.sent()
        self.assertEqual(third[:3], second[:3])  # the same words, so the model only reads what is new
        self.assertEqual([m["content"] for m in third[1:]], [
            "We open at 9", "Answer to: We open at 9", "When?", "Answer to: When?", "And on Sunday?"])
        for n in range(4):
            chat = self.say(f"{n} " + "long words " * 330, chat)
        self.assertTrue(chat["turns"][-1]["run"]["history_cut"])
        self.assertNotIn("We open at 9", str(self.sent()[-1]))

    def test_titles_and_renaming(self):
        chat = self.say("tell me about bread")
        self.assertEqual(chat["title"], "Weekend bread class")
        path = f"/api/chats/{chat['id']}/title"
        self.assertEqual(self.http.put(path, json={"title": "  My   own\ntitle "}).json()["title"], "My own title")
        self.assertEqual(self.say("more", chat)["title"], "My own title")
        self.assertEqual(self.http.put(path, json={"title": "  "}).status_code, 422)
        self.assertEqual(self.http.put("/api/chats/no/title", json={"title": "x"}).status_code, 404)

    def test_editing_keeps_both_ways_the_chat_went(self):
        chat = self.say("two", self.say("one"))
        chat = self.say("three", chat)
        turn = chat["turns"][1]
        self.sent()
        path = f"/api/chats/{chat['id']}/turns/{turn['id']}"
        edited = self.wait(self.http.put(f"{path}/text", json={"text": "TWO"}))
        self.assertEqual([text for text, _ in self.words(edited)], ["one", "TWO"])
        self.assertEqual([m["content"] for m in self.sent()[0][1:]], ["one", "Answer to: one", "TWO"])
        edited = self.say("four", edited)
        self.assertEqual([text for text, _ in self.words(edited)], ["one", "TWO", "four"])
        back = self.http.put(f"{path}/version", json={"run_id": turn["run"]["id"]}).json()
        self.assertEqual(self.words(back), self.words(chat))
        again = self.http.put(f"{path}/version", json={"run_id": edited["turns"][1]["run"]["id"]}).json()
        self.assertEqual(self.words(again), self.words(edited))
        self.assertEqual(self.http.put(f"{path}/text", json={"text": " "}).status_code, 422)
        self.assertEqual(self.http.put(f"/api/chats/{chat['id']}/turns/no/text", json={"text": "x"}).status_code, 409)
        # Deleting takes the replies of every version along.
        runs = [t["run"]["id"] for t in (*chat["turns"], *edited["turns"])]
        self.assertEqual(self.http.delete(f"/api/chats/{chat['id']}").status_code, 204)
        self.assertEqual({self.http.get(f"/api/runs/{run}").status_code for run in runs}, {404})

    def test_another_answer(self):
        chat = self.say("one")
        turn = chat["turns"][0]
        chat = self.wait(self.http.post(f"/api/chats/{chat['id']}/turns/{turn['id']}/again"))
        self.assertEqual(len(chat["turns"][0]["versions"]), 2)
        self.assertNotEqual(chat["turns"][0]["run"]["id"], turn["run"]["id"])
        self.http.put("/api/settings", json={"default_model": "broken"})
        chat = self.wait(self.http.post(f"/api/chats/{chat['id']}/turns/{turn['id']}/again"))
        self.assertEqual(chat["turns"][0]["run"]["status"], "failed")

    def test_search(self):
        plan = self.say("Where is the CAFÉ on Mabini street?")
        self.http.put(f"/api/chats/{plan['id']}/title", json={"title": "Lunch with Ana"})
        other = self.say("mabini again, and nothing else")
        self.http.put(f"/api/chats/{other['id']}/title", json={"title": "Walks"})
        find = lambda words: self.http.get("/api/search", params={"q": words}).json()
        self.assertEqual({c["id"] for c in find("MABINI")}, {plan["id"], other["id"]})
        [found] = find("cafe mabini")
        self.assertEqual((found["id"], found["turn"]), (plan["id"], plan["turns"][0]["id"]))
        self.assertIn(["CAFÉ", True], found["text"])
        self.assertIn(["Ana", True], find("ana")[0]["title"])
        self.assertEqual(find("zebra") + find("  "), [])

    def test_pictures(self):
        raw = red_circle(80, 60)
        picture = self.upload("IMG 1.png", raw).json()
        self.assertEqual((picture["kind"], picture["width"], picture["name"]), ("picture", 80, "IMG 1.png"))
        shown = self.http.get(f"/api/files/{picture['id']}/picture")
        self.assertEqual((shown.content, shown.headers["content-type"]), (raw, "image/png"))
        chat = self.say(files=[picture["id"]])
        self.assertEqual(chat["turns"][0]["text"], "What is in this picture?")
        chat = self.say("What color?", chat)
        first, second = self.sent()
        self.assertEqual(len(first[1]["images"]), 1)
        self.assertEqual((second[1], "images" in second[3]), (first[1], False))  # once, where it was sent
        # A model that can't see never gets to guess.
        self.http.put("/api/settings", json={"default_model": "chatty"})
        blind = self.http.post("/api/chats", json={"text": "What is it?", "files": [self.upload("a.png", raw).json()["id"]]})
        self.assertEqual(blind.status_code, 409)
        self.assertIn("chatty can't look at pictures", blind.json()["detail"])
        self.assertEqual(self.say("Go on", chat)["turns"][-1]["run"]["files"], [])
        self.http.delete(f"/api/chats/{chat['id']}")
        self.assertEqual(self.http.get(f"/api/files/{picture['id']}/picture").status_code, 404)

    def test_documents(self):
        plan = self.upload("plan.PDF", pdf("We start at 10", "Bring an apron")).json()
        self.assertEqual((plan["name"], plan["pages"], plan["kind"]), ("plan.pdf", 2, "document"))
        letter = self.upload("letter.docx", docx("Dear Ana")).json()
        chat = self.say("When?", files=[plan["id"], letter["id"]])
        chat = self.say("And who?", chat)
        first, second = self.sent()
        for words in ("We start at 10", "Bring an apron", "Dear Ana", "Name: plan.pdf"):
            self.assertIn(words, first[1]["content"])
        self.assertEqual(second[:2], first[:2])
        self.assertEqual(second[-1]["content"], "And who?")
        self.say("Without them", chat, keep_files=False)
        self.assertNotIn("Dear Ana", str(self.sent()))

    def test_a_document_that_is_too_long(self):
        long = "\n\n".join(f"Part {n}. Nothing to see in this part of the book." for n in range(3000))
        file = self.upload("book.txt", (long + "\n\nThe treasure is under the mango tree.").encode()).json()
        run = self.say("Where is the treasure?", files=[file["id"]])["turns"][0]["run"]
        self.assertIn("mango tree", self.sent()[0][1]["content"])
        self.assertIn("book.txt: too long to read whole", run["steps"][0]["note"])

    def test_refused_files(self):
        for name, raw, status, words in (
            ("song.mp3", b"ID3 abc", 415, "can't be used"), ("run.exe", b"MZ\x90", 415, "can't be used"),
            ("photo.jpg", b"not a picture", 415, "can't be used"), ("a.png", b"\x89PNG\r\n\x1a\n", 422, "damaged"),
            ("a.pdf", b"%PDF-1.7", 422, "damaged"), ("a.zip", b"PK\x03\x04", 422, "damaged"), ("a.txt", b" ", 422, "empty"),
            ("a.txt", b"x" * 1_100_000, 413, "1 MB"), ("big.pdf", b"%PDF-" + b"x" * 10_200_000, 413, "too big"),
        ):
            with self.subTest(name):
                reply = self.upload(name, raw)
                self.assertEqual((reply.status_code, words in reply.json()["detail"]), (status, True), reply.text)
        # The contents decide, whatever the name says.
        self.assertEqual(self.upload("notes.txt", red_circle(8, 8)).json()["kind"], "picture")
        self.assertEqual(self.http.post("/api/skills", params={"filename": "a.md"}, content=b"x" * 3_000_000).status_code, 413)


if __name__ == "__main__":
    unittest.main()
