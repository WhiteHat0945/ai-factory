"""Settings. Every value can be changed with an environment variable."""

import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = Path(os.environ.get("FACTORY_FRONTEND", ROOT / "frontend"))
DATA_DIR = Path(os.environ.get("FACTORY_DATA", ROOT / "data"))

# "phone" when the whole factory runs inside the Android app, see on_phone.py.
DEVICE = os.environ.get("FACTORY_DEVICE", "computer")

# Where this app listens. 127.0.0.1 means only this computer can open it.
HOST = os.environ.get("FACTORY_HOST", "127.0.0.1")
PORT = int(os.environ.get("FACTORY_PORT", "8000"))

# The encrypted address for the Android app. It only opens when you turn on phone access.
PHONE_PORT = int(os.environ.get("FACTORY_PHONE_PORT", "8443"))

# Extra names or addresses that may open the app, separated by commas.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"] + [
    h.strip() for h in os.environ.get("FACTORY_ALLOWED_HOSTS", "").split(",") if h.strip()
]

# Where the local AI (Ollama) listens.
OLLAMA_URL = os.environ.get("FACTORY_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")

# The model used until you pick another one on the page.
DEFAULT_MODEL = os.environ.get("FACTORY_MODEL", "qwen3.5:4b")

# How much text the model can hold at once, and the most it may write per step.
# Both are in tokens; one token is roughly four English letters.
CONTEXT_TOKENS = int(os.environ.get("FACTORY_CONTEXT", "8192"))
MAX_OUTPUT_TOKENS = int(os.environ.get("FACTORY_MAX_OUTPUT", "3000"))

# The same limit for outside companies. It is higher because their models often spend
# tokens on private reasoning first. You pay for tokens used, not for the limit.
CLOUD_MAX_OUTPUT_TOKENS = int(os.environ.get("FACTORY_CLOUD_MAX_OUTPUT", "25000"))

# How much of a chat's earlier messages goes along with a new one, in tokens.
HISTORY_TOKENS = int(os.environ.get("FACTORY_HISTORY", "3000"))

# How many letters of a linked page every worker gets. A local model has to fit the page,
# the chat and its own answer in FACTORY_CONTEXT, so its share is worked out from that.
PAGE_LETTERS_LOCAL = int(os.environ.get(
    "FACTORY_PAGE_LETTERS",
    max(2000, int((CONTEXT_TOKENS - MAX_OUTPUT_TOKENS - 700) * 3.2) - 6000),
))
PAGE_LETTERS_CLOUD = int(os.environ.get("FACTORY_CLOUD_PAGE_LETTERS", "30000"))

# Only the tests set these, to talk to stand-ins instead of the real companies.
COMPANY_URLS = {
    name: os.environ[f"FACTORY_{name.upper()}_URL"].rstrip("/")
    for name in ("grok", "openai", "gemini", "claude", "groq")
    if os.environ.get(f"FACTORY_{name.upper()}_URL")
}

if urlsplit(OLLAMA_URL).hostname not in ("127.0.0.1", "localhost", "::1"):
    raise SystemExit(
        "FACTORY_OLLAMA_URL must point to this computer (127.0.0.1 or localhost), "
        "because models listed under Ollama are shown as private to this computer."
    )
