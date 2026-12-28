# Report: AI Factory 3, one chat for anything

December 28, 2026. "Stand-in" means a small program that answers the way Ollama or a company does.
What ran with a real AI model is marked as such in part 4.

## 1. Summary of all changes

**One chat for anything**
- There is no category to pick. The app works out from the words and files what kind of message it is (code,
  sums, translation, summary, writing, ideas, explaining, a picture, or just a question). This is done with
  rules, not with a second request to the AI, so it doesn't make answers slower.
- **Why the alphabet question went wrong:** version 2 told the AI that it was "one worker on a production line"
  with "your step" to do. Small models mixed that up with the question. With the same instructions, the
  smallest model answered "How many days are in a leap year" on a test computer with "None of the steps
  mentioned in the query are provided". The new instructions are three plain sentences with no such talk, and
  the chat is sent as real back-and-forth messages.
- The second photo was read this way: keep its look, with the moon beside the heading, and drop the buttons.

**Chats**
- Titles are made from the first message at once, and then by the AI on the device after its first answer.
- Rename, delete with a question first, and a list grouped by day, with search.
- Chats, titles, the light or dark choice, the model and the skills are kept after a restart.

**Look**
- New icon: the moon behind the saw-tooth roof of a factory. It is used in the app, the browser and the
  splash screen, with a one-color version for themed icons.
- Splash screen: the moon rises behind the roof in under a second, the name comes in, and it fades into the chat
  as soon as the chat is ready. It never waits longer than the start itself takes. It follows light and dark.
- Night: stars of different sizes that twinkle at random. Day: slow clouds and a few far birds.
- The Lines and Workers screens and the row of choices are gone. Settings has AI models and Skills, and on a
  computer also Phone.
- Answers show headings, lists, tables and code blocks. Sums in LaTeX are shown in ordinary signs.

**Android**
- The model can be downloaded from the start page with one press, with its progress.
- Back first closes what is open (list, menu, dialog, settings) before it leaves the app.
- Releases can have a lasting signature, so that later versions install over them and keep everything. That
  needs the secret described in part 3. Until it is there, only test builds with a throwaway signature are possible,
  and their chats can't move to a later version.

## 2. The three features

1. **Edit, regenerate and copy.** Edit any earlier message, get another answer, and copy a message, an answer or a
   block of code. Nothing is overwritten: each version keeps the messages that followed it, and arrows go
   back and forth. A check mark and a short "Copied" confirm it.
2. **Files.** Up to four pictures, PDFs, Word files or text files in a message, with previews and progress. The
   contents decide what a file is. Long documents are cut to the parts that fit the question.
3. **Search.** Finds chats by title, messages and answers, marks the words, and opens the chat at that place.

## 3. Dependencies and settings

- **One new package:** `pypdf` 7.4 (BSD licence), which reads the text of PDFs. It has no compiled parts. Word files
  and everything on the page need no new package.
- **New app id** `app.aifactory.chat`. Versions 1 and 2 were signed with keys that are gone, so Android can't
  update them. Version 3 installs beside them, and nothing on the phone is deleted.
- **New repository secret** `SIGNING_PASSWORD` for the lasting signature, see `android/README.md`. The signing step has
  not run yet.
- **New setting** `FACTORY_HISTORY`: how much of a chat goes along with a new message.
- Saved data keeps its format. A computer that updates keeps its chats, skills, keys, lines and workers. Old
  replies by a line of workers still show every step and can still be corrected.
- New files: `backend/assistant.py`, `conversation.py`, `readers.py`; `frontend/js/turns.js`, `side.js`, `attach.js`,
  `markdown.js`, `sky.js`, `correct.js`; `android/signing_key.py`; `tests/test_assistant.py`, `try_page.py`,
  `ask_real_model.py`, `samples.py`. Removed: `frontend/js/lines.js`, `workers.js`.

## 4. Test results

GitHub runs all of this after every change. The same checks have to pass on `main` before a release is made.

| What | How | Result |
|---|---|---|
| Python tests | Stand-ins for Ollama and the companies | All passed |
| The page in Google Chrome, phone and computer size | Stand-in for Ollama | 12 of 12 |
| Everyday questions | **Real model** `qwen3.5:2b-q4_K_M` on a GitHub computer | 39 of 41 counted as right on the final build, 40 in an earlier run |
| The same questions | **Real model** `qwen3:0.6b` | Many wrong, so the app warns about it |
| The app on an emulator, Android 15 | **Real model** for everything that asks the AI | 28 of 28 |

- The questions cover facts, sums, translation, code, writing, ideas, follow-ups, a long document and a picture. "How
  many letter in the alphabet?" was answered "There are 26 letters in the English alphabet."
- A question counts as right when the expected word is in the answer. That is a rough measure: a recipe
  "for 10 people" counted, though the amounts hadn't been raised.
- The wrong ones were about Tagalog: the word for "Good morning", and a question in Tagalog about the capital of the
  Philippines, which was once answered with a time of day. In English it answered Manila.
- On the emulator: install, both splash screens, downloading the model, plain questions, a follow-up,
  answering with the internet off, going on in the background, a text file, a PDF, a picture, a web page,
  installing the same app again over itself with everything kept, and connecting to a computer.
- In some emulator runs, the page seemed half empty after switching between phone and computer. A closer look, with 28
  round trips, showed that the page was complete and that the tool reading the emulator's screen had an old copy. The
  check now opens the app again in that case. While looking for this, the connection to a computer was also made
  simpler and stricter: a small encrypted tunnel in the app checks the computer's certificate itself (`Tunnel.java`).
- An outside company was only tested with a stand-in.

## 5. The APK

`ai-factory.apk`, 55 MB, version 3.0, is on the repository's **Releases** page as **v3.0-test1**, from GitHub build
52324558337. SHA-256: `1f83dd7bca243cde8da5592aa48633ddfc028b9ba3b2d95ec262e1e97a011778`. It is for 64-bit phones
(arm64) with Android 8.0 or newer. The emulator ran the x86_64 build of the same code, because GitHub's computers can't run
the arm64 one.

**It has a throwaway signature.** A later version can't install over it, and its chats and models can't move there.

## 6. Limits, and what was not tested

- **Not tested:** this version on a real phone. Version 2 did run on a Poco F5. Also not tested: how fast version 3
  is there, battery use, other Android versions than 15, TalkBack, and a real key of an outside company.
- **Old chats:** the chats and models of the installed version 2 can't be moved over. They stay in the old app.
- **Small models make mistakes.** `qwen3.5:2b` was right on most test questions, not on all. `qwen3:0.6b` often gets
  facts wrong, whatever it is told, so it should only be used on phones with little memory.
- **Pictures** need a model that can see, such as `qwen3.5:2b-q4_K_M`. On a phone's processor this takes longer
  than text. HEIC photos can't be opened. The app doesn't take photos itself.
- **PDFs** without text (scans) are refused with a reason. Tables and layout in a PDF are lost, because only its words
  are read.
- **Long documents:** the model sees the parts that share words with the question. A question in other words than the
  document's can miss the right part.
- **Tagalog** and other languages are weaker than English with small models. See part 4.
- **"Research"** means what the model knows and the links you add. The app doesn't search the web. That would need a
  search service with its own key.
- **Titles by the AI** are only made with a model on the device. With an outside company, the title comes from
  your first message, so it costs nothing extra.
- Chats stay on the device they were made on. Moving them between a phone and a computer would need a sync
  service or an export, and neither exists yet.
