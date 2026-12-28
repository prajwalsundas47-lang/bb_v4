import subprocess
import threading

import providers

from nlp import get_intent
from commands import execute
from ai import think
from bb_notify import notify
from expert import ask_in_background
from settings import get_setting


def ask_study_question(question):
    key = get_setting("gemini_api_key")
    if not key:
        return "First type: set gemini_api_key to YOUR_KEY"
    ask_in_background(question, key, notify)
    return "Let me think..."


def crash_log():
    """BB's own recent Android errors, including ones from before a crash."""
    try:
        out = subprocess.run(
            ["logcat", "-d", "-b", "main", "-b", "crash", "-t", "1000",
             "AndroidRuntime:E", "DEBUG:F", "libc:F", "python:I", "*:S"],
            capture_output=True, text=True, errors="replace", timeout=10).stdout
    except Exception as e:
        return f"Could not read the log: {e}"
    return out[-3000:] or "No errors found in the log."


def process(text):
    if text.lower().strip() == "crash log":
        return crash_log()

    if text.lower().startswith("ask "):
        return ask_study_question(text[4:].strip())

    intent = get_intent(text)
    reply = execute(intent, text)

    if reply == "Sorry Boss, I didn't understand.":
        if not providers.active():
            return think(text)  # explains how to add a key
        threading.Thread(target=lambda: notify(think(text)), daemon=True).start()
        return "Let me think..."

    return reply
