"""Chats, where a whole production line answers each message.

A chat is a list of turns. A turn holds one message from the person and every version of
the reply. A version is an ordinary run, so correcting a step never overwrites anything:
it makes a new run that keeps the earlier steps and does the later ones again.
"""

import time
import uuid

from .files import FILES_PER_MESSAGE, SKILLS_PER_MESSAGE
from .links import MOST_LINKS, LinkError, check_link, find_links
from .runner import FINISHED, fresh_source, fresh_step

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

    # ---- Reading ----

    def get(self, chat_id):
        return self.store.get("chat", chat_id)

    def list(self):
        chats = sorted(self.store.all("chat"), key=lambda c: c["updated"], reverse=True)
        return [{"id": c["id"], "title": c["title"], "updated": c["updated"]} for c in chats]

    def show(self, chat):
        """The chat as the page needs it: every turn with the version being shown."""
        return {**chat, "turns": [self._show_turn(turn) for turn in chat["turns"]]}

    def _show_turn(self, turn):
        versions = [self.runner.get(run_id) for run_id in turn["versions"]]
        return {
            "id": turn["id"],
            "text": turn["text"],
            "versions": [{"id": r["id"], "change": r.get("change")} for r in versions if r],
            "run": self.runner.get(turn["current"]),
        }

    # ---- Writing ----

    async def send(self, chat, line, workers, text, default_model, links=(), keep_page=True,
                   files=(), keep_files=True, skills=()):
        """Add a message and let the line answer. `chat` is None for a new chat."""
        new_sources = self._new_sources(links)
        new_files = self._chosen("file", files, FILES_PER_MESSAGE, "file")
        chosen_skills = self._chosen("skill", skills, SKILLS_PER_MESSAGE, "skill")
        what = "page" if new_sources else "file"
        several = len(new_sources) + len(new_files) > 1
        text = text or (f"Summarize these {what}s." if several else f"Summarize this {what}.")
        if chat:
            self._must_be_quiet(chat)
        await self.models.check({w["model"] or default_model for w in workers})
        if chat:
            chat = self.get(chat["id"])  # it may have changed while the models were checked
            if chat is None:
                raise ChatError("This chat was deleted.")
            self._must_be_quiet(chat)
        else:
            chat = self.store.add("chat", {"title": shorten(" ".join(text.split()), 60), "turns": []})
        history, cut = self.history(chat)
        sources = new_sources or (self._last_sources(chat) if keep_page else [])
        used_files = self._mark_sent(new_files) or (self._last_files(chat) if keep_files else [])
        used_skills = self._copy_skills(chosen_skills)
        turn_id = uuid.uuid4().hex[:12]
        run = self.runner.start(
            line, workers, text, default_model,
            chat_id=chat["id"], turn_id=turn_id, history=history, history_cut=cut, change=None,
            sources=sources, files=used_files, skills=used_skills,
        )
        chat["turns"].append(
            {"id": turn_id, "text": text, "versions": [run["id"]], "current": run["id"]}
        )
        return self._save(chat)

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
        return [{k: file[k] for k in ("id", "name", "type", "words")} for file in files]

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
            chat_id=chat["id"], turn_id=turn["id"], history=run["history"],
            history_cut=run["history_cut"],
            # A page that was read stays as it was. One that couldn't be opened is tried again.
            sources=[
                dict(source) if source["status"] == "done"
                else {**fresh_source(source["asked"]), "url": check_link(source["asked"])}
                for source in run.get("sources") or []
            ],
            files=run.get("files") or [], skills=run.get("skills") or [],
            change={"step": index, "worker": run["steps"][index]["worker"], "action": action},
        )
        turn["versions"].append(new["id"])
        turn["current"] = new["id"]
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
        turn = next((t for t in chat["turns"] if t["id"] == turn_id), None)
        if not turn or run_id not in turn["versions"]:
            raise ChatError("That version doesn't exist.")
        turn["current"] = run_id
        return self.store.put("chat", chat)

    def delete(self, chat):
        self._must_be_quiet(chat)
        for turn in chat["turns"]:
            for run_id in turn["versions"]:
                run = self.runner.get(run_id) or {}
                for source in run.get("sources") or []:
                    self.store.delete("page", source.get("page_id"))
                for file in [*(run.get("files") or []), *(run.get("skills") or [])]:
                    self.store.delete("file", file["id"])
                self.store.delete("run", run_id)
        self.store.delete("chat", chat["id"])

    def _save(self, chat):
        chat["updated"] = time.time()
        return self.store.put("chat", chat)

    def _must_be_quiet(self, chat):
        for turn in chat["turns"]:
            for run_id in turn["versions"]:
                run = self.runner.get(run_id)
                if run and run["status"] not in FINISHED:
                    raise ChatError("Wait for this reply to finish, or stop it first.")
