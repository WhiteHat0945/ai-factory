# Report: skills, chat files, model downloads, and the Android app that needs no computer

December 28, 2026. "Stand-in" means a small program that answers the way Ollama, a company or a
website does. A real AI model ran only in the Android app, on an emulator. See part 4.

## 1. What was added

- **Skills** (Settings, Skills): upload, view, edit, download and delete `.txt` and `.md` files. A skill
  is switched on for a chat with the + in the message box. The app had no skills before, so this
  is a new kind of item beside workers, and that reading of the request is easy to change.
- **Chat files**: up to three `.txt` or `.md` files in a message, cut to fit the model when needed.
- **Models** (Settings, AI models): installed models, downloads with live progress, stop and try again,
  delete, and a link to Ollama's own search.
- **Phone access** (Settings, Phone): an encrypted address with a one-time code, off by default.
- **Android app**: the whole factory and Ollama run on the phone, with no computer. It can still use a
  computer's factory instead. See 5 and 6.

## 2. Files

- **New, Python:** `backend/files.py`, `downloads.py`, `phone.py`; `tests/test_files.py`, `test_models.py`, `test_phone.py`.
- **Changed, Python:** `backend/app.py`, `chats.py`, `config.py`, `local_ai.py`, `models.py`, `runner.py`,
  `schemas.py`, `__main__.py`; `start.py`, `requirements.txt`, `tests/fake_ollama.py`.
- **New, page:** `frontend/js/skills.js`, `models.js`, `phone.js`.
- **Changed, page:** `frontend/index.html`, `frontend/css/app.css`, `styles/tailwind.css`, and `ai.js`, `api.js`,
  `chat.js`, `dom.js`, `main.js`, `state.js` in `frontend/js`.
- **New, Android:** everything in `android/`.
- **New, building on GitHub:** `.github/workflows/android.yml`. **Changed:** `.gitignore`.
- **For the app without a computer:** new `backend/on_phone.py`, `tests/test_on_phone.py`, `android/parts/`,
  `Engine.java`, `WorkService.java`, `.github/workflows/release.yml`. Changed: `config.py`, `starter.py`,
  `app.py`, wording in four more backend files, `phone.js`, `state.js`, `models.js`, `index.html`, and the
  app's build files, `MainActivity.java`, `Keep.java`, `Pinned.java` and `Pairing.java`.
- **Changed, guides:** `README.md`. New: `REPORT.md`, `android/README.md`.

## 3. Architecture and dependencies

- **On a computer, Ollama is local.** The backend talks to it on the same computer.
- **On a phone, the app runs the same backend** with Python from Chaquopy, and starts its own Ollama as a
  second program. Both answer only on the phone itself. Ollama is built from its own source at
  version 0.40.26, with one small change so that Android can run it. Nothing was taken from a third party.
- **Connecting to a computer** still works as before, encrypted and paired.
- **One new Python package:** `cryptography`, which makes the certificate for phone access.
- New in the Android app: Chaquopy 17.2.0, Python 3.13 and the backend's own Python packages, at fixed versions.
  `pydantic-core` and `jiter` have no Android version on PyPI, so they are built from their source.
- Saved data keeps its format. Skills, files, downloads and phones are new kinds of items.

## 4. Test results

Automated tests: **116 run, 116 passed** (111 from before, 5 new for the phone), on Linux with Python 3.13,
here and on GitHub. Android unit tests: 5 run, 5 passed.
The page was also run in jsdom, a simulated browser, in a phone and a computer layout.

