import time
from kivy.clock import Clock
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

for _ in range(30):
    time.sleep(0.02)
    Clock.tick()

sv = sync_screen.ids.content_scroll
child_box = sv.children[0]
print(f"sv: height={sv.height}, scroll_y={sv.scroll_y}")
print(f"child_box: height={child_box.height}, minimum_height={child_box.minimum_height}, pos={child_box.pos}")
for i, c in enumerate(child_box.children):
    print(f"  child {i} ({c.__class__.__name__} id={getattr(c, 'id', None)}): pos={c.pos}, size={c.size}")

btn = sync_screen.ids.start_server_btn
print("btn.pos:", btn.pos)
print("btn.parent:", btn.parent)
print("btn.parent.pos:", btn.parent.pos)
