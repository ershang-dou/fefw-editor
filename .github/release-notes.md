## Download

| File | For |
|---|---|
| **FEFW-Save-Editor-…-windows.zip** | Windows — no Python needed. Unzip anywhere and run `FEFW Save Editor.exe`. |
| **FEFW-Save-Editor-…-linux-x86_64.tar.gz** | Linux (glibc 2.35+: Arch, Fedora, Debian 12, Ubuntu 22.04 and newer) — no Python needed. Extract and run `./fefw-save-editor`. |
| **FEFW-Save-Editor-…-macos-arm64.zip** | macOS on Apple Silicon — no Python needed. Unzip and open `FEFW Save Editor.app` from that folder. |
| FEFW-Save-Editor-…-source.zip | Intel Macs and anyone with Python 3.10+: `pip install -r requirements.txt`, then `python editor.py`. |

**Close the game and back up your save folder first.** The first save next to
each slot also keeps the untouched original as `<slot>.bak`, and every save
after that keeps the copy it replaced as `<slot>.bak1`, `.bak2` and so on.

The `.exe` isn't code-signed, so Windows SmartScreen may say "Windows protected
your PC" — click *More info → Run anyway*. The Mac app isn't signed either:
Control-click `FEFW Save Editor.app` and choose Open the first time. Some
antivirus tools also flag PyInstaller-built programs by mistake; the source zip
is the same program if you'd rather run it with Python.

Settings and portraits are saved next to the `.exe`, the Linux binary, or the
Mac `.app`, so keep that folder writable (not `Program Files` or `/Applications`).