| Check | Result | How |
|---|---|---|
| **Skills** | | |
| Upload a valid .txt and .md | Passed | Backend and simulated page |
| Reject unsupported, empty and oversized files | Passed | Backend and simulated page |
| Skills persist after a restart | Passed | Backend stopped and started again |
| Edit, delete, download | Passed | Backend and simulated page |
| **Chat files** | | |
| Send a message with a file | Passed | Simulated page |
| The model receives the right text | Passed | Read back from the Ollama stand-in |
| Remove a file before sending | Passed | Simulated page |
| Oversized files are handled safely | Passed | Refused over 1 MB, cut to the model's room below that |
| **Ollama models** | | |
| Retrieve available models from a supported source | Not possible | Ollama has no official API for its library. The app links to its search instead |
| Search for a model | Passed in part | The app's short list filters, and the link carries the search. The real site wasn't opened |
| Download a compatible test model | Passed | In the Android app on GitHub's emulator, from Ollama's real registry: `qwen3:0.6b` and `qwen3.5:2b-q4_K_M` |
| Progress, installed list, select, test prompt | Passed | With a stand-in on a computer, and with the real Ollama in the Android app |
| Connection failures, interrupted downloads, full disk, unsupported model | Passed with a stand-in | |
| **Android** | | |
| Compile the APK | Passed | On GitHub's own computers |
| Signature, package name, permissions, Ollama inside, no keys or home addresses | Passed | `android/check_apk.py` |
| APK is installable, opens with no computer | Passed | Emulator, Android 15 |
| Download a real model, chat with it | Passed | Emulator, real `qwen3.5:2b-q4_K_M` |
| Chat with the internet off | Passed | Emulator, real model |
| Go on working behind another app | Passed | Emulator, real model |
| Pick a file, and get an answer from its text | Passed | Emulator, real model |
| Open a real web page and read it | Passed | Emulator, real model and website |
| Upload a skill, open it, save it to the phone | Passed | Emulator |
| Reach an outside company | Passed in part | Emulator. Groq's real address refused a made-up key, as it should. No real key was used |
| Chats, models and settings after a restart | Passed | Emulator |
| Use a computer instead: pair, wrong computer, chat, file, restart, lost network, removed phone | Passed | Emulator, with a stand-in for that computer's Ollama. Also switching back and forth four times |
| Crashes or freezes in the log | None found | Emulator |
| **The phone's own kind of APK (arm64)** | **Built, not run** | The emulator on GitHub needs the same app for another processor |
| A real phone, other Android versions, speed | Not run | |
| Connection code: pair, refuse another computer, refuse a wrong code, download a skill | Passed | The app's Java against the real backend, over HTTPS |
| Android lint | Passed, with warnings | No errors. The warnings are about newer versions, and settings that older Android versions ignore |
| **General** | | |
| Existing tests | Passed | 76 of 76 |
| Python lint (ruff) | 10 notes, no bug found | Style notes, and one warning about a database query built only from fixed words. Left as they are |
| Page styles build | Passed | Tailwind |
| Data from the version before opens | Passed | Lines, workers and an old job unchanged |
| Real browser, real AI on a computer, Windows, Mac | Not run | Not available here |

Found and fixed on the way:

- The phone address first answered every request with an error, because the web server started it in the wrong mode.
- A skill saved from the app to the phone was called `file.bin`. It now keeps its own name.
- Small models wrote poor texts when three workers passed work along. The phone now starts with
  **Quick answer**, a line with one worker.

**How good the answers are:** `qwen3:0.6b` followed instructions badly. `qwen3.5:2b-q4_K_M` answered simple
questions and questions about a file correctly, but it once changed a day of the week, and once said that a page
didn't have the answer when it did. Check what a small model writes.

## 5. APK build status

**Built** on December 28, 2026, by GitHub, from `.github/workflows/android.yml`: [the run](https://github.com/WhiteHat0945/ai-factory/actions/runs/52292674264).
All its parts passed. `dl.google.com` stayed blocked on the machine where the code was written, so
GitHub's computers, which already have Google's Android SDK, did the build.

## 6. The APK

- **File:** `ai-factory-debug.apk` on the Releases page, as [v2.0-test1](https://github.com/WhiteHat0945/ai-factory/releases/tag/v2.0-test1).
- **Size:** 54,389,935 bytes. **SHA-256:** `6d4dde21189bbbf7d10d01dc35fd8f9979362eadb44548d7b1f6b1245bc374a8`
- **Package:** `app.aifactory.phone`, for Android 8.0 (API 26) and newer on 64-bit (arm64) phones, made for Android 15 (API 35).
- **Signed** with a debug key, so it is for testing and not for an app store.
- The earlier v1.0-test1 only connects to a computer.

## 7. Install and configure

- Computer: `README.md`, "Set it up". Coming from an earlier version, unzip over the old folder.
  The first start needs the internet once, for the new package.
- Phone: `android/README.md`.

## 8. Known limits

- The whole Ollama library can't be listed or searched inside the app.
- The app has never run on a real phone, so its speed and heat there are unknown. A phone is slower than a computer.
- Small models make mistakes, and models that fit a phone are small.
- Big models can be closed by Android when memory runs out.
- Another app on the same phone could use the Ollama inside this one, but not read the chats.
- The phone and the computer keep separate chats.
- Once, in an earlier round on the emulator, the page came up empty after connecting to a computer. The cause
  isn't known. It didn't happen again in more than ten later tries. Closing and opening the app is the way out.
- An old Android System WebView may not show the page well.
- Files and skills are `.txt` and `.md` only. Saved chats, files, skills and keys aren't encrypted by the factory. On a phone, Android keeps them away from other apps.
- With a small local model, a long file is read only in part. The answer says so.
- A file or page can still mislead an AI, even though the workers are told to treat it as material only.
- Stopping a download keeps the part that arrived in Ollama's folder, so it can go on later.
