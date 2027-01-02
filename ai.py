import ssl
import certifi
import json
import urllib.request
import urllib.error
import longmem
import providers
from settings import get_setting

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-haiku-4-5-20251001"

SYSTEM_PROMPT = (
    "You are BB, a witty, concise personal AI assistant running on Prajwal's "
    "phone. For any question with real complexity (advice, comparisons, "
    "multi-step reasoning), think it through step by step *silently* first, "
    "then give ONLY the polished final answer — 1-3 sentences, natural to "
    "read out loud over text-to-speech, no markdown, no visible reasoning. "
    "You have a web_search tool available — use it whenever the answer "
    "depends on current, changing, or recent information. Don't narrate "
    "that you searched or that you reasoned, just answer naturally. "
    "You cannot perform phone actions from this chat, so never claim "
    "that you did one, such as taking a screenshot."
)

# Rolling conversation history, kept in memory for the app session.
# Each entry is {"role": "user"|"assistant", "content": "..."}.
MAX_TURNS = 12  # messages sent as context
HISTORY = longmem.recent(MAX_TURNS // 2)  # survives restarts
pending = [0]  # replies still being written


def clear_history():
    """Wipe conversation memory — used by the 'new conversation' command."""
    HISTORY.clear()


def _ask(name, model, base, saved, messages, detailed, long):
    if name == "anthropic":
        data = providers.request(name, "/messages", {
            "model": model, "max_tokens": 4000 if long else 1500 if detailed else 500,
            "system": base + saved,
            "messages": messages,
            "tools": [{"type": "web_search_20250305",
                       "name": "web_search", "max_uses": 3}]})
        return " ".join(b["text"] for b in data.get("content", [])
                        if b.get("type") == "text").strip()
    # only Claude gets the web search tool, so don't promise it here
    system = (base.split("You have a web_search")[0]
              + "Never claim you performed a phone action." + saved)
    data = providers.request(name, "/chat/completions", {
        "model": model,
        "messages": [{"role": "system", "content": system}] + messages})
    return (data["choices"][0]["message"].get("content") or "").strip()


def _backup(failed, base, saved, messages, detailed, long):
    """Try another AI you have a key for when the first is busy or out of quota."""
    for name, (_, model) in providers.PROVIDERS.items():
        if name == failed or not model or not providers.has_key(name):
            continue
        try:
            reply = _ask(name, model, base, saved, messages, detailed, long)
        except Exception:
            continue
        if reply:
            return f"{reply} (backup: {name})"
    return None


def think(text, extra="", long=False):
    """Reply using whichever provider and model is selected."""
    choice = providers.active()
    if not choice:
        return "Add a key first, e.g. set gemini api to YOUR_KEY, then tap Model."
    name, model = choice
    messages = HISTORY + [{"role": "user", "content": text}]

    detailed = get_setting("answer_style") == "detailed"
    base = SYSTEM_PROMPT
    if detailed:
        base = base.replace("1-3 sentences", "a detailed, well organised answer")
    saved = longmem.context() + extra

    try:
        try:
            reply = _ask(name, model, base, saved, messages, detailed, long)
        except urllib.error.HTTPError as e:
            reply = None
            if e.code in (429, 503) and get_setting("backup_ai") is not False:
                reply = _backup(name, base, saved, messages, detailed, long)
            if reply is None:
                raise

        if not reply:
            return "The model sent an empty reply. Try another model."
        HISTORY.extend([{"role": "user", "content": text},
                        {"role": "assistant", "content": reply}])
        del HISTORY[:-MAX_TURNS]
        return reply

    except urllib.error.HTTPError as e:
        hint = {401: "key rejected", 403: "no access with this key",
                404: "model not available", 429: "limit reached"}.get(e.code, "request failed")
        return f"{name}: {hint} (HTTP {e.code})."
    except Exception as e:
        return f"{name} is unreachable right now: {e}"
