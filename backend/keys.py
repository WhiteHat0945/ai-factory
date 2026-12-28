"""Keeps API keys in data/keys.json on this computer.

The rest of the app may ask for a key only to call that company. Keys are never sent to
the page, saved with jobs, or written to messages.
"""

import json
import os

from . import config


class Keys:
    def __init__(self, path=None):
        self.path = path or config.DATA_DIR / "keys.json"
        try:
            self._keys = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self._keys = {}
        except (ValueError, OSError):
            print(f"Couldn't read {self.path}. Add your API keys again on the page.")
            self._keys = {}

    def get(self, company):
        return self._keys.get(company)

    def set(self, company, key):
        self._save({**self._keys, company: key})

    def remove(self, company):
        self._save({name: key for name, key in self._keys.items() if name != company})

    def _save(self, keys):
        """Write a new file first, so a crash can't leave a half-written one."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".new")
        new.unlink(missing_ok=True)
        # 0o600: on Mac and Linux, only your own user account can read the file.
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            json.dump(keys, file)
        os.replace(new, self.path)
        self._keys = keys
