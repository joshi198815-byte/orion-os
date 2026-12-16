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
        # QMP exige negociar capacidades antes de cualquier comando; sin esto
        # QEMU responde error a `quit` y `screendump` (run 49777697219:
        # TimeoutExpired al apagar; run 49780680967: cero frames capturados).
        self.cmd("qmp_capabilities")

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
        r = self.cmd("screendump", {"filename": str(destino)})
        return bool(r and "return" in r)

    def click_abs(self, x, y):
        self.cmd("input-send-event", {"events": [
            {"type": "abs", "data": {"axis": "x", "value": int(x)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y)}},
        ]})
        time.sleep(0.2)
        self.cmd("input-send-event", {"events": [
            {"type": "btn", "data": {"down": True, "button": "left"}},
        ]})
        time.sleep(0.1)
        self.cmd("input-send-event", {"events": [
            {"type": "btn", "data": {"down": False, "button": "left"}},
        ]})

    def tecla(self, qcode):
        self.cmd("input-send-event", {"events": [
            {"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": qcode}}},
            {"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": qcode}}},
        ]})


def capturar_configuracion(qmp, outdir, medidor, base_bytes):
    """Abre el panel de Configuracion con un click en la barra y lo captura.

    Mismo criterio que el verificador del live: el popup cambia una fraccion
    apreciable de la pantalla respecto del escritorio base.
    """
    base = medidor.pixeles(base_bytes)
    if not base:
        print("CONFIGURACION=FAIL motivo=captura_base_ilegible", flush=True)
        return False
    w, h, _, _ = base
    destino = outdir / "configuracion.png"
    temporal = outdir / "frame-config.ppm"
    # 5%: el tooltip del boton cambia ~2%; el panel real (440x540) ~15-20%.
    umbral = 0.05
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
                  % (destino, frac * 100, px, py), flush=True)
            return True
        qmp.tecla("esc")
        time.sleep(0.4)
    if temporal.exists():
        destino.write_bytes(temporal.read_bytes())
        temporal.unlink()
    print("CONFIGURACION=FAIL motivo=sin_panel max_cambio=%.2f%%" % (mejor * 100),
          flush=True)
    return False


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
        # Directorio entero: linux-zen deja vmlinuz-linux-zen e
        # initramfs-linux-zen.img (los nombres fijos de releng no existen).
        subprocess.run(["bsdtar", "-xf", str(iso), "-C", str(destino),
                        "arch/boot/x86_64"],
                       capture_output=True, timeout=900)
    kern = sorted(destino.rglob("vmlinuz*"))
    init = [p for p in sorted(destino.rglob("initramfs*.img"))
            if "fallback" not in p.name] or sorted(destino.rglob("initramfs*.img"))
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
            # No se pisa si ya existe: fase A y fase B comparten el MISMO
            # NVRAM (como un reinicio real). grub-install registra la entrada
            # EFI en fase A y fase B la encuentra al arrancar del disco; con un
            # NVRAM limpio en fase B, OVMF no sabia que disco arrancar.
            if not copia.exists():
                shutil.copyfile(vars_, copia)
            return ["-drive", "if=pflash,format=raw,readonly=on,file=%s" % code,
                    "-drive", "if=pflash,format=raw,file=%s" % copia]
        return ["-bios", code]
    return []


