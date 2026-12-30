"""Pick one or more files on the phone and ask Gemini about them."""
import base64
import io
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import zipfile

import certifi

from settings import get_setting

LIMIT = 14 * 1024 * 1024  # Gemini inline requests are limited to about 20 MB
MAX_FILES = 10
ZIP_TEXT = 600_000  # characters of text taken from one zip
TEXT_TYPES = (".py", ".java", ".kt", ".txt", ".md", ".json", ".xml", ".yml", ".yaml",
              ".spec", ".html", ".css", ".js", ".csv", ".log", ".gradle", ".sh")
CODE = 4711
_done = [None]
_bound = [False]


def pick(done):
    """Open the file picker, then call done(list_of_files, message)."""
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
    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, True)
    current.startActivityForResult(intent, CODE)


def _read(resolver, uri):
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
    is_text = (mime.startswith("text/") or mime == "application/json"
               or name.lower().endswith(TEXT_TYPES))
    ok = (is_text or name.lower().endswith(".zip")
          or mime.startswith(("image/", "video/", "audio/")) or mime == "application/pdf")
    return (mime, data, is_text, name) if ok else None


def _result(request, result, intent):
    if request != CODE or result != -1 or intent is None:
        return
    try:
        from jnius import autoclass
        current = autoclass("org.kivy.android.PythonActivity").mActivity
        resolver = current.getContentResolver()
        clip = intent.getClipData()
        if clip is not None:
            uris = [clip.getItemAt(i).getUri() for i in range(clip.getItemCount())]
        else:
            uris = [intent.getData()]
        files, problems, total = [], [], 0
        for uri in uris[:MAX_FILES]:
            file = _read(resolver, uri)
            if file is None:
                problems.append("I can't read one of those file types yet.")
            elif total + len(file[1]) > LIMIT:
                problems.append(f"Skipped {file[3]}: the files total more than 14 MB.")
            else:
                total += len(file[1])
                files.append(file)
        if len(uris) > MAX_FILES:
            problems.append(f"Only the first {MAX_FILES} files were added.")
        _done[0](files, "\n".join(problems))
    except Exception as e:
        _done[0]([], f"Couldn't open the file: {e}")


def unzip_text(data):
    """The readable text inside a zip, so Gemini can check the code."""
    out, skipped, used = [], 0, 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for item in z.infolist():
            if item.is_dir():
                continue
            if (not item.filename.lower().endswith(TEXT_TYPES)
                    or used + item.file_size > ZIP_TEXT):
                skipped += 1
                continue
            text = z.read(item).decode("utf-8", "replace")
            used += len(text)
            out.append(f"--- {item.filename} ---\n{text}")
    if skipped:
        out.append(f"({skipped} files in the zip were not included.)")
    return "\n".join(out)


def ask(files, question):
    key = get_setting("gemini_api_key")
    if not key:
        return "First type: set gemini_api_key to YOUR_KEY"
    parts = []
    try:
        for mime, data, is_text, name in files:
            if name.lower().endswith(".zip"):
                parts.append({"text": f"Zip {name}:\n{unzip_text(data)}"})
            elif is_text:
                parts.append({"text": f"File {name}:\n" + data.decode("utf-8", "replace")})
            else:
                parts.append({"text": f"File {name}:"})
                parts.append({"inline_data": {"mime_type": mime,
                                              "data": base64.b64encode(data).decode("ascii")}})
    except Exception as e:
        return f"Couldn't read a file: {e}"
    parts.append({"text": question})
    model = get_setting("gemini_model") or "gemini-3.5-flash-lite"
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent", data=json.dumps({"contents": [{"parts": parts}]}).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    for attempt in (1, 2):
        try:
            ctx = ssl.create_default_context(cafile=certifi.where())
            with urllib.request.urlopen(req, timeout=120, context=ctx) as response:
                reply = json.loads(response.read().decode("utf-8"))
            answer = reply["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in answer if not p.get("thought")).strip()
        except urllib.error.HTTPError as e:
            if e.code == 503 and attempt == 1:
                time.sleep(3)
                continue
            return f"Gemini error {e.code}. Try again, or use smaller files."
        except Exception as e:
            return f"Couldn't send the files: {e}"
