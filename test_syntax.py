import os
os.environ["KIVY_GL_BACKEND"] = "angle_sdl2"

import traceback

result = "TEST OK"
try:
    import py_compile
    py_compile.compile("main.py", doraise=True)
    py_compile.compile("app/screens/home/home.py", doraise=True)
    from kivy.lang import Builder
    Builder.load_file("app/screens/home/home.kv")
except Exception as e:
    result = f"TEST FAILED: {e}\n{traceback.format_exc()}"

with open("test_result.txt", "w") as f:
    f.write(result)