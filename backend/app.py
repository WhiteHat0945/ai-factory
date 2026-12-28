"""The web server: the JSON API under /api, and the page itself."""

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config, readers, starter
from .chats import ChatError, Chats
from .downloads import Downloads
from .errors import AIError
from .files import (
    SKILL_BYTES, Attachments, FileError, Skills, download_headers, read_attachment, read_body,
    split_name, to_text,
)
from .keys import Keys
from .links import LinkReader
from .local_ai import LocalAI
from .models import Models, split
from .phone import PhoneError, Phones
from .runner import FINISHED, Runner
from .schemas import (
    EditIn, KeyIn, LineIn, MessageIn, ModelIn, RedoIn, RunIn, SettingsIn, SkillIn, TitleIn, VersionIn,
    WorkerIn,
)
from .store import Store


@asynccontextmanager
async def lifespan(app):
    app.state.store = Store()
    app.state.ai = LocalAI()
    app.state.models = Models(app.state.ai, Keys())
    app.state.links = getattr(app.state, "links", None) or LinkReader()
    app.state.runner = Runner(app.state.store, app.state.models, app.state.links)
    app.state.chats = Chats(app.state.store, app.state.runner, app.state.models)
    app.state.skills = Skills(app.state.store)
    app.state.files = Attachments(app.state.store)
    app.state.downloads = Downloads(app.state.store, app.state.ai)
    app.state.phones = Phones(app, app.state.store)
    await app.state.phones.open_if_wanted()
    yield
    await app.state.phones.close()
    await app.state.downloads.close()
    await app.state.chats.close()
    await app.state.runner.close()
    await app.state.ai.close()


app = FastAPI(title="Agentic AI 102", lifespan=lifespan)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Stop other websites open in the same browser from using this API."""
    origin = request.headers.get("origin")
    if request.url.path.startswith("/api") and origin:
        if urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Requests from other sites aren't allowed."}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-cache"
    return response


NAME_LETTERS = 40
MOST_BYTES = 2_000_000  # in one request, whatever it is for
MOST_FILE_BYTES = readers.BIGGEST + 100_000  # and when it is a file for a chat


class Limits:
    """Refuse unknown host names and oversized requests. A paired phone was already let in by
    backend/phone.py, and it reaches this computer by its address on the home network."""

    def __init__(self, app):
        self.app = app
        self.known_hosts = TrustedHostMiddleware(app, allowed_hosts=config.ALLOWED_HOSTS)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"0")
        most = MOST_FILE_BYTES if scope["path"] == "/api/files" else MOST_BYTES
        if not length.isdigit() or int(length) > most:
            return await JSONResponse({"detail": "That is too big to send."}, 413)(scope, receive, send)
        read = 0

        async def counted():
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > most:
                raise HTTPException(413, "That is too big to send.")
            return message

        inner = self.app if scope.get("phone") else self.known_hosts
        await inner(scope, counted, send)


app.add_middleware(Limits)


@app.exception_handler(RequestValidationError)
async def bad_input(_request, problem):
    """Turn a list of technical errors into one sentence."""
    first = problem.errors()[0]
    field = str(first["loc"][-1]).replace("_", " ")
    return JSONResponse({"detail": f"Check the {field}: {first['msg']}."}, 422)


@app.exception_handler(ChatError)
async def not_now(_request, problem):
    return JSONResponse({"detail": str(problem)}, 409)


@app.exception_handler(FileError)
async def bad_file(_request, problem):
    return JSONResponse({"detail": str(problem)}, problem.status)


@app.exception_handler(PhoneError)
async def phone_problem(_request, problem):
    return JSONResponse({"detail": str(problem)}, 409)


@app.exception_handler(AIError)
async def ai_problem(_request, problem):
    return JSONResponse({"detail": str(problem)}, 503)


def find(kind, item_id):
    item = app.state.store.get(kind, item_id)
    if item is None:
        raise HTTPException(404, f"That {kind} doesn't exist any more.")
    return item


# ---- AI models, keys and settings ----

@app.get("/api/status")
async def status():
    ai = await app.state.ai.status()
    return {**ai, "default_model": chosen_model()}


def show_settings():
    saved = app.state.store.get("settings", "main")
    return {"default_model": saved["default_model"], "name": saved.get("name", ""),
            "welcomed": saved.get("welcomed", False), "last_models": saved.get("last_models", {})}


@app.get("/api/settings")
async def get_settings():
    return show_settings()


@app.put("/api/settings")
async def save_settings(body: SettingsIn):
    """Change some of the settings. A model that can't be used now is refused."""
    changes = body.model_dump(exclude_none=True)
    if "name" in changes:
        shown = "".join(c if c.isprintable() else " " for c in changes["name"])
        changes["name"] = " ".join(shown.split())[:NAME_LETTERS].strip()
    model = changes.get("default_model")
    if model:
        await app.state.models.check_choice(model)
    saved = app.state.store.get("settings", "main")  # read after the wait, so nothing gets lost
    if model:  # and remember it as the last one used from there
        changes["last_models"] = {**saved.get("last_models", {}), split(model)[0] or "local": model}
    app.state.store.put("settings", {**saved, **changes})
    return show_settings()


