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


def process(text):
    if text.lower().startswith("ask "):
        return ask_study_question(text[4:].strip())

    intent = get_intent(text)
    reply = execute(intent, text)

    if reply == "Sorry Boss, I didn't understand.":
        if get_setting("anthropic_api_key"):
            return think(text)
        return ask_study_question(text)

    return reply
