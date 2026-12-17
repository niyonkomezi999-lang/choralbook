"""
QRScannerScreen — Lecteur de QR Code avec caméra et fallback collage
Design séparé dans qr_scanner.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/qr_scanner/ (Doc 10 §5)
"""

import logging

from kivy.clock import Clock
from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel, MDIcon
from kivy.uix.boxlayout import BoxLayout
from kivy.metrics import dp
from app.widgets.song_card import (
    C_TITLE_LIGHT,
    C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT,
    C_TEXT_MUTED_DARK,
)
from kivy.app import App
from kivy.utils import platform

logger = logging.getLogger(__name__)
CAMERA_PERMISSION = "android.permission.CAMERA"


class QRScannerScreen(MDScreen):
    """
    Uses the native CameraX/ZXing scanner on Android.
    Manual entry remains available when camera scanning is unavailable.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._scan_active = False
        self._scan_completed = False
        self._native_scan_callback = None

    def on_pre_enter(self, *args):
        self._scan_active = True
        self._scan_completed = False
        if platform == "android":
            self._request_camera_permission()
        else:
            self._start_camera()

    def _request_camera_permission(self):
        try:
            from android.permissions import check_permission, request_permissions
        except ImportError as exc:
            logger.error("API des permissions Android indisponible : %s", exc)
            self._show_camera_fallback(
                "Impossible de demander l'autorisation caméra. "
                "Vous pouvez saisir ou coller le code."
            )
            return

        if check_permission(CAMERA_PERMISSION):
            self._start_camera()
            return

        def on_result(_permissions, grants):
            granted = len(grants) == 1 and bool(grants[0])
            Clock.schedule_once(
                lambda _dt: self._on_camera_permission_result(granted), 0
            )

        request_permissions([CAMERA_PERMISSION], on_result)

    def _on_camera_permission_result(self, granted):
        if not self._scan_active:
            return
        if granted:
            self._start_camera()
        else:
            self._show_camera_fallback(
                "Autorisez l'accès à la caméra pour scanner un QR Code, "
                "ou saisissez/collez le code ci-dessous."
            )

    def _start_camera(self):
        if not self._scan_active:
            return
        if platform != "android":
            self._show_camera_fallback(
                "Le scan caméra est disponible uniquement sur Android. "
                "Saisissez ou collez le code ci-dessous."
            )
            return
        self._start_native_camera()

    def _start_native_camera(self):
        try:
            from jnius import PythonJavaClass, autoclass, java_method
        except ImportError as exc:
            logger.error("Pyjnius est indisponible pour le scanner natif : %s", exc)
            self._show_camera_fallback(
                "Scanner natif indisponible. Vous pouvez saisir ou coller le code."
            )
            return

        screen = self

        class ScanCallback(PythonJavaClass):
            __javainterfaces__ = ["org/choralbook/qr/QrScanCallback"]
            __javacontext__ = "app"

            @java_method("(Ljava/lang/String;)V")
            def onResult(self, payload):
                result = str(payload) if payload else None
                Clock.schedule_once(
                    lambda _dt: screen._on_native_scan_result(result), 0
                )

        callback = ScanCallback()
        try:
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            bridge = autoclass("org.choralbook.qr.QrScannerBridge")
            bridge.launch(activity, callback)
        except Exception as exc:
            logger.error("Impossible de démarrer le scanner CameraX : %s", exc)
            self._show_camera_fallback(
                "Impossible de démarrer le scanner natif. "
                "Vous pouvez saisir ou coller le code."
            )
            return

        self._native_scan_callback = callback

    def _on_native_scan_result(self, payload):
        self._native_scan_callback = None
        if not self._scan_active or self._scan_completed:
            return
        if payload:
            self._deliver(payload)
        else:
            status = self.ids.get("status_lbl")
            if status:
                status.text = "Scan annulé. Vous pouvez réessayer ou coller un code."

    def on_leave(self, *args):
        self._stop_camera()

    def _stop_camera(self):
        self._scan_active = False

    def _show_camera_fallback(self, message):
        preview = self.ids.get("preview")
        status = self.ids.get("status_lbl")
        if status:
            status.text = "Saisie manuelle disponible"
        if not preview:
            return
        app = App.get_running_app()
        is_dark = (
            getattr(app, "theme_cls", None)
            and app.theme_cls.theme_style == "Dark"
        )
        title_color = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_color = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        preview.clear_widgets()
        fallback = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            size_hint=(0.88, None),
            height=dp(170),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        fallback.add_widget(MDIcon(
            icon="camera-off-outline",
            font_size="42sp",
            size_hint=(None, None),
            size=(dp(48), dp(48)),
            pos_hint={"center_x": 0.5},
            theme_icon_color="Custom",
            icon_color=(124/255, 77/255, 255/255, 1),
        ))
        fallback.add_widget(MDLabel(
            text="Scan caméra indisponible",
            font_style="Title",
            role="medium",
            bold=True,
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=dp(34),
            theme_text_color="Custom",
            text_color=title_color,
        ))
        fallback.add_widget(MDLabel(
            text=message,
            font_style="Body",
            role="medium",
            halign="center",
            valign="top",
            size_hint_y=None,
            height=dp(72),
            theme_text_color="Custom",
            text_color=muted_color,
        ))
        preview.add_widget(fallback)

    def use_paste(self, *args):
        paste_field = self.ids.get("paste_field")
        if not paste_field:
            return
        text = paste_field.text.strip()
        if text:
            self._deliver(text)

    def _deliver(self, payload):
        if self._scan_completed:
            return
        self._scan_completed = True
        self._stop_camera()
        app = App.get_running_app()
        cb = getattr(app, "qr_scan_callback", None)
        ret = getattr(app, "qr_scan_return", "sync")
        if cb:
            cb(payload)
        if ret in ("sync", "choirs", "home", "programs", "settings"):
            app.goto_tab(ret)
        else:
            app.root_sm.current = ret

    def go_back(self, *args):
        app = App.get_running_app()
        ret = getattr(app, "qr_scan_return", "sync")
        if ret in ("sync", "choirs", "home", "programs", "settings"):
            app.goto_tab(ret)
        else:
            app.root_sm.current = ret


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "qr_scanner.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)