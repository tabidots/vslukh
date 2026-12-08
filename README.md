# Vslukh (Вслух, "Aloud")

Select Russian text in the browser, and press a single hotkey to:

1. restore missing **ё** in the selection, and
2. hear it read aloud by [Silero](https://github.com/snakers4/silero-models).

Restoring **ё** is not only helpful for human reading (especially for non-native speakers), but the native macOS Look Up popover and Dictionary.app work are *ё-sensitive*. ([My own dictionary site](http://slovarish.com) is *ё-insensitive*, but on desktop, the Look Up popover can be faster.)

A small local FastAPI server does the heavy lifting (TTS, stress, text cleanup, playback). A minimal Chromium extension just collects the selection and talks to it. Personal tool, no cloud services. macOS only for now; feel free to make a PR with compatibilty for other OSes.

- [What it does](#what-it-does)
- [How it fits together](#how-it-fits-together)
- [Requirements](#requirements)
- [Setup](#setup)
  - [1. Server](#1-server)
  - [2. Extension](#2-extension)
  - [3. Background service (optional)](#3-run-the-server-in-the-background-optional)
- [Usage](#usage)
- [Configuration](#configuration)
- [Limitations](#limitations)
- [Layout](#layout)
- [Credits](#credits)

## What it does

- **Speak (`⌘⇧2`)**: synthesizes the selection with Silero `v5_6_ru` and plays it, while also restoring ё in place. Audio is cached on disk, so pressing the key again on an unchanged selection replays instantly without regenerating.
- **ё restoration uses context**: the accentor sees the surrounding sentence, not just the selected word, so homographs like *все/всё* resolve the way the model resolves them in running text.
- **In-place DOM edit**: only the individual `е` characters are replaced via `Text.replaceData`, so links, `<em>`, and other markup inside the selection are untouched.
- **Stress**: [`silero-stress`](https://pypi.org/project/silero-stress/) marks stress before synthesis (Silero's built-in auto-stress mispronounces words like *вьетнамских*). A hand-maintained override table fixes remaining cases.
- **Numbers and Latin**: numbers are spelled out by [`rutextnorm`](https://pypi.org/project/rutextnorm/) and Latin-script words are pronounced with a "best guess."

## How it fits together

```
 Chromium extension (background.js)             FastAPI server (127.0.0.1:8765)

 ⌘⇧2: collect selection + surrounding text
   │
   ├─ POST /speak {text} ──────────────────▶ normalize → stress → fixes
   │   (fire and forget)                      → split → Silero → cache → afplay
   │
   ├─ POST /yo {text, context, offset} ────▶ accentor on the sentence context
   │◀─ offsets of е that should be ё ─────── 
   │
   └─ replace those characters in the DOM, restore the selection

 ⌘⇧0: POST /stop ──────────────────────────▶ terminate afplay
```

Both endpoints share one accentor, with its results cached in memory. The audio cache key is a hash of the *processed* text (after normalization, stress and overrides), so the selection hits the same file with or without ё.

## Requirements

- macOS (playback uses `afplay`)
- Python 3 with PyTorch (CPU is fast enough, faster than real time)
- Chrome or another Chromium browser, such as Vivaldi

## Setup

### 1. Server

Clone the repo, then if you have `uv` installed:


```bash
uv venv && source .venv/bin/activate
uv pip install torch silero silero-stress rutextnorm soundfile fastapi uvicorn
```

If not:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install torch silero silero-stress rutextnorm soundfile fastapi uvicorn
```

Then run:

```bash
uvicorn server:app --host 127.0.0.1 --port 8765
```

The first start downloads the Silero model, so give it a moment. Keep it bound to `127.0.0.1`.

Quick check that it works without the extension:

```bash
curl -X POST localhost:8765/speak -H 'Content-Type: application/json' \
     -d '{"text":"Привет, как дела?"}'
```

### 2. Extension

1. Open `chrome://extensions` and enable **Developer mode**.
2. **Load unpacked** and pick the `extension/` folder.
3. Check or change the hotkeys at `chrome://extensions/shortcuts`.
4. Reload the extension after any edit to `manifest.json` or `background.js`.

### 3. Run the server in the background (optional)

A launchd agent keeps it running. Save as `~/Library/LaunchAgents/local.vslukh.plist`, adjusting the paths:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>local.vslukh</string>
  <key>ProgramArguments</key>
  <array>
    <string>/path/to/.venv/bin/python</string>
    <string>-m</string><string>uvicorn</string>
    <string>server:app</string>
    <string>--host</string><string>127.0.0.1</string>
    <string>--port</string><string>8765</string>
  </array>
  <key>WorkingDirectory</key><string>/path/to/vslukh</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict>
</plist>
```

```bash
launchctl load ~/Library/LaunchAgents/local.vslukh.plist
```

## Usage

Select text on a page, then press `⌘⇧2` to restore ё in the selection and speak it. Pressing `⌘⇧2` again on the same selection will replay from the cache. Press `⌘⇧0` to stop playback.

The default Look Up shortcut is `⌘⌥D`. For best results, set **Oxford Russian Dictionary** *(Русско-английский / Англо-русский)* as the main (topmost) dictionary source in Dictionary.app → Settings.

## Configuration

- **Voice, sample rate, pause length**: constants near the top of `server.py` (`xenia` by default; `v5_6_ru` also offers `aidar`, `baya`, `kseniya`, `eugene`).
- **Stress overrides**: `stress_fixes.txt`, one `wrong right` pair per line (tab-separated), keyed on the exact (wrong) output of `silero-stress`:

  ```
  # wrong-stressed   corrected
  зан+ялся           занялс+я
  ```

  Inflections need their own lines. Changed entries need no cache handling, because the stress marks are part of the hashed text.
- **Cache**: `~/.cache/silero`; files more than one week old are wiped on startup.

## Limitations

- **Pages**: no text nodes means no ё edit. That covers `<input>`/`<textarea>`, Chrome's PDF viewer and closed shadow DOM. Frameworks that re-render a paragraph can overwrite the edit. Only the top frame is handled.
- **Numbers**: the normalizer picks a case for the spelled-out number, and it can be wrong on subtle constructions.
- **Homographs**: only as good as `silero-stress` is in context.
- **Platform**: `afplay` is macOS-specific. On other systems, swap the playback call.
- **Not a public tool**: no auth, no CORS, no packaging. Server and extension are meant to run on one machine.

## Layout

```
server.py            FastAPI app: /speak, /yo, /stop
stress_fixes.txt     stress override table
extension/
  manifest.json      MV3; commands, host permission for 127.0.0.1:8765
  background.js      selection collection, DOM edit, server calls
```

## Credits

[Silero models](https://github.com/snakers4/silero-models), [silero-stress](https://pypi.org/project/silero-stress/), [rutextnorm](https://pypi.org/project/rutextnorm/).
