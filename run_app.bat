@echo off
cd /d C:\Users\DANIEL\Desktop\choralbook\choralbook
set KIVY_GL_BACKEND=sdl2
set KIVY_NO_ARGS=1
.\venv\Scripts\python.exe main.py > C:\Users\DANIEL\Desktop\app_output.txt 2>&1
