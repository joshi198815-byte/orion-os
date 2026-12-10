# server

Perfil ORION Server: instalación mínima, administración remota, firewall y
actualizaciones de seguridad.

**Estado:** manifiesto y validador implementados y probados (hito H8). No existe
imagen/ISO de servidor ni instalador remoto.

## Qué existe

`orion_server/` (stdlib puro) + `orion_server/manifests/server.json`:

- Manifiesto declarativo: paquetes, unidades systemd, firewall, ssh y updates.
- `validate_manifest()` con reglas duras — cada una existe porque su violación ya
  es un incidente:
  - `firewall.default` **debe** ser `deny` (un server con aceptar-todo es un
    problema esperando IP).
  - `ssh.permit_root_login` y `ssh.password_auth` deben ser `false`.
  - `updates.security_auto` debe ser `true`.
  - Claves desconocidas son error: un `permit_root_logins` mal escrito no puede
    pasar como "opción ausente".
- `plan()` devuelve pasos idempotentes y deterministas (firewall → paquetes →
  hardening ssh → reglas de entrada → unidades → updates).

## Uso

```sh
python -m orion_server validate
python -m orion_server plan --json
```

## Qué NO existe

- Imagen o ISO de servidor y su instalador.
- Aplicación real del plan (`ufw`, `sshd_config`, `systemctl enable`).
- Administración remota (panel/CLI por SSH) y despliegue.

Contrato: `tests/unit/test_ai_policy_and_server_profile.py`
(`ServerManifestTest`).
