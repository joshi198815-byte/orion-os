#!/usr/bin/env python3
"""Muestra por que la ISO no llega al escritorio.

Tres limites de la verificacion normal, resueltos aca:
1. El arranque por syslinux no le pasa console=ttyS0 al kernel: el serial queda
   mudo y un fallo de sesion es invisible. Este script saca vmlinuz+initramfs
   del ISO y arranca con -kernel/-append console=ttyS0 ignore_loglevel.
2. El serial solo trae mensajes de systemd. El motivo real (kwin_wayland, DRM,
   EACCES) vive en el journal del guest.
3. Por SSH no se puede entrar: en el live root no tiene clave y el usuario orion
   tiene la clave vacia, que sshd rechaza ("Permission denied"). La consola serie
   queda abierta con getty y si entra sin clave, asi que el journal se lee por
   ahi con una conexion bidireccional (chardev unix).

Medido: "Started Session 1 of User orion" a los 18 s y a los 36 s
"Stopping User Manager for UID 1000", con el frame en 1280x800 negro uniforme.

Salida: DIAG_*, lineas SERIAL| y GUEST|, y VEREDICTO_ARRANQUE=...
exit 0 siempre que haya podido correr (es diagnostico, no gate).
"""
import json
import os
import re
import select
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
    "loginctl list-sessions --no-legend",
    "ps -eo user,cmd | grep -E 'plasmashell|kwin_wayland' | grep -v grep | head -5",
    # Errores de QML/plasmoid: el serial del kernel NO trae el stderr de
    # plasmashell, y sin esto no se sabe por que un applet no dibuja o se repite.
    "journalctl -b _COMM=plasmashell --no-pager | grep -iE 'error|qml|fail|warn|asistente|orion|menu' | tail -50",
    "journalctl -b _COMM=kwin_wayland --no-pager | grep -iE 'error|fail|warn' | tail -15",
    "ls /usr/share/plasma/plasmoids/ | grep orion",
    # Que quedo realmente en el appletsrc del usuario vivo tras arrancar Plasma.
    "grep -nE '^\\[(Containments|ScreenMapping)' /home/orion/.config/plasma-org.kde.plasma.desktop-appletsrc | head -40",
    "grep -nE '^(screenMapping|plugin|AppletOrder|floating|thickness|alignment)' /home/orion/.config/plasma-org.kde.plasma.desktop-appletsrc | head -60",
    "cat /tmp/orion-escritorio.log 2>&1 | tail -20",
    "ls -l /home/orion/.config/autostart 2>&1 | tail -8",
    "ls -l /home/orion/Desktop 2>&1 | tail -8",
    "fuser -v /dev/dri/card0 2>&1 | tail -3",
]