def find_company(company_id):
    if company_id not in app.state.models.companies:
        raise HTTPException(404, "This app doesn't know that AI company.")


@app.get("/api/companies")
async def list_companies(refresh: bool = False):
    """Outside AI companies, whether a key is set, and their models. Never the key."""
    return await app.state.models.companies_status(refresh)


@app.put("/api/companies/{company_id}/key", status_code=204)
async def save_key(company_id: str, body: KeyIn):
    find_company(company_id)
    key = body.key.get_secret_value().strip()
    if not 8 <= len(key) <= 500 or not all("!" <= letter <= "~" for letter in key):
        raise HTTPException(422, "That doesn't look like an API key. Copy it again, without spaces.")
    try:
        await app.state.models.set_key(company_id, key)
    except AIError as problem:
        raise HTTPException(400, f"The key wasn't saved. {problem}") from None


@app.delete("/api/companies/{company_id}/key", status_code=204)
async def remove_key(company_id: str):
    find_company(company_id)
    app.state.models.remove_key(company_id)


# ---- Local models ----

@app.get("/api/models/downloads")
async def list_downloads():
    return app.state.downloads.list()


@app.post("/api/models/downloads", status_code=202)
async def start_download(body: ModelIn):
    """Download a model with Ollama, or go on with one that broke off."""
    return await app.state.downloads.start(body.model)


@app.delete("/api/models/downloads/{download_id}", status_code=204)
async def stop_download(download_id: str):
    """Stop a download that is running, or take an old one off the list."""
    await app.state.downloads.stop(find("download", download_id))


@app.post("/api/models/remove", status_code=204)
async def remove_model(body: ModelIn):
    """Delete an installed model from this computer."""
    status = await app.state.ai.status()
    if not status["running"]:
        raise AIError(status["error"])
    # Only a name that Ollama itself listed is ever passed on.
    if body.model not in [m["name"] for m in status["models"]]:
        raise HTTPException(404, "That model isn't installed.")
    await app.state.ai.remove(body.model)


# ---- Skills and attached files ----

@app.get("/api/skills")
async def list_skills():
    return app.state.skills.list()


@app.post("/api/skills", status_code=201)
async def upload_skill(request: Request, filename: str):
    """The body is the file itself, a .txt or .md file."""
    name, kind = split_name(filename)
    text = to_text(await read_body(request, SKILL_BYTES))
    return app.state.skills.add(name, kind, text)


@app.get("/api/skills/{skill_id}")
async def get_skill(skill_id: str):
    return find("skill", skill_id)


@app.put("/api/skills/{skill_id}")
async def save_skill(skill_id: str, body: SkillIn):
    return app.state.skills.save(find("skill", skill_id), body.name, body.text)


@app.delete("/api/skills/{skill_id}", status_code=204)
async def delete_skill(skill_id: str):
    find("skill", skill_id)
    app.state.store.delete("skill", skill_id)


@app.get("/api/skills/{skill_id}/file")
async def download_skill(skill_id: str):
    skill = find("skill", skill_id)
    return Response(skill["text"], headers=download_headers(skill["name"], skill["type"]))


@app.post("/api/files", status_code=201)
async def attach_file(request: Request, filename: str):
    """A file for the next chat message. The body is the file itself."""
    raw = await read_body(request, readers.BIGGEST)
    return app.state.files.add(await read_attachment(filename, raw))


@app.get("/api/files/{file_id}/picture")
async def show_picture(file_id: str):
    picture = find("picture", file_id)
    return Response(base64.b64decode(picture["data"]), media_type=picture["media"], headers={
        "Cache-Control": "private, max-age=86400", "Content-Security-Policy": "default-src 'none'; sandbox"})


@app.delete("/api/files/{file_id}", status_code=204)
async def detach_file(file_id: str):
    app.state.files.remove(find("file", file_id))


