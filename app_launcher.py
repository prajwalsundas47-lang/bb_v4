"""Open any installed app by the name shown under its icon."""
import difflib
import re
from urllib.parse import quote_plus

from apps import APPS

try:
    from jnius import autoclass

    activity = autoclass("org.kivy.android.PythonActivity").mActivity
except Exception:
    activity = None


def _key(name):
    return "".join(c for c in name.lower() if c.isalnum())


def installed_apps():
    """{simplified name: (shown name, package)} for every app with an icon."""
    Intent = autoclass("android.content.Intent")
    pm = activity.getPackageManager()
    intent = Intent(Intent.ACTION_MAIN)
    intent.addCategory(Intent.CATEGORY_LAUNCHER)
    found = pm.queryIntentActivities(intent, 0)
    apps = {}
    for i in range(found.size()):
        info = found.get(i)
        label = info.loadLabel(pm)
        label = label if isinstance(label, str) else label.toString()
        apps[_key(label)] = (label, info.activityInfo.packageName)
    return apps


def find(wanted, apps):
    """Best (name, package) for what was asked, or None."""
    key = _key(wanted)
    if not key:
        return None
    if key in apps:
        return apps[key]
    packages = {package: entry for entry in apps.values() for package in [entry[1]]}
    close = difflib.get_close_matches(wanted, APPS.keys(), n=1, cutoff=0.8)
    for package in APPS.get(close[0] if close else wanted, []):
        if package in packages:
            return packages[package]
    if len(key) >= 3:
        partial = sorted((k for k in apps if key in k), key=len)
        if partial:
            return apps[partial[0]]
    near = difflib.get_close_matches(key, apps.keys(), n=1, cutoff=0.75)
    return apps[near[0]] if near else None


def _view(url, package):
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
    intent.setPackage(package)
    activity.startActivity(intent)


SEARCH = {
    "com.android.vending": "market://search?q=",
    "com.google.android.youtube": "https://www.youtube.com/results?search_query=",
    "com.android.chrome": "https://www.google.com/search?q=",
}


def open_app(app_name):
    if activity is None:
        return "Android launcher is not available."
    wanted, action, query = app_name.lower().strip(), None, None
    more = re.match(r"(.+?)\s+(?:and|then)\s+(search|install|download)\s+(?:for\s+)?(.+)", wanted)
    if more:
        wanted, action, query = more.groups()
    try:
        app = find(wanted, installed_apps())
        if not app:
            return f"I couldn't find an app called '{wanted}'."
        name, package = app
        if query and package in SEARCH:
            _view(SEARCH[package] + quote_plus(query), package)
            extra = " Tap Install on the one you want." if action != "search" else ""
            return f"Searching {name} for '{query}'.{extra}"
        activity.startActivity(activity.getPackageManager().getLaunchIntentForPackage(package))
        if query:
            return f"Opening {name}. I can't {action} inside it yet."
        return f"Opening {name}..."
    except Exception as e:
        return f"Couldn't open it: {e}"
