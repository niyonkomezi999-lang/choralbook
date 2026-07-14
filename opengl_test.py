from OpenGL.GL import glGetString, GL_VERSION
from OpenGL.GLUT import glutInit, glutCreateWindow

glutInit()
glutCreateWindow(b"Test")

print(glGetString(GL_VERSION))