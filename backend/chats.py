"""Chats: messages, their replies, titles and search.

A chat is a list of turns. A turn holds one message from the person and every version of the
reply. A version is an ordinary run, and none is ever overwritten: editing a message or asking
for another reply adds a version. Each version has its own continuation of the chat. When
another version is shown, the turns that followed it come back too ("later" in the turn).

The assistant answers. Lines of workers, from earlier versions of the app, still can.
"""

import asyncio
import re
import time
import unicodedata
import uuid
from contextlib import aclosing

from . import assistant
from .errors import AIError
from .files import FILES_PER_MESSAGE, SKILLS_PER_MESSAGE, delete_file
from .links import MOST_LINKS, LinkError, check_link, find_links
from .models import split
from .runner import FINISHED, fresh_assistant, fresh_source, fresh_step

TITLE_SECONDS = 90
SEARCH_RESULTS = 50
AROUND_HIT = 70  # letters shown before and after a word that was found

# What each worker gets to read of the earlier conversation, in letters. The limit is the
# same however long the chat gets, so a small model isn't overloaded and the cost of a
# message to an outside company doesn't creep up. 6,000 letters are about 1,000 words.
LATEST_ANSWER = 4000
EARLIER_MESSAGES = 2000
ONE_MESSAGE = 800


class ChatError(Exception):
    """Something the person can't do right now, in plain words."""


def shorten(text, limit):
    return text if len(text) <= limit else text[:limit].rstrip() + " [cut here]"


def folded(text):
    """The text in small letters without accents, and where each letter came from."""
    letters, places = [], []
    for place, letter in enumerate(text):
        for part in unicodedata.normalize("NFKD", letter).casefold():
            if not unicodedata.combining(part):
                letters.append(part)
                places.append(place)
    return "".join(letters), places


def marked(text, words, around=None):
    """The text in pieces, [words, whether this is what was searched for]. With `around`, only
    the part near the first word that was found."""
    plain, places = folded(text)
    hits = set()
    for word in words:
        at = plain.find(word)
        while at >= 0 and len(hits) < 5000:
            hits.update(range(places[at], places[at + len(word) - 1] + 1))
            at = plain.find(word, at + len(word))
    start, end = 0, len(text)
    if around is not None:
        first = min(hits, default=0)
        start, end = max(0, first - around), min(len(text), first + around * 2)
        start = 0 if start == 0 else text.find(" ", start, first) + 1 or start
    pieces = [["…", False]] if start else []
    for place in range(start, end):
        letter = " " if text[place].isspace() else text[place]
        if pieces and pieces[-1][1] == (place in hits):
            pieces[-1][0] += letter
        else:
            pieces.append([letter, place in hits])
    return pieces + ([["…", False]] if end < len(text) else [])


def fitted_messages(texts):
    """The first message, which often holds the facts, and then the newest that fit."""
    kept, room = set(), EARLIER_MESSAGES
    for index in [0, *range(len(texts) - 1, 0, -1)]:
        size = len(shorten(texts[index], ONE_MESSAGE))
        if size > room:
            break
        kept.add(index)
        room -= size
    return [shorten(texts[i], ONE_MESSAGE) for i in sorted(kept)], len(kept) < len(texts)