# ---- Phone access ----

def on_this_computer(request):
    """Only the computer itself lets phones in, never the network."""
    if config.DEVICE == "phone":
        raise HTTPException(404, "This factory runs on the phone itself.")
    if request.scope.get("phone") or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "Do this on the computer that runs the factory.")


@app.get("/api/phone")
async def phone_status(request: Request):
    if config.DEVICE == "phone":
        return {"here": False, "alone": True}  # nothing to connect: this is the phone
    if request.scope.get("phone"):
        return {"here": False, "paired": True}
    on_this_computer(request)
    return {"here": True, **app.state.phones.status()}


@app.put("/api/phone/on")
async def phone_on(request: Request):
    on_this_computer(request)
    await app.state.phones.turn_on()
    return {"here": True, **app.state.phones.status()}


@app.put("/api/phone/off")
async def phone_off(request: Request):
    on_this_computer(request)
    await app.state.phones.turn_off()
    return {"here": True, **app.state.phones.status()}


@app.post("/api/phone/code")
async def phone_code(request: Request):
    on_this_computer(request)
    return app.state.phones.new_code()


@app.delete("/api/phone/phones/{device_id}", status_code=204)
async def remove_phone(request: Request, device_id: str):
    on_this_computer(request)
    app.state.phones.remove(device_id)


# ---- Workers ----

@app.get("/api/workers")
async def list_workers():
    return app.state.store.all("worker")


@app.post("/api/workers", status_code=201)
async def add_worker(body: WorkerIn):
    return app.state.store.add("worker", body.model_dump())


@app.put("/api/workers/{worker_id}")
async def save_worker(worker_id: str, body: WorkerIn):
    find("worker", worker_id)
    return app.state.store.put("worker", {"id": worker_id, **body.model_dump()})


@app.delete("/api/workers/{worker_id}", status_code=204)
async def delete_worker(worker_id: str):
    worker = find("worker", worker_id)
    used = [l["name"] for l in app.state.store.all("line") if worker_id in l["worker_ids"]]
    if used:
        raise HTTPException(
            409, f"{worker['name']} still works on: {', '.join(used)}. Take it off the line first."
        )
    app.state.store.delete("worker", worker_id)


# ---- Lines ----

def check_line(body):
    for worker_id in body.worker_ids:
        find("worker", worker_id)


@app.get("/api/lines")
async def list_lines():
    return app.state.store.all("line")


@app.post("/api/lines", status_code=201)
async def add_line(body: LineIn):
    check_line(body)
    return app.state.store.add("line", body.model_dump())


@app.put("/api/lines/{line_id}")
async def save_line(line_id: str, body: LineIn):
    find("line", line_id)
    check_line(body)
    return app.state.store.put("line", {"id": line_id, **body.model_dump()})


@app.delete("/api/lines/{line_id}", status_code=204)
async def delete_line(line_id: str):
    find("line", line_id)
    app.state.store.delete("line", line_id)


@app.get("/api/starters")
async def list_starters():
    """The built-in lines this factory doesn't have yet."""
    return {"missing": [name for name, _ in starter.missing_lines(app.state.store)]}


@app.post("/api/starters", status_code=201)
async def add_starters():
    """Add them. Existing workers, lines and jobs are never changed."""
    return starter.add_missing(app.state.store)


# ---- Chats ----

def chosen_model():
    return app.state.store.get("settings", "main")["default_model"]


def line_with_workers(line_id):
    default_model = chosen_model()
    if not line_id:
        return None, [], default_model  # the assistant
    line = find("line", line_id)
    return line, [find("worker", w) for w in line["worker_ids"]], default_model


def need_words(body):
    if not body.text and not body.files and not any(link.strip() for link in body.links):
        raise HTTPException(422, "Write a message or add a link or file.")


@app.get("/api/chats")
async def list_chats():
    return app.state.chats.list()


@app.get("/api/search")
async def search_chats(q: str = Query(max_length=200)):
    """Chats that hold these words, with the place that fits best."""
    return app.state.chats.search(q)


@app.post("/api/chats", status_code=201)
async def new_chat(body: MessageIn):
    line, workers, model = line_with_workers(body.line_id)
    chats = app.state.chats
    need_words(body)
    return chats.show(await chats.send(
        None, line, workers, body.text, model, body.links, files=body.files, skills=body.skills))


@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: str):
    return app.state.chats.show(find("chat", chat_id))


