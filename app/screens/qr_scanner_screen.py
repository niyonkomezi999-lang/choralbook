import threading
from kivy.clock import Clock
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.app import App
from kivy.metrics import dp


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
        self.build_ui()

    def build_ui(self):
        main = BoxLayout(orientation="vertical")
        self.toolbar = MDTopAppBar(
            title="Scanner un QR Code", elevation=4,
            left_action_items=[["arrow-left", self.go_back]])
        main.add_widget(self.toolbar)

        # Camera preview (best-effort: requires hardware + a QR decoder library)
        self.preview = AnchorLayout(size_hint_y=0.55)
        try:
            from kivy.uix.camera import Camera
            self.camera = Camera(play=False, resolution=(640, 480))
            self.preview.add_widget(self.camera)
            self.camera.play = True
        except Exception:
            self.camera = None
            self.preview.add_widget(MDLabel(
                text="Caméra indisponible sur cet appareil.\nUtilisez le collage ci-dessous.",
                halign="center", theme_text_color="Secondary"))
        main.add_widget(self.preview)

        self.status_lbl = MDLabel(
            text="Pointez le QR Code vers la caméra…", halign="center",
            size_hint_y=None, height=dp(40), theme_text_color="Secondary")
        main.add_widget(self.status_lbl)

        self.paste_field = MDTextField(
            hint_text="Coller le code QR / UUID", mode="rectangle",
            size_hint_y=None, height=dp(48))
        main.add_widget(self.paste_field)

        btn_box = BoxLayout(orientation="horizontal", spacing=dp(10),
                            size_hint_y=None, height=dp(48), padding=[dp(12), 0, dp(12), 0])
        btn_box.add_widget(MDRaisedButton(text="Utiliser le collage", on_release=self.use_paste))
        main.add_widget(btn_box)
        self.add_widget(main)

    def on_pre_enter(self, *args):
        if self.camera:
            self._poll_ev = Clock.schedule_interval(self._poll_frame, 0.5)

    def on_leave(self, *args):
        if self._poll_ev:
            self._poll_ev.cancel()
            self._poll_ev = None
        if self.camera:
            self.camera.play = False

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
        except Exception:
            return None
        return None

    def use_paste(self, instance):
        text = self.paste_field.text.strip()
        if text:
            self._deliver(text)

    def _deliver(self, payload):
        app = App.get_running_app()
        cb = getattr(app, "qr_scan_callback", None)
        ret = getattr(app, "qr_scan_return", "sync")
        if cb:
            cb(payload)
        app.root_sm.current = ret

    def go_back(self, *args):
        app = App.get_running_app()
        app.root_sm.current = getattr(app, "qr_scan_return", "sync")