def fase_a(iso: Path, disco: Path, outdir: Path, firmware: str) -> tuple:
    """Instala el disco desde el live. Devuelve (ok, motivo, paquetes).

    El instalador corre en PRIMER PLANO sobre la consola serie y este script lee
    esa consola en vivo, volcando TODO a `instalacion-serial.log` (artefacto).

    Antes se mandaba `tail -2` cada 20 s contra el shell: si una linea se
    corrompia (mensajes del kernel intercalados) el shell quedaba esperando y no
    volvia a responder, y el unico sintoma era silencio. Peor: si la imagen de
    disco llenaba el volumen del runner, el invitado se colgaba y el proceso
    moria sin dejar ni el motivo (run 49743181384: 32 min, log del job 404).
    Ahora un invitado mudo, un QEMU que termina o una excepcion tienen motivo
    propio y evidencia en el artefacto.
    """
    r = extraer(iso, outdir / "boot")
    if not r:
        return False, "no_se_pudo_extraer_kernel_o_initramfs", 0
    kernel, initrd = r

    tmp = Path(tempfile.mkdtemp(prefix="orion-inst-"))
    qmp_sock, ser_sock = tmp / "qmp.sock", tmp / "ser.sock"
    acel, _ = aceleracion()
    # El live se arranca con el firmware pedido. Antes fase A ignoraba
    # `firmware` y siempre caia en BIOS: el instalador veia /sys/firmware/efi
    # ausente, instalaba grub i386-pc y fase B (UEFI) no podia arrancar el
    # disco. Con --firmware uefi el live ve UEFI e instala grub x86_64-efi.
    fw = firmware_args(firmware, outdir)
    if fw is None:
        return False, "sin_ovmf", 0
    # Con OVMF + -kernel, QEMU no expone el CD-ROM IDE al invitado (medido en
    # local con QEMU 10.2: con pflash el kernel no ve sr0 y archiso muere con
    # "archisolabel=ORION_OS device did not show up", run 49775006381). En UEFI
    # la ISO se adjunta como segundo disco virtio (vdb, despues del destino
    # vda) y archiso la monta por etiqueta igual que el CD.
    if firmware == "uefi":
        cdrom = []
        medio = ["-drive", "file=%s,if=virtio,format=raw,readonly=on" % iso]
    else:
        cdrom = ["-cdrom", str(iso)]
        medio = []
    orden = [
        "qemu-system-x86_64", "-m", "4096", "-smp", "4", *acel, *fw,
        "-kernel", str(kernel), "-initrd", str(initrd), "-append", APPEND_LIVE,
        *cdrom,
        "-drive", "file=%s,if=virtio,format=qcow2" % disco,
        *medio,
        "-nic", "user,model=virtio-net-pci",
        "-device", "virtio-vga", "-display", "none",
        "-qmp", "unix:%s,server,nowait" % qmp_sock,
        "-serial", "unix:%s,server,wait=on" % ser_sock,
    ]
    log = open(outdir / "qemu-instalacion.log", "wb")
    qemu = subprocess.Popen(orden, stdout=log, stderr=log)
    serial_txt = outdir / "instalacion-serial.log"
    serial_txt.write_text("", encoding="utf-8")
    vistos = ""

    def volcar(texto: str) -> None:
        nonlocal vistos
        if not texto:
            return
        vistos += texto
        # Append (no reescritura completa): la consola puede traer decenas de
        # miles de lineas de kernel y reescribir todo en cada lectura seria
        # cuadratico.
        with open(serial_txt, "a", encoding="utf-8") as fh:
            fh.write(texto)

    def mostrar(cola: str) -> None:
        for lin in cola.replace("\r", "\n").splitlines():
            lin = lin.strip()
            if lin and not lin.startswith("$"):
                print("GUEST %s" % lin, flush=True)

    try:
        ser = Serie(ser_sock)
        qmp = Qmp(qmp_sock)
        # El live entra por getty en ttyS0 como root (sin clave).
        buf = ""
        fin = time.time() + 240
        while time.time() < fin and "login:" not in buf:
            buf += ser.leer(3)
        volcar(buf)
        if "login:" not in buf:
            return False, "sin_prompt_login", 0
        ser.enviar("root")
        buf = ""
        fin = time.time() + 120

        def hay_prompt(texto: str) -> bool:
            # El prompt llega con secuencias ANSI y los mensajes de audit del
            # kernel se intercalan en la misma linea: buscar '#' solo en los
            # ultimos 200 bytes daba sin_shell_root aunque el shell ya estaba
            # (run 49880513569). Se limpia ANSI y se busca el prompt real.
            limpio = re.sub(r"\x1b\][^\x07]*(?:\x07|\x1b\\)", "", texto)
            limpio = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", limpio)
            return bool(re.search(r"(?:orion|root)[^\n]{0,3}[#$]|(?m:^)[^\n]{0,40}[#$]\s*$",
                                  limpio))

        while time.time() < fin and not hay_prompt(buf[-4000:]):
            buf += ser.leer(2)
        volcar(buf)
        if not hay_prompt(buf[-4000:]):
            return False, "sin_shell_root", 0

        # Primer plano: lo que imprime el instalador va directo a la consola
        # serie (y este script lo vuelca al artefacto); `2>&1` incluye errores.
        # pacstrap escribe su detalle en /tmp/pacstrap.log y el instalador solo
        # publica hitos (`sync=OK`, `pacstrap N paquetes`, `configurando...`,
        # `INSTALADO=OK|FAIL`), asi que la consola no se satura.
        extra = " --serial" if os.environ.get("ORION_SERIAL_INSTALADO", "1") == "1" else ""
        ser.enviar("orion-instalar --auto --disco /dev/vda%s 2>&1" % extra)
        print("INSTALADOR_LANZADO t=0s", flush=True)

        limite = time.time() + int(os.environ.get("INSTALACION_TIMEOUT_S", "2400"))
        inicio = time.time()
        ultimo = time.time()
        while time.time() < limite:
            if qemu.poll() is not None:
                print("QEMU_RC=%s" % qemu.returncode, flush=True)
                return False, "qemu_termino_rc_%s" % qemu.returncode, 0
            cola = ser.leer(5)
            if cola:
                volcar(cola)
                mostrar(cola)
            if time.time() - ultimo >= 30:
                ultimo = time.time()
                print("PROGRESO t=%ds bytes=%d" % (int(time.time() - inicio), len(vistos)),
                      flush=True)
            if re.search(r"^INSTALADO=FAIL motivo=(\S+)", vistos, re.M):
                motivo = re.search(r"^INSTALADO=FAIL motivo=(\S+)", vistos, re.M).group(1)
                volcar(ser.leer(3))
                return False, "instalador:%s" % motivo, 0
            m = re.search(r"^INSTALADO=OK .*paquetes=(\d+)", vistos, re.M)
            if m:
                volcar(ser.leer(2))
                # Apagar la VM no debe invalidar una instalacion que ya dijo OK
                # (run 49777697219: `quit` no termino en 60 s y el
                # TimeoutExpired tumbo fase A con INSTALADO=OK ya impreso; el
                # instalador ya habia hecho sync + umount). Se fuerza kill.
                try:
                    qmp.cmd("quit")
                    qemu.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    qemu.kill()
                    qemu.wait(timeout=10)
                return True, "", int(m.group(1))

        # Timeout: cortar el instalador y dejar el estado del invitado en el
        # artefacto (una corrida de 45 min sin evidencia no se puede depurar).
        print("TIMEOUT t=%ds bytes=%d" % (int(time.time() - inicio), len(vistos)),
              flush=True)
        ser.enviar("\x03")
        volcar(ser.leer(1))
        ser.enviar("echo __DIAG_INSTALADOR__; df -h; lsblk; "
                   "tail -40 /tmp/pacstrap.log 2>/dev/null | tr -d '\\r'; "
                   "dmesg | tail -20; echo __FIN_DIAG__")
        volcar(ser.leer(12))
        return False, "timeout_instalacion", 0
    except Exception as exc:  # noqa: BLE001 - el motivo real tiene que quedar arriba
        import traceback
        tb = traceback.format_exc()
        volcar("\nTRACEBACK\n%s\n" % tb)
        print("INSTALACION=FAIL motivo=excepcion_%s" % exc.__class__.__name__, flush=True)
        return False, "excepcion_%s" % exc.__class__.__name__, 0
    finally:
        if qemu.poll() is None:
            qemu.kill()
        log.close()


