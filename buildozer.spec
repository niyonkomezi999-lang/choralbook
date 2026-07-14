[app]

# (str) Title of your application
title = ChoralBook

# (str) Package name
package.name = choralbook

# (str) Package domain (needed for android packaging)
package.domain = org.choralbook

# (str) Source code where the main.py lives
source.dir = .

# (list) Source files to include (let empty to include all the files)
source.include_exts = py,png,jpg,kv,db,txt,ini

# (str) Application versioning
version = 1.0.0

# (list) Application requirements
# comma separated e.g. requirements = sqlite3,kivy
# NOTE: pyzbar is omitted here because its native `zbar` library is not bundled
# by Buildozer by default; the QR scanner screen falls back to paste on device.
requirements = python3,kivy,kivymd,sqlite3,pillow,numpy,plyer

# (str) Supported orientations (one of landscape, sensorLandscape, portrait or all)
orientation = portrait

# (bool) Use Android's fullscreen mode
fullscreen = 0

# (list) Permissions
# CAMERA for QR scanning; BLUETOOTH* for the secondary sync transport.
android.permissions = INTERNET, ACCESS_COARSE_LOCATION, ACCESS_FINE_LOCATION, CHANGE_WIFI_MULTICAST_STATE, CAMERA, BLUETOOTH, BLUETOOTH_ADMIN, BLUETOOTH_CONNECT, BLUETOOTH_SCAN

# (int) Target Android API, should be as high as possible.
android.api = 33

# (int) Minimum API your APK will support.
android.minapi = 26

# (str) Android NDK version to use
# android.ndk = 25b

# (bool) Enable Android auto-backup
android.allow_backup = True

# (str) Format of packaging (apk or aab)
android.release_artifact = apk
android.debug_artifact = apk

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug and error)
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
warn_on_root = 1
