#!/usr/bin/env python3
"""Arranca la ISO en QEMU y mide si el ESCRITORIO REAL se dibuja.

Contrato de salida (se imprime siempre, se lee):
  ACELERACION=kvm|tcg
  (por intento) INTENTO=n DIM=.. COLORES=.. VEREDICTO=..
  ESCRITORIO=OK intento=<n> evidencia=<png>
  ESCRITORIO=FAIL motivo=<...> ultimo_frame=<png>
exit 0 solo si imprimio ESCRITORIO=OK.

Por que un solo proceso Python y no bash + socket por intento:
- La version anterior abria una conexion QMP nueva en cada vuelta; a la 4ta
  captura QEMU dejaba de responder (el chardev QMP admite un cliente a la vez)
  y el resto de los 40 intentos se iba en silencio. Aca hay UNA conexion por
  toda la corrida.
- Guarda el ultimo frame aunque falle: sin ver la pantalla no se puede saber si
  el guest quedo en un panic de kernel o en una consola en blanco.
"""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def cargar_medidor():
    spec = importlib.util.spec_from_file_location("medidor", AQUI / "medir-captura.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Qmp:
    """Una conexion QMP persistente."""

    def __init__(self, ruta, espera=30):
        fin = time.time() + espera
        while True:
            try:
                self.s = socket.socket(socket.AF_UNIX)
                self.s.settimeout(20)
                self.s.connect(str(ruta))
                break
            except OSError:
                if time.time() > fin:
                    raise
                time.sleep(1)
        self.f = self.s.makefile("rw")
        self.f.readline()  # saludo
        self.cmd(execute="qmp_capabilities")

    def cmd(self, **kw):
        self.f.write(json.dumps(kw) + "\n")
        self.f.flush()
        while True:
            linea = self.f.readline()
            if not linea:
                return None
            d = json.loads(linea)
            if "return" in d or "error" in d:
                return d

    def screendump(self, destino):
        r = self.cmd(execute="screendump", arguments={"filename": str(destino)})
        return bool(r and "return" in r)

    def click_abs(self, x, y):
        """Mueve el puntero absoluto (virtio-tablet) y hace click izquierdo."""
        self.cmd(execute="input-send-event", arguments={"events": [
            {"type": "abs", "data": {"axis": "x", "value": int(x)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y)}},
        ]})
        time.sleep(0.2)
        self.cmd(execute="input-send-event", arguments={"events": [
            {"type": "btn", "data": {"down": True, "button": "left"}},
        ]})
        time.sleep(0.1)
        self.cmd(execute="input-send-event", arguments={"events": [
            {"type": "btn", "data": {"down": False, "button": "left"}},
        ]})

    def tecla(self, qcode):
        self.cmd(execute="input-send-event", arguments={"events": [
            {"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": qcode}}},
            {"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": qcode}}},
        ]})


