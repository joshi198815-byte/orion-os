#!/usr/bin/env python3
"""Verifica la INSTALACION a disco de ORION OS en QEMU (FASE 3).

Hasta esta fase el CI solo probaba el LIVE: la ISO arranca y muestra Plasma.
Nunca se comprobo que ORION se instale EN UN DISCO y que ESE disco arranque
solo hasta el escritorio. Este script hace las dos cosas:

  Fase A (live -> disco): arranca la ISO con un disco qcow2 y consola serie,
      entra por getty en ttyS0 y corre
          orion-instalar --auto --disco /dev/vda [--serial]
      Espera `INSTALADO=OK` (pacstrap baja ~1 GB: son varios minutos) y, si
      no aparece o sale `INSTALADO=FAIL`, corta con el motivo real.

  Fase B (disco -> escritorio): apaga la VM, arranca DESDE EL DISCO (BIOS u
      OVMF segun el firmware pedido), espera la sesion grafica, toma capturas
      por QMP y las mide con tools/ci/medir-captura.py (resolucion >= 1024x700,
      >24 colores, COBERTURA >= 20%). Solo entonces imprime ESCRITORIO=OK.

Contrato de salida (se imprime una sola linea final):
    INSTALACION=OK firmware=bios|uefi paquetes=N cobertura=XX%
    INSTALACION=FAIL motivo=<cual>
exit 0 solo con INSTALACION=OK.
"""
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
APPEND_LIVE = ("archisobasedir=arch archisolabel=ORION_OS "
               "console=ttyS0,115200 ignore_loglevel systemd.show_status=yes")


def cargar_medidor():
    spec = importlib.util.spec_from_file_location("medidor", AQUI / "medir-captura.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Qmp:
    def __init__(self, ruta, espera=40):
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
        self.f.readline()

    def cmd(self, ejec, args=None):
        payload = {"execute": ejec}
        if args:
            payload["arguments"] = args
        self.f.write(json.dumps(payload) + "\n")
        self.f.flush()
        while True:
            linea = self.f.readline()
            if not linea:
                return None
            dato = json.loads(linea)
            if "return" in dato or "error" in dato:
                return dato

    def screendump(self, destino):
        self.cmd("screendump", {"filename": str(destino), "format": "png"})


class Serie:
    """Consola serie bidireccional (chardev unix, server, wait=on)."""

    def __init__(self, ruta, espera=60):
        fin = time.time() + espera
        while True:
            try:
                self.s = socket.socket(socket.AF_UNIX)
                self.s.settimeout(5)
                self.s.connect(str(ruta))
                break
            except OSError:
                if time.time() > fin:
                    raise
                time.sleep(1)

    def leer(self, segundos=3):
        fin = time.time() + segundos
        datos = b""
        while time.time() < fin:
            self.s.settimeout(max(0.2, fin - time.time()))
            try:
                d = self.s.recv(65536)
            except (socket.timeout, OSError):
                break
            if not d:
                break
            datos += d
        return datos.decode("utf-8", "replace")

    def enviar(self, texto):
        self.s.sendall((texto + "\n").encode())
        time.sleep(0.5)


def extraer(iso: Path, destino: Path):
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True, exist_ok=True)
    if shutil.which("bsdtar"):
        subprocess.run(["bsdtar", "-xf", str(iso), "-C", str(destino),
                        "arch/boot/x86_64/vmlinuz-linux",
                        "arch/boot/x86_64/initramfs-linux.img"],
                       capture_output=True, timeout=900)
    kern = list(destino.rglob("vmlinuz*"))
    init = list(destino.rglob("initramfs*.img"))
    if not kern or not init:
        return None
    return kern[0], init[0]


def aceleracion():
    if os.path.exists("/dev/kvm") and os.access("/dev/kvm", os.W_OK):
        return ["-enable-kvm", "-cpu", "host"], "kvm"
    return ["-accel", "tcg,thread=multi", "-cpu", "qemu64"], "tcg"


def firmware_args(firmware: str, outdir: Path):
    if firmware == "uefi":
        code = vars_ = None
        for c in ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd"):
            if Path(c).is_file():
                code = c
                break
        for v in ("/usr/share/OVMF/OVMF_VARS_4M.fd", "/usr/share/OVMF/OVMF_VARS.fd"):
            if Path(v).is_file():
                vars_ = v
                break
        if not code:
            return None
        copia = outdir / "OVMF_VARS.fd"
        if vars_:
            shutil.copyfile(vars_, copia)
            return ["-drive", "if=pflash,format=raw,readonly=on,file=%s" % code,
                    "-drive", "if=pflash,format=raw,file=%s" % copia]
        return ["-bios", code]
    return []


