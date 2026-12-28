"""Decides who answers for a model name.

A plain name like "qwen3.5:4b" is a local model in Ollama. A name with "::" belongs to an
outside company: "groq::llama-3.3-70b-versatile". The app never swaps one for another.
"""

import asyncio
import time
from contextlib import aclosing

from .cloud import COMPANIES
from .errors import AIError, RateLimited

REMEMBER_LISTS_FOR = 600  # seconds
LONGEST_WAIT = 60  # seconds
TRIES = 3


def split(model):
    """"groq::llama" -> ("groq", "llama"); "qwen3.5:4b" -> (None, "qwen3.5:4b")."""
    company, found, name = model.partition("::")
    return (company, name) if found else (None, model)


class Models:
    def __init__(self, local, keys):
        self.local = local
        self.keys = keys
        self.companies = {company.id: company() for company in COMPANIES}
        self.lists = {}  # company id -> (time, models)

    # ---- Keys and lists of models ----

    async def companies_status(self, refresh=False):
        """What the page may know: which companies have a key, never the key itself."""
        return await asyncio.gather(
            *(self._company_status(c, refresh) for c in self.companies.values())
        )

    async def _company_status(self, company, refresh):
        key = self.keys.get(company.id)
        status = {
            "id": company.id, "name": company.name, "keys_page": company.keys_page,
            "key_set": bool(key), "models": [], "error": None,
        }
        if key:
            try:
                status["models"] = await self._list(company, key, refresh)
            except AIError as problem:
                status["error"] = str(problem)
        return status

    async def _list(self, company, key, refresh=False):
        when, models = self.lists.get(company.id, (0, None))
        if models is None or refresh or time.monotonic() - when > REMEMBER_LISTS_FOR:
            models = [
                {**m, "id": f"{company.id}::{m['id']}"}
                for m in await company.models(key)
            ]
            self.lists[company.id] = (time.monotonic(), models)
        return models

    async def set_key(self, company_id, key):
        """Try the key by listing models, which is free, then keep it."""
        company = self.companies[company_id]
        await self._list(company, key, refresh=True)
        self.keys.set(company_id, key)

    def remove_key(self, company_id):
        self.keys.remove(company_id)
        self.lists.pop(company_id, None)

    # ---- Answering ----

    async def check(self, wanted):
        """Raise a clear error if any of these models can't be used right now."""
        local = set()
        for model in wanted:
            company_id, name = split(model)
            if company_id is None:
                local.add(name)
            else:
                self._company_and_key(company_id)
        if local:
            await self.local.check(local)

    async def check_choice(self, model):
        """Raise a clear error unless this model can be used now. Asked before it is chosen."""
        company_id, name = split(model)
        if company_id is None:
            return await self.local.check({name})
        company, key = self._company_and_key(company_id)
        if model not in [m["id"] for m in await self._list(company, key)]:
            raise AIError(f"{company.name} doesn't offer {name} with your key. Pick another model.")

    def _company_and_key(self, company_id):
        company = self.companies.get(company_id)
        if company is None:
            raise AIError(f"This app doesn't know the AI company {company_id}. Pick another model.")
        key = self.keys.get(company_id)
        if not key:
            raise AIError(f"{company.name} needs an API key. Add yours under AI models.")
        return company, key

    async def context(self, model):
        """How many tokens a local model can hold, or None for an outside company's model."""
        company_id, name = split(model)
        return await self.local.context(name) if company_id is None else None

    async def sees(self, model):
        """Whether a model can look at pictures. None when nobody says so beforehand."""
        company_id, name = split(model)
        if company_id is None:
            return await self.local.sees(name)
        _, models = self.lists.get(company_id, (0, None))
        return next((m.get("vision") for m in models or [] if m["id"] == model), None)

    async def chat(self, model, system, messages, temperature):
        company_id, name = split(model)
        if company_id is None:
            # Closed at once when the reader stops early, so that Ollama stops too.
            async with aclosing(self.local.chat(name, system, messages, temperature)) as pieces:
                async for piece in pieces:
                    yield piece
            return

        company, key = self._company_and_key(company_id)
        for attempt in range(1, TRIES + 1):
            started = False
            try:
                async for kind, value in company.chat(key, name, system, messages, temperature):
                    started = started or kind == "text"
                    yield kind, value
                return
            except RateLimited as limit:
                # Only wait when the company says how long, and nothing was written yet.
                if started or limit.wait is None or limit.wait > LONGEST_WAIT or attempt == TRIES:
                    raise
                seconds = max(1, round(limit.wait + 0.5))
            yield "waiting", {"company": company.name, "seconds": seconds}
            await asyncio.sleep(seconds)
