"""Downloads models with Ollama's own pull API. No command is ever run for this.

A download goes on when the page is closed. If it breaks off, Ollama keeps the parts that
arrived, so starting it again goes on from there.
"""

import asyncio
import os
import re
import shutil
import sys
import time
from pathlib import Path

from . import config
from .errors import AIError
from .local_ai import full_name, is_cloud

# name or person/name, and an optional :tag. The same letters Ollama itself allows, but
# without another server's address in front.
NAME = re.compile(
    r"(?:[A-Za-z0-9_][A-Za-z0-9_-]{0,79}/)?[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}"
    r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,79})?"
)
PAGE = re.compile(r"(?:https?://)?(?:www\.)?ollama\.com/(?:library/)?(.+?)/?$", re.IGNORECASE)
KEEP_FREE = 1_000_000_000  # bytes to leave on the disk
QUIET = 120  # seconds without news before a download counts as broken off


def model_name(typed):
    """Check a name before Ollama ever sees it. An address on ollama.com works too."""
    typed = typed.strip()
    page = PAGE.fullmatch(typed)
    name = page[1] if page else typed
    if not NAME.fullmatch(name):
        raise AIError("That isn't a model name. It should look like qwen3.5:4b, as shown on ollama.com.")
    if is_cloud({"name": name}):
        raise AIError(f"{name} runs in Ollama's cloud, not on this {config.DEVICE}, so it can't be downloaded.")
    return name


def models_folder():
    """Where Ollama keeps its models on this computer, or the nearest folder that exists."""
    if os.environ.get("OLLAMA_MODELS"):
        folder = Path(os.environ["OLLAMA_MODELS"])
    elif sys.platform.startswith("linux") and Path("/usr/share/ollama/.ollama/models").exists():
        folder = Path("/usr/share/ollama/.ollama/models")
    else:
        folder = Path.home() / ".ollama" / "models"
    while not folder.exists():
        folder = folder.parent
    return folder


def free_space():
    try:
        return shutil.disk_usage(models_folder()).free
    except OSError:
        return None


def gigabytes(size):
    return f"{size / 1e9:.1f} GB"


class Downloads:
    def __init__(self, store, ai, free_space=free_space):
        self.store = store
        self.ai = ai
        self.free_space = free_space
        self.tasks = {}
        self.live = {}
        for item in store.all("download"):
            if item["status"] in ("waiting", "downloading", "checking"):
                self._end(item, "failed", "The app was closed before this download finished. "
                                          "Press Try again to go on from where it stopped.")

    def list(self):
        return [self.live.get(d["id"], d) for d in self.store.all("download")]

    async def start(self, typed):
        name = full_name(model_name(typed))
        status = await self.ai.status()
        if not status["running"]:
            raise AIError(status["error"])
        for item in self.list():
            if item["model"] == name:
                if item["id"] in self.tasks:
                    return item
                self.store.delete("download", item["id"])
        item = self.store.add("download", {
            "model": name, "status": "waiting", "done": 0, "total": 0, "error": None,
            "started": time.time(),
        })
        self.live[item["id"]] = item
        self.tasks[item["id"]] = asyncio.create_task(self._work(item))
        return item

    async def stop(self, item):
        """Stop a download, or take a finished or failed one off the list."""
        task = self.tasks.get(item["id"])
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        else:
            self.store.delete("download", item["id"])

    async def close(self):
        for task in list(self.tasks.values()):
            task.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    async def _work(self, item):
        layers = {}  # digest -> (done, total), because a model comes in several parts
        news = self.ai.pull(item["model"], QUIET)
        try:
            async for event in news:
                if event.get("digest") and event.get("total"):
                    layers[event["digest"]] = (event.get("completed") or 0, event["total"])
                    item["status"] = "downloading"
                    item["done"] = sum(done for done, _ in layers.values())
                    item["total"] = sum(total for _, total in layers.values())
                    self._check_space(item)
                elif event.get("status") == "success":
                    self._end(item, "done", None)
                    return
                elif layers:
                    item["status"] = "checking"
            raise AIError("The download broke off. Press Try again to go on from where it stopped.")
        except asyncio.CancelledError:
            self._end(item, "stopped", None)
        except AIError as problem:
            self._end(item, "failed", str(problem))
        except Exception:  # keep the page informed whatever goes wrong
            self._end(item, "failed", "Something unexpected went wrong. Try again.")
        finally:
            await news.aclose()
            self.tasks.pop(item["id"], None)
            self.live.pop(item["id"], None)

    def _check_space(self, item):
        free, missing = self.free_space(), item["total"] - item["done"]
        if free is not None and missing + KEEP_FREE > free:
            raise AIError(
                f"There isn't enough room for {item['model']}. It still needs {gigabytes(missing)}, "
                f"and {gigabytes(free)} is free. Free some space or pick a smaller model."
            )

    def _end(self, item, status, error):
        item.update(status=status, error=error)
        self.store.put("download", item)
