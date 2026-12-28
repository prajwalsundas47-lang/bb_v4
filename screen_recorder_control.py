"""
Wraps the screen recorder's Activity-side logic (from the standalone
project's main.py) as plain functions BB's main.py/commands.py can call,
instead of a separate Kivy App class.

DIAGNOSTIC VERSION: reports every step via on_error/on_success so we can
see exactly where the flow stops.
"""
from jnius import autoclass, cast
from recording_settings import RecordingSettings
import notification_helper as notif

from jnius import autoclass
PythonActivity = autoclass('org.kivy.android.PythonActivity')
Intent = autoclass('android.content.Intent')
Context = autoclass('android.content.Context')
VERSION = autoclass('android.os.Build$VERSION')

MEDIA_PROJECTION_REQUEST_CODE = 4200
_pending_settings = [None]
_is_recording = [False]

SERVICE_CLASS_NAME = "org.bb.bbv4.ServiceRecordingService"


def is_recording():
    return _is_recording[0]
    start_floating_control()

def start_recording(on_error=None, on_success=None):
    from android import activity as android_activity

    if on_error:
        on_error("DIAG: start_recording called")

    def handler(*a):
        android_activity.unbind(on_activity_result=handler)
        _on_activity_result(*a, on_error=on_error, on_success=on_success)

    _pending_settings[0] = RecordingSettings()
    android_activity.bind(on_activity_result=handler)

    try:
        activity = PythonActivity.mActivity
        MediaProjectionManager = autoclass('android.media.projection.MediaProjectionManager')
        manager = activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE)
        capture_intent = manager.createScreenCaptureIntent()
        activity.startActivityForResult(capture_intent, MEDIA_PROJECTION_REQUEST_CODE)
        if on_error:
            on_error("DIAG: startActivityForResult called OK")
    except Exception as e:
        if on_error:
            on_error(f"DIAG: exception before dialog: {e}")

def start_floating_control():
    activity = PythonActivity.mActivity
    FloatingService = autoclass('org.bb.bbv4.FloatingControlService')
    intent = Intent(activity, FloatingService)
    activity.startService(intent)

def stop_floating_control():
    activity = PythonActivity.mActivity
    FloatingService = autoclass('org.bb.bbv4.FloatingControlService')
    intent = Intent(activity, FloatingService)
    activity.stopService(intent)


def _on_activity_result(request_code, result_code, data, on_error=None, on_success=None):
    if on_error:
        on_error(f"DIAG: got activity_result rc={request_code} result={result_code}")
    if request_code != MEDIA_PROJECTION_REQUEST_CODE:
        if on_error:
            on_error("DIAG: request_code mismatch, ignoring")
        return
    RESULT_OK = -1
    if result_code != RESULT_OK or data is None:
        if on_error:
            on_error("Screen recording permission was denied.")
        return
    try:
        _start_service(result_code, data, _pending_settings[0])
        if on_success:
            on_success("Recording started.")
    except Exception as e:
        if on_error:
            on_error(f"DIAG: exception in _start_service: {e}")


def _start_service(result_code, projection_data, settings):
    activity = PythonActivity.mActivity
    ServiceClass = autoclass(SERVICE_CLASS_NAME)
    service_intent = Intent(activity, ServiceClass)
    service_intent.putExtra("projection_result_code", result_code)
    service_intent.putExtra("projection_result_data", cast('android.os.Parcelable', projection_data))
    service_intent.putExtra("width", settings.width)
    service_intent.putExtra("height", settings.height)
    service_intent.putExtra("fps", settings.fps)
    service_intent.putExtra("bitrate", settings.bitrate)
    service_intent.putExtra("mime", settings.mime)
    service_intent.putExtra("audio_mode", settings.audio_mode)

    if VERSION.SDK_INT >= 26:
        activity.startForegroundService(service_intent)
    else:
        activity.startService(service_intent)
    _is_recording[0] = True
def ensure_recording_permissions():
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    Manifest = autoclass('android.Manifest$permission')
    ContextCompat = autoclass('androidx.core.content.ContextCompat')
    ActivityCompat = autoclass('androidx.core.app.ActivityCompat')

    activity = PythonActivity.mActivity
    needed = [Manifest.RECORD_AUDIO, Manifest.FOREGROUND_SERVICE]
    missing = [p for p in needed if ContextCompat.checkSelfPermission(activity, p) != 0]
    if missing:
        ActivityCompat.requestPermissions(activity, missing, 202)
        return False
    return True

def has_overlay_permission():
    Settings = autoclass('android.provider.Settings')
    activity = PythonActivity.mActivity
    if VERSION.SDK_INT >= 23:
       return bool(Settings.canDrawOverlays(activity))
    return True
def request_overlay_permission():
    Settings = autoclass('android.provider.Settings')
    Uri = autoclass('android.net.Uri')
    activity = PythonActivity.mActivity
    intent = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                     Uri.parse("package:" + activity.getPackageName()))
    activity.startActivity(intent)
def request_projection():
    activity = PythonActivity.mActivity
    intent = manager.createScreenCaptureIntent()
    activity.startActivityForResult(intent, 100)
def stop_recording():
    activity = PythonActivity.mActivity
    stop_intent = Intent(notif.ACTION_STOP)
    activity.sendBroadcast(stop_intent)

    ServiceClass = autoclass(SERVICE_CLASS_NAME)
    service_intent = Intent(activity, ServiceClass)
    activity.stopService(service_intent)

    _is_recording[0] = False
    stop_floating_control()
recorder.setAudioSource(1)   # NEW: microphone
recorder.setVideoSource(2)   # already there
recorder.setOutputFormat(2)  # already there (MP4)
recorder.setAudioEncoder(3)  # NEW: AAC
recorder.setAudioEncodingBitRate(128000)  # NEW
recorder.setAudioSamplingRate(44100)      # NEW
recorder.setVideoEncoder(2)  # already there
# ...the rest, then recorder.prepare()
