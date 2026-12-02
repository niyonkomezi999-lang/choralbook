"""
QRScannerScreen — Lecteur de QR Code avec caméra et fallback collage
Design séparé dans qr_scanner.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/qr_scanner/ (Doc 10 §5)
"""

import logging
from threading import Thread

from kivy.clock import Clock
from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel
from kivy.app import App
from kivy.utils import platform

logger = logging.getLogger(__name__)
CAMERA_PERMISSION = "android.permission.CAMERA"


class QRScannerScreen(MDScreen):
    """
    Scans QR codes from the device camera using OpenCV. When the camera or
    decoder is unavailable, a paste fallback keeps the discovery flow usable.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.camera = None
        self._poll_ev = None
        self._scan_active = False
        self._scan_completed = False
        self._decode_in_progress = False
        self._scan_generation = 0

    def on_pre_enter(self, *args):
        self._scan_generation += 1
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
        if self.camera:
            self.camera.play = True
        elif not self._setup_camera():
            return
        if self.camera and self._poll_ev is None:
            self._poll_ev = Clock.schedule_interval(self._poll_frame, 0.5)

    def on_leave(self, *args):
        self._stop_camera()

    def _stop_camera(self):
        self._scan_active = False
        self._scan_generation += 1
        if self._poll_ev:
            self._poll_ev.cancel()
            self._poll_ev = None
        if self.camera:
            self.camera.play = False

    def _setup_camera(self):
        """Initialise la caméra et l'ajoute au preview (ou affiche un fallback)."""
        preview = self.ids.get("preview")
        if not preview:
            return False

        try:
            if platform != "android":
                try:
                    from kivy.core.camera.camera_opencv import CameraOpenCV
                    from kivy.graphics.texture import Texture
                    if not hasattr(CameraOpenCV, "_patched_safe"):
                        CameraOpenCV._patched_safe = True
                        orig_init = CameraOpenCV.init_camera

                        def safe_init_camera(cam_self):
                            if not hasattr(cam_self, "fps"):
                                cam_self.fps = 1.0 / 30
                            try:
                                orig_init(cam_self)
                            except Exception as exc:
                                logger.warning(
                                    "Impossible d'initialiser la caméra OpenCV : %s",
                                    exc
                                )
                                cam_self._device = None
                                cam_self.stopped = True

                        # Kivy's Clock resolves bound callbacks by __name__.
                        def _update(cam_self, dt):
                            if (
                                getattr(cam_self, "stopped", True)
                                or getattr(cam_self, "_device", None) is None
                            ):
                                return
                            try:
                                if (
                                    hasattr(cam_self._device, "isOpened")
                                    and not cam_self._device.isOpened()
                                ):
                                    return
                                ret, frame = cam_self._device.read()
                                if not ret or frame is None:
                                    return
                                if cam_self._texture is None:
                                    cam_self._texture = Texture.create(
                                        cam_self._resolution
                                    )
                                    cam_self._texture.flip_vertical()
                                    cam_self.dispatch("on_load")
                                cam_self._format = "bgr"
                                cam_self._buffer = frame.reshape(-1)
                                cam_self._copy_to_gpu()
                            except Exception as exc:
                                logger.debug(
                                    "Impossible de mettre à jour l'image caméra : %s",
                                    exc
                                )

                        CameraOpenCV.init_camera = safe_init_camera
                        CameraOpenCV._update = _update
                except Exception as exc:
                    logger.warning("Patches OpenCV non applicables : %s", exc)
            from kivy.uix.camera import Camera
            self.camera = Camera(play=False, resolution=(640, 480))
            if not self._camera_provider_available(
                getattr(self.camera, "_camera", None)
            ):
                raise RuntimeError("Aucun appareil photo connecté")
            preview.add_widget(self.camera)
            self.camera.play = True
            return True
        except Exception as exc:
            logger.warning("Impossible d'ouvrir la caméra : %s", exc)
            self.camera = None
            self._show_camera_fallback(
                "Caméra indisponible sur cet appareil. "
                "Utilisez la saisie ou le collage ci-dessous."
            )
            return False

    @staticmethod
    def _camera_provider_available(camera_provider):
        if camera_provider is None:
            return False
        if platform == "android":
            return getattr(camera_provider, "_android_camera", None) is not None
        if not hasattr(camera_provider, "_device"):
            return True
        device = camera_provider._device
        if device is None:
            return False
        is_opened = getattr(device, "isOpened", None)
        return not callable(is_opened) or is_opened()

    def _show_camera_fallback(self, message):
        preview = self.ids.get("preview")
        status = self.ids.get("status_lbl")
        if status:
            status.text = message
        if not preview:
            return
        preview.clear_widgets()
        preview.add_widget(MDLabel(
            text=message,
            halign="center",
            font_style="Body",
            role="medium",
            theme_text_color="Custom",
            text_color=(0.5, 0.5, 0.6, 1)
        ))

    def _poll_frame(self, dt):
        if (
            not self._scan_active
            or self._scan_completed
            or self._decode_in_progress
            or not self.camera
            or not self.camera.texture
        ):
            return
        try:
            texture = self.camera.texture
            pixels = bytes(texture.pixels)
            width, height = texture.width, texture.height
        except Exception as exc:
            logger.warning("Impossible de lire l'image de la caméra : %s", exc)
            return

        self._decode_in_progress = True
        generation = self._scan_generation
        try:
            Thread(
                target=self._decode_frame,
                args=(pixels, width, height, generation),
                daemon=True
            ).start()
        except RuntimeError as exc:
            self._decode_in_progress = False
            logger.error("Impossible de démarrer le décodage QR : %s", exc)

    def _decode_frame(self, pixels, width, height, generation):
        try:
            payload = self._decode_pixels(pixels, width, height)
        except Exception as exc:
            logger.warning("Erreur pendant le décodage QR : %s", exc)
            payload = None
        Clock.schedule_once(
            lambda _dt: self._on_frame_decoded(generation, payload), 0
        )

    def _on_frame_decoded(self, generation, payload):
        self._decode_in_progress = False
        if (
            generation != self._scan_generation
            or not self._scan_active
            or self._scan_completed
        ):
            return
        if payload:
            self._deliver(payload)

    def _decode_texture(self, texture):
        return self._decode_pixels(
            bytes(texture.pixels), texture.width, texture.height
        )

    def _decode_pixels(self, pixels, width, height):
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            logger.error("Le décodeur QR OpenCV est indisponible : %s", exc)
            return None

        try:
            frame = np.frombuffer(pixels, dtype=np.uint8).reshape(
                height, width, 4
            )
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_RGBA2RGB)
            detector = cv2.QRCodeDetector()
            data, _points, _straight = detector.detectAndDecode(rgb_frame)
            if data:
                return data
        except Exception as exc:
            logger.warning("Impossible de décoder le QR Code : %s", exc)
        return None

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