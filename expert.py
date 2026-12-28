import json, ssl, certifi, urllib.request
import os
from kivy.app import App
URL = ("https://generativelanguage.googleapis.com/v1beta/"
       "models/gemini-helium:generateContent")
PROMPT = ("You are an expert in physics, chemistry, botany, "
          "zoology and maths. Explain simply, step by step. "
          "Check calculations. Say when you are unsure.")

def ask_expert(question, api_key):
    body = {"system_instruction": {"parts": [{"text": PROMPT}]},
            "contents": [{"parts": [{"text": question}]}]}
    req = urllib.request.Request(
        URL, json.dumps(body).encode(),
        {"x-goog-api-key": api_key,
         "Content-Type": "application/json"})
    try:
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, context=ctx, timeout=120) as r:
            data = json.load(r)
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except Exception as e:
        return f"Expert error: {e}"
path = os.path.join(App.get_running_app().user_data_dir, "key.txt")

if text.startswith("setkey "):
    with open(path, "w") as f:
        f.write(text[7:].strip())
    self.add_message("Key saved")
    return

if text.lower().startswith("ask "):
    if not os.path.exists(path):
        self.add_message("First type: setkey YOUR_KEY")
        return
    with open(path) as f:
        api_key = f.read()
    ask_in_background(text[4:], api_key, self.add_message)
    return
