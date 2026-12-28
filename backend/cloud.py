"""Talks to outside AI companies: xAI (Grok), OpenAI, Gemini, Claude and Groq.

Each company is a small class that can list its models and write one answer. To add
another company, write a class like these and add it to COMPANIES at the bottom.
"""

import json
import re
from urllib.parse import quote

import anthropic
import httpx

from . import config
from .errors import AIError, RateLimited


def with_pictures(messages, words, picture):
    """The conversation in a company's own form. `words` and `picture` make its two kinds of
    pieces; a message without pictures stays plain text."""
    return [{"role": m["role"], "content": m["content"] if not m.get("images") else [
        *(picture(f"data:{i['media']};base64,{i['data']}", i) for i in m["images"]), words(m["content"]),
    ]} for m in messages]


class Company:
    id = name = url = keys_page = ""
    max_output = config.CLOUD_MAX_OUTPUT_TOKENS

    def __init__(self):
        self.url = config.COMPANY_URLS.get(self.id, self.url)
        self.refused = {}  # model -> optional settings it doesn't accept

    async def models(self, key):
        """Return [{"id", "name"}] for the models that can write text, and "vision" where the
        company says whether a model can look at pictures."""
        raise NotImplementedError

    def chat(self, key, model, system, messages, temperature):
        """Yield the same (kind, value) pairs as LocalAI.chat, for the same kind of messages."""
        raise NotImplementedError

    # ---- Turning failures into plain words ----

    def wrong_key(self):
        return AIError(f"{self.name} didn't accept your API key. Check it under AI models.")

    def problem(self, status, message, key, code="", wait=None):
        """Explain an error answer. The key is cut out, in case the company repeats it."""
        message = " ".join(str(message or "").replace(key, "[key]").split())[:300]
        if status == 401:
            return self.wrong_key()  # their own text can hold parts of the key
        if code in ("insufficient_quota", "billing_error") or status == 402:
            return AIError(f"Your {self.name} account has no credit left. Check its billing page.")
        if status == 429:
            return RateLimited(
                f"You've reached {self.name}'s usage limit. Wait a little, or pick another model.",
                wait,
            )
        if status >= 500:
            return AIError(f"{self.name} is having trouble right now. Try again later.")
        return AIError(f"{self.name} said: {message or f'error {status}'}")

    def broke_off(self):
        return AIError(f"{self.name}'s answer broke off before it was finished. Run the job again.")

    def declined(self):
        return AIError(f"{self.name} declined to answer this. Change the job or the instructions.")


