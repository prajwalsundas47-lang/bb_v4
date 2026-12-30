"""Type "diagnostics": version, keys, data files and connectivity. Never prints keys."""
import os
import urllib.request
import ssl

import certifi

import providers
from config import CHATS_FILE, NOTES_FILE, ROUTINES_FILE, SETTINGS_FILE


def report():
    choice = providers.active()
    lines = ["BB 5.0 diagnostics", "AI: " + (" / ".join(choice) if choice else "no key saved")]
    for path in (SETTINGS_FILE, CHATS_FILE, NOTES_FILE, ROUTINES_FILE):
        size = f"{os.path.getsize(path)} bytes" if os.path.exists(path) else "not created"
        lines.append(f"{os.path.basename(path)}: {size}")
    try:
        context = ssl.create_default_context(cafile=certifi.where())
        urllib.request.urlopen("https://www.google.com/generate_204", timeout=8, context=context).close()
        lines.append("Internet: OK")
    except Exception as e:
        lines.append(f"Internet: failed ({e})")
    return "\n".join(lines)
