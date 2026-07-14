import sys
import os
os.environ['KIVY_GL_BACKEND'] = 'sdl2'
os.environ['KIVY_NO_ARGS'] = '1'

try:
    import kivy
    print(f"Kivy {kivy.__version__} imported OK")
    from kivy.core.window import Window
    print("Window OK")
    print("SUCCESS: Kivy works!")
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()