class WebCompany(Company):
    """What all but Claude share: JSON requests and server-sent events."""

    def headers(self, key):
        return {"Authorization": f"Bearer {key}"}

    def explain(self, status, raw, key, headers=None):
        try:
            error = json.loads(raw)
            error = error[0] if isinstance(error, list) else error
            if isinstance(error["error"], str):  # xAI's form
                message, code = error["error"], str(error.get("code") or "")
            else:
                error = error["error"]
                message, code = error.get("message"), str(error.get("code") or "")
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            message, code = "", ""
        return self.problem(status, message, key, code, self.wait_time(raw, headers or {}))

    @staticmethod
    def wait_time(raw, headers):
        found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", headers.get("retry-after", ""))
        if not found:  # Gemini puts it in the answer instead
            text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
            found = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', text)
        return float(found.group(1)) if found else None

    def unreachable(self):
        return AIError(f"Couldn't reach {self.name}. Check this {config.DEVICE}'s internet connection.")

    async def get(self, key, path, **params):
        try:
            async with httpx.AsyncClient(timeout=15) as http:
                reply = await http.get(self.url + path, headers=self.headers(key), params=params)
        except httpx.HTTPError:
            raise self.unreachable() from None
        if reply.status_code != 200:
            raise self.explain(reply.status_code, reply.content, key, reply.headers)
        try:
            return reply.json()
        except ValueError:
            raise AIError(f"{self.name} sent an answer this app couldn't read.") from None

    async def stream(self, key, path, model, body, optional):
        """Send a request and yield each event's JSON.

        `optional` holds settings that some models refuse, such as the temperature. When
        one is refused, ask again without it and remember that for next time.
        """
        refused = self.refused.setdefault(model, set())
        started = False
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10)) as http:
                while True:
                    used = {name: v for name, v in optional.items() if name not in refused}
                    request = self.with_options(body, used)
                    async with http.stream(
                        "POST", self.url + path, headers=self.headers(key), json=request
                    ) as reply:
                        if reply.status_code != 200:
                            raw = await reply.aread()
                            text = raw.decode("utf-8", "replace")
                            blamed = {name for name in used if name in text}
                            if reply.status_code in (400, 422) and blamed:
                                refused |= blamed
                                continue
                            raise self.explain(reply.status_code, raw, key, reply.headers)
                        async for line in reply.aiter_lines():
                            if line.startswith("data:") and line[5:].strip() != "[DONE]":
                                started = True
                                yield json.loads(line[5:])
                        return
        except httpx.HTTPError as problem:
            if started:
                raise self.broke_off() from None
            if isinstance(problem, httpx.ReadTimeout):
                raise AIError(f"{self.name} took too long to answer. Try again.") from None
            raise self.unreachable() from None
        except ValueError:
            raise AIError(f"{self.name} sent an answer this app couldn't read.") from None

    def with_options(self, body, options):
        return {**body, **options}


class Groq(WebCompany):
    id = "groq"
    name = "Groq"
    keys_page = "https://console.groq.com/keys"
    url = "https://api.groq.com/openai/v1"
    # Kept low, because small Groq accounts only allow a few thousand tokens a minute.
    max_output = min(4096, config.CLOUD_MAX_OUTPUT_TOKENS)
    other_kinds = re.compile(r"whisper|orpheus|tts|guard")

    async def models(self, key):
        found = (await self.get(key, "/models")).get("data") or []
        return [
            {"id": m["id"], "name": m["id"]}
            for m in found
            if m.get("active", True) and not self.other_kinds.search(m["id"])
        ]

    async def chat(self, key, model, system, messages, temperature):
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                *with_pictures(messages, lambda text: {"type": "text", "text": text}, lambda url, _: {
                    "type": "image_url", "image_url": {"url": url}}),
            ],
            "max_completion_tokens": self.max_output,
            "stream": True,
        }
        optional = {"temperature": temperature}
        if "gpt-oss" not in model:
            optional["reasoning_format"] = "parsed"  # keeps private reasoning out of the answer
        ended = None
        async for event in self.stream(key, "/chat/completions", model, body, optional):
            if event.get("error"):
                raise self.explain(200, json.dumps(event), key)
            for choice in event.get("choices") or []:
                delta = choice.get("delta") or {}
                if delta.get("content"):
                    yield "text", delta["content"]
                elif delta.get("reasoning"):
                    yield "thinking", None
                ended = choice.get("finish_reason") or ended
        if not ended:
            raise self.broke_off()
        if ended == "content_filter":
            raise self.declined()
        yield "end", ended


