# Report: Agentic AI 102, version 5

December 29, 2026. "Stand-in" means a small program that answers the way Ollama or a company does. What ran with a
real AI model is marked as such under Testing.

## New in version 5

**Your icon.** The robot in its helmet, with the ring, is traced from your picture and not redrawn: laid over each other, fewer
than 1 in 10,000 dots differ clearly. It is now

- the app's icon, whole inside Android's round and square shapes, and in one color for themed icons and notifications;
- the splash screen: the ring closes in, the robot opens its eyes, once and in under a second. It stands on its own black
  disc, so it shows on the light sky too;
- the browser's icon, and the picture on the welcome, the start screen and above the list of chats. It takes the place of
  the sun and the moon beside the greeting. The stars and clouds are as they were.

**The manual.** Fourteen short parts, from installing to what to do when something goes wrong, for people who aren't technical.

- In the app under **Manual**, below the list of chats, and on the start screen as long as there are no chats. It needs no internet.
- On GitHub as `frontend/manual.md`, linked at the top of the README and on the release page. Both are the same file.
- `tests/test_manual.py` compares every button it names with the app, so it can't fall behind without a test failing.

**Files:** new are `frontend/manual.md`, `frontend/js/manual.js`, `frontend/sign.svg` and `tests/test_manual.py`. Changed are
`index.html`, `main.js`, `chat.js`, `theme.js`, `tailwind.css`, `favicon.svg`, the Android icons and splash screen, the app's
id (`app.agenticai102.chat`) and the guides. No dependency was added, and nothing changed in how chats are stored.

## What version 4 brought

| Asked for | What was made |
|---|---|
| Model selector beside Send | A small button with the model's name. It opens a list with **On this phone** (or computer) and **Online** |
| Local models found automatically | Read from Ollama each time the list opens, and every 20 seconds. With none installed, it says so and leads to the downloads |
| Online providers | Grok, OpenAI, Gemini and Claude. Their models come from each company, for your key. Nothing about models is written into the app |
| Unavailable providers | Gray, with "API key required" or "Unavailable" and the reason. They can't be chosen, and the backend refuses them too |
| Remembered choice | Kept for new chats and after a restart, with the last model used from each company |
| Onboarding | A first screen that asks for a name. It can be skipped, changed and shown again in Settings, General |
| Greetings | Morning, afternoon, evening and night by the device's clock, mixed with others, never the same twice in a row, only on an empty chat |
| Response rendering | Panels and cards by kind, see below |
| Settings | A new General page. AI models shows what is installed and every company |
| Name | Agentic AI 102 in the app, its launcher, the splash screen, the browser and the guides |

**How answers are shown**

- **Text:** headings, lists, checklists, quotes, dividers and links.
- **Code:** a panel with the language, the file name when the answer gives one, colors, copying, and scrolling when it is long.
- **Commands:** marked as Terminal. Copying leaves out the `$`. Nothing is ever run.
- **JSON:** checked, and marked when it isn't valid.
- **Email:** a card with the subject by itself, **Copy draft** and **Edit**. What the AI says around it stays outside.
- **Drafts:** the same card without a subject.
- **Documents:** a longer text with headings gets a page of its own with **Copy Markdown**.
- **Tables:** scroll sideways by themselves.
- **Pictures in an answer** are shown as a link and not loaded, because loading one tells that website about you.

An edit in a draft is only for copying. It isn't saved in the chat.

**Decisions made along the way**

- The companies are marked with letters in one style, not with their logos, which belong to them.
- **Grok** (xAI) and **Groq** are two different companies. Groq still works for anyone with a key, and only then shows in the list.
- When a chat that has messages would go to another company, the app asks first, because the earlier messages go along.
- If a chosen online model stops working, the app says so. It never moves to another model by itself.

**A bug that was fixed:** version 3 could stop showing an answer in the middle of a list until the answer was
finished. The new test, which writes answers letter by letter, found it.

## Files and components

| Suggested | In this project |
|---|---|
| ChatMessage | `frontend/js/turns.js` |
| MarkdownRenderer | `frontend/js/markdown.js`, with `render.js` deciding which component shows what |
| CodeBlock | `frontend/js/code-block.js`, `highlight.js` (new) |
| WritingArtifact, EmailArtifact | `frontend/js/writing.js` (new) |
| TableRenderer | `frontend/js/table.js` (new) |
| FileAttachment | `frontend/js/attach.js` |
| ModelSelector | `frontend/js/model-selector.js` (new) |
| WelcomeScreen, PersonalizedGreeting | `frontend/js/welcome.js`, `greeting.js` (new) |

Also changed: `chat.js`, `main.js`, `ai.js`, `api.js`, `state.js`, `side.js`, `index.html` and `tailwind.css` on the page;
`app.py`, `cloud.py`, `models.py`, `schemas.py`, `config.py` and `assistant.py` in the backend; the Android app's name,
id and checks; and the tests.

