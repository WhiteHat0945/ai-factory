# Report: Agentic AI 102, version 4

December 29, 2026. The app was called AI Factory before. "Stand-in" means a small program that answers the way
Ollama or a company does. What ran with a real AI model is marked as such under Testing.

## What is new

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

- The icon stays as it was, since you asked to keep the visual identity. It shows a factory roof, from the old name.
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
- **New app id** `app.agenticai102`, so this version installs beside the earlier ones.

## Dependencies

None were added. The colors for code are about 150 lines of the app's own.

## Security

- Keys stay in the backend, in a file only the app (or your user account) can read. On Android that is the app's private
  storage, which Android encrypts together with the phone. They are never sent to the page, logged, or put in the APK.
- Everything an AI writes becomes plain page elements, never HTML. Only http and https links work. A test with a
  script in an answer shows it as text.
- Every choice of a model is checked in the backend, when it is chosen and again when a message is sent.
- Your name never goes to an AI. A test checks what is sent.
- A message can't be sent twice: Send is off while one is on its way, and the backend refuses a second one.

## Testing

RESULTS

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

APKPART