class OpenAI(WebCompany):
    id = "openai"
    name = "OpenAI"
    keys_page = "https://platform.openai.com/api-keys"
    url = "https://api.openai.com/v1"
    writes = re.compile(r"^(gpt-|chatgpt-|o\d|ft:)")
    other_kinds = re.compile(r"audio|realtime|transcribe|translate|tts|image|search|instruct|live")

    async def models(self, key):
        found = (await self.get(key, "/models")).get("data") or []
        found.sort(key=lambda m: m.get("created") or 0, reverse=True)
        return [
            {"id": m["id"], "name": m["id"]}
            for m in found
            if self.writes.search(m["id"]) and not self.other_kinds.search(m["id"])
        ]

    def request(self, model, system, messages):
        return {
            "model": model,
            "instructions": system,
            "input": with_pictures(messages, lambda text: {"type": "input_text", "text": text}, lambda url, _: {
                "type": "input_image", "image_url": url}),
            "max_output_tokens": self.max_output,
            "stream": True,
            "store": False,  # ask the company not to keep this answer for later requests
        }

    async def chat(self, key, model, system, messages, temperature):
        body = self.request(model, system, messages)
        async for event in self.stream(
            key, "/responses", model, body, {"temperature": temperature}
        ):
            kind = event.get("type", "")
            if kind == "response.output_text.delta":
                yield "text", event["delta"]
            elif kind.startswith("response.reasoning"):
                yield "thinking", None
            elif kind.startswith("response.refusal"):
                raise self.declined()
            elif kind == "response.completed":
                yield "end", "stop"
                return
            elif kind == "response.incomplete":
                reason = (event["response"].get("incomplete_details") or {}).get("reason")
                if reason == "content_filter":
                    raise self.declined()
                yield "end", "length"
                return
            elif kind in ("error", "response.failed"):
                error = event.get("error") or (event.get("response") or {}).get("error") or event
                code = str(error.get("code") or "")
                status = 429 if code == "rate_limit_exceeded" else 200
                raise self.problem(status, error.get("message"), key, code)
        raise self.broke_off()


class Grok(OpenAI):
    """xAI's Grok. Its API follows OpenAI's, see docs.x.ai. Not to be mixed up with Groq."""

    id = "grok"
    name = "Grok"
    keys_page = "https://console.x.ai/team/default/api-keys"
    url = "https://api.grok.com/v1"

    def explain(self, status, raw, key, headers=None):
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        if status == 400 and "api key" in text.lower():  # a wrong key is sent as a 400
            return self.wrong_key()
        return super().explain(status, raw, key, headers)

    async def models(self, key):
        found = (await self.get(key, "/language-models")).get("models") or []
        return [
            {"id": m["id"], "name": m["id"], "vision": "image" in (m.get("input_modalities") or [])}
            for m in found
            if "text" in (m.get("output_modalities") or ["text"])
        ]

    def request(self, model, system, messages):
        body = super().request(model, system, messages)
        # xAI's own examples give the instructions as the first message.
        body["input"] = [{"role": "system", "content": body.pop("instructions")}, *body["input"]]
        return body


class Gemini(WebCompany):
    id = "gemini"
    name = "Gemini"
    keys_page = "https://aistudio.google.com/apikey"
    url = "https://generativelanguage.googleapis.com/v1beta"
    other_kinds = re.compile(r"embedding|image|tts|audio|live|robotics|computer-use")

    def headers(self, key):
        return {"x-goog-api-key": key}

    def explain(self, status, raw, key, headers=None):
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        if "API_KEY_INVALID" in text or "API key not valid" in text:  # sent as a 400
            return self.wrong_key()
        return super().explain(status, raw, key, headers)

    async def models(self, key):
        found = (await self.get(key, "/models", pageSize=1000)).get("models") or []
        return [
            {"id": m["name"].removeprefix("models/"), "name": m.get("displayName") or m["name"]}
            for m in found
            if "generateContent" in (m.get("supportedGenerationMethods") or [])
            and not self.other_kinds.search(m["name"])
        ]

    def with_options(self, body, options):
        return {**body, "generationConfig": {**body["generationConfig"], **options}}

    async def chat(self, key, model, system, messages, temperature):
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [*({"inlineData": {"mimeType": i["media"], "data": i["data"]}}
                            for i in m.get("images") or []), {"text": m["content"]}],
            } for m in messages],
            "generationConfig": {"maxOutputTokens": self.max_output},
        }
        path = f"/models/{quote(model, safe='')}:streamGenerateContent?alt=sse"
        ended = None
        async for event in self.stream(key, path, model, body, {"temperature": temperature}):
            if event.get("error"):
                status = event["error"].get("code")
                raise self.explain(status if isinstance(status, int) else 200, json.dumps(event), key)
            if (event.get("promptFeedback") or {}).get("blockReason"):
                raise self.declined()
            for candidate in event.get("candidates") or []:
                for part in (candidate.get("content") or {}).get("parts") or []:
                    if part.get("thought"):
                        yield "thinking", None
                    elif part.get("text"):
                        yield "text", part["text"]
                ended = candidate.get("finishReason") or ended
        if not ended:
            raise self.broke_off()
        if ended == "STOP":
            yield "end", "stop"
        elif ended in ("MAX_TOKENS", "CONTINUATION"):
            yield "end", "length"
        elif ended in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "ESCALATION"):
            raise self.declined()
        else:
            raise AIError(f"Gemini stopped early and gave this reason: {ended}")


