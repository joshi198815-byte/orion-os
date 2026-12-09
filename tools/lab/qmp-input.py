#!/usr/bin/env python3
"""ORION OS - entrada de raton/teclado por QMP sobre la sesion del guest.

Motivo: la evidencia de escritorio (P4/Dock con ventana abierta) no se puede
producir sin interactuar con el guest. `screendump` solo prueba que hay
framebuffer; abrir una aplicacion real exige mover el puntero y clickear el
icono del Dock. QMP expone eso con input-send-event (abs) y send-key.

Uso:
  qmp-input.py <qmp.sock> move <x> <y>
  qmp-input.py <qmp.sock> click <x> <y>
  qmp-input.py <qmp.sock> key <nombre> [<nombre> ...]
  qmp-input.py <qmp.sock> type <texto>

Los eventos absolutos requieren el dispositivo usb-tablet que ya monta
tools/testing/lab-boot-c.sh; con usb-kbd las teclas van al seat activo.
"""
import json
import socket
import sys
import time

# QMP key names (qcode) para lo que usa el laboratorio.
QCODES = {
    " ": "spc", "-": "minus", ".": "dot", "/": "slash", "\n": "ret",
    "_": "shift-minus", ":": "shift-semicolon",
}
SHIFTED = {"_", ":", "!", "?", "%", "*", "(", ")"}


def connect(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(20)
    s.connect(path)
    f = s.makefile("rwb")

    def rd():
        line = f.readline()
        if not line:
            raise RuntimeError("QMP cerro la conexion")
        return json.loads(line)

    rd()  # saludo
    f.write(b'{"execute":"qmp_capabilities"}\n')
    f.flush()
    rd()
    return s, f, rd


def cmd(f, rd, name, args=None):
    payload = {"execute": name}
    if args:
        payload["arguments"] = args
    f.write((json.dumps(payload) + "\n").encode())
    f.flush()
    return rd()


def move(f, rd, x, y):
    return cmd(f, rd, "input-send-event", {"events": [
        {"type": "abs", "data": {"axis": "x", "value": int(x)}},
        {"type": "abs", "data": {"axis": "y", "value": int(y)}},
    ]})


def click(f, rd, x, y):
    move(f, rd, x, y)
    time.sleep(0.35)
    for down in (True, False):
        cmd(f, rd, "input-send-event", {"events": [
            {"type": "btn", "data": {"down": down, "button": "left"}},
        ]})
        time.sleep(0.12)


def qcode(ch):
    if ch in QCODES:
        return QCODES[ch]
    if ch.isalpha():
        base = ch.lower()
        return ("shift-" + base) if ch.isupper() else base
    if ch.isdigit():
        return ch
    raise SystemExit(f"caracter sin qcode: {ch!r}")


def key(f, rd, names):
    events = []
    for n in names:
        events.append({"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": n}}})
        events.append({"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": n}}})
    return cmd(f, rd, "input-send-event", {"events": events})


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    sock = argv[1]
    op = argv[2]
    s, f, rd = connect(sock)
    try:
        if op == "move":
            r = move(f, rd, argv[3], argv[4])
        elif op == "click":
            click(f, rd, argv[3], argv[4])
            r = {"return": "click"}
        elif op == "key":
            r = key(f, rd, argv[3:])
        elif op == "type":
            for ch in argv[3]:
                key(f, rd, [qcode(ch)])
                time.sleep(0.04)
            r = {"return": "typed"}
        else:
            raise SystemExit(f"operacion desconocida: {op}")
    finally:
        f.close()
        s.close()
    if "error" in r:
        print(f"QMP_ERROR {r['error']}")
        return 2
    if op in ("move", "click"):
        print(f"POINTER={argv[3]},{argv[4]} op={op} qmp=OK")
    else:
        print(f"KEY op={op} qmp=OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