def capturar_configuracion(qmp, outdir, medidor, base_bytes):
    """Click en el boton Configuracion de la barra y captura el panel abierto.

    La barra superior flotante mide ~44 px y el boton Configuracion es el
    ultimo widget a la derecha (despues de la bandeja). Se prueban coordenadas
    y se compara contra el escritorio base; un cambio apreciable = popup.
    """
    base = medidor.pixeles(base_bytes)
    if not base:
        print("CONFIGURACION=FAIL motivo=captura_base_ilegible")
        return False
    w, h, _, _ = base
    destino = outdir / "configuracion.png"
    temporal = outdir / "frame-config.ppm"
    # El tooltip del boton cambia ~2% de la pantalla; el panel (440x540) cambia
    # ~15-20%. Con 2% se aprobaba una captura con tooltip y sin panel (live
    # 1.0.0), asi que el umbral es 5%.
    umbral = 0.05
    # El boton Configuracion es el ultimo de la barra, centrado cerca de x=1246
    # (dx=34) e y=30 en 1280x800.
    candidatos = []
    for dx in (34, 30, 38, 26, 42, 18, 48, 56, 70, 88, 108, 128):
        for fy in (0.038, 0.034, 0.028, 0.022):
            candidatos.append((w - max(1, w * dx // 1280), int(h * fy)))
    mejor = 0.0
    for px, py in candidatos:
        ax = int(px * 32767 / max(1, w - 1))
        ay = int(py * 32767 / max(1, h - 1))
        qmp.click_abs(ax, ay)
        time.sleep(1.3)
        if not qmp.screendump(temporal):
            continue
        datos = temporal.read_bytes()
        frac = medidor.diferencia_fraccion(base_bytes, datos)
        if frac is None:
            continue
        mejor = max(mejor, frac)
        if frac >= umbral:
            destino.write_bytes(datos)
            print("CONFIGURACION=OK evidencia=%s cambio=%.2f%% click=%d,%d"
                  % (destino, frac * 100, px, py))
            return True
        qmp.tecla("esc")
        time.sleep(0.4)
    if temporal.exists():
        destino.write_bytes(temporal.read_bytes())
        temporal.unlink()
    print("CONFIGURACION=FAIL motivo=sin_panel max_cambio=%.2f%%" % (mejor * 100))
    return False


def main():
    if len(sys.argv) < 2:
        print("ESCRITORIO=FAIL motivo=falta_iso")
        return 2
    iso = sys.argv[1]
    outdir = Path(sys.argv[2] if len(sys.argv) > 2 else "./evidencia")
    intentos = int(os.environ.get("INTENTOS", "40"))
    espera = int(os.environ.get("ESPERA", "15"))
    memoria = os.environ.get("MEMORIA_MB", "4096")
    cpus = os.environ.get("CPUS", "4")

    outdir.mkdir(parents=True, exist_ok=True)
    # El socket QMP NO puede vivir en un montaje de Windows (drvfs no soporta
    # bind de sockets unix): siempre en un tmpdir del sistema.
    qmp_sock = Path(tempfile.mkdtemp(prefix="orion-qmp-")) / "qmp.sock"
    serial = outdir / "serial.log"
    frame = outdir / "frame.ppm"
    for ruta in (qmp_sock, serial, frame):
        if ruta.exists():
            ruta.unlink()

    if not Path(iso).is_file():
        print("ESCRITORIO=FAIL motivo=iso_inexistente")
        return 2

    # /dev/kvm puede existir sin permiso de escritura (root:kvm 660 y el usuario
    # fuera del grupo kvm; medido en el run 49461597247). Se intenta abrir antes
    # de darlo por ausente: es la diferencia entre 3 min y 20 min de corrida.
    if os.path.exists("/dev/kvm") and not os.access("/dev/kvm", os.W_OK):
        try:
            subprocess.run(["sudo", "-n", "chmod", "666", "/dev/kvm"],
                           capture_output=True, timeout=20)
        except Exception:
            pass
    if os.path.exists("/dev/kvm") and os.access("/dev/kvm", os.W_OK):
        acel = ["-enable-kvm", "-cpu", "host"]
        print("ACELERACION=kvm")
    else:
        # SIN KVM se corta aca: medido en el run 49458830512 (runner sin
        # /dev/kvm), la ISO arranca por TCG y en 240 s no llega al escritorio:
        # 4 min tirados y el run igual falla. Mejor fallar en 1 s con el motivo
        # claro (es infra: se relanza) que esperar media hora para nada.
        # Forzar TCG a proposito: ORION_PERMITIR_TCG=1.
        if os.environ.get("ORION_PERMITIR_TCG") != "1":
            print("ACELERACION=sin_kvm")
            print("ESCRITORIO=FAIL motivo=sin_kvm (este runner no expuso /dev/kvm;"
                  " relanzar. Para forzar TCG: ORION_PERMITIR_TCG=1)")
            return 5
        acel = ["-accel", "tcg,thread=multi", "-cpu", "qemu64"]
        print("ACELERACION=tcg")

    # Firmware: por defecto BIOS (syslinux). Con ORION_FIRMWARE=uefi se arranca
    # con OVMF, que es la UNICA forma de probar que el bootmode
    # `uefi.systemd-boot` del profiledef realmente llega al escritorio (el CI
    # solo probaba BIOS). OVMF necesita una copia escribible de las VARS.
    firmware = os.environ.get("ORION_FIRMWARE", "bios").lower()
    extra = []
    if firmware == "uefi":
        code = vars_ = None
        for code_c in ("/usr/share/OVMF/OVMF_CODE_4M.fd",
                       "/usr/share/OVMF/OVMF_CODE.fd",
                       "/usr/share/ovmf/OVMF.fd"):
            if Path(code_c).is_file():
                code = code_c
                break
        for vars_c in ("/usr/share/OVMF/OVMF_VARS_4M.fd",
                       "/usr/share/OVMF/OVMF_VARS.fd",
                       "/usr/share/ovmf/OVMF_VARS.fd"):
            if Path(vars_c).is_file():
                vars_ = vars_c
                break
        if not code:
            print("FIRMWARE=uefi")
            print("ESCRITORIO=FAIL motivo=sin_ovmf (falta el paquete ovmf en el runner)")
            return 6
        copia_vars = Path(os.path.dirname(str(serial))) / "OVMF_VARS.fd"
        if vars_:
            with open(vars_, "rb") as fi, open(copia_vars, "wb") as fo:
                fo.write(fi.read())
            extra = ["-drive", "if=pflash,format=raw,readonly=on,file=%s" % code,
                     "-drive", "if=pflash,format=raw,file=%s" % copia_vars]
        else:
            extra = ["-bios", code]
        print("FIRMWARE=uefi code=%s vars=%s" % (code, vars_ or "(solo bios)"))
    else:
        print("FIRMWARE=bios")

    orden = [
        "qemu-system-x86_64", "-m", memoria, "-smp", cpus, *acel,
        *extra,
        "-cdrom", str(iso), "-boot", "order=d",
        "-device", "virtio-vga",
        "-device", "virtio-tablet-pci",
        "-display", "none",
        "-qmp", "unix:%s,server,nowait" % qmp_sock,
        "-serial", "file:%s" % serial,
        "-netdev", "user,id=n0", "-device", "virtio-net-pci,netdev=n0",
    ]
    with open(outdir / "qemu.log", "wb") as log:
        qemu = subprocess.Popen(orden, stdout=log, stderr=log)

    try:
        time.sleep(5)
        if qemu.poll() is not None:
            print("ESCRITORIO=FAIL motivo=qemu_murio rc=%s" % qemu.returncode)
            return 3
        medidor = cargar_medidor()
        try:
            qmp = Qmp(qmp_sock)
        except Exception as exc:
            print("ESCRITORIO=FAIL motivo=qmp_no_responde error=%s" % exc)
            return 4

        ultimo = None
        for i in range(1, intentos + 1):
            time.sleep(espera)
            try:
                pista = serial.read_text(encoding="utf-8", errors="replace").strip().splitlines()
                linea = pista[-1][-110:] if pista else ""
            except OSError:
                linea = ""
            print("INTENTO=%d serial=%s" % (i, linea.replace("\n", " ")))
            if not qmp.screendump(frame):
                print("INTENTO=%d screendump=fallo" % i)
                continue
            datos = frame.read_bytes()
            try:
                from io import StringIO
                from contextlib import redirect_stdout
                buf = StringIO()
                with redirect_stdout(buf):
                    rc = medidor.medir(datos)
                salida = buf.getvalue().strip().replace("\n", " ")
            except Exception as exc:
                print("INTENTO=%d medicion_error=%s" % (i, exc))
                continue
            print("INTENTO=%d %s" % (i, salida))
            if rc == 0:
                destino = outdir / "escritorio.png"
                destino.write_bytes(datos)
                print("ESCRITORIO=OK intento=%d evidencia=%s" % (i, destino))
                try:
                    capturar_configuracion(qmp, outdir, medidor, datos)
                except Exception as exc:
                    print("CONFIGURACION=FAIL motivo=excepcion_%s" % exc.__class__.__name__)
                return 0
            ultimo = outdir / "ultimo.png"
            ultimo.write_bytes(datos)

        # sin escritorio: dejar el frame y el serial para poder mirarlos
        if frame.exists():
            (outdir / "ultimo.png").write_bytes(frame.read_bytes())
        print("ESCRITORIO=FAIL motivo=sin_escritorio_en_%d_intentos ultimo_frame=%s"
              % (intentos, outdir / "ultimo.png"))
        return 1
    finally:
        qemu.kill()
        try:
            qemu.wait(timeout=10)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