class Claude(Company):
    """Uses Anthropic's own Python package."""

    id = "claude"
    name = "Claude"
    keys_page = "https://platform.claude.com/keys/api-keys"
    url = "https://api.anthropic.com"

    def client(self, key, timeout):
        # Retries are off, because models.py waits and retries for every company alike.
        return anthropic.AsyncAnthropic(
            api_key=key, base_url=self.url, max_retries=0,
            timeout=anthropic.Timeout(timeout, connect=10),
        )

    def explain(self, problem, key, started=False):
        if isinstance(problem, anthropic.APIStatusError):
            kind = problem.type or ""
            # An error in the middle of an answer has no error status, only its type.
            status = {
                "authentication_error": 401, "rate_limit_error": 429,
                "overloaded_error": 529, "api_error": 500,
            }.get(kind, problem.status_code or 200)
            wait = WebCompany.wait_time("", problem.response.headers)
            body = problem.body if isinstance(problem.body, dict) else {}
            message = (body.get("error") or {}).get("message") or ""
            return self.problem(status, message, key, kind, wait)
        if started:
            return self.broke_off()
        if isinstance(problem, anthropic.APITimeoutError):
            return AIError("Claude took too long to answer. Try again.")
        return AIError(f"Couldn't reach Claude. Check this {config.DEVICE}'s internet connection.")

    async def models(self, key):
        try:
            async with self.client(key, 15) as client:
                return [{"id": m.id, "name": m.display_name} async for m in client.models.list(limit=1000)]
        except anthropic.APIError as problem:
            raise self.explain(problem, key) from None

    async def chat(self, key, model, system, messages, temperature):
        # `temperature` isn't sent: Claude's API no longer accepts it.
        started, reason = False, None
        try:
            async with self.client(key, 600) as client:
                async with client.messages.stream(
                    model=model, max_tokens=self.max_output, system=system,
                    messages=with_pictures(
                        messages, lambda text: {"type": "text", "text": text}, lambda _, picture: {
                            "type": "image", "source": {
                                "type": "base64", "media_type": picture["media"], "data": picture["data"]}}),
                ) as stream:
                    async for event in stream:
                        started = True
                        if event.type == "content_block_start" and event.content_block.type == "thinking":
                            yield "thinking", None
                        elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                            yield "text", event.delta.text
                        elif event.type == "message_delta":
                            reason = event.delta.stop_reason or reason
        except anthropic.APIError as problem:
            raise self.explain(problem, key, started) from None
        except (anthropic.AnthropicError, ValueError):
            raise AIError("Claude sent an answer this app couldn't read.") from None
        except Exception:
            # A connection that drops mid-answer surfaces as an error of the package's
            # own web library, so it can't be named here.
            if started:
                raise self.broke_off() from None
            raise
        if reason is None:
            raise self.broke_off()
        if reason == "refusal":
            raise self.declined()
        yield "end", "length" if reason in ("max_tokens", "model_context_window_exceeded") else "stop"


COMPANIES = [Grok, OpenAI, Gemini, Claude, Groq]