# --- Sonda de identidad: se corre DENTRO del live (ORION_SONDA=1) ---------
# Cada chequeo imprime CHK_ok=<nombre> o CHK_FAIL=<nombre>; el veredicto sale
# de contar los CHK_FAIL. Es lo que cierra el circulo entre "los tests del
# repo" y "lo que realmente trae la ISO construida".
ORDENES_SONDA = [
    "grep -q '^NAME=\"ORION OS\"' /etc/os-release && echo CHK_ok=osrelease || echo CHK_FAIL=osrelease",
    "grep -q '^ID=orion' /etc/os-release && echo CHK_ok=osid || echo CHK_FAIL=osid",
    "[ -x /usr/local/bin/orion-instalar ] && echo CHK_ok=instalar || echo CHK_FAIL=instalar",
    "[ -x /usr/local/bin/orion-bienvenida ] && echo CHK_ok=bienvenida || echo CHK_FAIL=bienvenida",
    "[ -x /usr/local/bin/orion-identidad ] && echo CHK_ok=identidad || echo CHK_FAIL=identidad",
    "[ -x /usr/local/bin/orion-escritorio ] && echo CHK_ok=escritorio || echo CHK_FAIL=escritorio",
    "grep -q latam /etc/X11/xorg.conf.d/00-keyboard.conf && echo CHK_ok=teclado || echo CHK_FAIL=teclado",
    "grep -q 'LayoutList=latam' /etc/skel/.config/kxkbrc && echo CHK_ok=kxkbrc || echo CHK_FAIL=kxkbrc",
    "ls /usr/share/plasma/plasmoids/ 2>/dev/null | grep -c '^org.orion' | grep -qE '^[3-9]' && echo CHK_ok=plasmoids || echo CHK_FAIL=plasmoids",
    "ls /home/orion/Desktop/instalar-orion.desktop >/dev/null 2>&1 && echo CHK_ok=icono_instalar || echo CHK_FAIL=icono_instalar",
    "timedatectl show -p Timezone --value 2>/dev/null | grep -q 'America/Argentina' && echo CHK_ok=zona || echo CHK_FAIL=zona",
    "command -v archinstall >/dev/null 2>&1 && echo CHK_ok=archinstall || echo CHK_FAIL=archinstall",
    "[ -x /usr/local/bin/orion-asistente ] && echo CHK_ok=asistente || echo CHK_FAIL=asistente",
    "command -v aplay >/dev/null 2>&1 && echo CHK_ok=aplay || echo CHK_FAIL=aplay",
    "command -v espeak-ng >/dev/null 2>&1 && echo CHK_ok=espeak || echo CHK_FAIL=espeak",
    # Marca del menu de arranque: los .cfg de la base releng se reescriben en
    # preparar.sh, pero el ISO montado es lo unico que lo prueba de verdad.
    "find /run/archiso/bootmnt -maxdepth 4 -type f \\( -name '*.cfg' -o -name '*.conf' \\) -print0 2>/dev/null | xargs -0 -r grep -lqE 'ORION OS' 2>/dev/null && echo CHK_ok=marca_arranque || echo CHK_FAIL=marca_arranque",
    "[ -x /usr/local/bin/orion-lanzar ] && echo CHK_ok=lanzar || echo CHK_FAIL=lanzar",
    "[ -x /usr/local/bin/orion-energia ] && echo CHK_ok=energia || echo CHK_FAIL=energia",
    # Herramientas de KDE que usan los scripts propios (si faltan, la
    # bienvenida y el fondo no hacen nada y no hay error visible).
    "command -v kdialog >/dev/null 2>&1 && echo CHK_ok=kdialog || echo CHK_FAIL=kdialog",
    "command -v kwriteconfig6 >/dev/null 2>&1 && echo CHK_ok=kwriteconfig || echo CHK_FAIL=kwriteconfig",
    "command -v plasma-apply-wallpaperimage >/dev/null 2>&1 && echo CHK_ok=wallpaper_cli || echo CHK_FAIL=wallpaper_cli",
    "{ command -v qdbus6 >/dev/null 2>&1 || command -v dbus-send >/dev/null 2>&1; } && echo CHK_ok=dbus_cli || echo CHK_FAIL=dbus_cli",
    "[ -f /usr/share/orion/escritorio/layout.js ] && echo CHK_ok=layout || echo CHK_FAIL=layout",
    "grep -q ORION_LAYOUT=OK /usr/share/orion/escritorio/layout.js && echo CHK_ok=layout_marca || echo CHK_FAIL=layout_marca",
    # Hasta 100 s de espera: la sonda corre ANTES de que el escritorio
    # aplique el layout (run 49616217378 fallo por timing, ver diagnostico.log
    # donde ORION_ESCRITORIO LAYOUT=aplicado aparece despues).
    "for i in $(seq 1 25); do grep -q LAYOUT=aplicado /tmp/orion-escritorio.log 2>/dev/null && break; sleep 4; done; grep -q LAYOUT=aplicado /tmp/orion-escritorio.log 2>/dev/null && echo CHK_ok=layout_converge || echo CHK_FAIL=layout_converge",
    # Panel de Configuracion instanciado de verdad en la barra (no solo el QML
    # en disco): orion-escritorio lo cuenta en medir() y lo registra en config=1.
    "grep -q 'config=1' /tmp/orion-escritorio.log 2>/dev/null && echo CHK_ok=panel_config || echo CHK_FAIL=panel_config",
    # Kernel linux-zen en el live: uname y paquete instalado.
    "uname -r | grep -q zen && pacman -Q linux-zen >/dev/null 2>&1 && echo CHK_ok=kernel_zen || echo CHK_FAIL=kernel_zen",
    # Paridad de escritorio (auditoria 2026-12-15): estos paquetes se agregaron
    # a packages.x86_64 y la sonda confirma que de verdad quedaron en la ISO.
    "pacman -Q kscreen powerdevil polkit-kde-agent xdg-desktop-portal-kde bluedevil bluez kwallet-pam kdeplasma-addons breeze kde-gtk-config >/dev/null 2>&1 && echo CHK_ok=kde_escritorio || echo CHK_FAIL=kde_escritorio",
    "pacman -Q ufw flatpak >/dev/null 2>&1 && echo CHK_ok=red_seguridad || echo CHK_FAIL=red_seguridad",
    "pacman -Q curl wget htop fastfetch inxi pciutils usbutils playerctl power-profiles-daemon >/dev/null 2>&1 && echo CHK_ok=utilidades || echo CHK_FAIL=utilidades",
    "pacman -Q lutris mangohud gamescope gamemode lib32-mesa lib32-vulkan-radeon >/dev/null 2>&1 && echo CHK_ok=gaming || echo CHK_FAIL=gaming",
    "pacman -Q ffmpeg haruna poppler intel-media-driver >/dev/null 2>&1 && echo CHK_ok=multimedia || echo CHK_FAIL=multimedia",
    # Voz offline (FASE 2): se chequean los archivos que el asistente usa de verdad.
    # Voz (FASE 2): todas las piezas viven bajo /usr/share/orion/voz (un solo
    # arbol, el que se verifico conservado en el airootfs.sfs de la ISO).
    "VZ=; [ -f /usr/share/orion/voz/python/vosk/libvosk.so ] || VZ=$VZ:libvosk; [ -f /usr/share/orion/voz/python/vosk/__init__.py ] || VZ=$VZ:vosk_py; [ -f /usr/share/orion/voz/modelo/am/final.mdl ] || VZ=$VZ:modelo; [ -x /usr/share/orion/voz/piper/piper ] || VZ=$VZ:piper; ls /usr/share/orion/voz/voces/*.onnx >/dev/null 2>&1 || VZ=$VZ:voces; if [ -z \"$VZ\" ]; then echo CHK_ok=voz; else echo CHK_FAIL=voz; echo VOZ_FALTA=$VZ; ls -la /usr/share/orion 2>&1 | head -8; ls -la /usr/share/orion/voz 2>&1 | head -8; cat /etc/profile.d/orion-voz.sh 2>&1 | head -3; ls -la /usr/share/orion/voz/piper 2>&1 | head -12; fi",
    "PYTHONPATH=/usr/share/orion/voz/python python3 -c 'import vosk' >/dev/null 2>&1 && echo CHK_ok=vosk_import || { echo CHK_FAIL=vosk_import; PYTHONPATH=/usr/share/orion/voz/python python3 -c 'import vosk' 2>&1 | tail -2; }",
    # El asistente tiene que declararse en modo voz (las tres piezas presentes).
    "orion-asistente --check 2>/dev/null | grep -q 'modo=voz' && echo CHK_ok=asistente_modo_voz || echo CHK_FAIL=asistente_modo_voz",
    # Sesion de voz de punta a punta SIN microfono: piper sintetiza -> ffmpeg
    # remuestrea -> vosk reconoce el texto. Si el texto vuelve, ambas mitades
    # funcionan juntas dentro del guest (no es solo importar vosk).
    "orion-asistente --voz-prueba >/tmp/orion-voz-prueba.log 2>&1 && grep -q '^VOZ_PRUEBA=OK' /tmp/orion-voz-prueba.log && echo CHK_ok=voz_punta_a_punta || { echo CHK_FAIL=voz_punta_a_punta; tail -3 /tmp/orion-voz-prueba.log; }",
    # Paridad de sistema (FASE 5): snapshots, drivers y herramientas.
    "pacman -Q snapper snap-pac grub-btrfs dkms linux-zen-headers >/dev/null 2>&1 && echo CHK_ok=snapshots || echo CHK_FAIL=snapshots",
    "pacman -Q nvidia-open-dkms nvidia-utils nvidia-settings vulkan-tools btop mesa-utils >/dev/null 2>&1 && echo CHK_ok=drivers_herramientas || echo CHK_FAIL=drivers_herramientas",
    "[ -x /usr/local/bin/orion-drivers ] && [ -x /usr/local/bin/orion-firewall ] && [ -x /usr/local/bin/orion-copias ] && echo CHK_ok=binarios_sistema || echo CHK_FAIL=binarios_sistema",
    "echo SONDA_FIN",
]

