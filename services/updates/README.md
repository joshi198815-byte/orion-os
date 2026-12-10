# updates

Servicio de actualizaciones firmadas de ORION OS (`orion-update`).

**Estado:** CERRADO la capa verificable (hito H3, 2026-12-10). Falta el servicio
systemd/D-Bus que descargue por red; la verificación y la aplicación ya existen y
están probadas.

## Piezas

- `orion_update/ed25519.py` — Ed25519 (RFC 8032) en Python puro, sin dependencias.
  Valida el vector canónico de la RFC (test en `tests/unit/test_updates_and_signing.py`).
- `orion_update/channel.py` — manifiesto canónico + firma + aplicación atómica.
  Rechaza firmante no confiable, firma inválida, hash que no coincide y degradación.
- `orion_update/__main__.py` — CLI (`python -m orion_update`).

## Uso

```sh
# claves
python -m orion_update keygen

# firmar un manifiesto 1.0 -> 1.1 desde un repositorio de paquetes
python -m orion_update sign --repo ./repo --from 1.0 --to 1.1 \
    --package orion-hello=1.1:orion-hello/orion-hello --seed <HEX> --out ./signed

# verificar y aplicar en el cliente
python -m orion_update verify --manifest ./signed/manifest.json \
    --sig ./signed/manifest.sig --trusted <PUBKEY>
python -m orion_update apply --client ./client --repo ./repo \
    --manifest ./signed/manifest.json --sig ./signed/manifest.sig --trusted <PUBKEY>
python -m orion_update status --client ./client
```

La firma de artefactos de release (ISO, imágenes) usa la misma primitiva:
`tools/release/sign-artifacts.py` (hito H4).