class Chats:
    def __init__(self, store, runner, models):
        self.store = store
        self.runner = runner
        self.models = models
        self.naming = {}  # chat id -> the task that asks the model for a title
        runner.when_done = self._name_when_done

    # ---- Reading ----

    def get(self, chat_id):
        return self.store.get("chat", chat_id)

    def list(self):
        chats = sorted(self.store.all("chat"), key=lambda c: c["updated"], reverse=True)
        return [{"id": c["id"], "title": c["title"], "updated": c["updated"], "naming": c["id"] in self.naming}
                for c in chats]

    def show(self, chat):
        """The chat as the page needs it: every turn with the version being shown."""
        return {**chat, "turns": [self._show_turn(turn) for turn in chat["turns"]]}

    def _show_turn(self, turn):
        versions = [self.runner.get(run_id) for run_id in turn["versions"]]
        return {
            "id": turn["id"],
            "text": turn["text"],
            "links": [source["asked"] for source in (self.runner.get(turn["current"]) or {}).get("sources") or []
                      if not source.get("kept")],
            "versions": [{"id": r["id"], "change": r.get("change")} for r in versions if r],
            "run": self.runner.get(turn["current"]),
        }

    # ---- Writing ----

    async def send(self, chat, line, workers, text, default_model, links=(), keep_page=True,
                   files=(), keep_files=True, skills=()):
        """Add a message and answer it. `chat` is None for a new chat, and `line` is None for the
        assistant."""
        new_sources = self._new_sources(links)
        new_files = self._chosen("file", files, FILES_PER_MESSAGE, "file")
        chosen_skills = self._chosen("skill", skills, SKILLS_PER_MESSAGE, "skill")
        given = bool(text)
        text = text or self._usual_question(new_sources, new_files)
        if chat:
            self._must_be_quiet(chat)
        model = default_model
        await self.models.check({w["model"] or default_model for w in workers} if line else {model})
        sees = await self._can_see(new_files, None if line else model)
        if chat:
            chat = self.get(chat["id"])  # it may have changed while the models were checked
            if chat is None:
                raise ChatError("This chat was deleted.")
            self._must_be_quiet(chat)
        else:
            names = [item["name"] for item in new_files]
            chat = self.store.add("chat", {
                "title": assistant.first_title(text if given else "", [*names, *links]), "turns": []})
        self._stop_naming()
        sources = new_sources or (self._last_sources(chat) if keep_page else [])
        used_files = self._mark_sent(new_files) or [
            file for file in (self._last_files(chat) if keep_files else [])
            if sees or file.get("kind") != "picture"]
        used_skills = self._copy_skills(chosen_skills)
        turn_id = uuid.uuid4().hex[:12]
        more = {"chat_id": chat["id"], "turn_id": turn_id, "change": None,
                "sources": sources, "files": used_files, "skills": used_skills}
        if line:
            history, cut = self.history(chat)
            run = self.runner.start(
                line, workers, text, default_model, history=history, history_cut=cut, **more)
        else:
            run = self._ask_assistant(text, model, [turn["current"] for turn in chat["turns"]], more)
        chat["turns"].append(
            {"id": turn_id, "text": text, "versions": [run["id"]], "current": run["id"]}
        )
        return self._save(chat)

    def _ask_assistant(self, text, model, before, more):
        files = more["files"]
        kind = assistant.kind_of(
            text, images=any(file.get("kind") == "picture" and not file.get("kept") for file in files),
            files=bool(files or more["sources"]))
        return self.runner.start_steps(
            "", assistant.NAME, text, [fresh_assistant(kind, model)],
            kind=kind, before=before, history_cut=False, **more)

    @staticmethod
    def _usual_question(sources, files):
        """What is asked when someone sends only a file or a link."""
        if files and all(file.get("kind") == "picture" for file in files):
            return "What is in this picture?" if len(files) == 1 else "What is in these pictures?"
        what = "page" if sources else "file"
        return f"Summarize these {what}s." if len(sources) + len(files) > 1 else f"Summarize this {what}."

    async def _can_see(self, files, model):
        """Refuse a picture that the model would never get to see, instead of letting it guess."""
        sees = model is not None and await self.models.sees(model) is not False
        if not sees and any(file.get("kind") == "picture" for file in files):
            name = split(model)[1] if model else "This line"
            raise ChatError(f"{name} can't look at pictures. Take the picture out, or choose another "
                            "model in Settings, under AI models.")
        return sees

    # ---- Editing a message, and asking for another reply ----

    async def edit(self, chat, turn_id, text, links, default_model):
        """Send an earlier message again in other words. The old one stays as a version."""
        return await self._again(chat, turn_id, default_model, text, self._new_sources(links))

    async def regenerate(self, chat, turn_id, default_model):
        """Another reply to the same message, by the model that is chosen now."""
        return await self._again(chat, turn_id, default_model)

    async def _again(self, chat, turn_id, model, text=None, new_sources=None):
        self._must_be_quiet(chat)
        await self.models.check({model})
        sees = await self._can_see([], model)
        chat = self.get(chat["id"])
        index = next((i for i, t in enumerate(chat["turns"]) if t["id"] == turn_id), None) if chat else None
        if index is None:
            raise ChatError("That message doesn't exist any more.")
        self._must_be_quiet(chat)
        self._stop_naming()
        turn = chat["turns"][index]
        old = self.runner.get(turn["current"])
        files = old.get("files") or []
        if text is None and not sees and any(file.get("kind") == "picture" for file in files):
            await self._can_see(files, model)  # says why not
        sources = [self._fresh(source) for source in old.get("sources") or []]
        if new_sources is not None:
            had = {source["asked"]: source for source in sources}
            sources = ([had.get(source["asked"], source) for source in new_sources]
                       or [source for source in sources if source.get("kept")])
        run = self._ask_assistant(text or old["job"], model, [t["current"] for t in chat["turns"][:index]], {
            "chat_id": chat["id"], "turn_id": turn_id, "sources": sources,
            "files": [file for file in files if sees or file.get("kind") != "picture"],
            "skills": old.get("skills") or [],
            "change": {"step": 0, "worker": assistant.NAME, "action": "message" if text else "again"},
        })
        turn["versions"].append(run["id"])
        self._show_version(chat, index, run["id"])
        return self._save(chat)

    @staticmethod
    def _fresh(source):
        """A page that was read stays as it was. One that couldn't be opened is tried again."""
        if source["status"] == "done":
            return dict(source)
        return {**fresh_source(source["asked"]), "url": check_link(source["asked"])}

    def _show_version(self, chat, index, run_id):
        """Show a version of a turn, with the turns that followed that version."""
        turn = chat["turns"][index]
        later = turn.setdefault("later", {})
        later[turn["current"]] = chat["turns"][index + 1:]
        chat["turns"][index + 1:] = later.pop(run_id, [])
        turn["current"] = run_id
        turn["text"] = (self.runner.get(run_id) or {}).get("job", turn["text"])

    def _chosen(self, kind, ids, most, word):
        ids = list(dict.fromkeys(ids))
        if len(ids) > most:
            raise ChatError(f"A message can use up to {most} {word}s. Take some out.")
        found = [self.store.get(kind, item_id) for item_id in ids]
        if not all(found):
            raise ChatError(f"One of the {word}s doesn't exist any more. Add it again.")
        return found

    def _mark_sent(self, files):
        for file in files:
            self.store.put("file", {**file, "sent": True})
        keep = ("id", "name", "type", "words", "kind", "pages", "part")
        return [{k: file[k] for k in keep if k in file} for file in files]

    def _copy_skills(self, skills):
        """A copy, so that editing or deleting a skill later doesn't change this reply."""
        copies = []
        for skill in skills:
            copy = self.store.add("file", {
                "name": skill["name"], "type": skill["type"], "text": skill["text"],
                "words": len(skill["text"].split()), "added": time.time(), "sent": True,
            })
            copies.append({"id": copy["id"], "name": skill["name"], "skill_id": skill["id"]})
        return copies

    def _last_files(self, chat):
        """The files the last message used, so that a follow-up still knows them."""
        if not chat["turns"]:
            return []
        run = self.runner.get(chat["turns"][-1]["current"]) or {}
        return [{**file, "kept": True} for file in run.get("files") or []]

    @staticmethod
    def _new_sources(links):
        links = list(dict.fromkeys(link.strip() for link in links if link.strip()))
        if len(links) > MOST_LINKS:
            raise ChatError(f"The app reads up to {MOST_LINKS} links at a time. Take some out.")
        try:
            return [{**fresh_source(link), "url": check_link(link)} for link in links]
        except LinkError as problem:
            raise ChatError(str(problem)) from None

    def _last_sources(self, chat):
        """The pages the last message used, so that a follow-up still knows them."""
        if not chat["turns"]:
            return []
        turn = chat["turns"][-1]
        for run_id in [turn["current"], *reversed(turn["versions"])]:
            run = self.runner.get(run_id)
            sources = (run or {}).get("sources") or []
            if sources and all(source["status"] == "done" for source in sources):
                return [{**source, "kept": True} for source in sources]
        return []

    def history(self, chat):
        """What earlier turns add to the next message, and whether any of it was cut."""
        if not chat["turns"]:
            return "", False
        messages, cut = fitted_messages([turn["text"] for turn in chat["turns"]])
        cut = cut or any(message.endswith("[cut here]") for message in messages)
        parts = ["Earlier messages from the person, oldest first:\n"
                 + "\n".join(f"- {message}" for message in messages)]
        answer = next(filter(None, map(self._answer, reversed(chat["turns"]))), None)
        if answer:
            cut = cut or len(answer) > LATEST_ANSWER
            parts.append(f"The latest finished answer:\n{shorten(answer, LATEST_ANSWER)}")
            parts.append("If the new message asks for a change, change that answer and keep its facts.")
        return "\n\n".join(parts), cut

    def _answer(self, turn):
        """The version being shown, or the newest finished one if that was stopped."""
        for run_id in [turn["current"], *reversed(turn["versions"])]:
            run = self.runner.get(run_id)
            if run and run["status"] == "done":
                return run["steps"][-1]["output"]
        return None

    async def redo(self, run, index, action, text):
        """Correct one step, then run only the steps after it. The old version stays."""
        chat = self.get(run.get("chat_id") or "")
        turn = chat and next((t for t in chat["turns"] if run["id"] in t["versions"]), None)
        if not turn:
            raise ChatError("Only replies in a chat can be corrected.")
        self._must_be_quiet(chat)
        steps = self._corrected(run["steps"], index, action, text)
        needed = {step["model"] for step in steps if step["status"] != "done"}
        if needed:
            await self.models.check(needed)
        chat = self.get(chat["id"])
        turn = chat and next((t for t in chat["turns"] if t["id"] == turn["id"]), None)
        if not turn:
            raise ChatError("This chat was deleted.")
        self._must_be_quiet(chat)
        new = self.runner.start_steps(
            run["line_id"], run["line_name"], run["job"], steps,
            chat_id=chat["id"], turn_id=turn["id"], history=run.get("history", ""),
            history_cut=run["history_cut"], **({"kind": run["kind"], "before": run["before"]} if run.get("kind") else {}),
            sources=[self._fresh(source) for source in run.get("sources") or []],
            files=run.get("files") or [], skills=run.get("skills") or [],
            change={"step": index, "worker": run["steps"][index]["worker"], "action": action},
        )
        turn["versions"].append(new["id"])
        self._show_version(chat, chat["turns"].index(turn), new["id"])
        return self._save(chat)

    @staticmethod
    def _corrected(old, index, action, text):
        if not 0 <= index < len(old):
            raise ChatError("That step doesn't exist.")
        if any(step["status"] != "done" for step in old[:index]):
            raise ChatError("The steps before this one aren't finished.")
        if action != "again" and not text:
            raise ChatError("Write something first.")
        if action == "ask" and find_links(text):
            raise ChatError("Links are only opened from the message box. Send the link there.")
        if action == "ask" and not old[index]["output"]:
            raise ChatError("This step has nothing to change yet. Run it again instead.")

        steps = [{**step, "requests": list(step.get("requests") or [])} for step in old]
        for step in steps[:index]:
            step["kept"] = True
        for step in steps[index:]:
            # Later steps keep what the person asked of them, but start from a clean page.
            step.update(fresh_step(), kept=False, edited=False, draft="")
        step = steps[index]
        if action == "edit":
            step.update(status="done", output=text, edited=True)
        elif action == "ask":
            step["draft"] = old[index]["output"]
            step["requests"].append(text)
        return steps

    def choose(self, chat, turn_id, run_id):
        """Show another version. Follow-up messages build on the one being shown."""
        self._must_be_quiet(chat)
        index = next((i for i, t in enumerate(chat["turns"]) if t["id"] == turn_id), None)
        if index is None or run_id not in chat["turns"][index]["versions"]:
            raise ChatError("That version doesn't exist.")
        if chat["turns"][index]["current"] != run_id:
            self._show_version(chat, index, run_id)
        return self.store.put("chat", chat)

    def delete(self, chat):
        self._must_be_quiet(chat)
        self._stop_naming(chat["id"])
        for turn in self._every_turn(chat["turns"]):
            for run_id in turn["versions"]:
                run = self.runner.get(run_id) or {}
                for source in run.get("sources") or []:
                    self.store.delete("page", source.get("page_id"))
                for file in [*(run.get("files") or []), *(run.get("skills") or [])]:
                    delete_file(self.store, file["id"])
                self.store.delete("run", run_id)
        self.store.delete("chat", chat["id"])

    def _every_turn(self, turns):
        """These turns, and the ones that belong to versions that aren't shown now."""
        for turn in turns:
            yield turn
            for later in (turn.get("later") or {}).values():
                yield from self._every_turn(later)

    def _save(self, chat):
        chat["updated"] = time.time()
        return self.store.put("chat", chat)

    # ---- Titles ----

    def rename(self, chat, title):
        """The person's own title, which nothing replaces."""
        self._stop_naming(chat["id"])
        title = " ".join("".join(c if c.isprintable() else " " for c in title).split())
        if not title:
            raise ChatError("Write a title first.")
        return self.store.put("chat", {**chat, "title": title, "named": "person"})

    def _name_when_done(self, run, sent):
        """After the first finished reply, ask the local model for a title. It has just read the
        chat, so that takes a moment. A company would charge for it, so there the title made
        from the first message stays."""
        chat = self.get(run.get("chat_id") or "")
        if not chat or chat.get("named") or not sent or not run.get("kind"):
            return
        model = run["steps"][-1]["model"]
        if split(model)[0] is None:
            task = asyncio.create_task(self._name(chat["id"], run, *sent))
            self.naming[chat["id"]] = task
            task.add_done_callback(lambda done: self.naming.get(chat["id"]) is done and self.naming.pop(chat["id"]))

    async def _name(self, chat_id, run, system, messages):
        conversation = [*messages, {"role": "assistant", "content": run["steps"][-1]["output"]},
                        {"role": "user", "content": assistant.ASK_FOR_TITLE}]
        said = ""
        try:
            async with asyncio.timeout(TITLE_SECONDS), self.runner.one_at_a_time:
                async with aclosing(self.models.chat(
                        run["steps"][-1]["model"], system, conversation, 0.2)) as pieces:
                    async for kind, value in pieces:
                        said += value if kind == "text" else ""
                        if len(said) > 120 or "\n" in said.strip():
                            break
        except (AIError, TimeoutError):
            return  # the first title is good enough
        chat, title = self.get(chat_id), assistant.tidy_title(said)
        if title and chat and not chat.get("named"):  # without one, the next reply tries again
            self.store.put("chat", {**chat, "title": title, "named": "model"})

    def _stop_naming(self, chat_id=None):
        """The person's next message always goes first."""
        for name in [chat_id] if chat_id else list(self.naming):
            task = self.naming.pop(name, None)
            if task:
                task.cancel()

    async def close(self):
        tasks = list(self.naming.values())
        self._stop_naming()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ---- Search ----

    def search(self, typed):
        """Chats that hold every word, in the title or in any message. A chat whose title fits
        comes first, and then the newest."""
        words = [folded(word)[0] for word in typed.split()][:10]
        if not words:
            return []
        found = []
        for chat in sorted(self.store.all("chat"), key=lambda c: c["updated"], reverse=True):
            title = folded(chat["title"])[0]
            missing = [word for word in words if word not in title]
            best, texts = None, title
            for turn in chat["turns"]:
                run = self.runner.get(turn["current"]) or {}
                steps = run.get("steps") or [{"output": ""}]
                for text in (turn["text"], steps[-1]["output"]):
                    text = re.sub(r"[*`#|]+|^\s*[-+>]\s", "", text, flags=re.MULTILINE)  # Markdown's signs
                    plain = folded(text)[0]
                    texts += "\n" + plain
                    hits = sum(word in plain for word in words)
                    if hits and (best is None or hits > best[0]):
                        best = (hits, text, turn["id"])
            if all(word in texts for word in words):
                found.append((bool(missing), {
                    "id": chat["id"], "updated": chat["updated"], "title": marked(chat["title"], words),
                    "turn": best[2] if best else None, "text": marked(best[1], words, AROUND_HIT) if best else [],
                }))
        return [chat for _, chat in sorted(found, key=lambda item: item[0])][:SEARCH_RESULTS]

    def _must_be_quiet(self, chat):
        for turn in chat["turns"]:
            for run_id in turn["versions"]:
                run = self.runner.get(run_id)
                if run and run["status"] not in FINISHED:
                    raise ChatError("Wait for this reply to finish, or stop it first.")
