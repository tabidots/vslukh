import time
import hashlib
import pathlib
import re
import subprocess
import soundfile as sf
import torch
import sys
import shutil
from fastapi import FastAPI
from rutextnorm import normalize_russian
from pydantic import BaseModel
from silero import silero_tts
from silero_stress import load_accentor
from functools import lru_cache
import threading

_lock = threading.Lock()

@lru_cache(maxsize=256)
def accent(text):
    with _lock:                       # /speak and /yo can run at the same time
        return accentor(text)


model, _ = silero_tts(language='ru', speaker='v5_6_ru')
accentor = load_accentor()
CACHE = pathlib.Path.home() / '.cache/silero'
CACHE.mkdir(parents=True, exist_ok=True)
SR = 48000
app = FastAPI()
player = None

# Wipe old files (more than 1 week) from the cache
cutoff = time.time() - 7 * 86400
for f in CACHE.glob('*.wav'):
    if f.stat().st_mtime < cutoff:
        f.unlink()


FIXES_FILE = pathlib.Path(__file__).with_name('stress_fixes.txt')
_fixes, _fixes_mtime = {}, None


def stress_fixes():
    global _fixes, _fixes_mtime
    m = FIXES_FILE.stat().st_mtime if FIXES_FILE.exists() else None
    if m != _fixes_mtime:
        _fixes_mtime = m
        _fixes = {}
        if m is not None:
            for line in FIXES_FILE.read_text(encoding='utf-8').splitlines():
                parts = line.split('#', 1)[0].split()
                if len(parts) == 2:
                    _fixes[parts[0].lower()] = parts[1]
    return _fixes


_TOKEN = re.compile(r'[\w+]+')

def fix_stress(text):
    def sub(m):
        w = m.group(0)
        fix = stress_fixes().get(w.lower())
        if not fix:
            return w
        return fix.capitalize() if w[0].isupper() else fix
    return _TOKEN.sub(sub, text)


# Uncomment one line to force a specific player instead of auto-detection.
# On Windows, if you experience latency, use ffplay.
PLAYER = None
# PLAYER = ['afplay']                                              # macOS
# PLAYER = ['paplay']                                              # Linux (PulseAudio / PipeWire)
# PLAYER = ['aplay', '-q']                                         # Linux (ALSA)
# PLAYER = ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet']  # any OS with ffmpeg
# PLAYER = ['mpv', '--no-video', '--really-quiet']                 # any OS with mpv


def player_cmd(path):
    if PLAYER:
        return PLAYER + [path]
    if sys.platform == 'darwin':
        return ['afplay', path]
    if sys.platform == 'win32':
        p = path.replace("'", "''")        # PowerShell single-quote escaping
        return ['powershell', '-NoProfile', '-Command',
                f"(New-Object Media.SoundPlayer '{p}').PlaySync()"]
    for cmd in (['paplay'], ['aplay', '-q'],
                ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet'],
                ['mpv', '--no-video', '--really-quiet']):
        if shutil.which(cmd[0]):
            return cmd + [path]
    raise RuntimeError('No audio player found; set PLAYER in server.py')


class Req(BaseModel):
    text: str
    speaker: str = 'xenia'


def prepare(text):
    return fix_stress(accent(normalize_russian(text)))


def synth(text, speaker):                      # text is already processed
    parts = [p for p in re.split(r'(?<=[.!?…])\s+', text) if p.strip()]
    return torch.cat([model.apply_tts(text=p, speaker=speaker, sample_rate=SR) for p in parts])


@app.post('/speak')
def speak(r: Req):
    global player
    t = prepare(r.text)
    path = CACHE / \
        (hashlib.sha256(f'{r.speaker}|{t}'.encode()).hexdigest()[:16] + '.wav')
    cached = path.exists()
    if not cached:
        sf.write(path, synth(t, r.speaker).numpy(), SR)
    if player and player.poll() is None:
        player.terminate()
    player = subprocess.Popen(player_cmd(str(path)))
    return {'cached': cached}


@app.post('/stop')
def stop():
    if player and player.poll() is None:
        player.terminate()


class YoReq(BaseModel):
    text: str
    context: str = ''
    offset: int = -1


def yo_offsets(text, context='', offset=-1, pad=300):
    fixed = None
    if offset >= 0 and context[offset:offset + len(text)] == text:
        a = max(0, offset - pad)
        win = context[a: offset + len(text) + pad]
        chars = [c for c in accent(win) if c != '+']
        if len(chars) == len(win):
            i = offset - a
            fixed = ''.join(chars[i:i + len(text)])
    if fixed is None:                 # long selection or failed alignment: it brings its own context
        fixed = accent(text).replace('+', '')
    if len(fixed) != len(text):
        return []
    return [i for i, (a, b) in enumerate(zip(text, fixed))
            if a in 'еЕ' and b in 'ёЁ']


@app.post('/yo')
def yo(r: YoReq):
    return {'offsets': yo_offsets(r.text, r.context, r.offset)}