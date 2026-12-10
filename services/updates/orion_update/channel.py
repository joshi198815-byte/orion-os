"""Canal de actualizaciones firmado de ORION OS (hito H3).

Modelo: un *manifiesto* JSON describe que paquetes cambian de `from_version`
a `to_version`, con el `sha256` y el tamano de cada archivo. El manifiesto va
firmado con Ed25519 (RFC 8032). El cliente solo aplica una actualizacion si:

1. El `signer` declarado esta en el conjunto de claves de confianza.
2. La firma Ed25519 valida sobre los bytes canonicos del manifiesto.
3. Cada archivo del repositorio coincide con su `sha256` y `size`.
4. La version destino no es una degradacion (salvo `allow_downgrade`).

Nada de esto depende de red ni de D-Bus: es la capa verificable. El servicio
de red (systemd/`orion-update`) se apoya en estas funciones.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import ed25519

SCHEMA_VERSION = 1


class UpdateError(Exception):
    """Error base del canal de actualizaciones."""


class ManifestError(UpdateError):
    """El manifiesto no tiene la forma esperada."""


class UntrustedSigner(UpdateError):
    """El firmante no esta entre las claves de confianza."""


class BadSignature(UpdateError):
    """La firma no valida para los bytes del manifiesto."""


class HashMismatch(UpdateError):
    """Un paquete del repositorio no coincide con el hash firmado."""


class DowngradeRefused(UpdateError):
    """La version destino es menor que la instalada y no se permite."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_keys(keys) -> set[str]:
    if isinstance(keys, str):
        keys = [keys]
    normalized = set()
    for key in keys:
        value = key.strip().lower()
        if not value:
            continue
        if len(value) != 64:
            raise ValueError(f"clave publica Ed25519 invalida (se esperaban 128 hex): {value!r}")
        normalized.add(value)
    return normalized


def _version_key(version: str) -> tuple[int, ...]:
    parts = []
    for chunk in str(version).replace("-", ".").split("."):
        number = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(number) if number else 0)
    return tuple(parts)


