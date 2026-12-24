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
source.exclude_dirs = tests, bin, build, venv, .venv, .git, .vscode, .pytest_cache, .gemini, .buildozer, p4a_recipes, data, __pycache__

# (list) List of exclusions using pattern matching
source.exclude_patterns = license,data/*,*.db,*.db-journal,*.db-wal,*.db-shm,*.txt,*.pyc,*.pyo,test_*.py

# (str) Application versioning
version = 1.0.0

# (list) Application requirements
# KivyMD 2.0.0 + ses dépendances explicites (sans materialshapes/pycairo, inutilisés dans app/).
# materialyoucolor est surchargé en 3.0.4 via p4a_recipes/materialyoucolor (requis par KivyMD 2.0 pour color_spec).
# Le scanner QR utilise l'implémentation native Android CameraX/ZXing.
# openssl est requis par cryptography (signatures Ed25519).
requirements = python3,kivy==2.3.1,filetype,kivymd==2.0.0,materialyoucolor,asynckivy==0.6.4,asyncgui==0.6.3,pyjnius,sqlite3,pillow,qrcode,openssl,cryptography

# Native Android QR scanner (CameraX preview/analyzer + ZXing Core).
android.enable_androidx = True
android.add_src = app/android/src/main/java
android.add_manifest_xml = app/android/AndroidManifest.xml
android.gradle_dependencies = androidx.activity:activity:1.7.2,androidx.camera:camera-camera2:1.2.3,androidx.camera:camera-lifecycle:1.2.3,androidx.camera:camera-view:1.2.3,androidx.core:core:1.10.1,com.google.zxing:core:3.5.1,org.jetbrains.kotlin:kotlin-stdlib:1.8.10,org.jetbrains.kotlin:kotlin-stdlib-jdk7:1.8.10,org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.8.10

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
# Laissez commenté sur Google Colab (utilise la version recommandée par p4a).
# Sur WSL avec p4a release-2026.05.09, la version installée est 28c.
# android.ndk = 25b

# (bool) Accept Android SDK licenses automatically (évite les blocages interactifs au build)
android.accept_sdk_license = True

# (bool) Use the Android SDK packages already installed by the build setup.
# Décommentez uniquement sur une machine locale dont le SDK/build-tools est déjà installé.
# android.skip_update = True

# (list) The Android archs to build for
# Pour prendre en charge d'anciens téléphones 32 bits, utilisez : arm64-v8a, armeabi-v7a
android.archs = arm64-v8a

# (str) Local python-for-android recipes (force materialyoucolor 3.0.4 compatible avec KivyMD 2.0.0)
p4a.local_recipes = ./p4a_recipes

# (str) Format of packaging (apk or aab)
android.release_artifact = apk
android.debug_artifact = apk

[buildozer]

# (str) Sur WSL local uniquement (évite les erreurs d'extraction DrvFS) :
# décommentez la ligne suivante ou utilisez un build_dir Linux.
# Ne pas laisser actif sur Google Colab.
# build_dir = /home/daniel/buildozer-build

# (int) Log level (0 = error only, 1 = info, 2 = debug and error)
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
warn_on_root = 1
