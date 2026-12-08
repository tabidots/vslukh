# Vslukh (Вслух, "Aloud")

Select Russian text in the browser, and press a single hotkey to:

1. restore missing **ё** in the selection, and
2. hear it read aloud by [Silero](https://github.com/snakers4/silero-models), whose voice quality and correctness of stress placement is on par with Yandex Translate's closed-source TTS.

Restoring **ё** is not only helpful for human reading (especially for non-native speakers), but the native macOS Look Up popover and Dictionary.app work are *ё-sensitive*. ([My own dictionary site](http://slovarish.com) is *ё-insensitive*, but on desktop, the Look Up popover can be faster.)

A small local FastAPI server does the heavy lifting (TTS, stress, text cleanup, playback). A minimal Chromium extension just collects the selection and talks to it. Personal tool, no cloud services. Originally written for and tested on macOS; other OSes are supported, but not tested.

- [What it does](#what-it-does)
- [Rationale and who this is for](#rationale-and-who-this-is-for)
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

## Rationale and who this is for

I am an intermediate Russian learner who is always looking for ways to make learning more efficient without making it more mechanical. Like all Russian learners, I struggle with word stress, but now generally only with words whose roots are unfamiliar or words with unexpected mobile stress.

There are extensions that will add stress marks to all the text on the active webpage in place, but

First, this adds a lot of unnecessary **visual noise**. You don't need to see stress markings on wordforms you already know. It is enough to be able to hover over an unfamiliar word (or one you aren't confident about) and see its stress in a popup, such as the macOS native Dicionary.app widget.

Second, there is a tradeoff between **efficiency vs. precision**. It is easy to make a program that pulls stress candidates from a dictionary and rewrites the text in place. However, there are many ambiguous words that require a more sophisticated model.

On top of that, a naive program is apt to *add* noise by introducing ambiguity where it does exist, but a human wouldn't perceive it. For example, in an article about cooking, RussianGram marks *блюду* as `блю́ду|блюду́` ( = "to the dish / I guard).

It may be more efficient (and also good listening practice) to simply have TTS read the sentence or paragraph out loud. Now, this requires a TTS model that is both sophisticated and lightweight. That's where Silero comes in. It is purpose-built for Russian (and other languages from that part of the world) and its output, to my ears, is on par with Yandex Translate's closed-source TTS.

Silero's rate of speech is rather fast, but for checking stress, it's not a problem, and Vslukh caches the generated audio for you, so it costs nothing to play back the same text as many times as you want.

However, there is one problem that still causes downstream problems for everything, including the *human* processing (at least for this non-native speaker), and that is the use of **е** instead of **ё** in the majority of cases. To cite a real example, Dictionary.app is ё-sensitive and fails to look up *тушеный*. Without `silero-stress`, the Silero `v5_6_ru` automatic stressor pronounces it *ту́шеный*.

In this instance, there is actually only one possible answer, *тушёный*, so this result is not really excusable.

Overall performance (including non-native Russian-speaking human reading performance) can be improved if the **ё**'s can be given back their rightful place in the text. This is especially important for

- participles (*озву́ченный, укра́шенный* but *совершённый, освещённый*)
- short forms of adjectives and participles (*силён*; *совершены́, освещены́*)
- participle-like adjectives (*жа́реный, кра́шеный* but *варёный, сушёный, тушёный, копчёный*)

Thankfully, `silero-stress` is up to the task and fits seamlessly into the processing pipeline, giving you the best of both worlds: easily readable text and correct audio.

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

- macOS, Linux, or Windows. Playback uses `afplay`, `paplay`/`aplay`/`ffplay`/`mpv`, or PowerShell, whichever is available.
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

(For Windows users, the `venv` activation command is `.venv\Scripts\activate`.)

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

On macOS, a launchd agent keeps it running. Save as `~/Library/LaunchAgents/local.vslukh.plist`, adjusting the paths:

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

On Linux, a `systemd` user unit with the same `ExecStart` does the job.

On Windows, put a shortcut to `.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8765` in `shell:startup`, or use Task Scheduler.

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

- **Text nodes only**: This isn't a major issue, but ё can only be restored in text nodes, so that excludes `<input>`/`<textarea>` elements, Chrome's PDF viewer and closed shadow DOM. Frameworks that re-render a paragraph can overwrite the edit. Only the top frame is handled.
- **Homographs**: only as good as `silero-stress` is in context.
- **Platforms**: Only tested on macOS. Playback on other systems is auto-detected, and can be overridden via `PLAYER` in `server.py`.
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
