# Agentic AI 102 for Android

One AI chat for anything, on your phone. **It needs no computer.** You type or add a photo, PDF, Word or
text file, and get an answer. The AI runs on the phone too, through Ollama, which is inside the app.
After its model is downloaded, it also answers without internet.

You can add your own key for Grok, OpenAI, Gemini, Claude or Groq as well. And if you have Agentic AI 102
on a computer, the app can use that one instead.

`../REPORT.md` says what was tested, and what wasn't.

## What you need

- Android 8.0 or newer, with a 64-bit processor (arm64). Nearly every phone from the last years has one.
- An up-to-date Android System WebView from Google Play.
- About 200 MB for the app, plus the size of each model, plus 1 GB that has to stay free.
- Memory for the model. The app suggests a small one when the phone has less than 8 GB.

| Model | Download | For phones with |
|---|---|---|
| `qwen3:0.6b` | 523 MB | 4 GB of memory. Quick, but it often gets facts wrong |
| `gemma3:1b` | 806 MB | 6 GB |
| `qwen3.5:2b-q4_K_M` | 1.9 GB | 8 GB or more. The app starts with this one there. It can look at pictures |
| `llama3.2:3b` | 2.0 GB | 8 GB or more |
| `qwen3.5:4b` | up to 4.0 GB | 12 GB or more, and patience. It can look at pictures |

The memory column is a careful guess. Any other small model from ollama.com can be typed by name.

## Install it

1. On the phone, download **agentic-ai-102.apk** from the repository's **Releases** page and open it.
2. Android asks whether this source may install apps. Allow it, install, and turn it off again.

**Updates:** releases with the lasting signature install over each other and keep the chats, models, keys and
settings. The release page says when a build has only a **throwaway signature**. Such a build is for trying
things out: later versions can't replace it or take over its chats.

**Earlier versions,** AI Factory and Agentic AI 102 up to 4.0, had other signatures. This version can't replace them
or take over their chats, so it installs beside them as an app of its own. Remove the old app yourself once you
don't need its chats any more, because that also deletes its models and frees their space.

## Start using it

[The manual](../frontend/manual.md) explains everything, and is inside the app too, under **Manual**. In short:

1. Open the app and say what it should call you, or skip that.
2. Press **Download it** to get the AI model. Use Wi-Fi, since models are big.
3. Ask anything. The plus adds photos and files, and the button beside Send changes the model.

You can use other apps while it works. Android then shows that Agentic AI 102 is still working.

**An outside company instead:** add your key under **AI models**, then choose one of its models.
The key stays in the app's private storage on the phone. Your messages then go to that company,
and it may charge you.

**A computer instead:** open **Settings**, then **Use a computer**, and type the address and
code from your computer's **Settings**, **Phone**. The two places keep separate chats. To come back,
choose **Use this phone alone**.

## How it works

| Part | What it does |
|---|---|
| `Engine.java` | Starts everything once, with Python from [Chaquopy](https://chaquo.com/chaquopy/) |
| `../backend/on_phone.py` | Runs the web server and Ollama on the phone, and lets only this app in |
| `MainActivity.java` | Shows the splash screen and the page, picks and saves files, and switches to a computer and back |
| `WorkService.java` | Keeps an answer or a download going while another app is open |
| `Pairing.java`, `Pinned.java`, `Tunnel.java`, `Keep.java` | The encrypted connection to a computer |
| `signing_key.py` | Makes the lasting key for releases from the repository's secret |
| `parts/build_ollama.sh` | Builds Ollama and its model runner for Android, from Ollama's own source |
| `parts/build_wheels.sh` | Builds the two Python packages that have no Android version on PyPI |

The app's own server listens at 127.0.0.1 on the phone, never on the network, and needs a secret that is
new at every start. Ollama inside the app listens there too, but it has no secret of its own.
Another app on the same phone could find and use it, though not read your chats, which it doesn't keep.

## Permissions

| Permission | Why |
|---|---|
| Internet | To download models, open links, and reach a company or your computer |
| See network state | To try again when the Wi-Fi comes back |
| Run in the foreground, for data | To finish an answer or a download while you use another app |

Files are picked and saved through Android's own screens, so the app has no access to your
storage. Plain http is only allowed inside the phone itself. No address, key or token is in the APK.

The app targets Android 15 (API 35). From API 37 on, an app also has to ask for the
[local network permission](https://developer.android.com/privacy-and-security/local-network-permission)
to reach a computer, so add that before raising `targetSdk`.

## Build it on GitHub

`.github/workflows/android.yml` does this on GitHub's own computers after every push, or when
you press **Run workflow** under **Actions**, **Android app**. In a public repository, anyone can
see the code, the logs and the results, so never add keys or your `data` folder.

- **Python tests:** all the tests of the program itself, a try in a real browser, and about 40 questions to a real model.
- **Ollama** and **Python packages for Android:** built once, and kept until their files change.
- **Build the APK:** one for phones and one for the emulator, with checks of what is inside, unit
  tests and lint. This APK has a throwaway signature.
- **Try the app on an emulator:** downloads a real model and chats with it on the emulator,
  also without internet, and then tries the connection to a computer.

To put a finished APK on the **Releases** page, open **Actions**, **Release the APK**, press **Run
workflow**, and give the number at the end of the finished run's address and a version, like
`v4.1-test1`. It takes only a run where everything passed.

**The lasting signature** comes from a secret of the repository called `SIGNING_PASSWORD` (**Settings**,
**Secrets and variables**, **Actions**): a random password of 24 letters and numbers or more. Keep a copy in a
password manager. Whoever has it can make updates that phones accept, and without it nobody can. The
workflow stops when the password makes another key than the one in `signed-by.txt`.

## Build it on your own computer

You need Linux (or WSL on Windows) for the parts, Python 3.13, Java 17, Go, Rust, CMake, Ninja, and the
Android SDK with NDK 29.0.14206865. In this folder, with `ANDROID_HOME` set:

```
bash parts/build_ollama.sh arm64-v8a app/src/phone/jniLibs/arm64-v8a
python3.13 -m pip install maturin==1.17.1
bash parts/build_wheels.sh parts/wheels
rm app/src/phone/jniLibs/arm64-v8a/*.txt
sh gradlew assemblePhoneDebug
```

The file is `app/build/outputs/apk/phone/debug/app-phone-debug.apk`.
