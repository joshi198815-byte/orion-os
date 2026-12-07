#!/usr/bin/env python3
"""Muestrea colores crudos de un PPM: cabecera + valores en puntos fijos.

Sirve para calibrar las firmas de color de dock-activity.py contra un frame
real, en vez de adivinar los canales.
"""
import sys

p = sys.argv[1]
data = open(p, "rb").read()
print("HEADER=%r" % data[:20])
# parse como P6 simple
i = 2
vals = []
while len(vals) < 3:
    while data[i : i + 1].isspace():
        i += 1
    if data[i : i + 1] == b"#":
        while data[i : i + 1] != b"\n":
            i += 1
        continue
    s = i
    while not data[i : i + 1].isspace():
        i += 1
    vals.append(int(data[s:i]))
i += 1
w, h, mx = vals
print("W=%d H=%d MAX=%d OFF=%d FILESIZE=%d" % (w, h, mx, i, len(data)))
px = data[i:]

def at(x, y):
    o = (y * w + x) * 3
    return (px[o], px[o + 1], px[o + 2])

for (x, y, what) in [
    (640, 770, "centro del Dock (entre iconos)"),
    (592, 762, "punto de actividad izq"),
    (618, 760, "tile dolphin"),
    (664, 745, "borde superior del Dock"),
    (200, 770, "fondo abajo-izq"),
    (640, 400, "fondo medio"),
    (640, 700, "fondo sobre el Dock"),
]:
    print("%-32s (%4d,%3d) = %s" % (what, x, y, at(x, y)))
