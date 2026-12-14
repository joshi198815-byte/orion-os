#!/usr/bin/env python3
"""Escribe en la VM por QMP (send-key), sin necesitar serial interactivo.

Problema que resuelve
---------------------
La VM arranca con `-serial file:...`: el log se puede LEER pero no escribir. La
ISO actual tampoco habilita sddm (se compilo antes del preset), asi que el
sistema se queda en `archiso login:`. Sin acceso de teclado no se puede entrar a
lanzar el display manager, y recompilar la ISO cuesta 20-40 min.

QMP tiene `send-key`, que inyecta pulsaciones en el dispositivo de entrada de la
VM. Eso llega a tty1 (la consola que se ve en la pantalla VNC) y permite
loguearse como root y arrancar sddm.

Uso:
    python3 escribir-qmp.py --socket /tmp/orion-web-qmp.sock --texto root
    python3 escribir-qmp.py --socket /tmp/orion-web-qmp.sock --texto "systemctl start sddm" --enter
"""

from __future__ import annotations

import argparse
import json
import socket
import time

# Mapa de caracteres a qcodes de QEMU (set 1). Cubre lo necesario para escribir
# en una shell: minusculas, digitos, espacio, guion, barra y punto.
QCODES = {
    "a": "a", "b": "b", "c": "c", "d": "d", "e": "e", "f": "f", "g": "g",
    "h": "h", "i": "i", "j": "j", "k": "k", "l": "l", "m": "m", "n": "n",
    "o": "o", "p": "p", "q": "q", "r": "r", "s": "s", "t": "t", "u": "u",
    "v": "v", "w": "w", "x": "x", "y": "y", "z": "z",
    "1": "1", "2": "2", "3": "3", "4": "4", "5": "5",
    "6": "6", "7": "7", "8": "8", "9": "9", "0": "0",
    " ": "spc", "-": "minus", "/": "slash", ".": "dot", ",": "comma",
    "_": "underscore", "@": "at", ":": "colon", "=": "equal",
}

SHIFT = {"_", "@", ":", "?", "!", '"', "'", "(", ")", "*", "&", "$", "#"}


def _enviar(sock: socket.socket, payload: dict) -> None:
    sock.sendall((json.dumps(payload) + "\n").encode())


def _leer(sock: socket.socket, buffer: bytes = b"") -> tuple[dict, bytes]:
    while b"\n" not in buffer:
        trozo = sock.recv(65536)
        if not trozo:
            raise RuntimeError("QMP cerro la conexion")
        buffer += trozo
    linea, _, resto = buffer.partition(b"\n")
    return json.loads(linea.decode("utf-8", "replace")), resto


def conectar(ruta: str) -> tuple[socket.socket, bytes]:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(15)
    sock.connect(ruta)
    saludo, buffer = _leer(sock)
    if "QMP" not in saludo:
        raise RuntimeError(f"saludo inesperado: {saludo}")
    _enviar(sock, {"execute": "qmp_capabilities"})
    while True:
        datos, buffer = _leer(sock, buffer)
        if "return" in datos and "event" not in datos:
            break
        if "error" in datos:
            raise RuntimeError(f"QMP: {datos['error']}")
    return sock, buffer


def tecla(sock: socket.socket, buffer: bytes, qcodigo: str, shift: bool = False) -> bytes:
    teclas = [{"type": "qcode", "data": "shift"}] if shift else []
    teclas.append({"type": "qcode", "data": qcodigo})
    _enviar(sock, {"execute": "send-key", "arguments": {"keys": teclas}})
    while True:
        datos, buffer = _leer(sock, buffer)
        if "return" in datos and "event" not in datos:
            return buffer
        if "error" in datos:
            raise RuntimeError(f"send-key {qcodigo}: {datos['error']}")


def escribir(sock: socket.socket, buffer: bytes, texto: str,
             pausa: float = 0.06) -> bytes:
    for ch in texto:
        minus = ch.lower()
        qc = QCODES.get(minus)
        if qc is None and ch.isalpha():
            qc = ch
        if qc is None:
            # Caracter no mapeado: se omite en vez de romper la secuencia.
            print(f"AVISO=sin_qcode {ch!r}")
            continue
        buffer = tecla(sock, buffer, qc, shift=(ch in SHIFT or ch.isupper()))
        time.sleep(pausa)
    return buffer


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="escribir-qmp")
    p.add_argument("--socket", required=True)
    p.add_argument("--texto", required=True)
    p.add_argument("--enter", action="store_true", help="pulsa Enter al final")
    p.add_argument("--pausa", type=float, default=0.06)
    args = p.parse_args(argv)

    sock, buffer = conectar(args.socket)
    try:
        buffer = escribir(sock, buffer, args.texto, args.pausa)
        if args.enter:
            buffer = tecla(sock, buffer, "ret")
        print(f"ESCRITO={args.texto!r} enter={args.enter}")
        return 0
    finally:
        sock.close()


if __name__ == "__main__":
    raise SystemExit(main())
