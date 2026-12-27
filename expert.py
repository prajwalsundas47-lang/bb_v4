import json, ssl, certifi, urllib.request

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
import threading
from kivy.clock import Clock
from expert import ask_expert

def ask_in_background(question, api_key, show):
    def work():
        answer = ask_expert(question, api_key)
        Clock.schedule_once(lambda dt: show(answer))
    threading.Thread(target=work, daemon=True).start()