def canonical_bytes(manifest: dict) -> bytes:
    """Bytes sobre los que se firma/verifica (JSON canonico, sin `signature`)."""
    body = {key: value for key, value in manifest.items() if key != "signature"}
    return json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def build_manifest(
    base_dir: Path | str,
    packages: dict,
    *,
    from_version: str,
    to_version: str,
    channel: str = "stable",
    created: str | None = None,
) -> dict:
    """Construye un manifiesto a partir de archivos reales del repositorio.

    `packages` es `{nombre: {"version": "1.1", "file": "ruta/relativa"}}`.
    El `sha256` y el `size` se calculan del disco, no se aceptan de entrada.
    """
    base = Path(base_dir)
    entries = {}
    for name, spec in packages.items():
        if "file" not in spec or "version" not in spec:
            raise ManifestError(f"paquete {name!r} sin 'file' o 'version'")
        path = base / spec["file"]
        if not path.is_file():
            raise ManifestError(f"paquete {name!r}: no existe {path}")
        entries[name] = {
            "version": str(spec["version"]),
            "file": str(spec["file"]),
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
    return {
        "schema": SCHEMA_VERSION,
        "channel": channel,
        "from_version": str(from_version),
        "to_version": str(to_version),
        "created": created or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "packages": entries,
    }


def sign_manifest(manifest: dict, seed_hex: str) -> tuple[str, str]:
    """Firma el manifiesto. Devuelve `(signature_hex, signer_pubkey_hex)`.

    El `signer` se inyecta en el manifiesto y se firma junto con el resto.
    """
    try:
        seed = bytes.fromhex(seed_hex.strip())
    except ValueError as exc:
        raise ManifestError("seed debe ser hex de 32 bytes") from exc
    if len(seed) != 32:
        raise ManifestError("seed debe ser hex de 32 bytes")
    public = ed25519.publickey(seed).hex()
    manifest["signer"] = public
    signature = ed25519.sign(canonical_bytes(manifest), seed, bytes.fromhex(public))
    return signature.hex(), public


def persist_manifest(
    out_dir: Path | str, manifest: dict, seed_hex: str
) -> tuple[Path, Path]:
    """Firma y escribe `manifest.json` + `manifest.sig` de forma atomica."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    signature_hex, _public = sign_manifest(manifest, seed_hex)
    manifest_path = out / "manifest.json"
    sig_path = out / "manifest.sig"
    _atomic_write(manifest_path, (
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8"))
    _atomic_write(sig_path, (signature_hex + "\n").encode("ascii"))
    return manifest_path, sig_path


def load_manifest(path: Path | str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ManifestError("el manifiesto debe ser un objeto JSON")
    if data.get("schema") != SCHEMA_VERSION:
        raise ManifestError(
            f"schema no soportado: {data.get('schema')!r} (esperado {SCHEMA_VERSION})"
        )
    for field in ("from_version", "to_version", "packages", "signer"):
        if field not in data:
            raise ManifestError(f"manifiesto sin campo obligatorio {field!r}")
    return data


def verify_manifest(
    manifest: dict, signature_hex: str, trusted_keys
) -> str:
    """Verifica firma y confianza. Devuelve el `signer` validado.

    Lanza `BadSignature`, `UntrustedSigner` o `ManifestError`.
    """
    trusted = _normalize_keys(trusted_keys)
    signer = str(manifest.get("signer", "")).strip().lower()
    if not signer:
        raise ManifestError("manifiesto sin 'signer'")
    if signer not in trusted:
        raise UntrustedSigner(
            f"firmante {signer[:16]}... no esta entre las {len(trusted)} claves de confianza"
        )
    try:
        signature = bytes.fromhex(signature_hex.strip())
    except ValueError as exc:
        raise BadSignature("la firma no es hex valido") from exc
    if not ed25519.verify(signature, canonical_bytes(manifest), bytes.fromhex(signer)):
        raise BadSignature("la firma Ed25519 no valida sobre el manifiesto")
    return signer


def _atomic_write(destination: Path, data: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        dir=str(destination.parent), delete=False, prefix=".orion-tmp-"
    )
    try:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        os.replace(handle.name, destination)
    except BaseException:
        handle.close()
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise


def read_state(client_dir: Path | str) -> dict:
    state_path = Path(client_dir) / "state.json"
    if not state_path.is_file():
        return {"version": None, "packages": {}}
    return json.loads(state_path.read_text(encoding="utf-8"))


def apply_update(
    client_dir: Path | str,
    package_dir: Path | str,
    manifest: dict,
    signature_hex: str,
    trusted_keys,
    *,
    allow_downgrade: bool = False,
) -> dict:
    """Aplica el manifiesto al cliente si la firma y los hashes son validos.

    Es idempotente por hash: si el archivo destino ya coincide, no reescribe.
    Devuelve el nuevo `state`.
    """
    verify_manifest(manifest, signature_hex, trusted_keys)

    client = Path(client_dir)
    packages_root = Path(package_dir)
    state = read_state(client)
    installed = state.get("version")

    to_version = str(manifest["to_version"])
    if installed and not allow_downgrade:
        if _version_key(to_version) < _version_key(str(installed)):
            raise DowngradeRefused(
                f"version destino {to_version} < instalada {installed}"
            )

    new_packages = dict(state.get("packages", {}))
    staged: list[tuple[Path, bytes]] = []
    for name, spec in manifest["packages"].items():
        source = packages_root / spec["file"]
        if not source.is_file():
            raise HashMismatch(f"paquete {name!r}: falta {source} en el repositorio")
        data = source.read_bytes()
        if len(data) != int(spec["size"]):
            raise HashMismatch(
                f"paquete {name!r}: tamano {len(data)} != firmado {spec['size']}"
            )
        actual = sha256_bytes(data)
        if actual != spec["sha256"]:
            raise HashMismatch(
                f"paquete {name!r}: sha256 {actual[:12]}... != firmado {spec['sha256'][:12]}..."
            )
        destination = client / "packages" / name / Path(spec["file"]).name
        staged.append((destination, data))
        new_packages[name] = {
            "version": str(spec["version"]),
            "sha256": actual,
            "path": str(destination.relative_to(client)),
        }

    for destination, data in staged:
        if destination.is_file() and sha256_file(destination) == sha256_bytes(data):
            continue
        _atomic_write(destination, data)

    new_state = {
        "version": to_version,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "packages": new_packages,
    }
    _atomic_write(
        client / "state.json",
        (json.dumps(new_state, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"),
    )
    return new_state
