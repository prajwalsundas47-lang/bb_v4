import re
import subprocess
import threading

import diagnostics
import features
import providers

from nlp import get_intent
from commands import execute
import automation
import longmem
import phone
import pilot
from ai import think, pending
from bb_notify import notify
from voice import stop_speaking
from expert import ask_in_background
from settings import get_setting


phone.start()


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


SLOW = ("propose_update", "apply_update", "search", "weather", "wikipedia", "advanced_math")


def process(text):
    if text.lower().strip() == "diagnostics":
        return run_later("diagnostics", diagnostics.report)

    if text.lower().strip() == "crash log":
        return crash_log()

    if text.lower().startswith("ask "):
        return ask_study_question(text[4:].strip())

    words = longmem.clean(text)
    code = re.match(r"(?i)(?:write|generate|create)(?: me)?(?: a| some)? (?:python (?:code|script|program|function)|code)\b", words)
    if code:
        return think_later(words, "\nDeveloper mode: reply with complete, runnable Python in one "
                                  "code block, then at most three lines on how to run it.", True)
    reply = pilot.handle(text)
    if reply is None:
        reply = phone.handle(text)
    if isinstance(reply, tuple):
        if reply[0] == "job":
            return run_later(text, reply[1])
        return answer_from_web(reply[1], *reply[2])
    if reply is None:
        reply = automation.handle(words, notify)
    if reply is None:
        reply = longmem.handle(words)
    if reply is None:
        reply = features.handle(words)
        if isinstance(reply, tuple):
            return think_later(words, "\n" + reply[1], True)
    if reply is None:
        if words.lower().rstrip("?.! ") in ("stop", "stop talking", "be quiet"):
            stop_speaking()
            return "Okay."
        day = re.search(r"(?i)\b(yesterday|today)\b", words)
        if day and re.search(r"(?i)what (were|did) (we|i)|remember what", words):
            date = longmem.today(1 if day[1].lower() == "yesterday" else 0)
            chats = longmem.search(date=date)
            if not chats:
                return f"I have no saved chats from {day[1].lower()}."
            return think_later(words, "\nChat log for " + date + ":\n" + chats)

        intent = get_intent(words)
        if intent in SLOW:  # network or heavy work: don't freeze the screen
            return run_later(words, lambda: execute(intent, words))
        reply = execute(intent, words)
        if reply in ("Sorry Boss, I didn't understand.", "I don't remember that."):
            return think_later(words) if providers.active() else think(words)

    longmem.log(text, reply)
    return reply


def answer_from_web(question, kind, value):
    def job():
        try:
            found = phone.material(kind, value)
        except Exception as e:
            if kind != "search":
                return f"I couldn't read that page: {e}"
            return execute("search", "search " + value)  # the old quick search
        if providers.active():
            return think(question, found)
        return found.replace(phone.UNTRUSTED, "")[:1500]

    return run_later(question, job)


def run_later(text, job):
    pending[0] += 1

    def work():
        try:
            reply = job()
            longmem.log(text, reply)
            notify(reply)
        except Exception as e:
            notify(f"That failed: {e}")
        finally:
            pending[0] -= 1

    threading.Thread(target=work, daemon=True).start()
    return "Let me think..."


def think_later(text, extra="", long=False):
    """Ask the model in the background so the screen doesn't freeze."""
    if not providers.active():
        return think(text)
    pending[0] += 1

    def work():
        try:
            reply = think(text, extra, long)
            longmem.log(text, reply)
            notify(reply)
        finally:
            pending[0] -= 1

    threading.Thread(target=work, daemon=True).start()
    return "Let me think..."
