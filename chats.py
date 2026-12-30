"""Saved conversations for the side menu."""
import os
import time
import storage

from config import NOTES_FILE

PATH = os.path.join(os.path.dirname(NOTES_FILE) or ".", "conversations.json")
KEEP = 50


def load():
    return storage.load(PATH, [])  # newest first

def _save(chats):
    storage.save(PATH, chats[:KEEP])

def add(chat_id, who, text):
    """Add a message and return the chat's id (a new one if chat_id is None)."""
    chats = load()
    chat = next((c for c in chats if c["id"] == chat_id), None)
    if chat is None:
        chat = {"id": time.time_ns(), "title": "", "messages": []}
    else:
        chats.remove(chat)
    chat["messages"].append([who, text])
    if not chat["title"] and who != "BB":
        chat["title"] = " ".join(text.split())[:40]
    _save([chat] + chats)
    return chat["id"]


def get(chat_id):
    return next((c for c in load() if c["id"] == chat_id), None)


def rename(chat_id, title):
    chats = load()
    for chat in chats:
        if chat["id"] == chat_id:
            chat["title"] = title.strip()[:40] or chat["title"]
    _save(chats)


def delete(chat_id):
    _save([c for c in load() if c["id"] != chat_id])


def search(word):
    word = word.lower().strip()
    return [c for c in load() if word in c["title"].lower()
            or any(word in m[1].lower() for m in c["messages"])]


def library():
    """(chat id, text) for every reply worth keeping: code or long answers."""
    return [(c["id"], text) for c in load() for who, text in c["messages"]
            if who == "BB" and ("```" in text or len(text) > 600)]
