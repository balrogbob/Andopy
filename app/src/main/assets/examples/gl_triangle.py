"""A spinning triangle with OpenGL ES 3.0 (andopy_gui.gl). Touch to change its color."""
import math

import numpy as np
from andopy_gui import gl
from andopy_gui.gl.gles import *

VS = """#version 300 es
layout(location = 0) in vec2 pos;
layout(location = 1) in vec3 color;
uniform float angle;
uniform float aspect;
out vec3 v_color;
void main() {
    float c = cos(angle), s = sin(angle);
    vec2 p = vec2(c * pos.x - s * pos.y, s * pos.x + c * pos.y);
    gl_Position = vec4(p.x / aspect, p.y, 0.0, 1.0);
    v_color = color;
}
"""
FS = """#version 300 es
precision mediump float;
in vec3 v_color;
uniform float tint;
out vec4 frag;
void main() { frag = vec4(mix(v_color, v_color.bgr, tint), 1.0); }
"""

view = gl.window("Triangle")
state = {"tint": 0.0, "prog": None}
view.bind("<Button-1>", lambda e: state.update(tint=1.0 - state["tint"]))


def draw(f):
    if state["prog"] is None:
        state["prog"] = gl.program(VS, FS)
        verts = np.array([0.0, 0.7, 1, 0, 0,
                          -0.6, -0.4, 0, 1, 0,
                          0.6, -0.4, 0, 0, 1], dtype=np.float32)
        glBindVertexArray(glGenVertexArrays(1))
        glBindBuffer(GL_ARRAY_BUFFER, glGenBuffers(1))
        glBufferData(GL_ARRAY_BUFFER, verts, GL_STATIC_DRAW)
        glEnableVertexAttribArray(0)
        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 20, 0)
        glEnableVertexAttribArray(1)
        glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 20, 8)
    prog = state["prog"]
    glClearColor(0.08, 0.08, 0.12, 1)
    glClear(GL_COLOR_BUFFER_BIT)
    glUseProgram(prog)
    glUniform1f(glGetUniformLocation(prog, "angle"), f.time)
    glUniform1f(glGetUniformLocation(prog, "aspect"), f.aspect)
    glUniform1f(glGetUniformLocation(prog, "tint"), state["tint"])
    glDrawArrays(GL_TRIANGLES, 0, 3)


gl.run(view, draw)
