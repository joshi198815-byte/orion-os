"""Validación de perfiles de red y render de keyfiles de NetworkManager.

Un perfil mal formado no puede llegar a `nmcli`: si el gateway no está en la
misma red que la dirección, la conexión queda "activa" y sin rutas, y el usuario
se queda sin red sin mensaje. Las validaciones de acá son las que atajan eso.
"""

from __future__ import annotations

import configparser
import ipaddress
import re
import uuid
from dataclasses import dataclass, field
from typing import Literal

Mode = Literal["dhcp", "static"]

PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
IFACE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")
MTU_MIN, MTU_MAX = 576, 9000
_NM_NAMESPACE = uuid.UUID("6f1d1d3e-8f14-5f4a-9d1c-0d3f1b2c4a55")


class ProfileError(ValueError):
    """Perfil inválido; el mensaje dice qué campo y por qué."""


@dataclass(frozen=True)
class NetworkProfile:
    name: str
    interface: str
    mode: Mode = "dhcp"
    address: str | None = None      # "10.0.0.5/24"
    gateway: str | None = None      # "10.0.0.1"
    dns: tuple[str, ...] = field(default_factory=tuple)
    mtu: int | None = None


def _check_ipv4(value: str, field_name: str) -> ipaddress.IPv4Address:
    try:
        parsed = ipaddress.ip_address(value)
    except ValueError as exc:
        raise ProfileError(f"{field_name} no es una dirección IP válida: {value!r}") from exc
    if parsed.version != 4:
        raise ProfileError(f"{field_name} debe ser IPv4 (recibí {value!r})")
    return parsed


def validate(profile: NetworkProfile) -> None:
    """Lanza `ProfileError` con el primer problema encontrado."""
    if not PROFILE_NAME_RE.match(profile.name or ""):
        raise ProfileError(
            f"nombre de perfil inválido {profile.name!r}: 1-32 caracteres alfanuméricos, '-' o '_'"
        )
    if not IFACE_RE.match(profile.interface or ""):
        raise ProfileError(f"interfaz inválida {profile.interface!r} (máximo 15 caracteres)")

    if profile.mode not in ("dhcp", "static"):
        raise ProfileError(f"modo inválido {profile.mode!r}: debe ser 'dhcp' o 'static'")
    if profile.mtu is not None and not MTU_MIN <= profile.mtu <= MTU_MAX:
        raise ProfileError(f"mtu {profile.mtu} fuera de rango ({MTU_MIN}-{MTU_MAX})")

    for entry in profile.dns:
        _check_ipv4(entry, "dns")

    if profile.mode == "dhcp":
        if profile.address or profile.gateway:
            raise ProfileError("un perfil DHCP no lleva address ni gateway")
        return

    if not profile.address:
        raise ProfileError("un perfil estático requiere address (ej. 10.0.0.5/24)")
    if "/" not in profile.address:
        raise ProfileError(f"address debe incluir prefijo (ej. 10.0.0.5/24), recibí {profile.address!r}")
    try:
        iface_net = ipaddress.ip_interface(profile.address)
    except ValueError as exc:
        raise ProfileError(f"address inválida: {profile.address!r}") from exc
    if iface_net.version != 4:
        raise ProfileError("address debe ser IPv4")

    if not profile.gateway:
        raise ProfileError("un perfil estático requiere gateway")
    gateway = _check_ipv4(profile.gateway, "gateway")
    if gateway not in iface_net.network:
        raise ProfileError(
            f"gateway {gateway} no pertenece a la red {iface_net.network} "
            "(la conexión quedaría sin rutas)"
        )
    if gateway == iface_net.ip:
        raise ProfileError("gateway no puede ser la propia dirección de la interfaz")


def _uuid_for(name: str) -> str:
    return str(uuid.uuid5(_NM_NAMESPACE, f"orion-network:{name}"))


def render_keyfile(profile: NetworkProfile) -> str:
    """Devuelve el contenido de `<nombre>.nmconnection` (formato keyfile INI)."""
    validate(profile)
    lines = [
        "[connection]",
        f"id=orion-{profile.name}",
        f"uuid={_uuid_for(profile.name)}",
        "type=ethernet",
        "autoconnect=true",
        f"interface-name={profile.interface}",
        "",
    ]
    if profile.mtu is not None:
        lines += ["[ethernet]", f"mtu={profile.mtu}", ""]

    lines.append("[ipv4]")
    if profile.mode == "dhcp":
        lines.append("method=auto")
    else:
        lines.append("method=manual")
        lines.append(f"address1={profile.address}")
        lines.append(f"gateway={profile.gateway}")
    if profile.dns:
        # NetworkManager separa múltiples DNS con ';' y exige el ';' final.
        lines.append("dns=" + "".join(f"{entry};" for entry in profile.dns))
    lines.append("")
    return "\n".join(lines)


def parse_keyfile(text: str) -> dict[str, dict[str, str]]:
    """Relee un keyfile. Sirve para verificar el round-trip en los tests."""
    parser = configparser.ConfigParser()
    parser.optionxform = str  # preserva mayúsculas de las claves
    parser.read_string(text)
    return {section: dict(parser.items(section)) for section in parser.sections()}
