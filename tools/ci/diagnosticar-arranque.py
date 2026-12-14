#!/usr/bin/env python3
"""Muestra por que la ISO no llega al escritorio.

Dos limites de la verificacion normal, resueltos aca:
1. El arranque por syslinux no le pasa console=ttyS0 al kernel: el serial queda
   mudo y un fallo de sesion es invisible. Este script saca vmlinuz+initramfs
   del ISO y arranca con -kernel/-append console=ttyS0 ignore_loglevel.
2. El serial solo trae mensajes de systemd. El motivo real (kwin_wayland, DRM,
   EACCES) vive en el journal, asi que despues del arranque entra por SSH y lo
   trae. Medido: "Started Session 1 of User orion" a los 18 s y a los 36 s
   "Stopping User Manager for UID 1000" con la pantalla en negro uniforme.

Salida: DIAG_*, lineas SERIAL| y GUEST|, y VEREDICTO_ARRANQUE=...
exit 0 siempre que haya podido correr (es diagnostico, no gate).
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

APPEND = ("archisobasedir=arch archisolabel=ORION_OS "
          "console=ttyS0,115200 earlyprintk=serial ignore_loglevel "
          "systemd.show_status=yes")

ORDENES_GUEST = [
    "echo SESIONES; loginctl list-sessions --no-legend",
    "echo CARD0; fuser -v /dev/dri/card0 2>&1 | tail -4",
    "echo KWIN; journalctl -b --no-pager -t kwin_wayland -n 40 | tail -40",
    "echo PLASMA; journalctl -b --no-pager _COMM=plasmashell -n 30 | tail -30",
    "echo SDDM; journalctl -b -u sddm --no-pager -n 25 | tail -25",
    ("echo DRM; journalctl -b --no-pager | grep -iE "
     "'atomic commit|EACCES|no outputs|kwin_wayland|drm' | tail -25"),
]


def extraer(iso, destino):
    """Saca vmlinuz e initramfs del ISO. Devuelve (kernel, initrd) o None."""
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    if shutil.which("xorriso"):
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", iso,
                        "-extract", "/arch/boot/x86_64", str(destino)],
                       capture_output=True, timeout=900)
    if not list(destino.rglob("vmlinuz*")) and shutil.which("bsdtar"):
        subprocess.run(["bsdtar", "-xf", iso, "-C", str(destino),
                        "arch/boot/x86_64/vmlinuz-linux",
                        "arch/boot/x86_64/initramfs-linux.img"],
                       capture_output=True, timeout=900)
    campos = list(destino.rglob("vmlinuz*"))
    initrds = list(destino.rglob("initramfs*.img"))
    if not campos or not initrds:
        return None
    return campos[0], initrds[0]


def journal():
    """Trae el journal del guest por SSH (hostfwd 2223 -> 22)."""
    if not shutil.which("sshpass"):
        print("DIAG_JOURNAL=omitido_falta_sshpass")
        return
    ssh = ["sshpass", "-p", os.environ.get("GUEST_PASS", "orion"),
           "ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=8",
           "-p", "2223", "root@127.0.0.1"]
    for orden in ORDENES_GUEST:
        try:
            r = subprocess.run(ssh + [orden], capture_output=True, text=True,
                               timeout=90)
        except Exception as exc:
            print("DIAG_JOURNAL=fallo %s" % exc)
            return
        salida = (r.stdout or r.stderr).strip()
        if not salida:
            print("GUEST| (vacio) %s" % orden[:50])
        for linea in salida.splitlines()[-45:]:
            print("GUEST| " + linea[:200])


def main():
    if len(sys.argv) < 2:
        print("DIAG=FAIL motivo=falta_iso")
        return 2
    iso = sys.argv[1]
    outdir = Path(sys.argv[2] if len(sys.argv) > 2 else "./diagnostico")
    outdir.mkdir(parents=True, exist_ok=True)
    espera = int(os.environ.get("DIAG_ESPERA", "120"))

    r = extraer(iso, outdir / "boot")
    if not r:
        print("DIAG=FAIL motivo=no_se_pudo_extraer_kernel_o_initramfs")
        return 2
    kernel, initrd = r
    print("DIAG_KERNEL=%s bytes=%d" % (kernel.name, kernel.stat().st_size))
    print("DIAG_INITRD=%s bytes=%d" % (initrd.name, initrd.stat().st_size))

    serial = outdir / "serial-diag.log"
    frame = outdir / "frame-diag.ppm"
    # El socket QMP NO puede vivir en un montaje de Windows (drvfs no soporta
    # bind de sockets unix): siempre en un tmpdir del sistema.
    qmp_sock = Path(tempfile.mkdtemp(prefix="orion-diag-")) / "qmp.sock"
    for p in (serial, frame, qmp_sock):
        if p.exists():
            p.unlink()

    acel = ["-enable-kvm", "-cpu", "host"] if (
        os.path.exists("/dev/kvm") and os.access("/dev/kvm", os.W_OK)
    ) else ["-accel", "tcg,thread=multi", "-cpu", "qemu64"]

    orden = [
        "qemu-system-x86_64", "-m", "4096", "-smp", "4", *acel,
        "-kernel", str(kernel), "-initrd", str(initrd), "-append", APPEND,
        "-cdrom", str(iso),
        "-device", "virtio-vga", "-display", "none",
        "-qmp", "unix:%s,server,nowait" % qmp_sock,
        "-serial", "file:%s" % serial,
        "-netdev", "user,id=n0,hostfwd=tcp::2223-:22",
        "-device", "virtio-net-pci,netdev=n0",
    ]
    with open(outdir / "qemu-diag.log", "wb") as log:
        qemu = subprocess.Popen(orden, stdout=log, stderr=log)
    try:
        time.sleep(espera)
        if qemu.poll() is not None:
            print("DIAG_QEMU=salio_rc%s" % qemu.returncode)
        try:
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(20)
            s.connect(str(qmp_sock))
            f = s.makefile("rw")
            f.readline()
            f.write(json.dumps({"execute": "qmp_capabilities"}) + "\n")
            f.flush()
            f.readline()
            f.write(json.dumps({"execute": "screendump",
                                "arguments": {"filename": str(frame)}}) + "\n")
            f.flush()
            f.readline()
            print("DIAG_FRAME=%s" % (frame if frame.exists() else "sin_frame"))
        except Exception as exc:
            print("DIAG_QMP=fallo %s" % exc)
        journal()
    finally:
        qemu.kill()

    texto = serial.read_text(encoding="utf-8", errors="replace") if serial.exists() else ""
    lineas = [l for l in texto.splitlines() if l.strip()]
    print("DIAG_SERIAL_LINEAS=%d" % len(lineas))
    for l in lineas[-45:]:
        print("SERIAL| " + l[:200])
    if not lineas:
        print("VEREDICTO_ARRANQUE=sin_salida_serial")
    elif any("Kernel panic" in l or "Attempted to kill init" in l for l in lineas):
        print("VEREDICTO_ARRANQUE=panic")
    elif any("Reached target" in l or "Startup finished" in l for l in lineas):
        print("VEREDICTO_ARRANQUE=arranco")
    else:
        print("VEREDICTO_ARRANQUE=incompleto")
    return 0


if __name__ == "__main__":
    sys.exit(main())
