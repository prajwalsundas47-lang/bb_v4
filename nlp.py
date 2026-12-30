def _has_fuzzy_word(text, target, threshold=0.75):
    """True if any word in text is a close match to target (handles typos
    like 'revord' for 'record')."""
    import difflib
    for word in text.split():
        if difflib.SequenceMatcher(None, word, target).ratio() >= threshold:
            return True
    return False


def get_intent(text):
    import re
    text = text.lower().strip()
    words = text.split()

    # BB Vision: before greetings, so "hey, what's on my screen" works
    if any(p in text for p in (
            "what am i looking at", "on my screen", "on the screen",
            "on screen", "this screen", "my screenshot", "this screenshot",
            "read screen", "read the screen", "explain screen",
            "screen ma k")) and "record" not in text:
        return "vision"

    # Greetings (whole-word match only, so "think"/"this" don't false-trigger)
    if re.fullmatch(r"(hi|hello|hey)( there| bb| boss)?[!.?, ]*", text):
        return "greeting"

    # Identity
    elif "who are you" in text:
        return "who_are_you"

    # Time
    elif re.search(r"^(what('?s| is)? )?(the )?time( is it)?( now)?\W*$|\bwhat time is it\b|\bcurrent time\b", text):
        return "time"

    # Self-update commands — MUST come before the recording checks below,
    # otherwise words like "is_recording" or "recorder" inside a filename
    # or instruction get fuzzy-matched to the recording intents first.
    elif text.startswith("update ") and " to " in text:
        return "propose_update"

    elif text in ("apply update", "confirm update", "push update"):
        return "apply_update"

    elif text in ("cancel update", "discard update"):
        return "cancel_update"

    # Recording: needs a clear command, so "world record" doesn't start capture
    elif re.search(r"^(please )?(stop|end|finish)\b.*\b(record|recording|revord)\b", text):
        return "stop_recording"
    elif re.search(r"^(please )?((start|begin) (the )?(screen )?(record|recording|revord)( (my|the) screen)?|record( (my|the))? screen|screen ?record(ing)?|record)( please)?\W*$", text):
        return "start_recording"

    # Date
    elif text == "date" or (text.startswith("what") and "date" in text):
         return "date"
    # Weather
    elif "weather" in text:
        return "weather"

    # Web search
    elif text.startswith("search ") or text.startswith("google ") or text.startswith("look up "):
        return "search"

    # Camera
    elif "take a photo" in text or "take a picture" in text or text == "take photo":
        return "camera"

    # System controls
    elif "volume up" in text or text == "louder":
        return "volume_up"
    elif "volume down" in text or text == "quieter":
        return "volume_down"
    elif re.search(r"\bmute\b", text):
        return "mute"
    elif "flashlight on" in text or "torch on" in text or "turn on the flashlight" in text or "turn on flashlight" in text:
        return "flashlight_on"
    elif "flashlight off" in text or "torch off" in text or "turn off the flashlight" in text or "turn off flashlight" in text:
        return "flashlight_off"
    elif "wifi" in text:
        return "wifi_settings"
    elif text.startswith("brightness "):
        return "brightness"

    # Settings
    elif text.startswith("set "):
        return "set_setting"
    elif text.startswith("get setting"):
        return "get_setting"

    # Memory
    elif text.startswith("remember"):
        return "remember"

    elif text == "what do you remember":
        return "recall_all"

    elif text.startswith("forget "):
        return "forget"

    elif text.startswith("wikipedia") or (text.startswith("what is") and "wikipedia" in text):
        return "wikipedia"

    elif text.startswith("what is"):
        return "recall"

    elif text in ("new conversation", "forget our conversation", "clear conversation", "reset conversation"):
        return "new_conversation"

    elif text.startswith("open "):
        return "open_app"

    # Fun / misc
    elif "joke" in text:
        return "joke"

    elif text in ["exit", "quit", "bye"]:
        return "exit"

    # Calculator
    allowed = "0123456789+-*/().%x "

    if text and all(ch in allowed for ch in text):
        return "calculate"
    elif text.startswith("derivative") or text.startswith("differentiate") or \
         text.startswith("integral") or text.startswith("integrate") or \
         text.startswith("limit of") or text.startswith("solve "):
        return "advanced_math"

    elif text in ("start conversation", "let's talk", "talk mode"):
        return "start_conversation"
    return "unknown"