def fase_a(iso: Path, disco: Path, outdir: Path, firmware: str) -> tuple:
    """Instala el disco desde el live. Devuelve (ok, motivo, paquetes)."""
    r = extraer(iso, outdir / "boot")
    if not r:
        return False, "no_se_pudo_extraer_kernel_o_initramfs", 0
    kernel, initrd = r

    tmp = Path(tempfile.mkdtemp(prefix="orion-inst-"))
    qmp_sock, ser_sock = tmp / "qmp.sock", tmp / "ser.sock"
    acel, _ = aceleracion()
    orden = [
        "qemu-system-x86_64", "-m", "4096", "-smp", "4", *acel,
        "-kernel", str(kernel), "-initrd", str(initrd), "-append", APPEND_LIVE,
        "-cdrom", str(iso),
        "-drive", "file=%s,if=virtio,format=qcow2" % disco,
        "-nic", "user,model=virtio-net-pci",
        "-device", "virtio-vga", "-display", "none",
        "-qmp", "unix:%s,server,nowait" % qmp_sock,
        "-serial", "unix:%s,server,wait=on" % ser_sock,
    ]
    log = open(outdir / "qemu-instalacion.log", "wb")
    qemu = subprocess.Popen(orden, stdout=log, stderr=log)
    try:
        ser = Serie(ser_sock)
        qmp = Qmp(qmp_sock)
        # El live entra por getty en ttyS0 como root (sin clave).
        buf = ""
        fin = time.time() + 240
        while time.time() < fin and "login:" not in buf:
            buf += ser.leer(3)
        if "login:" not in buf:
            return False, "sin_prompt_login", 0
        ser.enviar("root")
        buf = ""
        fin = time.time() + 90
        while time.time() < fin and "#" not in buf[-200:]:
            buf += ser.leer(2)
        if "#" not in buf[-200:]:
            return False, "sin_shell_root", 0

        # La instalacion va en background y se lee el log por la consola: asi
        # el shell sigue respondiendo mientras pacstrap baja 1 GB.
        extra = " --serial" if os.environ.get("ORION_SERIAL_INSTALADO", "1") == "1" else ""
        ser.enviar("orion-instalar --auto --disco /dev/vda%s > /root/instalacion.log 2>&1 &" % extra)
        ser.leer(2)

        limite = time.time() + int(os.environ.get("INSTALACION_TIMEOUT_S", "2400"))
        inicio = time.time()
        vistos = ""
        while time.time() < limite:
            time.sleep(20)
            ser.enviar("tail -2 /root/instalacion.log 2>/dev/null | tr -d '\\r'")
            cola = ser.leer(4)
            vistos += cola
            # Progreso en vivo al log del job: si el runner muere a mitad de
            # camino (run 49714608296: 76 min, paso sin cerrar, log 404) sin
            # esto no queda ni una linea de donde quedo la instalacion.
            print("PROGRESO t=%ds" % int(time.time() - inicio), flush=True)
            for lin in cola.replace("\r", "\n").splitlines():
                lin = lin.strip()
                if lin and "tail -2" not in lin and not lin.startswith("$"):
                    print("GUEST %s" % lin, flush=True)
            if re.search(r"^INSTALADO=FAIL motivo=(\S+)", vistos, re.M):
                motivo = re.search(r"^INSTALADO=FAIL motivo=(\S+)", vistos, re.M).group(1)
                # El `tail -2` del bucle solo trae el renglon final. El detalle real
                # (ej. las lineas `pacstrap: ...` que escribe orion-instalar-auto)
                # esta mas arriba: se pide UNA vez, al final, para no saturar la consola.
                # El shell del guest es zsh: `echo ==X==` falla con
                # "zsh: =X== not found" (expansion EQUALS). Marcadores sin `=` y
                # comillas simples en el tr.
                ser.enviar("echo INICIO_DETALLE; tail -60 /root/instalacion.log 2>/dev/null | tr -d '\\r'; echo FIN_DETALLE")
                vistos += ser.leer(6)
                (outdir / "instalacion-serial.log").write_text(vistos, encoding="utf-8")
                return False, "instalador:%s" % motivo, 0
            m = re.search(r"^INSTALADO=OK .*paquetes=(\d+)", vistos, re.M)
            if m:
                (outdir / "instalacion-serial.log").write_text(vistos, encoding="utf-8")
                qmp.cmd("quit")
                qemu.wait(timeout=60)
                return True, "", int(m.group(1))
        (outdir / "instalacion-serial.log").write_text(vistos, encoding="utf-8")
        return False, "timeout_instalacion", 0
    finally:
        if qemu.poll() is None:
            qemu.kill()
        log.close()