ANSI = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b[()][A-Z0-9]")


def limpiar(texto):
    return ANSI.sub("", texto).replace("\r", "")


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
        # Se extrae el directorio entero: con linux-zen los nombres son
        # vmlinuz-linux-zen / initramfs-linux-zen.img, no los de la base releng.
        subprocess.run(["bsdtar", "-xf", iso, "-C", str(destino),
                        "arch/boot/x86_64"],
                       capture_output=True, timeout=900)
    campos = sorted(destino.rglob("vmlinuz*"))
    initrds = [p for p in sorted(destino.rglob("initramfs*.img"))
               if "fallback" not in p.name] or sorted(destino.rglob("initramfs*.img"))
    if not campos or not initrds:
        return None
    return campos[0], initrds[0]


class Consola:
    """Chardev serie bidireccional del guest (getty de ttyS0)."""

    def __init__(self, ruta, espera=90):
        fin = time.time() + espera
        while True:
            try:
                self.s = socket.socket(socket.AF_UNIX)
                self.s.connect(str(ruta))
                break
            except OSError:
                if time.time() > fin:
                    raise
                time.sleep(1)
        self.buf = ""
        # `buf` se resetea por comando (para leer el ultimo); `todo` acumula
        # la sesion ENTERA. consola.log se escribe con `todo`: antes iba con
        # buf y quedaba solo el tail -> sonda_no_termino con los CHK_ok ya
        # impresos (run 49482362928).
        self.todo = ""

    def leer(self, segundos):
        fin = time.time() + segundos
        while time.time() < fin:
            listo, _, _ = select.select([self.s], [], [], 1.0)
            if not listo:
                continue
            try:
                datos = self.s.recv(65536)
            except OSError:
                break
            if not datos:
                break
            trozo = limpiar(datos.decode("utf-8", "replace"))
            self.buf += trozo
            self.todo += trozo

    def esperar(self, patron, segundos):
        fin = time.time() + segundos
        while time.time() < fin:
            if patron in self.buf:
                return True
            self.leer(2)
        return patron in self.buf

    def enviar(self, texto):
        self.s.sendall((texto + "\n").encode())
        time.sleep(0.4)


