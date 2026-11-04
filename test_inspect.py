from kivymd.app import MDApp
from app.screens.sync.sync import SyncScreen
from app.models.choir import Choir
from app.models.user import User
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.input.motionevent import MotionEvent

class MockTouch(MotionEvent):
    def __init__(self, x, y):
        super().__init__('mouse', 1, (x, y))
        self.profile = ['pos']
        self.x = x
        self.y = y
        self.px = x
        self.py = y
        self.ox = x
        self.oy = y
        self.dx = 0
        self.dy = 0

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
    
    # Trace on_touch_down through each widget from screen down to btn
    sv = None
    for child in screen.walk():
        if child.__class__.__name__ == 'ScrollView':
            sv = child
            break

    # Find the path from screen to btn
    path = []
    curr = btn
    while curr:
        path.append(curr)
        curr = curr.parent
    path.reverse()

    cx = btn.x + btn.width / 2
    cy = btn.y + btn.height / 2
    wcx, wcy = btn.to_window(cx, cy)
    print(f'Button local pos: {btn.pos}, window center: ({wcx}, {wcy})')

    touch = MockTouch(wcx, wcy)
    
    # Let us step through each widget in path and see how it dispatches touch
    for idx, widget in enumerate(path):
        print(f'\nStep {idx}: {widget.__class__.__name__} (id={getattr(widget, "id", None)})')
        print(f'  pos={widget.pos}, size={widget.size}')
        print(f'  touch.pos=({touch.x}, {touch.y})')
        print(f'  collide_point(touch.x, touch.y) = {widget.collide_point(touch.x, touch.y)}')
        if idx < len(path) - 1:
            child = path[idx + 1]
            print(f'  next child in path is {child.__class__.__name__}')
            print(f'  child in widget.children? {child in widget.children}')
            # Let us see what widget.on_touch_down does!
