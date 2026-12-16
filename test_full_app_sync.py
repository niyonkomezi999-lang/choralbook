import time
import os
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.input.motionevent import MotionEvent

class MockTouch(MotionEvent):
    def __init__(self, x, y):
        super().__init__('mouse', 1, (x, y))
        self.profile = ['pos', 'button']
        self.button = 'left'
        self.pos = (x, y)
        self.x = x
        self.y = y
        self.px = x
        self.py = y
        self.ox = x
        self.oy = y
        self.dx = 0
        self.dy = 0
        self.time_start = time.time()

from kivymd.uix.screenmanager import MDScreenManager
from main import ChoralBookApp

app = ChoralBookApp()
app._run_prepare()

for _ in range(15):
    Clock.tick()

tab_sm = None
for s in app.root.screens:
    for child in s.walk():
        if isinstance(child, MDScreenManager) and 'sync' in child.screen_names:
            tab_sm = child
            break

tab_sm.current = "sync"
sync_screen = tab_sm.get_screen("sync")
sync_screen.on_pre_enter()

for _ in range(20):
    time.sleep(0.02)
    Clock.tick()

btn = sync_screen.ids.start_server_btn
print("Initial btn.text:", btn.text)
print("Initial session_ready:", sync_screen.session_ready)

# Center of btn in window: (200.0, 472.0)
target_x = 200.0
target_y = 472.0
print(f"Testing touch at ({target_x}, {target_y})")

touch = MockTouch(target_x, target_y)
Window.dispatch('on_touch_down', touch)
touch.time_end = time.time()
Window.dispatch('on_touch_up', touch)

for _ in range(30):
    time.sleep(0.02)
    Clock.tick()

print("\n--- After click ---")
print("btn.text:", btn.text)
print("session_ready:", sync_screen.session_ready)
print("qr_img.opacity:", sync_screen.ids.qr_img.opacity)
print("qr_img.texture:", sync_screen.ids.qr_img.texture)
print("copy_payload_btn height:", sync_screen.ids.copy_payload_btn.height)
print("copy_payload_btn opacity:", sync_screen.ids.copy_payload_btn.opacity)

assert btn.text == "Arrêter", f"Expected 'Arrêter' but got {btn.text}"
assert sync_screen.session_ready is True
assert sync_screen.ids.qr_img.opacity == 1
assert sync_screen.ids.qr_img.texture is not None, "QR code texture was not generated!"

if sync_screen.server_thread:
    sync_screen.stop_server()

print("\nSUCCESS: Full app integration test passed perfectly!")
