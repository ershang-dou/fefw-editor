## What's new

- **Mac app.** Portraits and Chinese data stay inside `FEFW Save Editor.app`, so they still load when macOS relocates an unsigned app. Switching language reopens the app. Settings are saved in `~/Library/Application Support/Fortune's Weave Save Editor`.
- **Support rank A.** The Chinese name table keeps the letter A; it is no longer shown as 只要.
- **Simplified Chinese interface.** Switch with the 中文 / EN button in the header. Character, class, item, skill, mount and place names use the game's own Chinese text. A Chinese README is included.
- **Character portraits.** Named characters show their portrait beside the name in unit lists, Supports, Classes, Mounts and Add Unit. Stable and battalion rows show the rider who carries them.
- **Apple Silicon Mac build.** Unzip and open `FEFW Save Editor.app` — no Python needed. Intel Macs still use the source zip.
- Progress windows stay open during long convoy and support edits so the editor does not look frozen.

Also included from recent work: mounts and bonds, Notable Deeds and Karma, class checklists, drag-and-drop items, and bulk convoy adds.

## 更新内容

- **Mac 应用。** 头像和中文数据打包在 `FEFW Save Editor.app` 内，系统转移未签名应用后仍能加载。切换语言会重新打开应用。设置保存在 `~/Library/Application Support/Fortune's Weave Save Editor`。
- **支援等级 A。** 中文名称表保留字母 A，不再显示成「只要」。
- **简体中文界面。** 标题栏点「中文 / EN」即可切换。角色、兵种、道具、技能、坐骑和地名采用游戏官方中文。附带中文 README。
- **角色头像。** 单位列表、支援、兵种、坐骑与添加单位等处，具名角色名称旁显示头像；厩舍与营部行显示携带者。
- **Apple 芯片 Mac 包。** 解压后打开 `FEFW Save Editor.app`，无需安装 Python。Intel Mac 请使用源码包。
- 批量编辑道具袋或支援时会显示进度，界面不再长时间无响应。

## Download

| File | For |
|---|---|
| **FEFW-Save-Editor-…-windows.zip** | Windows — no Python needed. Unzip anywhere and run `FEFW Save Editor.exe`. |
| **FEFW-Save-Editor-…-linux-x86_64.tar.gz** | Linux (glibc 2.35+: Arch, Fedora, Debian 12, Ubuntu 22.04 and newer) — no Python needed. Extract and run `./fefw-save-editor`. |
| **FEFW-Save-Editor-…-macos-arm64.zip** | macOS on Apple Silicon — no Python needed. Unzip and open `FEFW Save Editor.app`. Portraits and Chinese data are inside the app. |
| FEFW-Save-Editor-…-source.zip | Intel Macs and anyone with Python 3.10+: `pip install -r requirements.txt`, then `python editor.py`. |

**Close the game and back up your save folder first.** The first save next to
each slot also keeps the untouched original as `<slot>.bak`, and every save
after that keeps the copy it replaced as `<slot>.bak1`, `.bak2` and so on.

The `.exe` isn't code-signed, so Windows SmartScreen may say "Windows protected
your PC" — click *More info → Run anyway*. The Mac app isn't signed either:
Control-click `FEFW Save Editor.app` and choose Open the first time. Some
antivirus tools also flag PyInstaller-built programs by mistake; the source zip
is the same program if you'd rather run it with Python.

Portraits ship inside the program. Settings are saved next to the Windows /
Linux binary, or in `~/Library/Application Support/Fortune's Weave Save Editor`
on Mac — keep that folder writable (not `Program Files`).
