# Hello World

A minimal Android app. Its screen shows only "Hello World :)". Version 6 shows one line, and each version
after it adds one more. The lines are in `app/src/main/res/layout/activity_main.xml`.

## Build it

You need JDK 17 or newer and the Android SDK with platform 36.

```
./gradlew assembleDebug
```

The APK is then in `app/build/outputs/apk/debug`. It installs on Android 8.0 and newer.

Copyright © 2026 Arjunren Von. See [LICENSE.md](LICENSE.md).
