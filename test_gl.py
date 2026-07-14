from kivy.config import Config

Config.set("graphics", "multisamples", "0")
Config.set("graphics", "fullscreen", "0")
Config.set("graphics", "resizable", "0")

import os
os.environ["KIVY_GL_BACKEND"] = "angle_sdl2"

from kivy.app import App
from kivy.uix.label import Label

class TestApp(App):
    def build(self):
        return Label(text="Bonjour")

TestApp().run()