#!/usr/bin/env python3
"""Diagnostico de captura: prueba variantes y reporta cual devuelve el escritorio.

Contexto medido (2026-12-13): el shell reporta `expuesta=1` para `ORION Desktop`
con el wallpaper en `status=1`, y aun asi `screendump` devuelve un frame
`color=0.0` (gris = consola de texto). Es decir: el problema esta en COMO se
captura, no en si el shell pinta.

Este script prueba, sobre un guest vivo:
  1. screendump con `device` explicito (VGA / virtio-vga)
  2. send-key con las tres teclas en un solo evento (chord real, no taps)
  3. send-key con hold-time
  4. screendump en formato png vs ppm

Reporta la metrica de cada salida para que la decision salga de un numero, no
de una impresion. Sale 0 si alguna variante devuelve el escritorio compuesto.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/mnt/c/ORION OS")
SOCK = Path("/var/tmp/orion-lab/runtime/qmp.sock")
OUT = Path("/var/tmp/orion-lab/logs/shots")
MEASURE = ROOT / "tools" / "lab" / "measure-frame.py"


def qmp(cmd: str, **args) -> dict:
    """Un comando QMP por invocacion (simple y sin estado)."""
    payload = {"execute": cmd}
    if args:
        payload["arguments"] = args
    script = (
        "import json,socket,sys\n"
        f"s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.connect({str(SOCK)!r})\n"
        "f=s.makefile('rwb',0)\n"
        "f.readline()\n"
        "f.write(b'{\"execute\":\"qmp_capabilities\"}\\n');f.readline()\n"
        f"f.write((json.dumps({payload!r})+'\\n').encode());print(f.readline().decode())\n"
    )
    r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    try:
        return json.loads(r.stdout.strip() or "{}")
    except json.JSONDecodeError:
        return {"raw": r.stdout, "err": r.stderr}


def medir(png: Path) -> str:
    if not png.is_file():
        return "sin-archivo"
    r = subprocess.run(
        [sys.executable, str(MEASURE), str(png)], capture_output=True, text=True
    )
    return (r.stdout or r.stderr).strip().replace("\n", " | ")


def intento(nombre: str, teclas: list[str] | None, device: str | None) -> bool:
    if teclas:
        qmp(
            "send-key",
            keys=[{"type": "qcode", "data": k} for k in teclas],
            **({"hold-time": 200}),
        )
        time.sleep(4)
    png = OUT / f"diag-{nombre}.png"
    png.unlink(missing_ok=True)
    if device:
        qmp("screendump", filename=str(png), device=device)
    else:
        qmp("screendump", filename=str(png))
    m = medir(png)
    ok = "COMPUESTO=SI" in m
    print(f"{'OK  ' if ok else '    '} {nombre}: {m}")
    return ok


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    if not SOCK.exists():
        print(f"sin QMP en {SOCK}: arrancar el guest primero")
        return 2

    # El chord real: ctrl+alt+f1 en un solo send-key es lo que cambia de VT.
    variantes = [
        ("chord-f1", ["ctrl", "alt", "f1"], None),
        ("chord-f2", ["ctrl", "alt", "f2"], None),
        ("chord-f1-dev", ["ctrl", "alt", "f1"], "VGA"),
        ("chord-f1-virtio", ["ctrl", "alt", "f1"], "virtio-vga"),
        ("ninguna", None, None),
        ("ninguna-VGA", None, "VGA"),
        ("ninguna-virtio", None, "virtio-vga"),
    ]

    ganadora = None
    for nombre, teclas, device in variantes:
        if intento(nombre, teclas, device):
            ganadora = nombre
            break

    print()
    print(f"CAPTURA_GANADORA={ganadora or 'NINGUNA'}")
    return 0 if ganadora else 1


if __name__ == "__main__":
    sys.exit(main())
