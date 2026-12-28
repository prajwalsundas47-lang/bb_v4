"""
Screen recording for BB V4.

BB records in its own process using SystemRecorder.java. The background
service only keeps the "recording" notification alive, which Android
requires before screen capture is allowed.
"""
import os
import traceback
from datetime import datetime

from jnius import autoclass
from kivy.clock import Clock

from recording_settings import RecordingSettings
import notification_helper as notif

PythonActivity = autoclass('org.kivy.android.PythonActivity')
Intent = autoclass('android.content.Intent')
Context = autoclass('android.content.Context')
VERSION = autoclass('android.os.Build$VERSION')

MEDIA_PROJECTION_REQUEST_CODE = 4200
SERVICE_CLASS_NAME = "org.bb.bbv4.ServiceRecordingservice"
_is_recording = [False]
_busy = [False]
_recorder = [None]
_path = [None]
_on_error = [None]
_stop_receiver = [None]


def _say(message):
    if _on_error[0]:
        _on_error[0](message)


def is_recording():
    return _is_recording[0]


def start_recording(on_error=None, on_success=None):
    from android import activity as android_activity
    from android.permissions import check_permission, request_permissions, Permission

    _on_error[0] = on_error
    if _is_recording[0] or _busy[0]:
        _say("Already recording or starting.")
        return
    if not check_permission(Permission.RECORD_AUDIO):
        request_permissions([Permission.RECORD_AUDIO])
        _say("Allow the microphone permission, then start recording again.")
        return

    def handler(request_code, result_code, data):
        if request_code != MEDIA_PROJECTION_REQUEST_CODE:
            return
        android_activity.unbind(on_activity_result=handler)
        if result_code != -1 or data is None:
            _busy[0] = False
            _say("Screen recording permission was denied.")
            return
        try:
            activity = PythonActivity.mActivity
            autoclass(SERVICE_CLASS_NAME).start(activity, "")
        except Exception as e:
            _busy[0] = False
            _say(f"Recording service failed: {e}")
            return
        Clock.schedule_once(
            lambda dt: _begin(result_code, data, on_success, 1), 1)

    android_activity.bind(on_activity_result=handler)
    try:
        activity = PythonActivity.mActivity
        manager = activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE)
        _busy[0] = True
        activity.startActivityForResult(
            manager.createScreenCaptureIntent(), MEDIA_PROJECTION_REQUEST_CODE)
    except Exception as e:
        _busy[0] = False
        android_activity.unbind(on_activity_result=handler)
        _say(f"Could not ask for screen capture: {e}")


def _begin(result_code, data, on_success, attempt):
    """Try to start; the service can take a few seconds to be ready."""
    recorder = None
    try:
        activity = PythonActivity.mActivity
        manager = activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE)
        projection = manager.getMediaProjection(result_code, data)
        settings = RecordingSettings()
        Environment = autoclass('android.os.Environment')
        movies = Environment.getExternalStoragePublicDirectory(
            Environment.DIRECTORY_MOVIES).getAbsolutePath()
        folder = os.path.join(movies, "BBV4")
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        _path[0] = os.path.join(folder, f"BB_recording_{stamp}.mp4")
        density = activity.getResources().getDisplayMetrics().densityDpi
        recorder = autoclass('org.bb.bbv4.SystemRecorder')()
        recorder.start(projection, int(settings.width), int(settings.height),
                       int(settings.fps), int(settings.bitrate),
                       density, _path[0])
    except Exception as e:
        traceback.print_exc()
        if recorder:
            try:
                recorder.stop()
            except Exception:
                traceback.print_exc()
        if "foreground service" in str(e).lower() and attempt < 15:
            Clock.schedule_once(
                lambda dt: _begin(result_code, data, on_success, attempt + 1), 1)
            return
        _busy[0] = False
        _stop_service()
        _say(f"Recording failed: {e}")
        return
    _recorder[0] = recorder
    _is_recording[0] = True
    _busy[0] = False
    try:
        _listen_for_stop()
        if has_overlay_permission():
            start_floating_control()
    except Exception:
        traceback.print_exc()
    if on_success:
        on_success("Recording started.")


def _listen_for_stop():
    """The floating STOP button sends this broadcast."""
    if _stop_receiver[0]:
        return
    from android.broadcast import BroadcastReceiver

    def on_stop(context, intent):
        # no Clock here: Kivy pauses it while BB is in the background
        if _is_recording[0]:
            stop_recording()

    receiver = BroadcastReceiver(on_stop, actions=[notif.ACTION_STOP])
    receiver.start()
    _stop_receiver[0] = receiver


def _stop_service():
    try:
        autoclass(SERVICE_CLASS_NAME).stop(PythonActivity.mActivity)
    except Exception as e:
        _say(f"Could not stop recording service: {e}")


def stop_recording():
    activity = PythonActivity.mActivity
    recorder, _recorder[0] = _recorder[0], None
    _is_recording[0] = False
    if recorder:
        try:
            recorder.stop()
            if not os.path.exists(_path[0]) or os.path.getsize(_path[0]) == 0:
                _say("Recording failed: the video file is empty.")
            else:
                scanner = autoclass('android.media.MediaScannerConnection')
                scanner.scanFile(activity, [_path[0]], None, None)
                _say(f"Saved to {_path[0]}")
        except Exception as e:
            _say(f"Error while saving: {e}")
    _stop_service()
    try:
        stop_floating_control()
    except Exception:
        traceback.print_exc()


def start_floating_control():
    activity = PythonActivity.mActivity
    FloatingService = autoclass('org.bb.bbv4.FloatingControlService')
    activity.startService(Intent(activity, FloatingService))


def stop_floating_control():
    activity = PythonActivity.mActivity
    FloatingService = autoclass('org.bb.bbv4.FloatingControlService')
    activity.stopService(Intent(activity, FloatingService))


def ensure_recording_permissions():
    from android.permissions import check_permission, request_permissions, Permission
    if not check_permission(Permission.RECORD_AUDIO):
        request_permissions([Permission.RECORD_AUDIO])
        return False
    return True


def has_overlay_permission():
    Settings = autoclass('android.provider.Settings')
    if VERSION.SDK_INT >= 23:
        return bool(Settings.canDrawOverlays(PythonActivity.mActivity))
    return True


def request_overlay_permission():
    Settings = autoclass('android.provider.Settings')
    Uri = autoclass('android.net.Uri')
    activity = PythonActivity.mActivity
    activity.startActivity(Intent(
        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
        Uri.parse("package:" + activity.getPackageName())))


def request_projection():
    start_recording()
