[app]

# (str) Title of your application
title = ChoralBook

#icone de l'app
icon.filename = %(source.dir)s/assets/icon.png

# (str) Package name
package.name = choralbook

# (str) Package domain (needed for android packaging)
package.domain = org.choralbook

# (str) Source code where the main.py lives
source.dir = .

# (list) Source files to include (let empty to include all the files)
# Exclut explicitement les bases (.db) et fichiers d'état (.txt) pour ne pas embarquer de données réelles
source.include_exts = py,png,jpg,kv,atlas

# (list) List of directory to exclude (let empty to not exclude anything)
source.exclude_dirs = tests, bin, build, venv, .venv, .git, .vscode, .pytest_cache, .gemini, .buildozer, data, __pycache__

# (list) List of exclusions using pattern matching
source.exclude_patterns = license,data/*,*.db,*.db-journal,*.db-wal,*.db-shm,*.txt,*.pyc,*.pyo,test_*.py

# (str) Application versioning
version = 1.0.0

# (list) Application requirements
# KivyMD 2.0 + ses dépendances explicites (sans materialshapes/pycairo, inutilisés et incompatibles p4a)
# Camera scanning uses Android's native CameraX/ZXing implementation.
# openssl is required for cryptography (Ed25519).
requirements = python3,kivy==2.3.1,filetype,https://github.com/kivymd/KivyMD/archive/master.zip,materialyoucolor,asynckivy,asyncgui,sqlite3,pillow,qrcode,openssl,cryptography

# Native Android QR scanner (CameraX preview/analyzer + ZXing Core).
android.add_src = app/android/src/main/java
android.add_manifest_xml = app/android/AndroidManifest.xml
android.gradle_dependencies = androidx.activity:activity:1.7.2,androidx.camera:camera-camera2:1.2.3,androidx.camera:camera-lifecycle:1.2.3,androidx.camera:camera-view:1.2.3,androidx.core:core:1.10.1,com.google.zxing:core:3.5.1

# (str) Supported orientations (one of landscape, sensorLandscape, portrait or all)
orientation = portrait

# (bool) Use Android's fullscreen mode
fullscreen = 0

# (list) Permissions
# Wi-Fi Direct est prioritaire ; Bluetooth RFCOMM (appareils appairés) est le secours.
android.permissions = INTERNET, ACCESS_NETWORK_STATE, ACCESS_WIFI_STATE, CHANGE_WIFI_STATE, (name=android.permission.ACCESS_FINE_LOCATION;maxSdkVersion=32), (name=android.permission.NEARBY_WIFI_DEVICES;usesPermissionFlags=neverForLocation), CHANGE_WIFI_MULTICAST_STATE, CAMERA, (name=android.permission.BLUETOOTH;maxSdkVersion=30), (name=android.permission.BLUETOOTH_ADMIN;maxSdkVersion=30), BLUETOOTH_CONNECT

# (int) Target Android API, should be as high as possible.
android.api = 33

# (int) Minimum API your APK will support.
android.minapi = 26

# (str) Android NDK version to use
# android.ndk = 25b

# (bool) Accept Android SDK licenses automatically (évite les blocages interactifs au build)
android.accept_sdk_license = True

# (bool) Use the Android SDK packages already installed by the build setup.
android.skip_update = True

# (list) The Android archs to build for
# Pour un APK ~2x plus léger et un build ~2x plus rapide en test, ne gardez que : arm64-v8a
android.archs = arm64-v8a, armeabi-v7a


# (str) Format of packaging (apk or aab)
android.release_artifact = apk
android.debug_artifact = apk

[buildozer]

# (str) Keep build files on the WSL filesystem to avoid DrvFS extraction errors.
build_dir = /home/daniel/buildozer-build

# (int) Log level (0 = error only, 1 = info, 2 = debug and error)
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
warn_on_root = 1
