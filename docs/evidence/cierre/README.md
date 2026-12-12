# docs/evidence/cierre — evidencia de los pendientes con guest

Este directorio lo llena `tools/lab/close-pendientes.sh`: un archivo `<id>.txt` por
pendiente, con la salida literal del closer (`p6`, `p8`, `p9`, `p10`, `p12`).

**No se escribe a mano.** `tools/ci/pendientes.py --ingest` se niega a cerrar un
pendiente si:

- el archivo de evidencia no existe o está vacío;
- contiene una marca de fallo (`FALLA`, `FAILED`, `ERROR`) — salvo
  `--allow-fail-markers`, para logs del guest que traen líneas `ERROR` legítimas;
- no contiene una marca de OK (`RESULTADO=OK`, `VERDICT=PASS`, `PASS`, `OK`).

## Qué produce cada closer

| id | closer | evidencia esperada |
|---|---|---|
| p6 | `tools/testing/t4-guest-audio.sh` + `t4-probe-verify.sh` | niveles de audio y brillo leídos con `wpctl`/`brightnessctl` dentro del guest |
| p8 | `tools/testing/lab-graphical-shot.sh` | captura del selector de escritorios abierto |
| p9 | `tools/lab/desktop-prove.sh` + `taskbar-activity.py` | dos ventanas reales visibles en la taskbar |
| p10 | `tools/lab/t2-run-journal.sh` | `journalctl` con `systemd → orion-session → kwin_wayland` |
| p12 | `tools/testing/t6-chain.sh` | RAM/CPU en reposo y tiempo de arranque |

## Requisito previo

Una imagen base construida en un filesystem **ext4** y con una suite publicada en
el mirror; en este host el rebuild falla por drvfs (`fchmod`) y por
`resolute` 404. Detalle y comandos exactos en
`docs/roadmap/CIERRE-PENDIENTES-2026-12-11.md`.
