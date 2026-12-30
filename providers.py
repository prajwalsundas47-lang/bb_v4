"""AI companies BB can talk to. To add an OpenAI-compatible one, add a line."""
import json
import ssl
import time
import urllib.error
import urllib.request

import certifi

from settings import get_setting, set_setting

# name: (base URL, default model or "")
PROVIDERS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.5-flash-lite"),
    "anthropic": ("https://api.anthropic.com/v1", "claude-haiku-4-5-20251001"),
    "openai": ("https://api.openai.com/v1", ""),
    "groq": ("https://api.groq.com/openai/v1", ""),
    "openrouter": ("https://openrouter.ai/api/v1", ""),
    "mistral": ("https://api.mistral.ai/v1", ""),
    "deepseek": ("https://api.deepseek.com", ""),
}
ALIASES = {"claude": "anthropic", "google": "gemini", "chatgpt": "openai"}
NOT_CHAT = ("embed", "whisper", "tts", "audio", "image", "imagen", "veo",
            "moderation", "dall-e", "transcribe", "realtime", "aqa", "guard")


def setting_name(spoken):
    """'Groq API', 'groq api key' and 'groq_api_key' all mean groq_api_key."""
    key = spoken.strip().lower().replace(" ", "_")
    for suffix in ("_api_key", "_api", "_key"):
        if key.endswith(suffix):
            name = key[:-len(suffix)]
            name = ALIASES.get(name, name)
            if name in PROVIDERS or name == "elevenlabs":
                return name + "_api_key"
    return key


def has_key(name):
    return bool(get_setting(name + "_api_key"))


def active():
    """(provider, model) to use, or None if nothing is ready."""
    name, model = get_setting("ai_provider"), get_setting("ai_model")
    if name in PROVIDERS and model and has_key(name):
        return name, model
    for name, (_, default) in PROVIDERS.items():
        if default and has_key(name):
            return name, default
    return None


def select(name, model):
    set_setting("ai_provider", name)
    set_setting("ai_model", model)
    if name == "gemini":  # vision and attachments use this one
        set_setting("gemini_model", model)


def request(name, path, body=None, timeout=180):
    # Helium thinks for a long time by default, so ask it to think less
    if body and name == "gemini" and "helium" in body.get("model", ""):
        body = dict(body, reasoning_effort="low")
    key = get_setting(name + "_api_key")
    headers = {"Content-Type": "application/json", "User-Agent": "BB/4.0"}
    if name == "anthropic":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(
        PROVIDERS[name][0] + path,
        data=json.dumps(body).encode("utf-8") if body else None, headers=headers)
    ctx = ssl.create_default_context(cafile=certifi.where())
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 503 or attempt == 2:  # 503 means busy, so try once more
                raise
            time.sleep(3)


def list_models(name):
    path = "/models?limit=100" if name == "anthropic" else "/models"
    ids = [m["id"].replace("models/", "", 1) for m in request(name, path)["data"]]
    return sorted(i for i in ids if not any(w in i.lower() for w in NOT_CHAT))
