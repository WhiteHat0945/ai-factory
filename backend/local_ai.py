"""Talks to Ollama, the program that runs the AI model on this computer.

To use a different local AI program, replace this file: the rest of the app only
needs `status()`, `check()`, `context()`, `sees()` and `chat()`.
"""

import json

import httpx

from . import config
from .errors import AIError


ON_PHONE = config.DEVICE == "phone"
OFF = (
    "The AI on this phone isn't answering. Wait a moment, or close the app and open it again."
    if ON_PHONE else "Ollama isn't answering. Open the Ollama app, or run: ollama serve"
)


def full_name(model):
    """Ollama treats "gemma4" and "gemma4:latest" as the same model."""
    return model if ":" in model else f"{model}:latest"


def is_cloud(entry):
    """Ollama can also list models that run on its servers. They are left out, so
    that everything shown as local really stays on this computer."""
    tag = entry.get("name", "").rpartition(":")[2]
    return bool(
        entry.get("remote_host") or entry.get("remote_model")
        or tag == "cloud" or tag.endswith("-cloud")
    )


def answer_room(context):
    """The most tokens a step may write, so that a small model keeps room to read."""
    return min(config.MAX_OUTPUT_TOKENS, context * 2 // 5)


class LocalAI:
    def __init__(self, base_url=config.OLLAMA_URL):
        # trust_env=False: never send local AI traffic through a system proxy.
        self.http = httpx.AsyncClient(
            base_url=base_url, trust_env=False, timeout=httpx.Timeout(10, connect=3)
        )

        self.known = {}  # model -> what Ollama says about it, see about()

    async def close(self):
        await self.http.aclose()

    async def about(self, model):
        """{"context": how many tokens it can hold, "vision": whether it can look at pictures}.
        Each is None when Ollama doesn't say."""
        name = full_name(model)
        if name not in self.known:
            try:
                reply = await self.http.post("/api/show", json={"model": model})
                reply.raise_for_status()
                said = reply.json()
                info = said.get("model_info") or {}
                own = next((v for k, v in info.items() if k.endswith(".context_length")), None)
                skills = said.get("capabilities")
                self.known[name] = {
                    "context": max(512, int(own)) if own else None,
                    "vision": "vision" in skills if isinstance(skills, list) else None,
                }
            except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                return {"context": None, "vision": None}  # not known, so don't remember it
        return self.known[name]

    async def context(self, model):
        """How many tokens to give this model: the app's setting, or less if it can't hold that."""
        own = (await self.about(model))["context"]
        return min(config.CONTEXT_TOKENS, own) if own else config.CONTEXT_TOKENS

    async def sees(self, model):
        """Whether it can look at pictures, or None when Ollama doesn't say."""
        return (await self.about(model))["vision"]

    async def pull(self, model, quiet):
        """Download a model, and yield Ollama's own progress reports."""
        try:
            async with self.http.stream(
                "POST", "/api/pull", json={"model": model, "stream": True},
                timeout=httpx.Timeout(quiet, connect=5),
            ) as reply:
                if reply.status_code != 200:
                    raise AIError(self._explain_pull(self._error(await reply.aread()), model))
                async for line in reply.aiter_lines():
                    if line.strip():
                        event = json.loads(line)
                        if event.get("error"):
                            raise AIError(self._explain_pull(str(event["error"]), model))
                        yield event
        except httpx.ConnectError:
            raise AIError(OFF) from None
        except (httpx.HTTPError, json.JSONDecodeError, AttributeError):
            raise AIError(
                "The download broke off. Press Try again to go on from where it stopped."
            ) from None

    async def remove(self, model):
        """Delete an installed model from this computer."""
        try:
            reply = await self.http.request("DELETE", "/api/delete", json={"model": model})
        except httpx.HTTPError:
            raise AIError(OFF) from None
        if reply.status_code not in (200, 404):
            raise AIError(self._explain(reply.content, reply.status_code))
        self.known.pop(full_name(model), None)

    @staticmethod
    def _error(raw):
        try:
            return str(json.loads(raw)["error"])
        except (ValueError, KeyError, TypeError):
            return ""

    @staticmethod
    def _explain_pull(said, model):
        low = said.lower()
        if "file does not exist" in low or "not found" in low:
            return f"Ollama has no model called {model}. Check the name on ollama.com."
        if "no space left" in low or "not enough space" in low or "disk full" in low:
            return "The disk is full. Free some space, then press Try again."
        if "newer version" in low:
            if ON_PHONE:
                return f"{model} is too new for the Ollama inside this app. Pick another model."
            return f"{model} needs a newer version of Ollama. Update Ollama, then try again."
        if any(word in low for word in ("dial tcp", "no such host", "timeout", "connection", "eof", "tls")):
            return "Ollama couldn't reach its download server. Check the internet connection, then press Try again."
        return f"Ollama couldn't download {model}. It said: {said[:200] or 'nothing more'}"

    async def status(self):
        """Is Ollama running, and which local models does it have?"""
        try:
            reply = await self.http.get("/api/tags")
            reply.raise_for_status()
            found = reply.json()["models"] or []
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return {
                "running": False,
                "models": [],
                "error": OFF,
            }
        models = [
            {
                "name": m["name"], "size": m.get("size", 0),
                "parameters": (m.get("details") or {}).get("parameter_size") or "",
                "quantization": (m.get("details") or {}).get("quantization_level") or "",
            }
            for m in found if not is_cloud(m)
        ]
        for model in models:
            model["vision"] = await self.sees(model["name"])
        return {"running": True, "models": models, "error": None}

    async def check(self, wanted):
        """Raise a clear error if any of these models can't be used right now."""
        status = await self.status()
        if not status["running"]:
            raise AIError(status["error"])
        have = {full_name(m["name"]) for m in status["models"]}
        for model in wanted:
            if is_cloud({"name": model}):
                raise AIError(
                    f"{model} runs in Ollama's cloud, not on this {config.DEVICE}. Pick another model."
                )
            if full_name(model) not in have:
                raise AIError(
                    f"The model {model} isn't installed. Download it in Settings, under AI models"
                    + ("." if ON_PHONE else f", or run: ollama pull {model}")
                )

    async def chat(self, model, system, messages, temperature):
        """Yield (kind, value) pairs while the model works.

        `messages` is the conversation, oldest first: {"role": "user" or "assistant",
        "content": text, "images": [{"media", "data"}]}, where images are optional.

        kind is "thinking" (the model is reasoning privately), "text" (a piece of the
        answer) or "end" (the reason it stopped, normally "stop").
        """
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                *({"role": m["role"], "content": m["content"],
                   **({"images": [i["data"] for i in m["images"]]} if m.get("images") else {})}
                  for m in messages),
            ],
            "stream": True,
            "think": False,  # answers come sooner; models that must think use their least
            "options": {
                "temperature": temperature,
            },
        }
        context = await self.context(model)
        body["options"]["num_ctx"] = context
        body["options"]["num_predict"] = answer_room(context)
        # The first answer can be slow, because the model is loaded into memory first.
        slow = httpx.Timeout(900, connect=5)
        try:
            async with self.http.stream("POST", "/api/chat", json=body, timeout=slow) as reply:
                if reply.status_code != 200:
                    raw = await reply.aread()
                    raise AIError(self._explain(raw, reply.status_code))
                async for line in reply.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    if "error" in chunk:  # Ollama reports mid-answer problems this way
                        raise AIError(f"Ollama stopped: {chunk['error']}")
                    message = chunk.get("message") or {}
                    if message.get("content"):
                        yield "text", message["content"]
                    elif message.get("thinking"):
                        yield "thinking", None
                    if chunk.get("done"):
                        yield "end", chunk.get("done_reason") or "stop"
                        return
            raise AIError("Ollama stopped before the answer was finished.")
        except httpx.ConnectError:
            raise AIError(OFF) from None
        except httpx.ReadTimeout:
            raise AIError(
                "The model took more than 15 minutes to answer. Try a smaller model."
            ) from None
        except httpx.HTTPError:
            raise AIError("The connection to Ollama broke before the answer was finished.") from None
        except json.JSONDecodeError:
            raise AIError("Ollama sent an answer this app couldn't read.") from None

    @staticmethod
    def _explain(raw, code):
        try:
            return f"Ollama said: {json.loads(raw)['error']}"
        except (ValueError, KeyError, TypeError):
            return f"Ollama answered with error {code}."
