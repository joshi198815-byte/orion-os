"""Lectura del estado energético desde `/sys/class/power_supply`.

El kernel expone un directorio por fuente de energía con archivos de texto:
`type` (`Battery`, `Mains`, `USB`...), `status` (`Charging`, `Discharging`,
`Full`, `Not charging`) y `capacity` (0-100). No hay formato binario ni
dependencia externa: se leen archivos.

Detalles que importan en hardware real y que el parser contempla:

- No toda batería expone `capacity` (algunos drivers sólo dan `energy_now` /
  `power_now`); en ese caso el porcentaje queda en `None`, no en 0.
- Un equipo de escritorio **no tiene** directorio `Battery`: ausencia de batería
  significa "alimentado por red", no "batería al 0%".
- `status` puede faltar mientras el driver inicializa.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path("/sys/class/power_supply")
_BATTERY_TYPES = {"battery"}
_MAINS_TYPES = {"mains", "usb_pd", "usb-c", "usb", "ac", "wireless"}


@dataclass(frozen=True)
class PowerState:
    """Estado instantáneo del suministro eléctrico."""

    battery_present: bool
    percent: int | None
    charging: bool
    on_ac: bool
    battery_name: str | None = None

    def as_dict(self) -> dict:
        return {
            "battery_present": self.battery_present,
            "percent": self.percent,
            "charging": self.charging,
            "on_ac": self.on_ac,
            "battery_name": self.battery_name,
        }


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _entries(root: Path) -> list[Path]:
    try:
        return sorted(p for p in root.iterdir() if p.is_dir())
    except OSError:
        return []


def read_state(root: Path | str = DEFAULT_ROOT) -> PowerState:
    """Lee el estado real. Sin batería ⇒ `on_ac=True` (equipo de escritorio)."""
    base = Path(root)
    battery_name: str | None = None
    percent: int | None = None
    charging = False
    on_ac = False
    saw_mains = False

    for entry in _entries(base):
        kind = (_read(entry / "type") or "").lower()
        if kind in _BATTERY_TYPES:
            if battery_name is not None:
                # Varias baterías: se usa la primera en orden alfabético (BAT0
                # antes que BAT1) para que la decisión sea determinista.
                continue
            battery_name = entry.name
            raw = _read(entry / "capacity")
            if raw is not None:
                try:
                    percent = max(0, min(100, int(float(raw))))
                except ValueError:
                    percent = None
            status = (_read(entry / "status") or "").lower()
            charging = status in {"charging", "full"}
        elif kind in _MAINS_TYPES:
            online = (_read(entry / "online") or "").strip()
            saw_mains = saw_mains or online == "1"

    if battery_name is None:
        # Escritorio o VM sin batería: la energía de red es la única fuente.
        return PowerState(False, None, False, True, None)

    return PowerState(
        battery_present=True,
        percent=percent,
        charging=charging,
        on_ac=saw_mains,
        battery_name=battery_name,
    )
