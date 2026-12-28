"""Start Agentic AI 102 with one command: python start.py

The first time, this makes a private Python folder (.venv) next to this file and
installs the packages listed in requirements.txt into it.
"""

import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = VENV / "installed.txt"


def main():
    if sys.version_info < (3, 10):
        sys.exit("Agentic AI 102 needs Python 3.10 or newer. Get it from python.org.")

    wanted = (ROOT / "requirements.txt").read_text()
    if not PYTHON.exists() or not STAMP.exists() or STAMP.read_text() != wanted:
        print("Setting up for the first time. This needs the internet and takes a minute.")
        venv.create(VENV, with_pip=True)
        subprocess.check_call(
            [str(PYTHON), "-m", "pip", "install", "--quiet", "-r", str(ROOT / "requirements.txt")]
        )
        STAMP.write_text(wanted)

    try:
        sys.exit(subprocess.call([str(PYTHON), "-m", "backend"], cwd=ROOT))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
