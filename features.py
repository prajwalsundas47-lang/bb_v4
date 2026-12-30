"""Extra commands. handle() returns a reply, ("ai", instruction), or None."""
import datetime as dt
import json
import os
import re
import shutil
import time
from urllib.parse import quote

import automation
import storage
from bb_notify import notify
from config import MEMORY_FILE, NOTES_FILE, ROUTINES_FILE

PATH = os.path.join(os.path.dirname(NOTES_FILE) or ".", "features.json")
_watch = [None]
_card = [None]
UNITS = {("km", "miles"): 0.621371, ("m", "feet"): 3.28084, ("cm", "inches"): 0.393701,
         ("kg", "pounds"): 2.20462, ("litres", "gallons"): 0.264172}
AI = {
    r"(video )?script (for|about) .+": "Write a short video script with hook, body and ending.",
    r"hooks? (for|about) .+": "Give 5 opening hooks for this video topic.",
    r"(titles?|hashtags) (for|about) .+": "Give 5 titles and 10 hashtags.",
    r"thumbnail (text )?(for|about) .+": "Give 5 thumbnail texts of at most 4 words.",
    r"translate .+ (to|into) \w+": "Translate it. Reply with the translation only.",
    r"define .+": "Define the word simply, with one example.",
    r"quiz me (on|about) .+": "Ask one quiz question on this topic and wait for the answer.",
}


def _data():
    return storage.load(PATH, {})


def _java(name):
    from jnius import autoclass
    return autoclass(name)


def _activity():
    return _java("org.kivy.android.PythonActivity").mActivity


def _open(uri):
    Intent = _java("android.content.Intent")
    intent = Intent(Intent.ACTION_VIEW, _java("android.net.Uri").parse(uri))
    _activity().startActivity(intent)
    return "Opened a draft. Check it, then press send yourself."


def _battery():
    Intent = _java("android.content.Intent")
    i = _activity().registerReceiver(None, _java("android.content.IntentFilter")(Intent.ACTION_BATTERY_CHANGED))
    level = i.getIntExtra("level", 0) * 100 // i.getIntExtra("scale", 100)
    return f"Battery {level}%, {i.getIntExtra('temperature', 0) / 10:.1f} C."


def _ram():
    info = _java("android.app.ActivityManager$MemoryInfo")()
    _activity().getSystemService("activity").getMemoryInfo(info)
    return f"RAM free: {info.availMem / 1e9:.1f} of {info.totalMem / 1e9:.1f} GB."


def _music(word):
    code = {"play": 126, "pause": 127, "next": 87, "previous": 88}[word]
    Event = _java("android.view.KeyEvent")
    audio = _activity().getSystemService("audio")
    for action in (0, 1):
        audio.dispatchMediaKeyEvent(Event(action, code))
    return "Okay."


def srt(text):
    words, out = text.split(), []
    stamp = lambda s: f"00:{int(s // 60):02}:{int(s % 60):02},{int(s * 1000 % 1000):03}"
    for n, i in enumerate(range(0, len(words), 5)):
        part = words[i:i + 5]
        out.append(f"{n + 1}\n{stamp(i / 2.5)} --> {stamp((i + len(part)) / 2.5)}\n{' '.join(part)}\n")
    return "\n".join(out)


def _backup():
    from kivy.core.clipboard import Clipboard
    files = {"memory": (MEMORY_FILE, {}), "notes": (NOTES_FILE, []),
             "routines": (ROUTINES_FILE, {}), "features": (PATH, {})}
    return Clipboard, files


def _export():
    clip, files = _backup()
    clip.copy(json.dumps({k: storage.load(p, d) for k, (p, d) in files.items()}))
    return "Backup copied (no API keys or chats). Paste it into a notes app now."


def _import():
    clip, files = _backup()
    try:
        data = json.loads(clip.paste())
        chosen = [(p, data[k], d) for k, (p, d) in files.items()
                  if k in data and type(data[k]) is type(d)]
    except (ValueError, TypeError):
        chosen = []
    if not chosen:
        return "Copy your backup text first, then type: import data"
    done = 0
    for path, new, default in chosen:
        if not storage.load(path, default):  # never overwrite what's already there
            storage.save(path, new)
            done += 1
    return f"Restored {done} section(s). Sections that already had data were kept."