def fase_b(disco: Path, outdir: Path, firmware: str) -> tuple:
    """Arranca el disco instalado y mide el escritorio."""
    tmp = Path(tempfile.mkdtemp(prefix="orion-instb-"))
    qmp_sock = tmp / "qmp.sock"
    acel, _ = aceleracion()
    fw = firmware_args(firmware, tmp)
    if fw is None:
        return False, "sin_ovmf", 0

    orden = [
        "qemu-system-x86_64", "-m", "4096", "-smp", "4", *acel, *fw,
        "-drive", "file=%s,if=virtio,format=qcow2" % disco,
        "-nic", "user,model=virtio-net-pci",
        "-device", "virtio-vga", "-display", "none",
        "-qmp", "unix:%s,server,nowait" % qmp_sock,
        "-serial", "file:%s" % (outdir / "serial-instalado.log"),
    ]
    log = open(outdir / "qemu-instalado.log", "wb")
    qemu = subprocess.Popen(orden, stdout=log, stderr=log)
    medidor = cargar_medidor()
    try:
        qmp = Qmp(qmp_sock)
        intentos = int(os.environ.get("INTENTOS", "30"))
        espera = int(os.environ.get("ESPERA", "15"))
        for i in range(1, intentos + 1):
            time.sleep(espera)
            frame = outdir / ("frame-instalado-%02d.png" % i)
            try:
                qmp.screendump(frame)
            except Exception:
                continue
            if not frame.is_file():
                continue
            datos = frame.read_bytes()
            try:
                from contextlib import redirect_stdout
                from io import StringIO
                buf = StringIO()
                with redirect_stdout(buf):
                    rc = medidor.medir(datos)
                salida = buf.getvalue().strip().replace("\n", " ")
            except Exception as exc:
                print("INTENTO=%d medicion_error=%s" % (i, exc))
                continue
            print("INTENTO=%d rc=%s %s" % (i, rc, salida))
            if rc == 0:
                m = re.search(r"COBERTURA=([0-9.]+)%", salida)
                return True, "", (m.group(1) if m else "?")
        return False, "sin_escritorio_instalado", 0
    finally:
        if qemu.poll() is None:
            qemu.kill()
        log.close()


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print("uso: verificar-instalacion.py <iso> <disco.qcow2> [outdir]")
        return 2
    iso, disco = Path(args[0]), Path(args[1])
    outdir = Path(args[2] if len(args) > 2 else "./evidencia-instalacion")
    firmware = os.environ.get("ORION_FIRMWARE", "bios").lower()
    outdir.mkdir(parents=True, exist_ok=True)
    disco_tam = os.environ.get("DISCO_GB", "24")

    # El disco se recrea siempre: instalar sobre restos de otra corrida
    # escondería un fallo de particionado.
    if disco.exists():
        disco.unlink()
    subprocess.run(["qemu-img", "create", "-f", "qcow2", str(disco), "%sG" % disco_tam],
                   check=True, capture_output=True)
    print("DISCO=%s tam=%sG firmware=%s" % (disco, disco_tam, firmware))

    ok, motivo, paquetes = fase_a(iso, disco, outdir, firmware)
    if not ok:
        print("INSTALACION=FAIL motivo=fase_a_%s" % motivo)
        return 1
    print("FASE_A=OK paquetes=%d" % paquetes)

    ok, motivo, cob = fase_b(disco, outdir, firmware)
    if not ok:
        print("INSTALACION=FAIL motivo=fase_b_%s" % motivo)
        return 1
    print("INSTALACION=OK firmware=%s paquetes=%d cobertura=%s" % (firmware, paquetes, cob))
    return 0


if __name__ == "__main__":
    sys.exit(main())
