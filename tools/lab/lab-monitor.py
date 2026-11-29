#!/usr/bin/env python3
"""ORION OS — monitor de diagnostico del laboratorio WSL2 (solo lectura).

Lee la sesion registrada por `tools/lab/lab-run-gui.sh` y reporta su estado y
las evidencias observables del arranque. NO modifica la sesion, NO arranca ni
detiene QEMU, NO ejecuta comandos destructivos.

Uso:
    .jarvis/scripts/wsl-run.cmd tools/lab/lab-monitor.py
    .jarvis/scripts/wsl-run.cmd tools/lab/lab-monitor.py --json
    .jarvis/scripts/wsl-run.cmd tools/lab/lab-monitor.py --session <id> --tail 40
    python tools/lab/lab-monitor.py --list

Estados:
    RUNNING  el proceso QEMU de la sesion existe
    STOPPED  QEMU termino sin evidencia de error
    FAILED   QEMU termino con error (rc != 0 o errores en qemu.log)
    UNKNOWN  no hay sesion, faltan datos o no se puede comprobar el proceso

Niveles de evidencia (independientes; ninguno se infiere del anterior):
    qemu_started      proceso QEMU vivo                          (PID)
    graphics_window   ventana WSLg abierta  -> UNVERIFIED por diseno (no hay
                      forma determinista de verla desde este host; solo se
                      detectan ERRORES de conexion grafica en qemu.log)
    kernel_booted     "Linux version"/"EFI stub" en serial.log
    base_system       "systemd[1]"/"Reached target"/"login:" en serial.log
    compositor        rastro explicito de kwin/orion-session en serial.log
    orion_shell       rastro explicito de orion-shell en serial.log

Que QEMU siga ejecutandose NO implica que ORION funcione: por eso cada nivel
se reporta por separado y los no observables quedan en UNVERIFIED.

Codigos de salida:
    0  diagnostico emitido (RUNNING / STOPPED / FAILED / UNKNOWN)
    2  uso / argumentos invalidos
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

EX_OK = 0
EX_USAGE = 2

DEFAULT_SESSIONS_DIR = os.environ.get("ORION_LAB_SESSIONS") or "/var/tmp/orion/lab/sessions"

# Errores de inicializacion de QEMU (backend, acelerador, archivos, firmware).
QEMU_ERROR_PATTERNS = (
    r"invalid accelerator",
    r"Could not initialize",
    r"could not open",
    r"No such file",
    r"qemu: could not load",
    r"cannot load",
    r"Failed to create",
    r"permission denied",
    r"Aborted",
    r"qemu-system-x86_64: error",
)

# Problemas de conexion grafica: solo se afirman si estan escritos por QEMU.
GRAPHICS_ERROR_PATTERNS = (
    r"cannot open display",
    r"Unable to init server",
    r"gtk initialization failed",
    r"Gtk-WARNING",
    r"Could not initialize SDL",
    r"cannot initialize SDL",
    r"sdl: .*fail",
    r"Display .* (?:failed|not found)",
    r"e?gl: .*fail",
)

KERNEL_PATTERNS = (r"Linux version", r"EFI stub", r"Decompressing Linux")
BASE_SYSTEM_PATTERNS = (
    r"systemd\[1\]",
    r"Reached target",
    r"Started .*\.service",
    r"\blogin:",
)
COMPOSITOR_PATTERNS = (r"kwin_wayland", r"orion-session:", r"kwin_wayland_drm", r"Compositor")
SHELL_PATTERNS = (r"orion-shell", r"org\.orion\.Shell")

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")


# --- utilidades -------------------------------------------------------------
def _clean(line: str) -> str:
    return ANSI_RE.sub("", line.replace("\r", "")).rstrip()


def read_tail(path: Path, count: int) -> list[str]:
    """Ultimas `count` lineas utiles del archivo (vacio si no existe)."""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines = [t for t in (_clean(x) for x in raw.splitlines()) if t.strip()]
    return lines[-count:] if count > 0 else []


def pid_alive(pid: int | None) -> bool | None:
    """True/False si se puede determinar, None si la plataforma no lo permite."""
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                capture_output=True, text=True, timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        return str(pid) in proc.stdout
    if os.path.isdir("/proc"):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return None
        return True
    return None


def _btime() -> float | None:
    try:
        for line in Path("/proc/stat").read_text().splitlines():
            if line.startswith("btime "):
                return float(line.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


def pid_uptime(pid: int | None) -> float | None:
    """Segundos desde el arranque del proceso (None si no es observable)."""
    if not pid or os.name == "nt":
        return None
    try:
        stat = Path("/proc/%d/stat" % pid).read_text()
    except OSError:
        return None
    try:
        fields = stat[stat.rindex(")") + 2:].split()
        starttime = int(fields[19])
        hz = os.sysconf("SC_CLK_TCK")
        base = _btime()
    except (ValueError, IndexError, OSError):
        return None
    if not base:
        return None
    return max(0.0, time.time() - (base + starttime / hz))


def fmt_uptime(seconds: float | None) -> str:
    if seconds is None:
        return "no disponible"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return "%dh %02dm %02ds" % (h, m, s)
    if m:
        return "%dm %02ds" % (m, s)
    return "%ds" % s


def grep_any(lines: list[str], patterns: tuple[str, ...]) -> list[str]:
    hits = []
    for line in lines:
        for pat in patterns:
            if re.search(pat, line, re.IGNORECASE):
                hits.append(line)
                break
    return hits


# --- resolucion de la sesion ------------------------------------------------
def resolve_session(sessions_dir: Path, session_id: str | None) -> tuple[Path | None, str]:
    """Devuelve (dir de sesion, diagnostico)."""
    if not sessions_dir.is_dir():
        return None, "no existe el directorio de sesiones: %s" % sessions_dir
    if session_id:
        target = sessions_dir / session_id
        if not target.is_dir():
            return None, "no existe la sesion %r en %s" % (session_id, sessions_dir)
        return target, ""
    marker = sessions_dir / "latest.session"
    if marker.is_file():
        try:
            sid = marker.read_text(encoding="utf-8").strip()
        except OSError:
            sid = ""
        if sid:
            target = sessions_dir / sid
            if target.is_dir():
                return target, ""
            return None, ("latest.session apunta a %r, que no existe: "
                          "sesion incompleta o borrada" % sid)
    link = sessions_dir / "latest"
    if link.exists():
        target = Path(os.path.realpath(link))
        if target.is_dir():
            return target, ""
    return None, "no hay ninguna sesion registrada en %s" % sessions_dir


def load_session(session_dir: Path) -> tuple[dict, str]:
    path = session_dir / "session.json"
    if not path.is_file():
        return {}, "session.json ausente en %s" % session_dir
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError) as exc:
        return {}, "session.json ilegible (%s)" % exc
    if not isinstance(data, dict):
        return {}, "session.json no contiene un objeto JSON"
    return data, ""


# --- diagnostico ------------------------------------------------------------
def diagnose(session_dir: Path, tail: int) -> dict:
    session, load_diag = load_session(session_dir)
    qemu_log = Path(session.get("qemu_log") or (session_dir / "qemu.log"))
    serial_log = Path(session.get("serial_log") or (session_dir / "serial.log"))

    qemu_tail = read_tail(qemu_log, max(tail, 200))
    serial_tail = read_tail(serial_log, max(tail, 400))

    pid = session.get("pid")
    pid = pid if isinstance(pid, int) else None
    alive = pid_alive(pid)
    uptime = pid_uptime(pid) if alive else None

    qemu_errors = grep_any(qemu_tail, QEMU_ERROR_PATTERNS)
    graphics_errors = grep_any(qemu_tail, GRAPHICS_ERROR_PATTERNS)
    kernel_hits = grep_any(serial_tail, KERNEL_PATTERNS)
    base_hits = grep_any(serial_tail, BASE_SYSTEM_PATTERNS)
    compositor_hits = grep_any(serial_tail, COMPOSITOR_PATTERNS)
    shell_hits = grep_any(serial_tail, SHELL_PATTERNS)

    status = "UNKNOWN"
    reasons: list[str] = []
    if load_diag:
        reasons.append(load_diag)
    elif alive is True:
        status = "RUNNING"
        reasons.append("el proceso QEMU %d sigue activo" % pid)
    elif alive is False:
        if session.get("status") == "failed_to_start":
            status = "FAILED"
            reasons.append("el runner registro failed_to_start (QEMU murio al arrancar)")
        elif qemu_errors or graphics_errors:
            status = "FAILED"
            if qemu_errors:
                reasons.append("failed_to_start: QEMU termino y qemu.log contiene "
                               "errores de inicializacion")
            if graphics_errors:
                reasons.append("failed_to_start: QEMU termino y qemu.log registra un "
                               "fallo de conexion grafica")
        else:
            status = "STOPPED"
            reasons.append("el proceso QEMU %d ya no existe y no hay errores en qemu.log" % (pid or 0))
    else:
        reasons.append("no se pudo comprobar si el proceso %s existe en esta plataforma" % pid)

    if graphics_errors and alive is True:
        reasons.append("qemu.log contiene %d linea(s) de error de conexion grafica" % len(graphics_errors))

    def level(verified: bool, partial_hits: list[str], unverified_note: str) -> dict:
        if verified:
            return {"state": "VERIFIED", "evidence": partial_hits[:5]}
        if partial_hits:
            return {"state": "PARTIAL", "evidence": partial_hits[:5]}
        return {"state": "UNVERIFIED", "note": unverified_note}

    evidence = {
        "qemu_started": {
            "state": "VERIFIED" if alive is True else ("FAILED" if alive is False else "UNVERIFIED"),
            "evidence": ["pid=%s" % pid, "uptime=%s" % fmt_uptime(uptime)] if pid else [],
        },
        "graphics_window": {
            "state": "FAILED" if graphics_errors else "UNVERIFIED",
            "evidence": graphics_errors[:5],
            "note": ("errores de conexion grafica en qemu.log" if graphics_errors else
                     "una ventana WSLg no se puede verificar desde este host; "
                     "requiere inspeccion visual / captura"),
        },
        "kernel_booted": level(bool(kernel_hits), kernel_hits,
                               "serial.log sin 'Linux version'/'EFI stub'"),
        "base_system": level(bool(base_hits), base_hits,
                             "serial.log sin rastro de systemd/login"),
        "compositor": level(False, compositor_hits,
                            "sin rastro de kwin_wayland/orion-session en serial.log"),
        "orion_shell": level(False, shell_hits,
                             "sin rastro de orion-shell en serial.log"),
    }

    return {
        "session_id": session.get("session_id") or session_dir.name,
        "session_dir": str(session_dir),
        "status": status,
        "reasons": reasons,
        "pid": pid,
        "uptime_seconds": uptime,
        "uptime_human": fmt_uptime(uptime),
        "accel": session.get("accel"),
        "display_backend": session.get("display_backend"),
        "image": session.get("image"),
        "image_sha256": session.get("image_sha256"),
        "qemu_version": session.get("qemu_version"),
        "started_at_utc": session.get("started_at_utc"),
        "qemu_log": str(qemu_log),
        "serial_log": str(serial_log),
        "qemu_errors": qemu_errors[:10],
        "graphics_errors": graphics_errors[:10],
        "qemu_tail": read_tail(qemu_log, tail),
        "serial_tail": read_tail(serial_log, tail),
        # Sin session.json legible no hay nada que acreditar: se devuelve el
        # diagnostico solo, con evidencia vacia (no se inventan niveles).
        "evidence": {} if load_diag else evidence,
        "orion_working": False,
        "orion_working_note": (
            "no se declara que ORION funcione: QEMU activo no prueba kernel, "
            "compositor ni shell (ver niveles de evidencia)"
        ),
        "diagnostic": load_diag,
    }


# --- salida -----------------------------------------------------------------
def print_human(report: dict) -> None:
    print("=== ORION lab-monitor (solo lectura) ===")
    print("sesion:   %s" % report.get("session_id"))
    print("ruta:     %s" % report.get("session_dir"))
    print("estado:   %s" % report.get("status"))
    print("pid:      %s" % (report.get("pid") or "-"))
    print("uptime:   %s" % report.get("uptime_human"))
    print("accel:    %s   display: %s" % (report.get("accel"), report.get("display_backend")))
    print("imagen:   %s" % report.get("image"))
    print("sha256:   %s" % (report.get("image_sha256") or "-"))
    print("qemu:     %s" % (report.get("qemu_version") or "-"))
    print("inicio:   %s" % (report.get("started_at_utc") or "-"))
    print("motivos:")
    for reason in report.get("reasons") or ["-"]:
        print("  - %s" % reason)

    print("errores QEMU: %d" % len(report.get("qemu_errors") or []))
    for line in report.get("qemu_errors") or []:
        print("  ! %s" % line)
    print("errores graficos: %d" % len(report.get("graphics_errors") or []))
    for line in report.get("graphics_errors") or []:
        print("  ! %s" % line)

    print("evidencia por nivel (independiente):")
    for name in ("qemu_started", "graphics_window", "kernel_booted",
                 "base_system", "compositor", "orion_shell"):
        item = (report.get("evidence") or {}).get(name, {})
        print("  %-16s %s" % (name, item.get("state", "UNKNOWN")))
        if item.get("note"):
            print("                   %s" % item["note"])
        for line in (item.get("evidence") or [])[:3]:
            print("                   > %s" % line)

    for label, key in (("qemu.log", "qemu_tail"), ("serial.log", "serial_tail")):
        lines = report.get(key) or []
        print("%s (ultimas %d lineas relevantes):" % (label, len(lines)))
        for line in lines:
            print("  | %s" % line)
        if not lines:
            print("  | (vacio o sin registros utiles)")

    print("ORION funcionando: NO (no se infiere de QEMU activo)")


def list_sessions(sessions_dir: Path) -> int:
    if not sessions_dir.is_dir():
        print("no existe el directorio de sesiones: %s" % sessions_dir)
        return EX_OK
    dirs = sorted(p for p in sessions_dir.iterdir()
                  if p.is_dir() and (p / "session.json").is_file())
    if not dirs:
        print("sin sesiones registradas en %s" % sessions_dir)
        return EX_OK
    marker = ""
    latest = sessions_dir / "latest.session"
    if latest.is_file():
        try:
            marker = latest.read_text(encoding="utf-8").strip()
        except OSError:
            marker = ""
    for path in dirs:
        session, diag = load_session(path)
        flag = "*" if path.name == marker else " "
        print("%s %-32s status=%-16s pid=%s %s" % (
            flag, path.name, session.get("status", "?"),
            session.get("pid", "-"), diag))
    return EX_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lab-monitor.py",
        description="Monitor de diagnostico del laboratorio ORION (solo lectura).",
    )
    parser.add_argument("--sessions-dir", default=DEFAULT_SESSIONS_DIR,
                        help="raiz de sesiones (default %s)" % DEFAULT_SESSIONS_DIR)
    parser.add_argument("--session", metavar="ID",
                        help="diagnostica esta sesion en lugar de la ultima")
    parser.add_argument("--tail", type=int, default=20,
                        help="lineas de log a mostrar (default 20)")
    parser.add_argument("--json", action="store_true", help="salida JSON")
    parser.add_argument("--list", action="store_true", help="lista las sesiones registradas")
    args = parser.parse_args(argv)

    if args.tail < 0:
        parser.error("--tail debe ser >= 0")

    sessions_dir = Path(args.sessions_dir)
    if args.list:
        return list_sessions(sessions_dir)

    session_dir, diag = resolve_session(sessions_dir, args.session)
    if session_dir is None:
        report = {
            "session_id": None,
            "session_dir": None,
            "status": "UNKNOWN",
            "reasons": [diag],
            "pid": None,
            "uptime_human": "no disponible",
            "qemu_tail": [],
            "serial_tail": [],
            "qemu_errors": [],
            "graphics_errors": [],
            "evidence": {},
            "orion_working": False,
        }
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print("=== ORION lab-monitor (solo lectura) ===")
            print("estado:   UNKNOWN")
            print("motivo:   %s" % diag)
            print("ORION funcionando: NO (no hay sesion activa que diagnosticar)")
        return EX_OK

    report = diagnose(session_dir, args.tail)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_human(report)
    return EX_OK


if __name__ == "__main__":
    sys.exit(main())
