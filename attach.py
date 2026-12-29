"""Pick a file on the phone and ask Gemini about it."""
import base64
import json
import os
import ssl
import urllib.error
import urllib.request

import certifi

from settings import get_setting

LIMIT = 14 * 1024 * 1024  # Gemini inline requests are limited to about 20 MB
CODE = 4711
_done = [None]
_bound = [False]


def pick(done):
    """Open the file picker, then call done(file_or_None, message)."""
    from android import activity
    from jnius import autoclass
    Intent = autoclass("android.content.Intent")
    current = autoclass("org.kivy.android.PythonActivity").mActivity
    _done[0] = done
    if not _bound[0]:
        activity.bind(on_activity_result=_result)
        _bound[0] = True
    intent = Intent(Intent.ACTION_GET_CONTENT)
    intent.setType("*/*")
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    current.startActivityForResult(intent, CODE)


def _result(request, result, intent):
    if request != CODE or result != -1 or intent is None:
        return
    try:
        from jnius import autoclass
        current = autoclass("org.kivy.android.PythonActivity").mActivity
        resolver = current.getContentResolver()
        uri = intent.getData()
        mime = resolver.getType(uri) or "application/octet-stream"
        name = "File"
        try:
            cursor = resolver.query(uri, None, None, None, None)
            if cursor.moveToFirst():
                name = cursor.getString(cursor.getColumnIndex("_display_name")) or name
            cursor.close()
        except Exception:
            pass
        fd = resolver.openFileDescriptor(uri, "r").detachFd()
        with os.fdopen(fd, "rb") as f:
            data = f.read(LIMIT + 1)
        is_text = mime.startswith("text/") or mime == "application/json"
        media = mime.startswith(("image/", "video/", "audio/")) or mime == "application/pdf"
        if len(data) > LIMIT:
            _done[0](None, "That file is over 14 MB. Pick a smaller one.")
        elif not (is_text or media):
            _done[0](None, f"I can't read this type yet: {mime}")
        else:
            _done[0]((mime, data, is_text, name),
                     f"File attached ({mime}). Type your question and press Send.")
    except Exception as e:
        _done[0](None, f"Couldn't open the file: {e}")


def ask(file, question):
    key = get_setting("gemini_api_key")
    if not key:
        return "First type: set gemini_api_key to YOUR_KEY"
    mime, data, is_text = file[:3]
    if is_text:
        part = {"text": "File content:\n" + data.decode("utf-8", "replace")}
    else:
        part = {"inline_data": {"mime_type": mime,
                                "data": base64.b64encode(data).decode("ascii")}}
    body = {"contents": [{"parts": [part, {"text": question}]}]}
    model = get_setting("gemini_model") or "gemini-3.5-flash-lite"
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent", data=json.dumps(body).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    try:
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, timeout=120, context=ctx) as response:
            reply = json.loads(response.read().decode("utf-8"))
        parts = reply["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    except urllib.error.HTTPError as e:
        return f"Gemini error {e.code}. Try again, or use a smaller file."
    except Exception as e:
        return f"Couldn't send the file: {e}"