def guion(consola, ordenes=None):
    """Entra por la consola serie y trae el journal (o la sonda).

    ordenes: lista a ejecutar; por defecto ORDENES_GUEST.
    """
    if ordenes is None:
        ordenes = ORDENES_GUEST
    if not consola.esperar("login:", 150):
        print("DIAG_CONSOLA=sin_prompt_login")
        return
    print("DIAG_CONSOLA=prompt_login")
    consola.enviar("root")
    consola.leer(3)
    if "assword" in consola.buf[-200:]:
        print("DIAG_CONSOLA=pide_password (se manda vacia)")
        consola.enviar("")
        consola.leer(3)
    if not consola.esperar("#", 40):
        print("DIAG_CONSOLA=sin_shell")
        return
    print("DIAG_CONSOLA=shell_root")
    consola.buf = ""
    for i, orden in enumerate(ordenes, 1):
        marca = "__FIN_%d__" % i
        consola.enviar("%s ; echo %s" % (orden, marca))
        if not consola.esperar(marca, 60):
            print("GUEST| (timeout) %s" % orden[:60])
            continue
        texto = consola.buf
        corte = texto.rfind(marca)
        cuerpo = texto[:corte] if corte > 0 else texto
        lineas = [l for l in cuerpo.splitlines() if l.strip()]
        print("GUEST| $ %s" % orden[:90])
        for l in lineas[1:]:
            print("GUEST| " + l[:190])
        consola.buf = ""



def chequeos_esperados(ordenes=None):
    """Cuantos chequeos CHK_* tiene la sonda (cuenta las lineas con ambos caminos)."""
    lista = ORDENES_SONDA if ordenes is None else ordenes
    return len([l for l in lista if "CHK_ok=" in l and "CHK_FAIL=" in l])


def evaluar_sonda(consola_txt, minimo=None):
    """Veredicto de la sonda a partir del texto de la consola serie.

    Devuelve (veredicto, motivo, oks, fallos):
      veredicto: "OK" | "FAIL"
      motivo: el detalle que se imprime como SONDA_IDENTIDAD=FAIL motivo=...

    Solo cuentan las lineas EXACTAS `CHK_ok=<n>` / `CHK_FAIL=<n>` y `SONDA_FIN`:
    la consola ecos la linea de comando y esa linea trae `echo CHK_FAIL=...`
    (medido en el run 49484331485: motivo=bienvenida,escritorio,... falsos).
    """
    lineas = [l.strip() for l in consola_txt.splitlines()]
    oks = len([l for l in lineas if re.fullmatch(r"CHK_ok=\w+", l)])
    fallos = [m.group(1) for l in lineas
              for m in [re.fullmatch(r"CHK_FAIL=(\w+)", l)] if m]
    if "SONDA_FIN" not in lineas:
        return "FAIL", "sonda_no_termino", oks, fallos
    if fallos:
        return "FAIL", ",".join(sorted(set(fallos))), oks, fallos
    if minimo is None:
        # -1: la consola serie puede perder una linea; los fallos REALES ya se
        # evaluaron arriba con `fallos`, asi que esto solo caza una sonda cortada.
        minimo = max(1, chequeos_esperados() - 1)
    if oks >= minimo:
        return "OK", "", oks, fallos
    return "FAIL", "pocos_checks (%d de %d)" % (oks, minimo), oks, fallos


