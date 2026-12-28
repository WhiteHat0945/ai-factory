# AI Factory for Android

This small app shows the factory running on your computer. It holds no AI, chats or company
keys. It remembers only the computer's address, its certificate's fingerprint and a token for
this phone, which is encrypted with a key that Android keeps.

**State on December 28, 2026: built on GitHub and tried on an emulator with Android 15.** It
installed, connected, chatted, attached a file, stayed connected after a restart and came back
after a lost connection, with a stand-in for the AI. It hasn't run on a real phone, and saving a
file from the app to the phone hasn't been tried. See `REPORT.md` for all results.

## What you need

- To build: a GitHub account, or a computer with [Android Studio](https://developer.android.com/studio), which
  includes Java and can install the Android SDK. Allow several GB of free disk space.
- To use: Android 8.0 or newer, with an up-to-date Android System WebView from Google Play.

## Build the APK on GitHub

`.github/workflows/android.yml` does this on GitHub's own computers after every push, or when
you press **Run workflow** under **Actions**, **Android app**.
In a private repository, the builds use your account's GitHub Actions minutes. In a public one, anyone
can see the code, the logs and the results, so never add keys or your `data` folder.

It has three parts. If one fails, the run is marked as failed.

- **Python tests:** all the tests of the factory itself.
- **Build the APK:** builds it, checks its signature, permissions and contents, and keeps it. The
  unit tests and lint run after that, so a failure there doesn't hold back the APK.
- **Try the app on an emulator:** installs the APK on a pretend phone with Android 15 and
  goes through connecting, chatting, attaching a file, restarting and losing the connection.
  The AI is a stand-in. Pictures and the log are kept.

To get the APK, open the finished run and download **ai-factory-debug.apk** under **Artifacts**.
It stays there for 30 days.

To put that APK on the repository's **Releases** page, open **Actions**, **Release the APK**, press **Run
workflow**, and give the number at the end of the finished run's address and a version, like
`v1.0-test2`. It takes only a run where everything passed.

Each build on GitHub signs the app with a new debug key. Android won't install one over
another, so remove the old app first and connect again. Nothing is lost, because your chats are on the computer.

## Build the APK on your own computer

1. In Android Studio, choose **Open** and pick this `android` folder. Let it download what it
   asks for. That includes accepting Google's licence for the SDK.
2. Open the **Build** menu and choose the entry that builds an APK.

Or in a terminal, with Java 17 or newer, the SDK installed and `ANDROID_HOME` set to its folder:

```
sh gradlew assembleDebug testDebugUnitTest lintDebug
```

On Windows, use `.\gradlew.bat` in place of `sh gradlew`.

The file is `app/build/outputs/apk/debug/app-debug.apk`. It is signed with a debug key made on
your computer, which is fine for your own phone and not for an app store.

## Install it

1. Copy the APK to the phone and open it.
2. Android asks whether this source may install apps. Allow it, install, and turn it off again.

Or with a cable and USB debugging on: `adb install app-debug.apk`.

## Connect it

1. On the computer, start the factory. Open Settings, then Phone, turn on phone access and press
   **Show a code**.
2. On the phone, type the address and the code.

Ollama is set up on the computer, in the factory's own settings. The phone never talks to Ollama
directly, so Ollama doesn't have to be opened to your network.

## Permissions

| Permission | Why |
|---|---|
| Internet | To reach your computer |
| See network state | To try again when the Wi-Fi comes back |

Files are picked and saved through Android's own screens, so the app has no access to your
storage. Plain http is switched off. No address, key or token is in the source.

The app targets Android 15 (API 35). From API 37 on, an app also has to ask for the
[local network permission](https://developer.android.com/privacy-and-security/local-network-permission),
so add that before raising `targetSdk`.
