[app]
android.allow_backup = False
android.release_artifact = apk
title = BB
package.name = bbv4
package.domain = org.bb
android.add_src = src
source.dir = .
source.include_exts = py,png,jpg,json,xml
services= Recordingservice:service.py:foreground:foregroundServiceType=mediaProjection
version = 5.3

requirements = python3==3.11.9,hostpython3==3.11.9,kivy==2.3.1,pyjnius,certifi,sympy,android

orientation = portrait
fullscreen = 0

android.permissions = CAMERA,READ_CONTACTS,RECORD_AUDIO,INTERNET,RECORD_AUDIO,SYSTEM_ALERT_WINDOW,FOREGROUND_SERVICE,POST_NOTIFICATIONS,com.android.alarm.permission.SET_ALARM
android.api = 33
android.ant_path = /usr/share/ant
android.minapi = 29
android.archs = arm64-v8a

android.accept_sdk_license = True
android.add_resources = src/templates
p4a.hook = p4a_hook.py

[buildozer]
log_level = 3
warn_on_root = 1
