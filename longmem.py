"""Saved memories, projects, tasks and the chat log."""
import datetime
import json
import os
import re
import threading

from config import CHATS_FILE, NOTES_FILE
from settings import set_setting

_lock = threading.Lock()


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def today(offset=0):
    return str(datetime.date.today() - datetime.timedelta(days=offset))


def log(user, reply):
    if re.match(r"(?i)\s*(set |get setting)", user):  # may contain keys
        return
    with _lock:
        chats = _load(CHATS_FILE)
        chats.append({"date": today(), "user": user, "bb": str(reply)[:1500]})
        _save(CHATS_FILE, chats[-2000:])


def recent(count):
    messages = []
    for c in _load(CHATS_FILE)[-count:]:
        messages += [{"role": "user", "content": c["user"]},
                     {"role": "assistant", "content": c["bb"]}]
    return messages


def add(kind, text):
    with _lock:
        notes = _load(NOTES_FILE)
        number = max((n["id"] for n in notes), default=0) + 1
        notes.append({"id": number, "kind": kind, "text": text, "date": today()})
        _save(NOTES_FILE, notes)
    return f"Saved {kind} {number}: {text}"


def show(kind=None):
    notes = [n for n in _load(NOTES_FILE) if not kind or n["kind"] == kind]
    if not notes:
        return "Nothing saved yet."
    return "\n".join(f"{n['id']}. [{n['kind']}] {n['text']}" for n in notes)


def change(number, text=None, kind=None):
    """Edit a note, change its kind, or delete it when both are None."""
    with _lock:
        notes = _load(NOTES_FILE)
        found = [n for n in notes if n["id"] == number]
        if not found:
            return f"There is no memory {number}."
        if text:
            found[0]["text"] = text
        if kind:
            found[0]["kind"] = kind
        if not text and not kind:
            notes.remove(found[0])
        _save(NOTES_FILE, notes)
    return f"Updated {number}." if text or kind else f"Deleted {number}."


def context():
    notes = _load(NOTES_FILE)[-60:]
    if not notes:
        return ""
    return "\nSaved by the user:\n" + "\n".join(
        f"- {n['kind']} ({n['date']}): {n['text']}" for n in notes)


def search(word=None, date=None):
    hits = [c for c in _load(CHATS_FILE)
            if (not date or c["date"] == date)
            and (not word or word.lower() in (c["user"] + c["bb"]).lower())]
    return "\n".join(f"{c['date']} You: {c['user'][:100]}\nBB: {c['bb'][:120]}"
                     for c in hits[-8 if word else -25:])


def clean(text):
    """Drop a leading 'BB,' or 'Hey BB'."""
    return re.sub(r"(?i)^\s*(hey\s+)?bb\b[\s,:]*", "", text).strip()


def handle(text):
    """Return a reply for memory commands, or None for everything else."""
    t = clean(text).rstrip("?.! ")
    low = t.lower()

    if low in ("short answers", "detailed answers"):
        set_setting("answer_style", low.split()[0])
        return f"Okay, {low} from now."
    if low in ("what do you remember", "my memories", "show memories"):
        return show()
    if low in ("my projects", "my tasks"):
        return show(low[3:-1])
    if low in ("what was our latest project", "what is our latest project"):
        projects = [n for n in _load(NOTES_FILE) if n["kind"] == "project"]
        return (f"Your latest project is {projects[-1]['text']}." if projects
                else "No project saved yet. Say: save project NAME")

    m = re.match(r"(?i)(?:save|add) (project|task)\s+(.+)", t)
    if m:
        return add(m[1].lower(), m[2])
    m = re.match(r"(?i)(?:done|finish|finished) task (\d+)$", t)
    if m:
        return change(int(m[1]), kind="done")
    m = re.match(r"(?i)edit memory (\d+) to (.+)", t)
    if m:
        return change(int(m[1]), text=m[2])
    m = re.match(r"(?i)(?:delete|forget) (?:memory )?(\d+)$", t)
    if m:
        return change(int(m[1]))
    m = re.match(r"(?i)search (?:chats|history)(?: for)?\s+(.+)", t)
    if m:
        return search(word=m[1]) or "No chats mention that."
    # "remember what we..." is a question, not something to save
    m = re.match(r"(?i)remember (?!what\b|when\b|how\b)(?:that )?(.+)", t)
    if m:
        return add("memory", m[1])
    return None
