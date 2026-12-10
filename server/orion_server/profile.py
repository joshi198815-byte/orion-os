"""Validación del manifiesto del perfil ORION Server y plan de aplicación.

Un perfil de servidor se valida contra reglas duras, no contra "buenas
intenciones". Cada regla existe porque su violación ya es un incidente:

- `firewall.default == "deny"`: un servidor expuesto con aceptar-todo no es un
  servidor, es un problema esperando IP.
- `ssh.permit_root_login == False` y `ssh.password_auth == False`: root directo
  y contraseñas por SSH son fuerza bruta garantizada.
- `updates.security_auto == True`: parches de seguridad sin intervención.

Los campos desconocidos son error, no se ignoran: un `permit_root_logins` (con
"s") mal escrito se vería como "la opción no está" y el validador diría que todo
está bien.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

SCHEMA_VERSION = 1

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]{0,63}$")
UNIT_RE = re.compile(r"^[A-Za-z0-9@_.:\\-]+\.(service|timer|socket|target|path)$")
PORT_RE = re.compile(r"^(\d{1,5})(?:/(tcp|udp))?$")

TOP_LEVEL_KEYS = {"schema", "name", "version", "packages", "services", "firewall", "ssh", "updates"}
FIREWALL_KEYS = {"default", "allow"}
SSH_KEYS = {"permit_root_login", "password_auth", "port"}
UPDATES_KEYS = {"security_auto"}


class ProfileError(ValueError):
    """Manifiesto inválido. El mensaje dice el campo y el motivo."""


@dataclass(frozen=True)
class Step:
    id: str
    description: str


def _require_mapping(value, field_name: str) -> dict:
    if not isinstance(value, dict):
        raise ProfileError(f"{field_name} debe ser un objeto")
    return value


def _unknown_keys(mapping: dict, allowed: set[str], field_name: str) -> None:
    extra = sorted(set(mapping) - allowed)
    if extra:
        raise ProfileError(
            f"{field_name} tiene claves desconocidas: {', '.join(extra)} "
            f"(permitidas: {', '.join(sorted(allowed))})"
        )


def _validate_ports(entries, field_name: str) -> None:
    if not isinstance(entries, (list, tuple)):
        raise ProfileError(f"{field_name} debe ser una lista")
    for entry in entries:
        match = PORT_RE.match(str(entry))
        if not match:
            raise ProfileError(f"{field_name}: entrada inválida {entry!r} (formato 22 o 22/tcp)")
        port = int(match.group(1))
        if not 1 <= port <= 65535:
            raise ProfileError(f"{field_name}: puerto fuera de rango {port}")


def validate_manifest(data: dict) -> None:
    """Lanza `ProfileError` con el primer problema encontrado."""
    data = _require_mapping(data, "manifiesto")
    _unknown_keys(data, TOP_LEVEL_KEYS, "manifiesto")

    if data.get("schema") != SCHEMA_VERSION:
        raise ProfileError(
            f"schema no soportado: {data.get('schema')!r} (esperado {SCHEMA_VERSION})"
        )
    if not NAME_RE.match(str(data.get("name", ""))):
        raise ProfileError(
            f"name inválido {data.get('name')!r}: minúsculas, dígitos y '-', 2-32 caracteres"
        )
    if not str(data.get("version", "")).strip():
        raise ProfileError("falta version")

    packages = data.get("packages")
    if not isinstance(packages, list) or not packages:
        raise ProfileError("packages debe ser una lista no vacía")
    if len(set(packages)) != len(packages):
        raise ProfileError("packages tiene duplicados")
    for package in packages:
        if not PACKAGE_RE.match(str(package)):
            raise ProfileError(f"nombre de paquete inválido: {package!r}")

    services = data.get("services")
    if not isinstance(services, list) or not services:
        raise ProfileError("services debe ser una lista no vacía")
    if len(set(services)) != len(services):
        raise ProfileError("services tiene duplicados")
    for unit in services:
        if not UNIT_RE.match(str(unit)):
            raise ProfileError(
                f"unidad inválida {unit!r}: se espera nombre con sufijo .service/.timer/.socket/.target"
            )

    firewall = _require_mapping(data.get("firewall"), "firewall")
    _unknown_keys(firewall, FIREWALL_KEYS, "firewall")
    if firewall.get("default") != "deny":
        raise ProfileError(
            "firewall.default debe ser 'deny': un perfil server no puede aceptar todo por defecto"
        )
    _validate_ports(firewall.get("allow", []), "firewall.allow")

    ssh = _require_mapping(data.get("ssh"), "ssh")
    _unknown_keys(ssh, SSH_KEYS, "ssh")
    if ssh.get("permit_root_login") is not False:
        raise ProfileError("ssh.permit_root_login debe ser false (root directo = fuerza bruta)")
    if ssh.get("password_auth") is not False:
        raise ProfileError("ssh.password_auth debe ser false (sólo claves públicas)")
    if "port" in ssh:
        _validate_ports([ssh["port"]], "ssh.port")
        if "/" in str(ssh["port"]):
            raise ProfileError("ssh.port debe ser un número, sin protocolo")

    updates = _require_mapping(data.get("updates"), "updates")
    _unknown_keys(updates, UPDATES_KEYS, "updates")
    if updates.get("security_auto") is not True:
        raise ProfileError("updates.security_auto debe ser true: los parches no pueden esperar")


def load_manifest(path: Path | str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_manifest(data)
    return data


def plan(data: dict) -> list[Step]:
    """Pasos idempotentes para aplicar el perfil, en orden determinista."""
    validate_manifest(data)
    ssh_port = str(data["ssh"].get("port", 22))
    allow = sorted({str(entry) for entry in data["firewall"].get("allow", [])})
    steps: list[Step] = [
        Step("firewall.default-deny", "política por defecto: denegar entrada"),
        Step("packages.base", f"instalar {len(data['packages'])} paquetes del perfil"),
        Step("ssh.hardening",
             f"sshd: root=no, password=no, puerto {ssh_port}"),
    ]
    for entry in allow:
        steps.append(Step(f"firewall.allow-{entry.replace('/', '-')}", f"permitir entrada {entry}"))
    for unit in data["services"]:
        steps.append(Step(f"services.enable-{unit}", f"habilitar y arrancar {unit}"))
    if data["updates"].get("security_auto"):
        steps.append(Step("updates.security-auto", "activar actualizaciones de seguridad"))
    return steps
