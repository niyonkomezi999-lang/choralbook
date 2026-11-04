from kivymd.app import MDApp
from app.screens.sync.sync import SyncScreen
from app.models.choir import Choir
from app.models.user import User
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.input.motionevent import MotionEvent
import time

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

class TestApp(MDApp):
    def build(self):
        Window.size = (400, 750)
        self.current_choir = Choir(uuid='test-choir-uuid', name='Test Choir', owner_id=1, id=1)
        self.current_user = User(uuid='user-uuid', name='Chef', id=1)
        self.local_device_uuid = 'device-uuid'
        self.screen = SyncScreen()
        return self.screen

if __name__ == '__main__':
    app = TestApp()
    app._run_prepare()
    screen = app.screen
    screen.on_pre_enter()

    for _ in range(10):
        Clock.tick()

    btn = screen.ids.get('start_server_btn')
    cx = btn.x + btn.width / 2
    cy = btn.y + btn.height / 2
    wcx, wcy = btn.to_window(cx, cy)

    btn_events = []
    btn.bind(on_release=lambda *_: btn_events.append('RELEASE'))
    btn.bind(on_press=lambda *_: btn_events.append('PRESS'))

    sv = [c for c in screen.walk() if c.__class__.__name__ == 'ScrollView'][0]

    touch = MockTouch(wcx, wcy)
    print('Calling sv.on_touch_down...')
    sv.on_touch_down(touch)
    print('After sv.on_touch_down: btn_events =', btn_events)

    # In Kivy, on desktop SDL2 mouse click:
    # Does ScrollView delay by scroll_timeout?
    print('ScrollView.scroll_timeout =', sv.scroll_timeout)
    print('ScrollView.scroll_distance =', sv.scroll_distance)

    # Let us advance clock until _change_touch_mode is called
    Clock.tick()
    Clock.tick()
    Clock.tick()
    time.sleep(0.3)
    Clock.tick()
    Clock.tick()

    print('After timeout: btn_events =', btn_events, 'btn.state =', btn.state)
    print('touch.grab_list =', [g() for g in touch.grab_list])

    print('Calling sv.on_touch_up...')
    sv.on_touch_up(touch)
    print('After sv.on_touch_up: btn_events =', btn_events, 'btn.state =', btn.state)
    print('Server thread:', screen.server_thread)
    if screen.server_thread:
        screen.stop_server()