@app.post("/api/chats/{chat_id}/messages", status_code=201)
async def send_message(chat_id: str, body: MessageIn):
    chat = find("chat", chat_id)
    line, workers, model = line_with_workers(body.line_id)
    chats = app.state.chats
    need_words(body)
    return chats.show(await chats.send(
        chat, line, workers, body.text, model, body.links, body.keep_page,
        body.files, body.keep_files, body.skills,
    ))


@app.put("/api/chats/{chat_id}/title")
async def rename_chat(chat_id: str, body: TitleIn):
    chats = app.state.chats
    return chats.show(chats.rename(find("chat", chat_id), body.title))


@app.put("/api/chats/{chat_id}/turns/{turn_id}/text", status_code=201)
async def edit_message(chat_id: str, turn_id: str, body: EditIn):
    """Send an earlier message again in other words. The old one is kept as a version."""
    chats = app.state.chats
    return chats.show(await chats.edit(find("chat", chat_id), turn_id, body.text, body.links, chosen_model()))


@app.post("/api/chats/{chat_id}/turns/{turn_id}/again", status_code=201)
async def answer_again(chat_id: str, turn_id: str):
    """Another reply to the same message. The old one is kept as a version."""
    chats = app.state.chats
    return chats.show(await chats.regenerate(find("chat", chat_id), turn_id, chosen_model()))


@app.post("/api/runs/{run_id}/steps/{index}/redo", status_code=201)
async def redo_step(run_id: str, index: int, body: RedoIn):
    """Correct one step of a chat reply. Only that step and the later ones run."""
    chats = app.state.chats
    return chats.show(await chats.redo(find_run(run_id), index, body.action, body.text))


@app.put("/api/chats/{chat_id}/turns/{turn_id}/version")
async def choose_version(chat_id: str, turn_id: str, body: VersionIn):
    chats = app.state.chats
    return chats.show(chats.choose(find("chat", chat_id), turn_id, body.run_id))


@app.delete("/api/chats/{chat_id}", status_code=204)
async def delete_chat(chat_id: str):
    app.state.chats.delete(find("chat", chat_id))


# ---- Runs ----

def find_run(run_id):
    run = app.state.runner.get(run_id)
    if run is None:
        raise HTTPException(404, "That job doesn't exist any more.")
    return run


@app.get("/api/runs")
async def list_runs():
    # Replies in a chat are runs too, but they belong to their chat.
    runs = app.state.store.all("run", newest_first=True)
    runs = [r for r in runs if not r.get("chat_id")][:100]
    runs = [app.state.runner.live.get(r["id"], r) for r in runs]
    return [
        {
            "id": r["id"],
            "line_name": r["line_name"],
            "job": r["job"][:200],
            "status": r["status"],
            "created": r["created"],
        }
        for r in runs
    ]


@app.post("/api/runs", status_code=202)
async def start_run(body: RunIn):
    line, workers, default_model = line_with_workers(body.line_id)
    await app.state.models.check({w["model"] or default_model for w in workers})
    return app.state.runner.start(line, workers, body.job, default_model)


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    return find_run(run_id)


@app.post("/api/runs/{run_id}/cancel")
async def cancel_run(run_id: str):
    find_run(run_id)
    await app.state.runner.cancel(run_id)
    return find_run(run_id)


@app.delete("/api/runs/{run_id}", status_code=204)
async def delete_run(run_id: str):
    run = find_run(run_id)
    if run.get("chat_id"):
        raise HTTPException(409, "This is part of a chat. Delete the chat instead.")
    if run["status"] not in FINISHED:
        raise HTTPException(409, "Stop this job before deleting it.")
    app.state.store.delete("run", run_id)


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str):
    """Live updates as server-sent events, which the page reads with EventSource."""
    find_run(run_id)

    async def stream():
        events = app.state.runner.events(run_id)
        waiting = None
        try:
            while True:
                waiting = waiting or asyncio.ensure_future(anext(events))
                done, _ = await asyncio.wait({waiting}, timeout=15)
                if not done:
                    yield ": still here\n\n"  # keeps the connection open while it's quiet
                    continue
                try:
                    name, data = waiting.result()
                except StopAsyncIteration:
                    return
                waiting = None
                yield f"event: {name}\ndata: {json.dumps(data)}\n\n"
        finally:
            if waiting and not waiting.done():
                waiting.cancel()
                await asyncio.gather(waiting, return_exceptions=True)
            await events.aclose()

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
async def no_such_route(path: str):
    raise HTTPException(404, "There is nothing at this API address.")


app.mount("/", StaticFiles(directory=config.FRONTEND, html=True))
