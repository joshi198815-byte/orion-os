#!/usr/bin/env python3
"""ORION OS - T1: mueve el puntero con QMP y captura el framebuffer.

El Dock se auto-oculta cuando el puntero no esta encima, asi que para verlo hay
que provocar el revelado con eventos de entrada REALES: el pipeline ya lo hace
con eventos `rel`, pero un relative de 400px depende de donde este el puntero y
del tamano del framebuffer. Con `usb-tablet` conectado se puede usar `abs`, que
es determinista.

Uso:
  qmp-dock-shot.py <qmp.sock> <salida.ppm> <x> <y> [espera_ms]

Imprime POINTER_POS / SCREENDUMP para dejar rastro en el log de la corrida.
"""
import json
import socket
import sys
import time


def connect(path):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(20)
    s.connect(path)
    f = s.makefile("rwb", buffering=0)
    f.readline()  # banner qmp_version

    def cmd(**kw):
        f.write((json.dumps(kw) + "\n").encode())
        while True:
            line = f.readline()
            if not line:
                raise SystemExit("QMP cerrado")
            try:
                msg = json.loads(line)
            except Exception:
                continue
            if "return" in msg or "error" in msg:
                return msg

    cmd(execute="qmp_capabilities")
    return cmd


def main():
    sock, out, x, y = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    wait = (int(sys.argv[5]) if len(sys.argv) > 5 else 1500) / 1000.0
    cmd = connect(sock)
    ev = {"events": [
        {"type": "abs", "data": {"axis": "x", "value": x}},
        {"type": "abs", "data": {"axis": "y", "value": y}},
    ]}
    r = cmd(execute="input-send-event", arguments=ev)
    print("POINTER_POS=%d,%d qmp=%s" % (x, y, "OK" if "return" in r else r))
    time.sleep(wait)  # el revelado del Dock es animado en el shell
    r = cmd(execute="screendump", arguments={"filename": out})
    if "error" in r:
        print("SCREENDUMP=FAIL %s" % r["error"])
        return 2
    print("SCREENDUMP=%s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
