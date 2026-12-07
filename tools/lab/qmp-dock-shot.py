#!/usr/bin/env python3
"""ORION OS - T1: mueve el puntero con QMP y captura el framebuffer.

El Dock se auto-oculta cuando el puntero no esta encima, asi que para verlo hay
que provocar el revelado con eventos de entrada REALES: el pipeline ya lo hace
con eventos `rel`, pero un relative de 400px depende de donde este el puntero y
del tamano del framebuffer. Con `usb-tablet` conectado se puede usar `abs`, que
es determinista.

Uso:
  qmp-dock-shot.py <qmp.sock> <salida.ppm> <x> <y> [espera_ms] [WxH]
  qmp-dock-shot.py --selftest

<x>,<y> van en PIXELES de pantalla; se convierten al eje absoluto 0..0x7FFF de
QEMU con `axis_value()`. <WxH> es el tamano del framebuffer (default 1280x800).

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


def axis_value(px, extent):
    """Pixel de pantalla -> eje absoluto de QEMU (0..0x7FFF sobre el rango).

    `usb-tablet` espera el eje normalizado, NO el pixel: pasar 1240 tal cual
    dejaba el puntero a 1240/32767 del ancho, o sea pegado al borde IZQUIERDO
    (~48px en 1280), y el Dock nunca se revelaba. El mapeo usa extent-1 para que
    el ultimo pixel caiga en 0x7FFF exacto.
    """
    if extent <= 1:
        return 0
    px = max(0, min(px, extent - 1))
    return int(round(px * 0x7FFF / float(extent - 1)))


def selftest():
    checks = [
        (axis_value(0, 1280), 0),
        (axis_value(1279, 1280), 0x7FFF),
        (axis_value(1280, 1280), 0x7FFF),   # fuera de rango -> clamp
        (axis_value(-5, 1280), 0),
        (axis_value(799, 800), 0x7FFF),
        (axis_value(10, 1), 0),
    ]
    bad = [(got, want) for got, want in checks if got != want]
    # El centro de la pantalla (px 639.5 en 1280) no cae en un pixel entero: se
    # exige que quede a menos de MEDIO paso de eje (0x7FFF/(1280-1)/2 ~ 12.8).
    mid = axis_value(640, 1280)
    tol = 0x7FFF / 1279.0 / 2.0
    if abs(mid - 0x7FFF / 2.0) > tol:
        bad.append((mid, "centro dentro de medio paso de %.1f" % (0x7FFF / 2.0)))
    if bad:
        print("SELFTEST=FAIL %s" % bad)
        return 1
    print("SELFTEST=PASS checks=%d axis=0..0x7FFF centro=%d" % (len(checks) + 1, mid))
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        return selftest()
    if len(sys.argv) < 5:
        print("uso: qmp-dock-shot.py <qmp.sock> <salida.ppm> <x> <y> [espera_ms] [WxH]")
        return 64
    sock, out, x, y = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    wait = (int(sys.argv[5]) if len(sys.argv) > 5 else 1500) / 1000.0
    w, h = 1280, 800
    if len(sys.argv) > 6:
        w, h = (int(v) for v in sys.argv[6].lower().split("x"))
    cmd = connect(sock)
    ev = {"events": [
        {"type": "abs", "data": {"axis": "x", "value": axis_value(x, w)}},
        {"type": "abs", "data": {"axis": "y", "value": axis_value(y, h)}},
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
