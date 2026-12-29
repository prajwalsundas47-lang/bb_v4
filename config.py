APP_NAME = "BB V4"
VERSION = "4.0"
AUTHOR = "Prajwal"

MEMORY_FILE = "memory.json"
SETTINGS_FILE = "settings.json"

# Android replaces the app's code folder on every update, so keep data outside it.
import os
_DATA = os.environ.get("ANDROID_PRIVATE", ".")
MEMORY_FILE = os.path.join(_DATA, MEMORY_FILE)
SETTINGS_FILE = os.path.join(_DATA, SETTINGS_FILE)
CHATS_FILE = os.path.join(_DATA, "chats.json")
NOTES_FILE = os.path.join(_DATA, "notes.json")
ROUTINES_FILE = os.path.join(_DATA, "routines.json")
