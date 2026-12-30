import threading
import storage
from config import SETTINGS_FILE

_lock = threading.RLock()

DEFAULT_SETTINGS = {
    "voice_enabled": True,
    "wake_word": "bb",
    "theme": "dark",
    "default_city": "",
    # AI brain (ai.py) — set via chat: "set anthropic_api_key to sk-ant-..."
    "anthropic_api_key": "",
    # ElevenLabs TTS (elevenlabs_tts.py) — set via chat:
    # "set elevenlabs_api_key to YOUR_KEY"
    "elevenlabs_api_key": "",
    "elevenlabs_voice_id": "deZSq5evPFppexT3c7TY",
    "elevenlabs_enabled": True
}


def load_settings():
    with _lock:
        return {**DEFAULT_SETTINGS, **storage.load(SETTINGS_FILE, {})}

def save_settings(data):
    with _lock:
        storage.save(SETTINGS_FILE, data)

def get_setting(key):
    return load_settings().get(key.lower())


def set_setting(key, value):
    with _lock:
        data = load_settings()
        data[key.lower()] = value
        save_settings(data)
    return True

