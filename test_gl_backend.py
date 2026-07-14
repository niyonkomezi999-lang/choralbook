import os

os.environ["KIVY_GL_BACKEND"] = "glew"

from kivy.app import App
from kivy.uix.label import Label

class TestApp(App):
    def build(self):
        return Label(text="GLEW Test")

TestApp().run()