def _run(t):
    low, data = t.lower(), _data()
    simple = {"battery": _battery, "ram": _ram, "export data": _export, "import data": _import}
    if low in simple:
        return simple[low]()
    if low == "storage":
        d = shutil.disk_usage(os.path.dirname(PATH))
        return f"Storage free: {d.free / 1e9:.1f} of {d.total / 1e9:.1f} GB."
    m = re.fullmatch(r"(play|pause|next|previous) (music|song)", low)
    if m:
        return _music(m[1])
    m = re.fullmatch(r"(?i)(sms|whatsapp|email) (?:draft )?(.+)", t)
    if m:
        kind, body = m[1].lower(), quote(m[2])
        return _open({"sms": f"sms:?body={body}", "whatsapp": f"https://wa.me/?text={body}",
                      "email": f"mailto:?body={body}"}[kind])
    if low == "pomodoro":
        return automation.handle("remind me in 25 minutes to take a break", notify)
    if low == "start stopwatch":
        _watch[0] = time.monotonic()
        return "Stopwatch started."
    if low == "stop stopwatch":
        if _watch[0] is None:
            return "Stopwatch isn't running."
        seconds, _watch[0] = time.monotonic() - _watch[0], None
        return f"{int(seconds // 60)} min {seconds % 60:.1f} s"
    m = re.fullmatch(r"(?i)add card (.+?)\s*=\s*(.+)", t)
    if m:
        data.setdefault("cards", []).append([m[1], m[2]])
        storage.save(PATH, data)
        return "Card saved."
    if low == "flashcard":
        cards = data.get("cards")
        if not cards:
            return "No cards. Type: add card question = answer"
        _card[0] = cards[time.time_ns() // 1000 % len(cards)]
        return _card[0][0] + "\nType: show answer"
    if low == "show answer":
        return _card[0][1] if _card[0] else "Type flashcard first."
    m = re.fullmatch(r"done habit (.+)", low)
    if m:
        days = data.setdefault("habits", {}).setdefault(m[1], [])
        if str(dt.date.today()) not in days:
            days.append(str(dt.date.today()))
        storage.save(PATH, data)
        return f"{m[1]}: done on {len(days)} day(s)."
    if low == "my habits":
        return "\n".join(f"{k}: {len(v)} day(s)" for k, v in data.get("habits", {}).items()) or "No habits yet."
    m = re.fullmatch(r"spent (\d+(?:\.\d+)?) (?:on )?(.+)", low)
    if m:
        data.setdefault("spent", []).append([str(dt.date.today()), float(m[1]), m[2]])
        storage.save(PATH, data)
        return f"Logged {m[1]} for {m[2]}."
    if low == "my expenses":
        month = str(dt.date.today())[:7]
        rows = [r for r in data.get("spent", []) if r[0].startswith(month)]
        return "\n".join([f"This month: {sum(r[1] for r in rows):g}"] + [f"{r[0]} {r[1]:g} {r[2]}" for r in rows[-10:]])
    m = re.fullmatch(r"countdown (\d{4}-\d\d-\d\d)", low)
    if m:
        return f"{(dt.date.fromisoformat(m[1]) - dt.date.today()).days} day(s) to go."
    m = re.fullmatch(r"(?i)captions? (.+)", t)
    if m:
        from kivy.core.clipboard import Clipboard
        Clipboard.copy(srt(m[1]))
        return "SRT captions copied (estimated timing)."
    m = re.fullmatch(r"convert (\d+(?:\.\d+)?) (\w+) to (\w+)", low)
    if m:
        value, a, b = float(m[1]), m[2], m[3]
        if (a, b) in UNITS:
            return f"{value * UNITS[a, b]:.2f} {b}"
        if (b, a) in UNITS:
            return f"{value / UNITS[b, a]:.2f} {b}"
        return "I convert km/miles, m/feet, cm/inches, kg/pounds, litres/gallons."
    for pattern, instruction in AI.items():
        if re.fullmatch(pattern, low):
            return ("ai", instruction)


def handle(text):
    try:
        return _run(text.strip().rstrip("?.! "))
    except Exception as e:
        return f"That failed: {e}"
