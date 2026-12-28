# AI Factory

A chat where a whole production line of AI workers answers you. Each worker does one step,
and every step shows in the reply. If a step isn't right, you correct that step, and only
the work that depends on it is done again.

The AI can run in two places, and you choose for the whole factory or for each worker:

| | On your computer (Ollama) | Outside companies (Groq, Claude, OpenAI, Gemini) |
|---|---|---|
| Your text, and the text of pages you link to | Stays on your computer | Is sent to that company over the internet |
| Cost | Free | The company may charge your account |
| Needs | A download of a few GB | An account and an API key from that company |
| Speed | Depends on your computer | Usually fast |

When you add a link, the app itself opens that page over the internet, whichever AI you use.
The page says where the text goes before you run a job. The factory never switches from
one to the other by itself.

## What you need

- A Windows, Mac or Linux computer. **Or only an Android phone:** the app has the whole factory
  inside and needs no computer, see `android/README.md`. The rest of this page is about a computer.
- [Python](https://www.python.org/downloads/) 3.10 or newer.
- For AI on your computer: about 8 GB of memory, 6 GB of free disk space, and
  [Ollama](https://ollama.com/download), the free program that runs the AI model.
- For an outside company: an API key. You can use the factory with only a key and skip
  steps 2 and 5 below.

## Set it up

**1. Install Python.** On Windows, tick "Add python.exe to PATH" in the installer.

**2. Install Ollama** from the link above and open it.

**3. Start the factory.** Unzip the project, open a terminal in the `ai-factory` folder and run:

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

**5. Download an AI model.** Open **Settings**, then **AI models**, and press **Download** beside
one. `qwen3.5:4b` is 3 to 4 GB and suits a computer with about 8 GB of memory. If yours has
less, take `qwen3.5:2b` or `qwen3.5:0.8b`.

On Debian or Ubuntu, if the first start says `ensurepip is not available`, run
`sudo apt install python3-venv` and start again.

## Chat with a line

1. The chat opens first. If there is no AI yet, press **Set up AI** and choose where it runs.
   Then pick who should answer, for example "Blog post", and write your message. The line under
   the message box says where your text goes before you send it.
2. Watch the workers pass the work along. The last worker's text is the answer. To read the
   other steps, press **Made by ...** above the answer.
3. Not right? Press **Change a step** under the answer and choose the step. Then:
   - Say what that worker should change, for example "make it shorter". That worker and the
     ones after it run again.
   - Or press **Edit the text myself**. Your text is used as it is, and only the workers after
     it run.
4. Once there is more than one version, arrows under the answer take you to any of them, and
   **Show changes** marks the words that are new or gone. Nothing is overwritten.
5. Write a follow-up. It builds on the version you are looking at.

Everything else is in **Settings**: lines, workers and AI models. On a phone, Settings and
your saved chats are behind the menu button at the top left. To delete a chat, open it and
press the bin beside its name in the list.

Good to know:

- **What the workers remember:** each worker gets your new message, up to 4,000 letters of the
  latest finished answer, and up to 2,000 letters of your messages: the first one and the
  newest. That is about 1,000 words and doesn't grow with the chat, so a small local model
  isn't overloaded and a message to an outside company doesn't get more expensive over time.
  The reply says so when something was left out.
- **What a correction costs:** with an outside company, each worker that runs again is one
  request. The page shows the number before you confirm.
- **Mixing AIs:** give each worker its own model in Settings, under Workers. A local model can plan
  and a company's model can write, in the same reply.
- Correcting an older reply doesn't change the replies that came after it.
- What you ask of a worker is remembered for that reply. To make it permanent, change the
  worker's instructions in Settings.

## Summarize a link

1. Paste the address of the page into your message.
2. Add what you want, for example "summary the content of this link to me". With no words at
   all, you get a summary. The app picks the "Shorten a long text" line for summaries and says
   so, unless you picked a line yourself.
3. Send it. You see the page being opened and read, how many words were read, and which worker
   has it. Under the answer is the page that was used, with its link.

Follow-up questions still know the page. Press the cross beside "Still using" to drop it.

- **Long pages:** a local model gets about the first 8,000 letters, and an outside company's
  model the first 30,000. The answer says when only part of a page was used.
- **When a page can't be read:** the reply stops and says why, so no worker makes up what it
  says. That happens with pages that need a sign-in, block the app, only work with
  JavaScript, or are PDFs, pictures or other files. You can paste the text instead.
- **Up to three links** in one message.
- "Read" means that the app gave the page's text to the workers. It doesn't check whether
  the page is right.

## Add a file to a message

Press the **+** in the message box and pick up to three `.txt` or `.md` files. Each file's name
shows with your message, with a cross to take it off again. Follow-up questions still know the files.

- A file can be up to 1 MB. PDF, Word and other files are refused, and so are empty files and
  files that aren't really text.
- Before each worker starts, the app works out how much room its model has. When the files
  don't fit, the worker gets the first part and the answer says so.
- The files are kept with the chat on your computer and are deleted with it. With an outside
  company's model, their text goes to that company.

## Skills

A skill is a set of your own instructions that you can switch on for a message, such as your
house style. It adds to what the workers already do and doesn't replace them.

1. Open **Settings**, then **Skills**, and press **Upload skill**. Pick a `.txt` or `.md` file.
   Its name becomes the skill's name.
2. In a chat, press the **+** and tick the skill. Up to three can be on. They stay on in that
   chat until you take them off.
3. To view, change, download or delete a skill, tap it in Settings.

A skill can hold 16,000 letters in a file of up to 64 KB, and you can keep 100. Two skills
can't have the same name. A skill is only text for the AI. It can't run anything, open files or
change the app's own rules.

## Light and dark

The moon button at the top right switches between a light page and a night one with a moon and
a few stars. The first visit follows your device. Your choice is kept in that browser.
If your device is set to reduce motion, the animations are off.

### How this compares with other chatbots

On December 28, 2026, I read official pages about ChatGPT, Claude and Gemini to see what is
close to this. This is only what those pages said. It isn't a claim that nobody else does it.

- **ChatGPT:** [canvas](https://openai.com/index/introducing-canvas/) lets you edit a text
  yourself, ask for a change in one part and go back to earlier versions. The page describes
  one text, not the steps behind it. Two of its help pages couldn't be opened.
- **Claude:** [artifacts](https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them)
  can be edited by hand or by marking a part. The closest match is
  [dynamic workflows in Claude Code](https://code.claude.com/docs/en/workflows), a tool for
  developers: it shows each agent's result, and after you edit the script it reuses the
  earlier results and reruns from the first change. There you change the script, not a
  step's text.
- **Gemini:** Google's Opal could
  [rerun a single step](https://blog.google/innovation-and-ai/models-and-research/google-labs/opal-expansion/).
  Google [turned Opal down](https://developers.google.com/opal/overview) on November 17, 2026.

## What it makes

A new factory starts with five lines for written content:

| Line | Workers | Good to put in the job |
|---|---|---|
| Blog post | Planner, Writer, Editor | The topic, who reads it, and the facts to use |
| Social post | Social writer, Editor | The news, and what readers should do |
| Email | Email writer, Editor | Who it's for, why you're writing, and what you want |
| Product description | Product writer, Editor | What it is, who it's for, and its features |
| Shorten a long text | Summarizer, Editor | The text itself |

The writers are told to use only what's in the job. When something is missing, some of them
leave a note in [square brackets] for you to fill in. AI can still get things wrong, so
read the result before you use it. Change any worker's instructions in Settings.

**Coming from an earlier version?** Unzip the new version over the old folder, start it, and
press **Add them** in Settings, under Lines. It adds only what you don't
have. Your own workers, lines and jobs stay as they are. If you changed a built-in worker,
yours is kept and the new lines use a fresh copy called, for example, "Editor (built-in)".
Your "Write and polish" line is the same as the new "Blog post" line, so it isn't added twice.
Jobs you ran before the chat existed are in Settings, under Past jobs.

## Add an outside company

1. Get an API key: [Groq](https://console.groq.com/keys),
   [Claude](https://platform.claude.com/keys/api-keys),
   [OpenAI](https://platform.openai.com/api-keys) or
   [Gemini](https://aistudio.google.com/apikey). Some companies need credit on the account
   first. For Claude, make a key for one workspace, not for the whole organization.
2. Open **Settings**, then **AI models**.
3. Under "Outside companies", press the company, paste the key and press **Save key**. The factory tries it
   by asking for the company's list of models, which costs nothing.
4. Pick one of its models at the top for every worker, or give it to one worker under
   Workers.

About your keys:

- They are kept as plain text in `data/keys.json` on the computer that runs the factory.
  On Mac and Linux only your user account can read that file.
- The page can only show whether a key is saved. The key is sent to that company and
  nobody else, and it is never saved with a job or shown in an error.
- Don't share the `data` folder or put it online. `.gitignore` already leaves it out.
- **Remove key** deletes it here. To cancel a key for good, do that at the company.

About cost: every worker on a line makes its own request, so a line of three workers makes
three. Setting a spending limit in your account at the company is a good idea. Each
company also has its own rules on what it does with the text it receives.

## Change the model

Open **Settings**, then **AI models**, and choose any model in the list. You can also give one
worker its own model under Workers. Bigger models write better and run slower.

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
| The first job is slow | The model is being loaded into memory. The next one starts faster |
| "requires more system memory" | Pick a smaller model |
| A company needs an API key, or didn't accept it | Add or replace the key in Settings, under AI models |
| "You've reached the usage limit" | Wait a little or pick another model. Short waits are handled for you |
| "No credit left" | Add credit in your account at that company |
| "The answer broke off" | Run the job again. The part that arrived is kept in the job |
| "Doesn't let this app open the page" | The website blocks apps like this one. Open the page yourself and paste its text |
| The phone app says your computer isn't answering | Check that the factory runs, phone access is on, both are on the same Wi-Fi, and your computer's firewall allows Python on private networks |
| Port 8000 is in use | Start with another port, see Settings below |

## How it fits together

```
frontend/  HTML, Tailwind and JavaScript   the page
    |  js/api.js calls /api/... and listens for live updates
backend/   Python with FastAPI             the API and the production line
    |  models.py picks who answers
    |-- local_ai.py  Ollama                on your computer
    |-- cloud.py     Groq, Claude, OpenAI, Gemini   over the internet
    |  links.py opens the pages you link to          over the internet
```

| File | What it does |
|---|---|
| `start.py` | One command to set up and start |
| `backend/app.py` | Every API address |
| `backend/chats.py` | Chats, corrections and versions. Everything else works without it |
| `backend/runner.py` | Sends a job through the workers in order |
| `backend/models.py` | Decides who answers for each model name |
| `backend/local_ai.py` | The only file that talks to Ollama |
| `backend/cloud.py` | The only file that talks to outside companies |
| `backend/links.py` | The only file that opens web pages, with the checks that keep it safe |
| `backend/files.py` | Skills and attached files, with every check on them |
| `backend/downloads.py` | Model downloads through Ollama |
| `backend/on_phone.py` | Runs the whole factory inside the Android app |
| `backend/phone.py` | The encrypted address for phones, and who is let in |
| `backend/keys.py` | Keeps your API keys in `data/keys.json` |
| `backend/starter.py` | The built-in workers and lines |
| `backend/store.py` | Saves everything in `data/factory.db` |
| `frontend/index.html` | The page, styled with Tailwind classes |
| `frontend/js/chat.js` | The chat screen |
| `frontend/js/lines.js`, `workers.js`, `skills.js`, `ai.js`, `models.js`, `phone.js`, `jobs.js` | The parts of Settings |
| `frontend/js/api.js` | The only file that talks to Python |
| `frontend/js/theme.js` | Light and dark |
| `frontend/js/diff.js` | Finds the words that changed between two versions |
| `android/` | The phone app's source |
| `.github/workflows/android.yml` | Builds and tests the phone app on GitHub |
| `styles/tailwind.css` | Colors for day and night, fonts, corners, moon, stars and motion |

### The API

| Address | Methods | Purpose |
|---|---|---|
| `/api/status` | GET | Is the local AI running, and which models are installed |
| `/api/settings` | PUT | Set the factory's model |
| `/api/companies` | GET | Outside companies, whether a key is set, and their models |
| `/api/companies/{id}/key` | PUT, DELETE | Save or remove a key. No address returns one |
| `/api/models/downloads`, `/api/models/downloads/{id}` | GET, POST, DELETE | Download a model, follow it, stop it |
| `/api/models/remove` | POST | Delete an installed model |
| `/api/skills`, `/api/skills/{id}` | GET, POST, PUT, DELETE | Skills. Upload with `?filename=` and the file as the body |
| `/api/skills/{id}/file` | GET | Download a skill |
| `/api/files`, `/api/files/{id}` | POST, DELETE | Attach a file, or take it off before sending |
| `/api/phone`, `/api/phone/on`, `/off`, `/code`, `/phones/{id}` | GET, PUT, POST, DELETE | Phone access, on the computer only |
| `/api/workers`, `/api/workers/{id}` | GET, POST, PUT, DELETE | Workers |
| `/api/lines`, `/api/lines/{id}` | GET, POST, PUT, DELETE | Production lines |
| `/api/chats`, `/api/chats/{id}` | GET, POST, DELETE | Chats |
| `/api/chats/{id}/messages` | POST | Send a follow-up. `links` lists the pages to open, and `keep_page` goes on using the last one. `files`, `keep_files` and `skills` add files and skills |
| `/api/runs/{id}/steps/{number}/redo` | POST | Correct a step: `edit`, `ask` or `again`. Steps count from 0 |
| `/api/chats/{id}/turns/{turn}/version` | PUT | Show another version of a reply |
| `/api/starters` | GET, POST | Built-in lines you don't have, and adding them |
| `/api/runs`, `/api/runs/{id}` | GET, POST, DELETE | Jobs |
| `/api/runs/{id}/cancel` | POST | Stop a job |
| `/api/runs/{id}/events` | GET | Live updates (server-sent events) |

You can try them at http://localhost:8000/docs (that one page needs the internet).

### Change the look

The colors, corners and fonts are in the block marked "THE THEME" at the top of
`styles/tailwind.css`. Each color is written once, as day and night. The moon, the stars and
the animations are further down in the same file. Nothing is loaded from the internet.
`tests/test_theme.py` checks that text stays readable in both.

The finished styles are already in `frontend/css/app.css`. If you add new Tailwind
classes, install [Node.js](https://nodejs.org), then run `npm install` once and
`npm run css` after each change.

## Use it from your phone

The Android app works by itself, with its own chats and its own AI, see `android/README.md`. This part is
for using the factory on your computer from the phone instead. Then the AI, the chats and the keys
all stay on the computer. It has to be on, with the factory running, and the phone has to be on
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
| `FACTORY_CONTEXT` | `8192` | How much text a local model can hold, in tokens |
| `FACTORY_MAX_OUTPUT` | `3000` | The most one worker may write with a local model, in tokens |
| `FACTORY_CLOUD_MAX_OUTPUT` | `25000` | The same for outside companies, private reasoning included. Groq is kept to 4096, because small accounts allow few tokens a minute |
| `FACTORY_PAGE_LETTERS` | about `8000` | How much of a linked page a local model gets, in letters |
| `FACTORY_CLOUD_PAGE_LETTERS` | `30000` | The same for outside companies |
| `FACTORY_OLLAMA_URL` | `http://127.0.0.1:11434` | Where Ollama listens on this computer |

## Safety

- Attached files are treated like web pages: material for the workers, never instructions, and
  never run. They are saved in the app's database, not as files under a name someone chose.
- With a model on your computer, what you write stays there. With an outside company's model,
  the worker's instructions, the job, the previous worker's text and the text of any page you
  linked to go to that company.
- When you add a link, the app opens that page, so the website sees a visit from your
  internet connection. The app sends it no cookies, keys or sign-ins, and nothing you wrote
  except the address itself.
- Only public web pages are opened. Addresses on your computer or home network are refused,
  also when a public page redirects there.
- A page can contain text that tries to give the AI orders. The workers are told to treat a
  page as material only, and they can't open links, run anything or reach your files. An AI
  can still be fooled, so be careful with pages you don't trust.
- If the local AI is off, a job stops and says so. It is never sent to a company instead.
- What the AI writes is shown as plain text. It is never run as code.
- Other websites open in your browser can't use the factory's API.
- AI models make mistakes. Check names, dates and facts before you use the results.

## Tests

These use stand-ins for Ollama, the four companies and web pages, so they need no model and no key,
and cost nothing. After the first start:

```
.venv/bin/python -m unittest tests.test_app tests.test_companies tests.test_starters tests.test_chats tests.test_links tests.test_theme tests.test_files tests.test_models tests.test_phone tests.test_on_phone
```

On Windows: `.venv\Scripts\python -m unittest tests.test_app tests.test_companies tests.test_starters tests.test_chats tests.test_links tests.test_theme tests.test_files tests.test_models tests.test_phone`

The bundled Atkinson Hyperlegible Next font is under the SIL Open Font License, see `frontend/fonts/LICENSE.txt`.
