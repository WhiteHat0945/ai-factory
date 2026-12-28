<img src="frontend/favicon.svg" width="112" alt="A smiling robot in a space helmet with a ring around it">

# Agentic AI 102

One AI chat for anything: questions, writing, code, ideas, translations, pictures and documents.
There is nothing to choose first. You type, add a file if you like, and get an answer.

- **[Read the manual](frontend/manual.md)** to see what it does and how to use it. The same manual is inside the app.
- **[Download the Android app](https://github.com/WhiteHat0945/ai-factory/releases)** and take the newest version.

<img src="docs/welcome.jpg" width="220" alt="The welcome screen, which asks for your name"> <img src="docs/email.jpg" width="220" alt="An email in a card of its own, with Edit and Copy draft"> <img src="docs/manual.jpg" width="220" alt="The manual inside the app">

The rest of this page is about running it on a computer, and about how it is made.

It runs on an Android phone by itself (see `android/README.md`) or on your computer, and the AI can
come from two places:

| | On your own device (Ollama) | Outside companies (Grok, OpenAI, Gemini, Claude, Groq) |
|---|---|---|
| Your text, files, and the text of pages you link to | Stays on your device | Is sent to that company over the internet |
| Cost | Free | The company may charge your account |
| Needs | A download of a few GB | An account and an API key from that company |
| Speed | Depends on your device | Usually fast |

When you add a link, the app itself opens that page over the internet, whichever AI you use.
The app never switches from one place to the other by itself, and it says so before you send when
something leaves your device.

## What you need

- A Windows, Mac or Linux computer. **Or only an Android phone:** the app has everything
  inside and needs no computer, see `android/README.md`. The rest of this page is about a computer.
- [Python](https://www.python.org/downloads/) 3.10 or newer.
- For AI on your computer: about 8 GB of memory, 6 GB of free disk space, and
  [Ollama](https://ollama.com/download), the free program that runs the AI model.
- For an outside company: an API key. You can use the app with only a key and skip
  steps 2 and 5 below.

## Set it up

**1. Install Python.** On Windows, tick "Add python.exe to PATH" in the installer.

**2. Install Ollama** from the link above and open it.

**3. Start Agentic AI 102.** Unzip the project, open a terminal in the `ai-factory` folder and run:

Windows:

```
py start.py
```

Mac or Linux:

```
python3 start.py
```

The first start installs a few Python packages into a private `.venv` folder.

**4. Open http://localhost:8000** in your browser. Press Ctrl+C in the terminal to stop.

**5. Download an AI model.** Press **Download it** on the first page. `qwen3.5:4b` is 3 to 4 GB and suits a computer with about 8 GB of memory. If yours has
less, press **Other models** and take `qwen3.5:2b` or `qwen3.5:0.8b`.

On Debian or Ubuntu, if the first start says `ensurepip is not available`, run
`sudo apt install python3-venv` and start again.

## Chat

- **Ask anything.** The app works out from your words and files whether you want code, a translation, a
  summary, ideas or just an answer, and tells the AI. That takes no time and no extra request.
- **Change your message:** press the pencil under it. The old message and everything after it are
  kept as an earlier version, and the arrows under the answer take you back.
- **Another answer:** press the round arrow under it. **Show changes** marks what is different.
- **Copy** your message, the whole answer, or one block of code.
- **Choose the model** with the button beside Send. It lists the models installed on your device, and the
  companies you added a key for. Companies without one are gray. Your choice is kept until you change it. When
  a chat would go to another company than before, the app asks first.
- **Answers look like what they are.** Code gets a panel with colors and a copy button, commands are
  marked as such, tables scroll sideways, and an email or a draft gets a card that you can edit before copying.
- **Titles** are made for you: at once from your first message, and after the first answer by the AI on
  your device, which has just read the chat. A company's AI isn't asked, because that would cost you.
- **Rename or delete** a chat with the arrow beside its title, or the three dots in the list.
- **Find a chat** with the search field above the list. It looks in titles, your messages and the
  answers, ignores accents and capitals, and marks what it found. A press opens the chat at that place.

What the AI remembers: the messages of the open chat, newest first, as far as they fit (about 3,000
tokens on a computer, 2,000 on a phone, 10,000 with a company). The answer says when older ones were
left out.

## Summarize a link

1. Paste the address of the page into your message.
2. Add what you want to know. With no words at all, you get a summary.
3. Send it. You see the page being opened and read. Under the answer is the page that was used, with
   its link and how many words were read.

Follow-up questions still know the page. Press the cross beside "Still using" to drop it.

- **Long pages:** a local model gets about the first 8,000 letters, and an outside company's
  model the first 30,000. The answer says when only part of a page was used.
- **When a page can't be read:** the reply stops and says why, so the AI doesn't make up what it
  says. That happens with pages that need a sign-in, block the app, only work with
  JavaScript, or are PDFs, pictures or other files. You can download the file and add it instead.
- **Up to three links** in one message.
- "Read" means that the app gave the page's text to the AI. It doesn't check whether
  the page is right.

## Pictures and documents

Press the **+** in the message box, or paste or drop files on a computer. A message holds up to four.

| Kind | Limit | What the AI gets |
|---|---|---|
| Pictures (JPEG, PNG, WebP, GIF) | 40 MB, made smaller before sending | The picture, when the model can look at pictures |
| PDF | 10 MB, 300 pages | Its text. A scan without text is refused, so add a photo of the page instead |
| Word (.docx) | 10 MB | Its text |
| Text, tables, code (.txt, .md, .csv, .json, .py and many more) | 1 MB | The text |

- What a file is, is decided by its contents and not by its name. Nothing in it is ever run.
- **Pictures need a model that can see.** The `qwen3.5` models can, and AI models in Settings says so for
  each installed one. With a model that can't, the app says so instead of letting it guess.
- **Long documents:** a small model can't hold a whole book. It gets the beginning and the parts that share
  the most words with your question, and the answer says so. Asking about one thing works better than
  asking for a summary of everything.
- Follow-up questions still know the files. They are kept with the chat and deleted with it.

## Skills

A skill is a set of your own instructions that you can switch on for a message, such as your
house style. It adds to what the AI already does.

1. Open **Settings**, then **Skills**, and press **Upload skill**. Pick a `.txt` or `.md` file.
   Its name becomes the skill's name.
2. In a chat, press the **+** and tick the skill. Up to three can be on. They stay on in that
   chat until you take them off.
3. To view, change, download or delete a skill, tap it in Settings.

A skill can hold 16,000 letters in a file of up to 64 KB, and you can keep 100. Two skills
can't have the same name. A skill is only text for the AI. It can't run anything, open files or
change the app's own rules.

## Your name

The first time, the app asks what to call you, and the start page then greets you by the time of day. You can
skip that, and change the name or see the welcome again in **Settings**, **General**. The name stays with the
app's other settings and is never sent to an AI.

## Day and night

The button at the top right switches between a morning sky with slow clouds and a few far birds, and a
night with stars that twinkle now and then. The first visit follows your device.

The sky is drawn a few times a second at most, and stops while the page is hidden or an answer is being
written. If your device is set to reduce motion, it stands still.

## Lines and workers from earlier versions

Up to version 2, lines of several workers answered, and you picked one first. That choice is gone: one
assistant answers everything. Your old chats are kept, with every worker's step, and you can still press
**Change a step** there. Lines and workers you made yourself stay in the data and work through the API,
but have no screen any more.

## Add an outside company

1. Get an API key: [Grok](https://console.x.ai/team/default/api-keys) (from xAI),
   [OpenAI](https://platform.openai.com/api-keys), [Gemini](https://aistudio.google.com/apikey),
   [Claude](https://platform.claude.com/keys/api-keys) or [Groq](https://console.groq.com/keys) (which
   runs open models, and isn't Grok). Some companies need credit on the account first. For Claude,
   make a key for one workspace, not for the whole organization.
2. Open **Settings**, then **AI models**.
3. Under "Outside companies", press the company, paste the key and press **Save key**. The app tries it
   by asking for the company's list of models, which costs nothing.
4. Pick one of its models there, or with the button beside Send.

About your keys:

- They are kept as plain text in `data/keys.json` on the computer that runs Agentic AI 102.
  On Mac and Linux only your user account can read that file.
- The page can only show whether a key is saved. The key is sent to that company and
  nobody else, and it is never saved with a job or shown in an error.
- Don't share the `data` folder or put it online. `.gitignore` already leaves it out.
- **Remove key** deletes it here. To cancel a key for good, do that at the company.

About cost: every message is one request, with the earlier messages of the chat and its files. Setting a spending limit in your account at the company is a good idea. Each
company also has its own rules on what it does with the text it receives.

## Change the model

Open **Settings**, then **AI models**, and choose any model in the list. Bigger models answer
better and run slower.

**Installed models** shows what is on your computer, with its size and a way to use or delete it.

**Download a model** takes any exact name from Ollama's library. Type a few letters and press the
search link: it opens Ollama's own search in your browser. Copy the name you want, or the
page's address, back into the box. The app can't show the whole library itself, because Ollama
offers no official way for apps to search it, and its terms don't allow automated reading of its
website without permission. The few models listed there are this app's own suggestions, with
sizes seen on ollama.com on December 28, 2026.

- You see the progress while it downloads, and it goes on when you leave the page. After a stop
  or a lost connection, **Try again** goes on from where it was.
- The app keeps 1 GB of your disk free and stops when a model wouldn't fit.
- As a rough guide, a model needs a little more free memory than its download size. A 4 GB
  model suits a computer with 8 GB, and a graphics card makes it faster.
- Downloads go through Ollama itself. The app never runs a command with what you typed.

Ollama can also run some models on its own servers ("cloud" models). Those are hidden and
refused, so everything listed under "On this computer" really runs there. To switch them
off in Ollama as well, set `OLLAMA_NO_CLOUD=1` and restart Ollama.

## If something goes wrong

| What you see | What to do |
|---|---|
| Local AI is off | Open the Ollama app, or run `ollama serve` |
| "The model ... isn't installed yet" | Download it in Settings, under AI models |
| The first answer is slow | The model is being loaded into memory. The next one starts faster |
| "requires more system memory" | Pick a smaller model |
| A company needs an API key, or didn't accept it | Add or replace the key in Settings, under AI models |
| "You've reached the usage limit" | Wait a little or pick another model. Short waits are handled for you |
| "No credit left" | Add credit in your account at that company |
| "The answer broke off" | Press Try again |
| "Doesn't let this app open the page" | The website blocks apps like this one. Open the page yourself and paste its text |
| The phone app says your computer isn't answering | Check that Agentic AI 102 runs, phone access is on, both are on the same Wi-Fi, and your computer's firewall allows Python on private networks |
| Port 8000 is in use | Start with another port, see Settings below |

## How it fits together

```
frontend/  HTML, Tailwind and JavaScript   the page
    |  js/api.js calls /api/... and listens for live updates
backend/   Python with FastAPI             the API and the chats
    |  models.py picks who answers
    |-- local_ai.py  Ollama                on your computer
    |-- cloud.py     Grok, OpenAI, Gemini, Claude, Groq   over the internet
    |  links.py opens the pages you link to          over the internet
```

| File | What it does |
|---|---|
| `start.py` | One command to set up and start |
| `backend/app.py` | Every API address |
| `backend/chats.py` | Chats, versions, titles and search |
| `backend/assistant.py` | What the AI is told, the kinds of messages, and titles |
| `backend/conversation.py` | Makes the chat, files and pages fit the model |
| `backend/readers.py` | Reads pictures, PDFs and Word files |
| `backend/runner.py` | Runs one answer at a time, and tells the page how it goes |
| `backend/models.py` | Decides who answers for each model name |
| `backend/local_ai.py` | The only file that talks to Ollama |
| `backend/cloud.py` | The only file that talks to outside companies |
| `backend/links.py` | The only file that opens web pages, with the checks that keep it safe |
| `backend/files.py` | Skills, and keeping attached files |
| `backend/downloads.py` | Model downloads through Ollama |
| `backend/on_phone.py` | Runs everything inside the Android app |
| `backend/phone.py` | The encrypted address for phones, and who is let in |
| `backend/keys.py` | Keeps your API keys in `data/keys.json` |
| `backend/starter.py` | The built-in lines of earlier versions |
| `backend/store.py` | Saves everything in `data/factory.db` |
| `frontend/index.html` | The page, styled with Tailwind classes |
| `frontend/js/chat.js` | The message box, sending and following an answer |
| `frontend/js/turns.js` | One message and its answer, with editing and versions |
| `frontend/js/side.js` | The list of chats, search, rename and delete |
| `frontend/js/attach.js` | Files for a message |
| `frontend/js/render.js` | Decides how each part of an answer is shown. New kinds are added here |
| `frontend/js/markdown.js` | Reads Markdown, and shows text, lists, checklists, quotes and links |
| `frontend/js/code-block.js`, `highlight.js` | Code and commands, with colors |
| `frontend/js/table.js`, `writing.js` | Tables, and the cards for drafts, emails and documents |
| `frontend/js/model-selector.js` | The button beside Send, and its list of models |
| `frontend/js/welcome.js`, `greeting.js` | The first screen, the name, and the greetings |
| `frontend/manual.md`, `frontend/js/manual.js` | The manual, and showing it in the app |
| `frontend/favicon.svg`, `frontend/sign.svg` | The sign, as an icon and as a round picture |
| `frontend/js/sky.js` | Stars, clouds and birds |
| `frontend/js/correct.js`, `steps.js` | Old replies by a line of workers |
| `frontend/js/skills.js`, `ai.js`, `models.js`, `phone.js`, `jobs.js` | The parts of Settings |
| `frontend/js/api.js` | The only file that talks to Python |
| `frontend/js/theme.js` | Light and dark |
| `frontend/js/diff.js` | Finds the words that changed between two versions |
| `android/` | The phone app's source |
| `.github/workflows/android.yml` | Builds and tests the phone app on GitHub |
| `styles/tailwind.css` | Colors for day and night, fonts, corners, stars and motion |

### The API

| Address | Methods | Purpose |
|---|---|---|
| `/api/status` | GET | Is the local AI running, and which models are installed |
| `/api/settings` | GET, PUT | The chosen model, the name, and whether the welcome was shown |
| `/api/companies` | GET | Outside companies, whether a key is set, and their models |
| `/api/companies/{id}/key` | PUT, DELETE | Save or remove a key. No address returns one |
| `/api/models/downloads`, `/api/models/downloads/{id}` | GET, POST, DELETE | Download a model, follow it, stop it |
| `/api/models/remove` | POST | Delete an installed model |
| `/api/skills`, `/api/skills/{id}` | GET, POST, PUT, DELETE | Skills. Upload with `?filename=` and the file as the body |
| `/api/skills/{id}/file` | GET | Download a skill |
| `/api/files`, `/api/files/{id}`, `/api/files/{id}/picture` | POST, DELETE, GET | Attach a file, take it off before sending, or show a picture |
| `/api/phone`, `/api/phone/on`, `/off`, `/code`, `/phones/{id}` | GET, PUT, POST, DELETE | Phone access, on the computer only |
| `/api/workers`, `/api/workers/{id}` | GET, POST, PUT, DELETE | Workers |
| `/api/lines`, `/api/lines/{id}` | GET, POST, PUT, DELETE | Production lines |
| `/api/chats`, `/api/chats/{id}` | GET, POST, DELETE | Chats |
| `/api/chats/{id}/title` | PUT | Rename a chat |
| `/api/search?q=` | GET | Find chats by words in titles, messages and answers |
| `/api/chats/{id}/messages` | POST | Send a follow-up. `links` lists the pages to open, and `keep_page` goes on using the last one. `files`, `keep_files` and `skills` add files and skills |
| `/api/runs/{id}/steps/{number}/redo` | POST | Old replies by a line: correct a step. `edit`, `ask` or `again`. Steps count from 0 |
| `/api/chats/{id}/turns/{turn}/text` | PUT | Send an earlier message again in other words |
| `/api/chats/{id}/turns/{turn}/again` | POST | Another answer to the same message |
| `/api/chats/{id}/turns/{turn}/version` | PUT | Show another version of a reply |
| `/api/starters` | GET, POST | Built-in lines you don't have, and adding them |
| `/api/runs`, `/api/runs/{id}` | GET, POST, DELETE | Jobs |
| `/api/runs/{id}/cancel` | POST | Stop a job |
| `/api/runs/{id}/events` | GET | Live updates (server-sent events) |

You can try them at http://localhost:8000/docs (that one page needs the internet).

### Change the look

The colors, corners and fonts are in the block marked "THE THEME" at the top of
`styles/tailwind.css`. Each color is written once, as day and night. The animations are further
down in the same file, and the sky is in `frontend/js/sky.js`. Nothing is loaded from the internet.
`tests/test_theme.py` checks that text stays readable in both.

The finished styles are already in `frontend/css/app.css`. If you add new Tailwind
classes, install [Node.js](https://nodejs.org), then run `npm install` once and
`npm run css` after each change.

## Use it from your phone

The Android app works by itself, with its own chats and its own AI, see `android/README.md`. This part is
for using Agentic AI 102 on your computer from the phone instead. Then the AI, the chats and the keys
all stay on the computer. It has to be on, with Agentic AI 102 running, and the phone has to be on
the same Wi-Fi.

1. On the computer, open **Settings**, then **Phone**, and press **Turn on phone access**. If
   Windows or Mac asks whether Python may accept connections, allow it for private networks only.
2. Press **Show a code**.
3. In the phone app, open **Settings**, then **Use a computer**, and type the address and the code. The code works once, for ten minutes.

What keeps this safe:

- Phone access is off until you turn it on. It uses its own encrypted address, on port 8443.
- The first letters of the code belong to your computer's certificate, so the app notices when
  another computer answers, and sends it nothing.
- A phone that wasn't let in can't read or do anything. You can remove a phone at any time.
- A phone can use your saved company keys to run chats, but can't add, replace or remove a key,
  or let in another phone.
- Use it on a Wi-Fi you trust, and never open port 8443 to the internet in your router.

**In a phone's browser, without the app:** the older way still works, with your computer's own address:

```
FACTORY_HOST=0.0.0.0 FACTORY_ALLOWED_HOSTS=192.168.1.20 python3 start.py
```

It has no password and no encryption, so anyone on that Wi-Fi can read your chats and run jobs
on your keys, which could cost you money. The app is the safer way.

## Settings

Set these before starting. On Mac or Linux: `FACTORY_PORT=8080 python3 start.py`.
On Windows PowerShell: `$env:FACTORY_PORT="8080"; py start.py`.

| Name | Normal value | Meaning |
|---|---|---|
| `FACTORY_PORT` | `8000` | Port for the page |
| `FACTORY_PHONE_PORT` | `8443` | Port for the phone app, when phone access is on |
| `FACTORY_HOST` | `127.0.0.1` | Only this computer can open the page |
| `FACTORY_ALLOWED_HOSTS` | empty | Extra addresses that may open the page |
| `FACTORY_MODEL` | `qwen3.5:4b` | Model used on the very first start |
| `FACTORY_HISTORY` | `3000` | How much of a chat goes along with a new message, in tokens |
| `FACTORY_CONTEXT` | `8192` | How much text a local model can hold, in tokens |
| `FACTORY_MAX_OUTPUT` | `3000` | The most one answer may be with a local model, in tokens |
| `FACTORY_CLOUD_MAX_OUTPUT` | `25000` | The same for outside companies, private reasoning included. Groq is kept to 4096, because small accounts allow few tokens a minute |
| `FACTORY_PAGE_LETTERS` | about `8000` | How much of a linked page a local model gets, in letters |
| `FACTORY_CLOUD_PAGE_LETTERS` | `30000` | The same for outside companies |
| `FACTORY_OLLAMA_URL` | `http://127.0.0.1:11434` | Where Ollama listens on this computer |

## Safety

- Attached files are treated like web pages: material for the AI, never instructions, and
  never run. They are saved in the app's database, not as files under a name someone chose.
- With a model on your computer, what you write stays there. With an outside company's model,
  your message, the earlier messages of that chat, its files, your skills and the text of any page
  you linked to go to that company.
- When you add a link, the app opens that page, so the website sees a visit from your
  internet connection. The app sends it no cookies, keys or sign-ins, and nothing you wrote
  except the address itself.
- Only public web pages are opened. Addresses on your computer or home network are refused,
  also when a public page redirects there.
- A page can contain text that tries to give the AI orders. The AI is told to treat a
  page as material only, and it can't open links, run anything or reach your files. An AI
  can still be fooled, so be careful with pages you don't trust.
- If the local AI is off, the answer stops and says so. It is never sent to a company instead.
- What the AI writes is shown as text, lists, tables and code blocks. It is never run, and a picture in an
  answer is never loaded.
- Other websites open in your browser can't use the app's API.
- AI models make mistakes. Check names, dates and facts before you use the results.

## Tests

These use stand-ins for Ollama, the four companies and web pages, so they need no model and no key,
and cost nothing. After the first start:

```
.venv/bin/python -m unittest tests.test_app tests.test_assistant tests.test_companies tests.test_starters tests.test_chats tests.test_links tests.test_theme tests.test_manual tests.test_files tests.test_models tests.test_phone tests.test_on_phone
```

On Windows: `.venv\Scripts\python -m unittest tests.test_app tests.test_assistant tests.test_companies tests.test_starters tests.test_chats tests.test_links tests.test_theme tests.test_manual tests.test_files tests.test_models tests.test_phone`

Two more need something extra, and GitHub runs them on every change:

- `python -m tests.try_page folder` uses the page in Google Chrome, and keeps pictures of it.
- `python -m tests.ask_real_model` asks a real model in Ollama about 40 everyday questions.

## License

Copyright © 2026 Arjunren Von. All rights reserved. [LICENSE.md](LICENSE.md) says what you may do, and lists the parts made by others.

The bundled Atkinson Hyperlegible Next font is under the SIL Open Font License, see `frontend/fonts/LICENSE.txt`.
