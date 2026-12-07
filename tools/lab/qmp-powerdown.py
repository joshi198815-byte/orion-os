#!/usr/bin/env python3
"""Apaga el guest por QMP (system_powerdown) y espera a que muera el proceso.

Uso: qmp-powerdown.py <qmp.sock> [timeout_s]
"""
import json
import os
import socket
import sys
import time


def main(argv):
    sock_path = argv[1]
    timeout = int(argv[2]) if len(argv) > 2 else 90
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(20)
    s.connect(sock_path)

    def recv():
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        return buf

    recv()
    for cmd in ({"execute": "qmp_capabilities"},
                {"execute": "system_powerdown"}):
        s.sendall((json.dumps(cmd) + "\n").encode())
        print(recv().decode().strip())
    # esperar a que QEMU cierre el socket
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            probe.settimeout(2)
            probe.connect(sock_path)
            probe.close()
        except OSError:
            print("QMP_GONE despues de %.0fs" % (time.time() - t0))
            return
        time.sleep(2)
    print("QMP_STILL_UP despues de %ds" % timeout)


if __name__ == "__main__":
    main(sys.argv)
