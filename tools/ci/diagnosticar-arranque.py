#!/usr/bin/env python3
"""Muestra por que la ISO no llega al escritorio: arranca con console=ttyS0.

El arranque normal (syslinux) no escribe nada al puerto serie despues de
"Loading initramfs...ok": el kernel no recibe console=ttyS0, asi que un panic
queda invisible y la pantalla se queda en un solo color. Este diagnostico saca
vmlinuz+initramfs del ISO y los arranca con -kernel/-append para leer el log
completo del kernel.

Salida: imprime el serial (ultimas lineas) y VEREDICTO_ARRANQUE=...
exit 0 siempre que haya podido correr (es diagnostico, no gate).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

APPEND = ("archisobasedir=arch archisolabel=ORION_OS "
          "console=ttyS0,115200 earlyprintk=serial ignore_loglevel "
          "systemd.show_status=yes")


def extraer(iso, destino):
    """Saca vmlinuz e initramfs del ISO. Devuelve (kernel, initrd) o None."""
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    if shutil.which("xorriso"):
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", iso,
                        "-extract", "/arch/boot/x86_64", str(destino)],
                       capture_output=True, timeout=600)
    if shutil.which("bsdtar"):
        subprocess.run(["bsdtar", "-xf", iso, "-C", str(destino),
                        "arch/boot/x86_64/vmlinuz-linux",
                        "arch/boot/x86_64/initramfs-linux.img"],
                       capture_output=True, timeout=600)
    campos = list(destino.rglob("vmlinuz*"))
    initrds = list(destino.rglob("initramfs*.img"))
    if not campos or not initrds:
        return None
    return campos[0], initrds[0]


def main():
    if len(sys.argv) < 2:
        print("DIAG=FAIL motivo=falta_iso")
        return 2
    iso = sys.argv[1]
    outdir = Path(sys.argv[2] if len(sys.argv) > 2 else "./diagnostico")
    outdir.mkdir(parents=True, exist_ok=True)
    espera = int(os.environ.get("DIAG_ESPERA", "150"))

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
    ]
    with open(outdir / "qemu-diag.log", "wb") as log:
        qemu = subprocess.Popen(orden, stdout=log, stderr=log)
    try:
        time.sleep(espera)
        if qemu.poll() is not None:
            print("DIAG_QEMU=salio_rc%s" % qemu.returncode)
        try:
            import json
            import socket
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(20)
            s.connect(str(qmp_sock))
            f = s.makefile("rw")
            f.readline()
            for cmd in (
                {"execute": "qmp_capabilities"},
                {"execute": "screendump", "arguments": {"filename": str(frame)}},
            ):
                f.write(json.dumps(cmd) + "\n")
                f.flush()
                f.readline()
            print("DIAG_FRAME=%s" % (frame if frame.exists() else "sin_frame"))
        except Exception as exc:
            print("DIAG_QMP=fallo %s" % exc)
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