def fase_b(disco: Path, outdir: Path, firmware: str) -> tuple:
    """Arranca el disco instalado y mide el escritorio."""
    tmp = Path(tempfile.mkdtemp(prefix="orion-instb-"))
    qmp_sock = tmp / "qmp.sock"
    acel, _ = aceleracion()
    # Mismo OVMF_VARS que fase A: conserva la entrada EFI que dejo
    # grub-install (ver comentario en firmware_args).
    fw = firmware_args(firmware, outdir)
    if fw is None:
        return False, "sin_ovmf", 0

    orden = [
        "qemu-system-x86_64", "-m", "4096", "-smp", "4", *acel, *fw,
        "-drive", "file=%s,if=virtio,format=qcow2" % disco,
        "-nic", "user,model=virtio-net-pci",
        "-device", "virtio-vga", "-device", "virtio-tablet-pci", "-display", "none",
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
                if not qmp.screendump(frame):
                    print("INTENTO=%d screendump=fallo" % i, flush=True)
                    continue
            except Exception as exc:
                print("INTENTO=%d screendump_error=%s" % (i, exc), flush=True)
                continue
            if not frame.is_file():
                print("INTENTO=%d sin_frame" % i, flush=True)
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
                print("INTENTO=%d medicion_error=%s" % (i, exc), flush=True)
                continue
            print("INTENTO=%d rc=%s %s" % (i, rc, salida), flush=True)
            if rc == 0:
                m = re.search(r"COBERTURA=([0-9.]+)%", salida)
                try:
                    capturar_configuracion(qmp, outdir, medidor, datos)
                except Exception as exc:  # noqa: BLE001 - no invalida la instalacion
                    print("CONFIGURACION=FAIL motivo=excepcion_%s" % exc.__class__.__name__,
                          flush=True)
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
    # NVRAM limpio al inicio de cada corrida: fase A lo crea desde la
    # plantilla de OVMF y fase B reutiliza el mismo archivo.
    (outdir / "OVMF_VARS.fd").unlink(missing_ok=True)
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
