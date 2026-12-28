# AI Factory for Android

This app is the whole factory on your phone. **It needs no computer.** The chat, the lines of
workers, skills, files, links and dark mode are the same as on a computer, because the app runs
the same program. The AI runs on the phone too, through Ollama, which is inside the app. After a
model is downloaded, it also answers without internet.

You can add your own key for Groq, Claude, OpenAI or Gemini as well. And if you have AI Factory
on a computer, the app can use that one instead.

`../REPORT.md` says what was tested, and what wasn't.

## What you need

- Android 8.0 or newer, with a 64-bit processor (arm64). Nearly every phone from the last years has one.
- An up-to-date Android System WebView from Google Play.
- About 200 MB for the app, plus the size of each model, plus 1 GB that has to stay free.
- Memory for the model. The app suggests a small one when the phone has less than 8 GB.

| Model | Download | For phones with |
|---|---|---|
| `qwen3:0.6b` | 523 MB | 4 GB of memory. Quick, but it makes many mistakes |
| `gemma3:1b` | 806 MB | 6 GB |
| `qwen3.5:2b-q4_K_M` | 1.9 GB | 8 GB or more. The app starts with this one there |
| `llama3.2:3b` | 2.0 GB | 8 GB or more |
| `qwen3.5:4b` | up to 4.0 GB | 12 GB or more, and patience |

The memory column is a careful guess. Any other small model from ollama.com can be typed by name.

## Install it

1. On the phone, download **ai-factory-debug.apk** from the repository's **Releases** page and open it.
2. Android asks whether this source may install apps. Allow it, install, and turn it off again.

If an older test build is installed, remove it first, because each build has a new signature.
**Removing the app deletes its chats, skills, keys and models from the phone.**

## Start using it

1. Open the app. The first start takes a little longer.
2. Open the menu, **Settings**, then **AI models**, and download a model. Use Wi-Fi, since models are big.
3. Go back to the chat and write a message. **Quick answer** uses one worker, so it is the
   fastest. The other choices use two or three workers, one after the other.

You can use other apps while it works. Android then shows that AI Factory is still working.

**An outside company instead:** add your key under **AI models**, then choose one of its models.
The key stays in the app's private storage on the phone. Your messages then go to that company,
and it may charge you.

**A computer instead:** open **Settings**, then **Use a computer**, and type the address and
code from your computer's **Settings**, **Phone**. The two places keep separate chats. To come back,
choose **Use this phone alone**.

## How it works

| Part | What it does |
|---|---|
| `Engine.java` | Starts the factory once, with Python from [Chaquopy](https://chaquo.com/chaquopy/) |
| `../backend/on_phone.py` | Runs the web server and Ollama on the phone, and lets only this app in |
| `MainActivity.java` | Shows the page, picks and saves files, and switches to a computer and back |
| `WorkService.java` | Keeps an answer or a download going while another app is open |
| `Pairing.java`, `Pinned.java`, `Keep.java` | The encrypted connection to a computer |
| `parts/build_ollama.sh` | Builds Ollama and its model runner for Android, from Ollama's own source |
| `parts/build_wheels.sh` | Builds the two Python packages that have no Android version on PyPI |

The factory listens at 127.0.0.1 on the phone, never on the network, and needs a secret that is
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

- **Python tests:** all the tests of the factory itself.
- **Ollama** and **Python packages for Android:** built once, and kept until their files change.
- **Build the APK:** one for phones and one for the emulator, with checks of what is inside, unit
  tests and lint.
- **Try the app on an emulator:** downloads a real model and chats with it on the emulator,
  also without internet, and then tries the connection to a computer.

To put a finished APK on the **Releases** page, open **Actions**, **Release the APK**, press **Run
workflow**, and give the number at the end of the finished run's address and a version, like
`v2.0-test2`. It takes only a run where everything passed.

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
