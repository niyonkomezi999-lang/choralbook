import os
os.environ["KIVY_GL_BACKEND"] = "angle_sdl2"

import traceback

result = "TEST OK: toggle_theme existe sur ChoralBookApp"
try:
    from main import ChoralBookApp
    assert hasattr(ChoralBookApp, "toggle_theme"), "toggle_theme manquant"
except Exception as e:
    result = f"TEST FAILED: {e}\n{traceback.format_exc()}"

with open("test_toggle_result.txt", "w") as f:
    f.write(result)
