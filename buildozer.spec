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
# Exclut explicitement les bases (.db) et fichiers d'état (.txt) pour ne pas embarquer de données réelles
source.include_exts = py,png,jpg,kv,ini,json,atlas

# (list) List of directory to exclude (let empty to not exclude anything)
source.exclude_dirs = tests, bin, venv, .venv, .git, data, __pycache__

# (list) List of exclusions using pattern matching
source.exclude_patterns = license,data/*,*.db,*.db-journal,*.db-wal,*.db-shm,*.txt,test_*.py

# (str) Application versioning
version = 1.0.0

# (list) Application requirements
# comma separated e.g. requirements = sqlite3,kivy
# QR generation is pure Python; QR scanning still offers paste fallback because
# the native zbar decoder is not bundled by the current Android toolchain.
requirements = python3,kivy,kivymd,sqlite3,pillow,numpy,plyer,qrcode,cryptography

# (str) Supported orientations (one of landscape, sensorLandscape, portrait or all)
orientation = portrait

# (bool) Use Android's fullscreen mode
fullscreen = 0

# (list) Permissions
# Wi-Fi Direct is primary; classic Bluetooth RFCOMM is the fallback.
android.permissions = INTERNET, ACCESS_NETWORK_STATE, ACCESS_WIFI_STATE, CHANGE_WIFI_STATE, ACCESS_COARSE_LOCATION, ACCESS_FINE_LOCATION, NEARBY_WIFI_DEVICES, CHANGE_WIFI_MULTICAST_STATE, CAMERA, BLUETOOTH, BLUETOOTH_ADMIN, BLUETOOTH_CONNECT, BLUETOOTH_SCAN, BLUETOOTH_ADVERTISE

# (int) Target Android API, should be as high as possible.
android.api = 33

# (int) Minimum API your APK will support.
android.minapi = 26

# (str) Android NDK version to use
# android.ndk = 25b

# (bool) Enable Android auto-backup (désactivé pour empêcher la fuite des identifiants et clés cryptographiques locales)
android.allow_backup = False

# (str) Format of packaging (apk or aab)
android.release_artifact = apk
android.debug_artifact = apk

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug and error)
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
warn_on_root = 1
