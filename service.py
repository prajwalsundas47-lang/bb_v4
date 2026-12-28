"""
service.py - Screen recording foreground service for BB V4.

Records the screen with system sound using SystemRecorder.java.
"""
import os
import time
import atexit
import traceback
from datetime import datetime

from jnius import autoclass, cast

PythonService = autoclass('org.kivy.android.PythonService')
Context = autoclass('android.content.Context')
Environment = autoclass('android.os.Environment')

service = PythonService.mService
service.setAutoRestartService(False)

intent = service.getIntent()
result_code = intent.getIntExtra("projection_result_code", 0)
projection_data = intent.getParcelableExtra("projection_result_data")
width = intent.getIntExtra("width", 720)
height = intent.getIntExtra("height", 1280)
fps = intent.getIntExtra("fps", 30)
bitrate = intent.getIntExtra("bitrate", 5_000_000)

_recorder = [None]


def _output_path():
    movies_dir = Environment.getExternalStoragePublicDirectory(
        Environment.DIRECTORY_MOVIES
    ).getAbsolutePath()
    folder = os.path.join(movies_dir, "BBV4")
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(folder, f"BB_recording_{stamp}.mp4")


def _start_foreground():
    import notification_helper as notif
    notification = notif.build_recording_notification(service)
    service.startForeground(4201, notification)


def _start_recording():
    manager = cast(
        'android.media.projection.MediaProjectionManager',
        service.getSystemService(Context.MEDIA_PROJECTION_SERVICE),
    )
    projection = manager.getMediaProjection(result_code, projection_data)
    density = service.getResources().getDisplayMetrics().densityDpi

    SystemRecorder = autoclass('org.bb.bbv4.SystemRecorder')
    recorder = SystemRecorder()
    _recorder[0] = recorder
    recorder.start(projection, width, height, fps, bitrate,
                   density, _output_path())


def _cleanup(*_args):
    recorder, _recorder[0] = _recorder[0], None
    if recorder:
        try:
            recorder.stop()
        except Exception:
            traceback.print_exc()


atexit.register(_cleanup)

try:
    _start_foreground()
    _start_recording()
except Exception:
    traceback.print_exc()
    _cleanup()
    raise

while True:
    time.sleep(1)