To show something new, write a component with `draw` and `update` and add it to the list in `render.js`.

## Model providers

| Provider | How it is reached | Tested with |
|---|---|---|
| Ollama, on the device | Its own API | A real model |
| Grok (xAI), new | `api.grok.com`, Responses API, from xAI's documentation of December 2026 | Stand-in. The real address refused a wrong key as expected |
| OpenAI, Gemini, Claude, Groq | As before | Stand-ins. Groq's real address also refused a wrong key |

## Storage and configuration

- The name, whether the welcome was shown, the chosen model and the last model of each company are in the settings
  of the app's own database, beside the chats. Older data is read as it is, and nothing is changed or lost.
- The look (light or dark) stays where it was.
- New: `GET /api/settings`. `PUT /api/settings` changes only what is given, and refuses a model that can't be used.
- `FACTORY_GROK_URL` exists for the tests only.

## Dependencies

None were added. The colors for code are about 150 lines of the app's own.

## Security

- Keys stay in the backend, in a file only the app (or your user account) can read. On Android that is the app's private
  storage, which Android encrypts together with the phone. They are never sent to the page, logged, or put in the APK.
- Everything an AI writes becomes plain page elements, never HTML. Only http and https links work. A test with a
  script in an answer shows it as text.
- Every choice of a model is checked in the backend, when it is chosen and again when a message is sent.
- Your name never goes to an AI. A test checks what is sent.
- A message can't be sent twice: Send is off while one is on its way, and the backend refuses a
  second one in the same chat while an answer is being written.

## Testing

GitHub runs all of this after every change, and a release is only made from a run where everything passed.

| What | How | Result |
|---|---|---|
| Python tests | Stand-ins for Ollama and all five companies | All passed |
| The page in Google Chrome, phone and computer size | Stand-ins | 18 of 18 |
| Everyday questions | **Real model** `qwen3.5:2b-q4_K_M` on a GitHub computer | 39 of 42 counted as right |
| The app on an emulator, Android 15 | **Real model** for everything that asks the AI | 31 of 31 |

- **New for version 5:** every part of the manual opens, fits a phone and shows no leftover signs. On the emulator the
  manual is read with the internet switched off, and the icon is looked at in Android's own list of apps.
- **In the browser test since version 4:** the welcome, twelve greetings in a row, the list of models with and without keys, choosing,
  being refused and being asked before a chat goes to a company, the choice after a restart, each kind of answer,
  editing and copying a draft, a script in an answer, and an answer written letter by letter.
- **On the emulator since version 4:** the welcome with a name, the list of models beside Send, an email that a real model wrote
  shown in its card, and code in its panel.
- **The wrong answers** in the final run: "Good morning" in Tagalog, the capital of the Philippines when asked in Tagalog, and
  the color in a test picture, which it got right on the emulator. A question counts as right when the expected word is in the
  answer, which is a rough measure. Which ones are wrong changes a little from run to run.
- `qwen3:0.6b` gets many facts wrong, so the app warns about it.

## Limits, and what needs more backend support

- **No real key was used**, so an answer from the real Grok, OpenAI, Gemini, Claude or Groq hasn't been seen yet.
- **Not tested:** this version on a real phone, other Android versions than 15, and TalkBack.
- **Drafts are recognised** by what you ask for ("write an email", "draft an invitation") and by the marks in the answer.
  In languages other than English and Tagalog, a draft may show as ordinary text. Nothing gets lost then.
- **Files made by the AI:** it writes text, and can't make real files such as Word or PDF. The app doesn't pretend to.
  That would need a part of the backend that builds them.
- **Pictures made by the AI** would need a picture model and a place to keep them.
- **Keys in Android's Keystore** would protect them further on a phone that is unlocked and rooted. That needs a small
  bridge between the app and its Python part.
- Small models make mistakes, and handle Tagalog poorly. See Testing.

## The APK and its signature

`agentic-ai-102.apk`, 55 MB, version 5.0, is on the repository's **Releases** page as **v5.0-test1**, from GitHub build
52349835542. SHA-256: `5072c0c7bb57eff2ba2b6831280282b2559560fcb7488eb7908c89dc686f141e`. It is for 64-bit phones
(arm64) with Android 8.0 or newer. The emulator ran the x86_64 build of the same code.

**On a phone that has v4.0-test1:**

1. Install `agentic-ai-102.apk`. It becomes a second app called Agentic AI 102, with the new icon. The one with the old
   icon stays with its chats and model.
2. Download the AI model again in the new app. The two apps can't share it.
3. When you don't need the old chats any more, remove the app with the old icon. That frees its space, and deletes its chats.

**This build has a throwaway signature,** because the repository has no `SIGNING_PASSWORD` yet. A later version can't
install over it, and its chats can't move there. With the password in place, the next version gets the lasting
signature, and from then on every update keeps the chats. `android/README.md` has the steps.
