"""Start, stop and write to the floating bubble (BubbleService.java)."""
try:  # load on the main thread: other threads can't find app classes
    from jnius import autoclass
    _activity = autoclass("org.kivy.android.PythonActivity")
    _Service = autoclass("org.bb.bbv4.BubbleService")
    _Intent = autoclass("android.content.Intent")
    _Settings = autoclass("android.provider.Settings")
except Exception:
    _Service = None


def allowed():
    return bool(_Service and _Settings.canDrawOverlays(_activity.mActivity))


def start():
    """Call only while BB is on screen, or Android refuses the microphone."""
    if allowed():
        app = _activity.mActivity
        app.startForegroundService(_Intent(app, _Service))


def stop():
    if _Service:
        app = _activity.mActivity
        app.stopService(_Intent(app, _Service))


def show(text):
    if _Service:
        _Service.show(str(text)[:220])
