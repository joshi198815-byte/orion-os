# power

Servicio de administración energética (`orion-power`).

**Estado:** capa de decisión implementada y probada (hito H7). Falta el daemon
que aplica la decisión por D-Bus/logind.

## Qué existe

`orion_power/` (stdlib puro, sin dependencias):

- `state.py` — lee `/sys/class/power_supply` como lo expone el kernel (`type`,
  `status`, `capacity`, `online`). Contempla lo que rompe en hardware real:
  batería sin `capacity` (devuelve `None`, **no** 0 — un 0 haría suspender el
  equipo), equipo de escritorio sin batería (`on_ac=True`), `capacity` basura y
  múltiples baterías (se usa la primera en orden alfabético, determinista).
- `policy.py` — umbrales validados (`suspend_below <= critical_below <=
  notify_below`) y decisión: perfil `performance|balanced|powersave` más acción
  `none|notify_low|notify_critical|suspend`. Con cargador conectado nunca se
  suspende; sin `capacity` tampoco se suspende a ciegas.

## Uso

```sh
python -m orion_power state            # estado leído de sysfs
python -m orion_power decide --json    # perfil + acción + motivo
python -m orion_power --root ./falso decide   # con un sysfs de prueba
```

## Qué NO existe

- `orion-powerd`: daemon que aplica suspensión/perfil (D-Bus, logind, polkit).
- Integración con el panel: el panel consumirá `decide`; hoy no lo hace.

Contrato: `tests/unit/test_power_and_network.py` (`PowerStateTest`,
`PowerPolicyTest`).
