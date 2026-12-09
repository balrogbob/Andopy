# Andopy

A free and open-source Python IDE for Android: write, run and debug Python 3 directly on your phone or tablet.

No ads, no accounts, no "premium" packages. Licensed under Apache 2.0.

## Features

- **Code editor** with Python syntax highlighting, line numbers, auto-indent, bracket and quote pairing, undo/redo, find and replace, word wrap and adjustable text size.
- **Symbol bar** above the keyboard for the characters that are awkward to type on a phone (`( ) : = " [ ] { }` and Tab).
- **Run** any script with one tap. Output appears in an interactive console that supports `input()`, coloured error tracebacks, Ctrl-C (interrupt), Ctrl-D (end of input) and stopping a stuck program.
- **Python console (REPL)** for trying things out interactively.
- **Packages:** install, uninstall and list packages with pip from inside the app. Pure-Python packages from PyPI install anywhere. Packages with native code (numpy, pandas, pillow…) need Android builds; the app points pip at [Chaquopy's package index](https://chaquo.com/pypi-13.1/) by default.
- **Files:** a file browser for your workspace (create, rename and delete files and folders), plus opening and saving any file on the device through Android's file picker. "Open with Andopy" works from file managers.
- Every program runs in its own process with a fresh interpreter, so a crash or infinite loop can never take the editor down with it.

Python 3.13 is provided by [Chaquopy](https://github.com/chaquo/chaquopy) (MIT license). The editor is [Sora Editor](https://github.com/Rosemoe/sora-editor) (LGPL 2.1) with the MagicPython TextMate grammar (MIT license).

## Download

Every push is built by GitHub Actions. Open the [Actions tab](../../actions), choose the latest successful **Build APK** run and download the `andopy-debug-apk` artifact. Unzip it and install the APK (Android 7.0 or newer, 64-bit ARM or x86_64).

## Building

Requirements:

- JDK 17
- Android SDK (Android Studio installs it; set `ANDROID_HOME` or create `local.properties` with `sdk.dir=...`)
- **Python 3.13** on your `PATH` (Chaquopy uses it at build time to install pip into the app)

```sh
./gradlew assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
```

## How it works

| Part | File |
| --- | --- |
| Editor screen, file browser, menus | `app/src/main/java/io/github/balrogbob/andopy/MainActivity.kt` |
| Console screen (runs in the `:runner` process) | `ConsoleActivity.kt` |
| stdin/stdout bridge between Python and the console | `ConsoleBridge.kt`, `app/src/main/python/andopy_runner.py` |
| Syntax highlighting setup | `EditorSetup.kt`, `app/src/main/assets/textmate/` |
| Example scripts copied into the workspace on first start | `app/src/main/assets/examples/` |

Your scripts live in `Android/data/io.github.balrogbob.andopy/files/projects` on the device storage. Packages installed with pip go into the app's private storage.

## Roadmap

Ideas for future work:

- Code completion and inline errors (Jedi, or a language server)
- Tabs for several open files
- Light theme and theme selection
- Graphics output: matplotlib plots shown in the app, turtle, a simple GUI toolkit (Kivy or similar)
- Bundled scientific packages for offline use
- Git integration
- Projects with a configurable entry point
- A signed release build published on GitHub Releases / F-Droid

## License

Apache License 2.0. See [LICENSE](LICENSE).
