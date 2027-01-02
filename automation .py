"""Routines, reminders, daily planner, voice memos and developer mode."""
import datetime
import glob
import json
import os
import re
import threading
import time

import longmem
from config import NOTES_FILE, ROUTINES_FILE

try:
    from jnius import autoclass
    activity = autoclass("org.kivy.android.PythonActivity")
except Exception:
    activity = None
try:  # app classes must be loaded here; background threads can't find them
    Service = autoclass("org.bb.bbv4.BBAccessibilityService")
except Exception:
    Service = None

_recorder, _player = [None], [None]
BLOCKED = ("set_setting", "get_setting", "propose_update", "apply_update", "unknown")


def routines():
    try:
        with open(ROUTINES_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_routines(data):
    with open(ROUTINES_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


SWIPES = tuple("swipe " + way for way in ("left", "right", "up", "down"))
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
ICON_NAMES = {  # what people call a symbol -> what apps may label it
    "three dots": ("more options", "more"),
    "3 dots": ("more options", "more"),
    "copy": ("copy",),
    "chart": ("usage", "rate limit", "analytics", "chart"),
    "graph": ("usage", "rate limit", "analytics", "graph"),
    "dollar": ("billing",),
    "database": ("logs", "data"),
    "menu": ("menu", "navigation"),
    "share": ("share",),
    "plus": ("add", "create", "new"),
    "back arrow": ("back", "navigate up"),
}


def normalize(text):
    """Fix what speech recognition commonly gets wrong in screen commands."""
    t = text.strip().rstrip("?.! ")
    t = re.sub(r"(?i)^(?:(?:ya|yeah|ok|okay|please|now)\s+)+", "", t)
    t = re.sub(r"(?i)\s+(?:baby|bb|please)$", "", t)
    t = re.sub(r"(?i)^(?:tab|tape|click|press|touch|tap)(?: on)?(?: the)? ", "tap ", t)
    t = re.sub(r"(?i)^(?:school|screw|scrawl|scrolled) (up|down)\b", r"scroll \1", t)
    t = re.sub(r"(?i)^swipe to (?:the )?", "swipe ", t)
    t = re.sub(r"(?i)^(go back|go home|scroll up|scroll down)(?: \1)+$",
               lambda m: " and ".join([m[1]] * (len(m[0]) // len(m[1]))), t)
    t = re.sub(r"(?i)^(?:tap )?(?:like|heart)(?: (?:it|this|that|video|this video|"
               r"the video|reel|post|button))?$", "tap like", t)
    return t


def _tap_target(service, target):
    """Tap by label, then by icon name, then by looking at the screen."""
    import pilot
    words = target.lower().replace(" icon", "").replace(" button", "").split()
    number = 1
    if words and words[0] in ORDINALS:
        number = ORDINALS[words.pop(0)]
    elif len(words) > 1 and words[-1].isdigit():
        number = int(words.pop())
    name = " ".join(words)
    items = sorted(pilot._screen(), key=lambda i: (i[3], i[2]))
    for label in ICON_NAMES.get(name, (name,)):
        exact = [i for i in items if i[0].lower() == label]
        found = exact or [i for i in items
                          if re.search(r"\b" + re.escape(label) + r"\b", i[0].lower())]
        if len(found) >= number:
            item = found[number - 1]
            return service.tapAt(item[2], item[3])
    import vision
    path = os.path.join(activity.mActivity.getCacheDir().getAbsolutePath(), "tap.jpg")
    point = vision.locate(service, path, target)
    return bool(point) and service.tapRelative(point[0], point[1])


TIKTOK = ("com.zhiliaoapp.musically", "com.ss.android.ugc.trill")
LIKE_BUTTON = re.compile(r"like($|[,.]| video| this| reel| post| button)")


def _like(service):
    """Like what's on screen, without undoing an earlier like where possible."""
    import pilot
    app = str(service.currentApp())
    if app.startswith(TIKTOK):  # a double tap only ever likes
        return service.doubleTap()
    items = sorted(pilot._screen(), key=lambda i: (i[3], i[2]))
    for item in items:
        if LIKE_BUTTON.match(item[0].lower()):
            return service.tapAt(item[2], item[3])
    if app == "com.instagram.android":
        if any(i[0].lower() in ("liked", "unlike") for i in items):
            return True  # already liked
        return service.doubleTap()
    return _tap_target(service, "like")


def _screen(step):
    """Back, home, tap, type, scroll and swipe, through BB's accessibility service."""
    service = Service.getInstance() if Service else None
    if service is None:
        return "Turn on BB in Settings > Accessibility"
    low = step.lower()
    if low in ("go back", "go home"):
        service.performGlobalAction(1 if low == "go back" else 2)
    elif not __import__("pilot").safe_app(str(service.currentApp())):
        return "I don't control banking, password or settings screens."
    elif low.startswith("type "):
        if not service.typeText(step[5:]):
            return "Tap a text box first (I don't type passwords)"
    elif low in ("scroll up", "scroll down"):
        if not service.scroll(low == "scroll down"):
            return "Could not scroll"
    elif low in SWIPES:
        if not service.swipe(low.split()[1]):
            return "Could not swipe"
    elif low == "tap like":
        if not _like(service):
            return "Could not find the like button"
    elif not _tap_target(service, step[4:]):
        return f"Could not find '{step[4:]}'"


def _is_screen(low):
    return (low in ("go back", "go home", "scroll up", "scroll down") + SWIPES
            or low.startswith(("tap ", "type ")))


def _now(step, notify):
    """One spoken or typed screen command: leave BB, then act."""
    if Service is None or Service.getInstance() is None:
        return "Turn on BB in Settings > Accessibility"
    activity.mActivity.moveTaskToBack(True)

    def work():
        try:
            time.sleep(2)
            for one in step.split(" and ") if step.startswith(("go ", "scroll ")) else [step]:
                error = _screen(one)
                if error:
                    notify(error)
                    break
                time.sleep(1)
        except Exception as e:
            notify(f"That failed: {e}")
        finally:
            import jnius
            jnius.detach()

    threading.Thread(target=work, daemon=True).start()
    return "Okay."


def _close(name, notify):
    """Bring the app to the front, then swipe its card away in Recents."""
    if Service is None or Service.getInstance() is None:
        return "Turn on BB in Settings > Accessibility"
    package = None
    if name in ("app", "the app", "this", "this app", "it"):
        activity.mActivity.moveTaskToBack(True)
    else:
        import app_launcher
        app = app_launcher.find(name, app_launcher.installed_apps())
        if not app:
            return f"I couldn't find an app called '{name}'."
        name, package = app
        app_launcher.open_app(name)

    def work():
        try:
            service = Service.getInstance()
            time.sleep(3)
            front = str(service.currentApp())
            if front.startswith("org.bb.") or "launcher" in front or (package and front != package):
                notify(f"I couldn't bring {name} to the front, so I closed nothing.")
                return
            service.performGlobalAction(3)  # recent apps
            time.sleep(1.5)
            service.swipe("up")
            time.sleep(1)
            service.performGlobalAction(2)  # home
        except Exception as e:
            notify(f"That failed: {e}")
        finally:
            import jnius
            jnius.detach()

    threading.Thread(target=work, daemon=True).start()
    return f"Closing {name}."


def _run(name, steps, notify):
    from commands import execute
    from nlp import get_intent
    problems = []
    try:
        for step in steps:
            low = step.lower()
            wait = re.match(r"wait (\d+)", low)
            if wait:
                time.sleep(min(int(wait[1]), 60))
                continue
            try:
                if _is_screen(low):
                    error = _screen(step)
                    if error:
                        problems.append(error)
                        break  # don't keep tapping on the wrong screen
                elif get_intent(step) in BLOCKED:
                    problems.append(f"Skipped '{step}'")
                else:
                    execute(get_intent(step), step)
            except Exception as e:
                problems.append(f"{step}: {e}")
            time.sleep(2)
        notify(f"Routine '{name}' finished." + ("\n" + "\n".join(problems) if problems else ""))
    finally:
        if activity:
            import jnius
            jnius.detach()


def _routine(t, notify):
    low = t.lower()
    m = re.match(r"(?i)(?:create|make) (?:routine|shortcut|workflow) ([^:]+?)\s*(?::| do | with )\s*(.+)", t)
    if m:
        steps = [s.strip() for s in re.split(r",|\band then\b|\bthen\b", m[2]) if s.strip()]
        data = routines()
        data[m[1].lower()] = steps
        save_routines(data)
        return f"Saved '{m[1]}':\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    if low in ("my routines", "my shortcuts"):
        return "\n".join(f"{n}: {', '.join(s)}" for n, s in routines().items()) or "No routines yet."
    m = re.match(r"delete (?:routine|shortcut) (.+)", low)
    if m:
        data = routines()
        if data.pop(m[1], None) is None:
            return "No routine with that name."
        save_routines(data)
        return f"Deleted '{m[1]}'."
    m = re.match(r"(?:start|run) (?:my )?(.+)", low)
    if m and m[1] in routines():
        threading.Thread(target=_run, args=(m[1], routines()[m[1]], notify), daemon=True).start()
        return f"Starting {m[1]}."


def _clock(action, extras):
    Intent = autoclass("android.content.Intent")
    AlarmClock = autoclass("android.provider.AlarmClock")
    intent = Intent(getattr(AlarmClock, action))
    for key, value in extras:
        intent.putExtra(getattr(AlarmClock, key), value)
    intent.putExtra(AlarmClock.EXTRA_SKIP_UI, True)
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    activity.mActivity.startActivity(intent)


def _time(hour, minute, half):
    hour, minute = int(hour), int(minute or 0)
    if half:
        hour = hour % 12 + (12 if half.lower().startswith("p") else 0)
    return (hour, minute) if hour < 24 and minute < 60 else None


def _remind(t):
    body = t[len("remind me "):]
    if re.search(r"(?i)\btomorrow\b", body):
        return "I can only set the next alarm time for now. Add it as a task instead."
    m = re.search(r"(?i)\bin (\d+) (min|hour)\w*", body)
    at = re.search(r"(?i)\bat (\d{1,2})(?:[:.](\d\d))?\s*([ap]\.?m\.?)?", body)
    found = m or at
    if not found:
        return "Say when, e.g. remind me at 7 pm to study."
    what = (body[:found.start()] + body[found.end():]).strip()
    what = re.sub(r"(?i)^to\s+|\s+to$", "", what) or "Reminder"
    now = datetime.datetime.now()
    if m:
        seconds = int(m[1]) * (60 if m[2].lower() == "min" else 3600)
        if not 0 < seconds <= 86400:
            return "Timers can be up to 24 hours."
        when = now + datetime.timedelta(seconds=seconds)
        action, extras = "ACTION_SET_TIMER", [("EXTRA_LENGTH", seconds)]
    else:
        if not at[3] and 1 <= int(at[1]) <= 12:
            return f"{at[1]} am or pm? Please say the whole reminder again."
        clock = _time(at[1], at[2], at[3])
        if not clock:
            return "That time doesn't look right."
        when = now.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
        if when <= now:
            when += datetime.timedelta(days=1)
        action, extras = "ACTION_SET_ALARM", [("EXTRA_HOUR", clock[0]), ("EXTRA_MINUTES", clock[1])]
    try:
        _clock(action, extras + [("EXTRA_MESSAGE", what)])
    except Exception as e:
        return f"Could not set it in your Clock app: {e}"
    longmem.add("reminder", f"{when:%Y-%m-%d %H:%M} {what}")
    return f"Reminder set for {when:%d %b, %H:%M}: {what}"


def briefing():
    notes = longmem._load(NOTES_FILE)
    pick = lambda kind: [n for n in notes if n["kind"] == kind]
    lines = [f"Today is {datetime.date.today():%A, %d %B}."]
    for title, items in (
            ("Tasks to finish", pick("task")),
            ("Schedule", sorted(pick("schedule"), key=lambda n: n["text"])),
            ("Reminders", [n for n in pick("reminder") if n["text"].startswith(longmem.today())])):
        if items:
            lines.append(title + ":\n" + "\n".join(f"{n['id']}. {n['text']}" for n in items))
    projects = pick("project")
    if projects:
        lines.append("Current project: " + projects[-1]["text"])
    if len(lines) == 1:
        lines.append("Nothing planned. Say: add task ...")
    return "\n".join(lines)


def _study_report():
    week = {longmem.today(i) for i in range(7)}
    totals, today = {}, 0
    for n in longmem._load(NOTES_FILE):
        if n["kind"] == "study" and n["date"] in week:
            minutes, subject = n["text"].split(" min ", 1)
            totals[subject] = totals.get(subject, 0) + int(minutes)
            today += int(minutes) if n["date"] == longmem.today() else 0
    return f"Today: {today} min. Last 7 days:\n" + (
        "\n".join(f"{s}: {m} min" for s, m in totals.items()) or "nothing logged")


def _memo(low):
    folder = os.path.dirname(NOTES_FILE) or "."
    memos = sorted(glob.glob(os.path.join(folder, "memo_*.m4a")))
    if low == "my memos":
        return f"{len(memos)} voice memo(s) saved." if memos else "No memos yet."
    if low == "record memo":
        if _recorder[0]:
            return "Already recording. Say: stop memo"
        recorder = autoclass("android.media.MediaRecorder")()
        try:
            recorder.setAudioSource(1)
            recorder.setOutputFormat(2)
            recorder.setAudioEncoder(3)
            recorder.setOutputFile(os.path.join(folder, f"memo_{int(time.time())}.m4a"))
            recorder.prepare()
            recorder.start()
        except Exception as e:
            recorder.release()
            return f"Could not record. Check the microphone permission. ({e})"
        _recorder[0] = recorder
        return "Recording memo. Type: stop memo"
    if low == "stop memo":
        if not _recorder[0]:
            return "No memo is recording."
        recorder, _recorder[0] = _recorder[0], None
        try:
            recorder.stop()
        except Exception:
            return "That memo was too short to save."
        finally:
            recorder.release()
        return "Memo saved."
    if not memos:
        return "No memos yet."
    if _player[0]:
        _player[0].release()
    _player[0] = autoclass("android.media.MediaPlayer")()
    _player[0].setDataSource(memos[-1])
    _player[0].prepare()
    _player[0].start()
    return "Playing your latest memo."


def handle(text, notify):
    """Return a reply, or None if this isn't an automation or planner command."""
    t = normalize(text)
    low = t.lower()
    closing = re.match(r"(?:close|exit) (?!routine)(.+)", low)
    if closing:
        return _close(closing[1].strip(), notify)
    if _is_screen(low) or re.fullmatch(r"(go back|go home|scroll up|scroll down)( and \1)+", low):
        return _now(t, notify)
    if low.startswith(("swipe", "scroll", "zoom")):
        return "I can't do that one. Say scroll up or down, or swipe left or right."
    if low.startswith("remind me "):
        return _remind(t)
    m = re.match(r"(?i)(?:make|set|create|add)(?: me)?(?: an?)? (?:reminder|timer)\b\s*(.*)", t)
    if m:
        rest = re.sub(r"(?i)\b(?:for|after) (?=\d+ (?:min|hour))", "in ", m[1])
        return _remind("remind me " + rest)
    if low in ("daily briefing", "my briefing", "my day", "what should i finish today"):
        return briefing()
    if low in ("record memo", "stop memo", "play memo", "my memos"):
        return _memo(low)
    m = re.match(r"(?i)(?:add note|note)\s+(.+)", t)
    if m:
        return longmem.add("note", m[1])
    if low in ("my notes", "my reminders", "my schedule"):
        return longmem.show({"my notes": "note", "my reminders": "reminder", "my schedule": "schedule"}[low])
    m = re.match(r"(?i)add schedule (\d{1,2})(?:[:.](\d\d))?\s*([ap]m)?\s+(.+)", t)
    if m:
        clock = _time(m[1], m[2], m[3])
        return longmem.add("schedule", "%02d:%02d %s" % (*clock, m[4])) if clock else "That time doesn't look right."
    m = re.match(r"(?i)studied (\d+) (min|hour)\w*(?: of| on)?\s+(.+)", t)
    if m:
        return longmem.add("study", f"{int(m[1]) * (60 if m[2].lower() == 'hour' else 1)} min {m[3].lower()}")
    if low == "study report":
        return _study_report()
    return _routine(t, notify)
