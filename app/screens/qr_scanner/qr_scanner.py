"""
QRScannerScreen — Lecteur de QR Code avec caméra et fallback collage
Design séparé dans qr_scanner.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/qr_scanner/ (Doc 10 §5)
"""

import threading
import logging
from kivy.clock import Clock
from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel
from kivy.app import App

logger = logging.getLogger(__name__)


class QRScannerScreen(MDScreen):
    """
    Real QR Code scanner (Doc 5 §13 / Doc 6 §4.1). Uses the device camera when
    available and decodes frames with `pyzbar` (+ PIL/numpy). When the camera or
    a decoder library is unavailable (e.g. desktop), a paste fallback is offered
    so the same discovery flow still works.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.camera = None
        self._poll_ev = None
        self._camera_setup_done = False

    def on_pre_enter(self, *args):
        if not self._camera_setup_done:
            self._setup_camera()
            self._camera_setup_done = True
        if self.camera:
            self._poll_ev = Clock.schedule_interval(self._poll_frame, 0.5)

    def on_leave(self, *args):
        if self._poll_ev:
            self._poll_ev.cancel()
            self._poll_ev = None
        if self.camera:
            self.camera.play = False

    def _setup_camera(self):
        """Initialise la caméra et l'ajoute au preview (ou affiche un fallback)."""
        preview = self.ids.get("preview")
        if not preview:
            return

        try:
            try:
                from kivy.core.camera.camera_opencv import CameraOpenCV
                from kivy.graphics.texture import Texture
                if not hasattr(CameraOpenCV, '_patched_safe'):
                    CameraOpenCV._patched_safe = True
                    _orig_init = CameraOpenCV.init_camera

                    def safe_init_camera(cam_self):
                        if not hasattr(cam_self, 'fps'):
                            cam_self.fps = 1.0 / 30
                        try:
                            _orig_init(cam_self)
                        except Exception as exc:
                            logger.warning(
                                "Impossible d'initialiser la caméra OpenCV : %s",
                                exc
                            )
                            cam_self._device = None
                            cam_self.stopped = True

                    def safe_update(cam_self, dt):
                        if getattr(cam_self, 'stopped', True) or getattr(cam_self, '_device', None) is None:
                            return
                        try:
                            if hasattr(cam_self._device, 'isOpened') and not cam_self._device.isOpened():
                                return
                            ret, frame = cam_self._device.read()
                            if not ret or frame is None:
                                return
                            if cam_self._texture is None:
                                cam_self._texture = Texture.create(cam_self._resolution)
                                cam_self._texture.flip_vertical()
                                cam_self.dispatch('on_load')
                            cam_self._format = 'bgr'
                            cam_self._buffer = frame.reshape(-1)
                            cam_self._copy_to_gpu()
                        except Exception as exc:
                            logger.debug(
                                "Impossible de mettre à jour l'image caméra : %s",
                                exc
                            )

                    CameraOpenCV.init_camera = safe_init_camera
                    CameraOpenCV._update = safe_update
            except Exception as exc:
                logger.warning(
                    "Patches OpenCV non applicables : %s",
                    exc
                )
            from kivy.uix.camera import Camera
            self.camera = Camera(play=False, resolution=(640, 480))
            if getattr(self.camera._camera, '_device', None) is None:
                raise RuntimeError("Aucun appareil photo connecté")
            preview.add_widget(self.camera)
            self.camera.play = True
        except Exception:
            self.camera = None
            preview.add_widget(MDLabel(
                text="Caméra indisponible sur cet appareil.\nUtilisez la saisie ou le collage ci-dessous.",
                halign="center",
                font_style="Body",
                role="medium",
                theme_text_color="Custom",
                text_color=(0.5, 0.5, 0.6, 1)
            ))

    def _poll_frame(self, dt):
        if not self.camera or not self.camera.texture:
            return
        text = self._decode_texture(self.camera.texture)
        if text:
            self._deliver(text)

    def _decode_texture(self, texture):
        try:
            from pyzbar.pyzbar import decode
            from PIL import Image
            import numpy as np
            pixels = texture.pixels
            w, h = texture.width, texture.height
            arr = np.frombuffer(pixels, dtype=np.uint8)
            img = Image.frombytes("RGBA", (w, h), arr.tobytes()).convert("RGB")
            results = decode(img)
            if results:
                return results[0].data.decode("utf-8")
        except Exception as exc:
            logger.warning("Impossible de décoder le QR Code : %s", exc)
            return None
        return None

    def use_paste(self, *args):
        paste_field = self.ids.get("paste_field")
        if not paste_field:
            return
        text = paste_field.text.strip()
        if text:
            self._deliver(text)

    def _deliver(self, payload):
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