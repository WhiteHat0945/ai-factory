# Report: skills, chat files, model downloads and the Android app

December 28, 2026. "Stand-in" means a small program that answers the way Ollama, a company or a
website does. No real AI model was run.

## 1. What was added

- **Skills** (Settings, Skills): upload, view, edit, download and delete `.txt` and `.md` files. A skill
  is switched on for a chat with the + in the message box. The app had no skills before, so this
  is a new kind of item beside workers, and that reading of the request is easy to change.
- **Chat files**: up to three `.txt` or `.md` files in a message, cut to fit the model when needed.
- **Models** (Settings, AI models): installed models, downloads with live progress, stop and try again,
  delete, and a link to Ollama's own search.
- **Phone access** (Settings, Phone): an encrypted address with a one-time code, off by default.
- **Android app**: built and tried on an emulator. See 5 and 6.

## 2. Files

- **New, Python:** `backend/files.py`, `downloads.py`, `phone.py`; `tests/test_files.py`, `test_models.py`, `test_phone.py`.
- **Changed, Python:** `backend/app.py`, `chats.py`, `config.py`, `local_ai.py`, `models.py`, `runner.py`,
  `schemas.py`, `__main__.py`; `start.py`, `requirements.txt`, `tests/fake_ollama.py`.
- **New, page:** `frontend/js/skills.js`, `models.js`, `phone.js`.
- **Changed, page:** `frontend/index.html`, `frontend/css/app.css`, `styles/tailwind.css`, and `ai.js`, `api.js`,
  `chat.js`, `dom.js`, `main.js`, `state.js` in `frontend/js`.
- **New, Android:** everything in `android/`.
- **New, building on GitHub:** `.github/workflows/android.yml`. **Changed:** `.gitignore`.
- **Changed, guides:** `README.md`. New: `REPORT.md`, `android/README.md`.

## 3. Architecture and dependencies

- **Ollama is local.** The backend talks to it on the same computer. The phone app talks only to the
  backend, because a phone can't be expected to run these models, and because Ollama itself
  has no sign-in and would otherwise have to be opened to the network.
- **One new Python package:** `cryptography`, which makes the certificate for phone access.
- The Android app uses no libraries. JUnit is used only for its tests.
- Saved data keeps its format. Skills, files, downloads and phones are new kinds of items.

## 4. Test results

Automated tests: **111 run, 111 passed** (76 from before, 35 new), on Linux with Python 3.13.
All 111 also passed on GitHub. Android unit tests: 4 run, 4 passed, in the real build on GitHub.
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
| Download a compatible test model | Not run | registry.ollama.ai is blocked here |
| Progress, installed list, select, test prompt | Passed with a stand-in | Not with the real Ollama |
| Connection failures, interrupted downloads, full disk, unsupported model | Passed with a stand-in | |
| **Android** | | |
| Compile the APK | Passed | On GitHub's own computers |
| Signature, package name, permissions, no keys or home addresses inside | Passed | `android/check_apk.py` |
| APK is installable, opens, connects with a code | Passed | Emulator, Android 15 |
| Refuses a code that belongs to another computer | Passed | Emulator |
| Chat | Passed | Emulator, with a stand-in for Ollama |
| Pick a file on the phone, and the model receives its text | Passed | Emulator, with a stand-in for Ollama |
| Still connected after a restart | Passed | Emulator |
| Factory switched off, network lost and back, phone removed on the computer | Passed | Emulator |
| Crashes or freezes in the log | None found | Emulator |
| Upload a skill, save a file to the phone | Not run in the app | Tested only in the backend and simulated page |
| A real phone, other Android versions | Not run | |
| Connection code: pair, refuse another computer, refuse a wrong code, download a skill | Passed | The app's Java against the real backend, over HTTPS |
| Android lint | Passed, with warnings | No errors. The warnings are about newer versions, and settings that older Android versions ignore |
| **General** | | |
| Existing tests | Passed | 76 of 76 |
| Python lint (ruff) | 10 notes, no bug found | Style notes, and one warning about a database query built only from fixed words. Left as they are |
| Page styles build | Passed | Tailwind |
| Data from the version before opens | Passed | Lines, workers and an old job unchanged |
| Real browser, real AI, Windows, Mac | Not run | Not available here |

Found and fixed on the way: the phone address first answered every request with an error, because
the web server started it in the wrong mode.

## 5. APK build status

**Built** on December 28, 2026, by GitHub, from `.github/workflows/android.yml`: [the run](https://github.com/WhiteHat0945/ai-factory/actions/runs/52270599379).
All three parts passed: Python tests, the build with its unit tests and lint, and the emulator.
Two runs before it failed only in the emulator part. The first didn't find the emulator, and the
second didn't find the message box. Both mistakes were in the test and not in the app.

`dl.google.com` stayed blocked on the machine where the code was written, so GitHub's
computers, which already have Google's Android SDK, did the build.

## 6. The APK

- **File:** `ai-factory-debug.apk`, under **Artifacts** on [the run's page](https://github.com/WhiteHat0945/ai-factory/actions/runs/52270599379). GitHub keeps it until
  January 27, 2027. After that, or after a change, press **Run workflow** for a new one.
- **Also on the Releases page:** [v1.0-test1](https://github.com/WhiteHat0945/ai-factory/releases/tag/v1.0-test1), the same file.
- **Size:** 901,080 bytes. **SHA-256:** `a84fa1bd13260eabd49cba6f30e56cba8720e13dad4785cf6730a070735d6127`
- **Package:** `app.aifactory.phone`, for Android 8.0 (API 26) and newer, made for Android 15 (API 35).
- **Signed** with a debug key, so it is for testing and not for an app store.
- It isn't in this folder, because GitHub's file storage is blocked on the machine that wrote this.

## 7. Install and configure

- Computer: `README.md`, "Set it up". Coming from an earlier version, unzip over the old folder.
  The first start needs the internet once, for the new package.
- Phone: `android/README.md`, then `README.md`, "Use it from your phone".

## 8. Known limits

- The whole Ollama library can't be listed or searched inside the app.
- The phone app needs the computer on, the factory running and the same Wi-Fi.
- The phone app ran only on an emulator, never on a real phone. An old Android System WebView may not show the menu well.
- Files and skills are `.txt` and `.md` only. Saved chats, files, skills and keys on the computer aren't encrypted.
- With a small local model, a long file is read only in part. The answer says so.
- A file or page can still mislead an AI, even though the workers are told to treat it as material only.
- Stopping a download keeps the part that arrived in Ollama's folder, so it can go on later.