def main():
    # Los flags (--sonda) van en cualquier posicion: la ruta del ISO es el primer
    # argumento que NO empieza con "--". Antes `sys.argv[1]` se comia el flag y
    # el script intentaba extraer el kernel de "--sonda" (run 49480490727:
    # DIAG=FAIL motivo=no_se_pudo_extraer_kernel_o_initramfs).
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sonda = "--sonda" in sys.argv or os.environ.get("ORION_SONDA") == "1"
    if not args:
        print("DIAG=FAIL motivo=falta_iso")
        return 2
    iso = args[0]
    outdir = Path(args[1] if len(args) > 1 else "./diagnostico")
    outdir.mkdir(parents=True, exist_ok=True)
    espera = int(os.environ.get("DIAG_ESPERA", "20"))

    r = extraer(iso, outdir / "boot")
    if not r:
        print("DIAG=FAIL motivo=no_se_pudo_extraer_kernel_o_initramfs")
        return 2
    kernel, initrd = r
    print("DIAG_KERNEL=%s bytes=%d" % (kernel.name, kernel.stat().st_size))
    print("DIAG_INITRD=%s bytes=%d" % (initrd.name, initrd.stat().st_size))

    frame = outdir / "frame-diag.ppm"
    tmp = Path(tempfile.mkdtemp(prefix="orion-diag-"))
    qmp_sock = tmp / "qmp.sock"
    ser_sock = tmp / "ser.sock"
    for p in (frame, qmp_sock, ser_sock):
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
        # wait=on: QEMU NO arranca hasta que el cliente serial conecta. Con
        # nowait el cliente llegaba tarde y se perdia toda la salida previa
        # (medido: DIAG_CONSOLA_LINEAS=0, sin prompt de login).
        "-serial", "unix:%s,server,wait=on" % ser_sock,
    ]
    with open(outdir / "qemu-diag.log", "wb") as log:
        qemu = subprocess.Popen(orden, stdout=log, stderr=log)
    try:
        time.sleep(espera)
        if qemu.poll() is not None:
            print("DIAG_QEMU=salio_rc%s" % qemu.returncode)
        try:
            consola = Consola(ser_sock)
            guion(consola, ORDENES_SONDA if sonda else ORDENES_GUEST)
            consola.leer(2)
            (outdir / "consola.log").write_text(consola.todo, encoding="utf-8",
                                                errors="replace")
        except Exception as exc:
            print("DIAG_CONSOLA=fallo %s" % exc)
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
    finally:
        qemu.kill()

    consola_txt = ""
    if (outdir / "consola.log").exists():
        consola_txt = (outdir / "consola.log").read_text(encoding="utf-8",
                                                         errors="replace")
    print("DIAG_CONSOLA_LINEAS=%d" % len(consola_txt.splitlines()))
    if not consola_txt:
        print("VEREDICTO_ARRANQUE=sin_consola")
    elif "Kernel panic" in consola_txt or "Attempted to kill init" in consola_txt:
        print("VEREDICTO_ARRANQUE=panic")
    elif "Started Session" in consola_txt:
        print("VEREDICTO_ARRANQUE=sesion_iniciada")
    else:
        print("VEREDICTO_ARRANQUE=incompleto")
    if sonda:
        veredicto, motivo, oks, fallos = evaluar_sonda(consola_txt)
        print("SONDA_OK=%d" % oks)
        for f in fallos:
            print("SONDA_FALLA=%s" % f)
        if veredicto == "OK":
            print("SONDA_IDENTIDAD=OK checks=%d" % oks)
        else:
            print("SONDA_IDENTIDAD=FAIL motivo=%s" % motivo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
