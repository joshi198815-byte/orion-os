# ORION OS — Informe de capacidad de build (Fase 4)

**Fase:** 4 — Entorno gráfico ORION
**Ámbito:** auditoría **read-only** de almacenamiento, recursos y toolchain del host
para decidir si se puede construir la variante gráfica de la imagen
**Estado:** COMPLETADO (auditoría). Ningún build fue ejecutado en esta pasada.
**Fecha de medición:** 2026-11-30T01:29:49Z
**Host:** Windows 10.0.19045 (build 6466) + WSL2 `Ubuntu-26.04` (Running, v2)

> Este informe **no** declara que ORION OS arranque con interfaz gráfica. Declara
> cuánto espacio y cuánta máquina hay, cuánto costaría la capa gráfica y qué
> escenario de build se recomienda. Lo no ejecutado no se reporta como PASS.

---

## A. Resultado por paso

| Paso | Contenido | Estado | Evidencia |
| --- | --- | --- | --- |
| 1 | Línea base Git y del árbol | COMPLETADO | HEAD `5c76ea8`, `git cat-file -t` = `commit`, `git status` sin cambios |
| 2 | Almacenamiento del lado Windows | COMPLETADO | `lab-capacity-win.ps1`, `wmic logicaldisk` |
| 3 | Almacenamiento del lado WSL | COMPLETADO | `lab-capacity-wsl.sh`, `lab-baseline-measure.sh` |
| 4 | Recursos CPU/RAM/swap/WSLg/QEMU/TCG | COMPLETADO | `lab-capacity-pkgs.sh` |
| 5 | Toolchain, `qemu-system-gui`, delta gráfico | COMPLETADO | `lab-graphical-totals.sh`: 225 nuevos + 10 upgrades |
| 6 | Integridad del repositorio | COMPLETADO | `validate_repo.py` → 7/7 PASS, 134 tests OK, `git status` limpio |
| 7 | Este informe | COMPLETADO | — |

## B. Almacenamiento medido

### B.1 Windows (host)

| Métrica | Valor |
| --- | --- |
| Volumen | `C:` — 239 414 595 584 B (**223 GiB**) |
| Libre | 42 353 864 704 B (**39.46 GiB**) |
| Uso | **83 %** |
| VHDX de WSL (disco virtual de la distro) | **7.54 GiB** |
| `.wslconfig` | **no existe** (WSL usa valores por defecto: la distro puede crecer hasta el límite del volumen) |

### B.2 WSL2 (ext4 nativo)

| Métrica | Valor |
| --- | --- |
| Filesystem | `/dev/sdd` — 1007 GiB |
| Libre | **949 GiB** (uso 1 %) |
| `/tmp` (tmpfs) | 5.9 GiB |
| `/var/tmp/orion` (rootfs de trabajo previo) | 2.8 GiB |
| `build/out` (imagen base publicada) | 2.0 GiB |
| `build/out-graphical` | **AUSENTE** (no hay build gráfico previo) |
| `/var/tmp/orion-lab` | **AUSENTE** |

### B.3 Artefacto base reutilizable

| Métrica | Valor |
| --- | --- |
| Imagen | `build/out/orion-os-0.1.0-amd64.img` — **2.0 GiB**, sha256 `28bf2b607ca315bddc74b4ed2fe16a091bbf282c2d03d7c3b9a4fdc812df2895` |
| Rootfs base previo | **749 MiB**, **250 paquetes** declarados en el manifiesto |

## C. Recursos del host

| Recurso | Valor medido |
| --- | --- |
| CPU | Intel Core i7-4790 — 4C/8T |
| RAM Windows | 23.91 GiB totales / 17.39 GiB libres |
| RAM WSL2 | **11.6 GiB** visibles; el preflight del build midió **~3 GiB de swap activo** (corrige el «sin swap» de la fase de propuesta: ver §H.4) |
| Aceleración | `/dev/kvm` presente en el contenedor de WSL, pero **sin KVM anidable** → QEMU corre en **TCG** |
| Firmware | OVMF `OVMF_CODE_4M.fd` y variantes presentes |
| WSLg | activo (`DISPLAY`/`WAYLAND_DISPLAY` válidos) |
| QEMU | `qemu-system-x86_64` instalado; **`qemu-system-gui` ya instalado** (backends `gtk` y `sdl` disponibles junto a `none`/`curses`) |

## D. Coste de la capa gráfica (simulación `apt-get -s`, sin instalar)

Sobre `platform/system-base/config/packages-graphical.txt` (29 paquetes declarados),
en el índice apt del host:

| Métrica | Valor |
| --- | --- |
| Paquetes a instalar | **225 nuevos + 10 upgrades** |
| Descarga real (`--print-uris`) | 110 773 996 B = **105.6 MB** |
| Tamaño instalado proyectado (`Installed-Size`, 235 paquetes `Inst`) | 416 242 KiB = **406.5 MiB** |
| Nombres de paquete inexistentes | **0** — los 29 nombres resuelven en el índice |

Notas de resolución de nombres ya documentadas en el propio archivo de paquetes:
`liblayershellqtinterface6-dev` no existe en Ubuntu 26.04 (el paquete real es
`liblayershellqtinterface-dev`) y `kwriteconfig6` no es paquete (lo provee
`libkf6config-bin`). Ambas correcciones están aplicadas en el contenedor.

## E. Escenarios evaluados

Supuesto de coste del build gráfico: rootfs base 0.73 GiB + capa gráfica 0.40 GiB
+ imagen de salida 2.0–2.5 GiB ⇒ **pico ~3.5–4 GiB de disco** y **~475 paquetes**
por rootfs. El build es nativo (mmdebstrap + apt), no pasa por QEMU: TCG no lo
penaliza.

### Escenario A — Build gráfico en ext4 nativo, salida separada (**recomendado**)

- Rutas: rootfs en `/var/tmp/orion-lab`, artefacto en `build/out-graphical`.
- Disco: 949 GiB libres en `/dev/sdd` frente a ~4 GiB de pico → **holgura >200×**.
- No toca `build/out` (imagen base verificada) ni el VHDX de Windows.
- Riesgo: no queda nada en `C:`. Coste: I/O ext4, el más rápido disponible aquí.
- Estimación: bootstrap + 475 paquetes, **10–20 min** (sin medir en esta pasada).

### Escenario B — Build gráfico dentro del repo (`build/out-graphical` sobre `/mnt/c`)

- Disco: 39.46 GiB libres en `C:` frente a ~4 GiB → cabe, pero deja `C:` en ~35 GiB.
- I/O: `/mnt/c` desde WSL2 es 9p/virtiofs; un bootstrap de 475 paquetes ahí es
  típicamente **2–4× más lento** que ext4.
- Ventaja: el artefacto queda visible desde Windows sin copia.
- Riesgo: ensucia el volumen de sistema y no hay `.wslconfig` que limite el VHDX.

### Escenario C — Build gráfico + arranque QEMU con ventana WSLg en simultáneo

- Requiere `qemu-system-gui` — **ya instalado**, no hay provisión pendiente.
- Aceleración: solo TCG (sin KVM anidable) ⇒ arranque gráfico lento, apto para
  verificar hitos, no para uso interactivo.
- Memoria: 11.6 GiB en WSL y con swap disponible durante el build (§H.4); con
  `-m 3072` y el build en paralelo el margen es estrecho. **No compilar Qt dentro
  del guest.**
- Veredicto: válido como prueba de arranque **después** del build, no en paralelo
  con él.

## F. Recomendación

1. Ejecutar el **Escenario A**: build de la variante gráfica en
   `/var/tmp/orion-lab` con artefacto en `build/out-graphical`, sin tocar
   `build/out` ni `C:`.
2. Instalar la capa gráfica **solo dentro del rootfs** del chroot (no en el host
   WSL): en el host ya están `qemu-system-gui` y los backends gráficos; los 225
   paquetes declarados son dependencias del guest.
3. Antes de arrancar: fijar `-m 3072` y verificar presión de memoria **y swap
   activo**; el margen de RAM es el recurso más ajustado (no el disco).
4. Comparar con la imagen base por sha256 y publicar `out-graphical` como artefacto
   aparte; el arranque gráfico con hitos queda como paso posterior (Escenario C).

## G. Límites de este informe

- ~~Ningún build fue ejecutado~~: §E son estimaciones de la fase de propuesta;
  las mediciones reales están en §H (post-ejecución).
- Los totales de §D son de **simulación apt**; el consumo real en el guest puede
  variar por scripts post-instalación y por `Recommends` no instalados.
- El arranque gráfico sigue **BLOCKED** en este host hasta ejecutar el Escenario A
  y luego C; este documento no lo declara resuelto.

## H. Resultado de la ejecución (Escenario A) — 2026-11-30

Ejecutado sobre el Escenario A. Todas las cifras de esta sección son **medidas**,
no estimaciones, y cada una tiene su exit code.

| Paso | Acción | Resultado | Evidencia |
|---|---|---|---|
| 1 | rootfs base + capa gráfica (`--rootfs-only`, `ORION_WORK=/var/tmp/orion-lab`) | **PASS** exit=0, 343 s | `build/logs/rootfs-graphical.log` |
| 2 | `install-graphical.sh` + `verify-graphical.sh` dentro del rootfs | **PASS** 72 PASS / 0 FAIL, 2.3 GiB | `build/logs/install-graphical.log` |
| 3 | empaquetado `--image-only` → `build/out-graphical` | **PASS** exit=0, 352 s | `build/logs/image-graphical.log` |
| 4 | validación de artefactos | **PASS** exit=0 | `build/logs/verify-phase4.log` |
| 5 | regresión (unittest + `validate_repo.py`) | **PASS** 142 tests OK / 7-7 categorías | §H.3 |
| 6 | este informe + commit local | hecho | `git log` |

### H.1 Artefacto

```
build/out-graphical/orion-os-0.1.0-amd64.img          3 849 322 496 B (3.58 GiB)
build/out-graphical/orion-os-0.1.0-amd64.img.sha256   b3f85e480ca54b1a6ed314d1fe7dd95aff5b4e1861655f689752d50d16d02469
```

- `sha256` declarado == recalculado (`P4_SHA_DECLARED` = `P4_SHA_REAL`).
- `qemu-img info`: `raw`, 3.58 GiB virtuales = 3.58 GiB en disco (sin sparse).
- GPT válida (`sgdisk -v` exit=0): p1 `ORIONESP` FAT32 512 MiB (boot/esp),
  p2 `ORIONROOT` ext4 3157 MiB.
- Raíz y ESP montan en solo-lectura; `BOOTX64.EFI` 3 768 320 B en la ESP;
  `grub.cfg` con `root=LABEL=ORIONROOT`; kernel `7.0.0-14-generic`.

### H.2 Contenido real de la imagen

- 754 paquetes instalados en `/var/lib/dpkg/status` (el manifiesto de build
  declaraba 475 en la estimación de §E: el real es **+58 %**).
- Paquetes gráficos verificados **dentro de la imagen** (no en el rootfs de
  trabajo): `kwin-wayland`, `xwayland`, `libqt6core6t64`, `libqt6quick6`,
  `qt6-base-dev`, `konsole`, `wayland-protocols`, `systemd`.
- `orion-shell` compilado presente en `/usr/bin/orion-shell` (1 559 904 B).
- Nota: en suite `resolute` el paquete Qt Core es `libqt6core6t64` (renombrado
  time_t 64-bit); validar por `libqt6core6` a secas da falso negativo.

### H.3 Regresión

- `python3 -m unittest discover -s tests -t .` → `Ran 142 tests`, `OK (skipped=6)`, exit=0.
- `python3 tools/testing/validate_repo.py` → `RESUMEN 7/7 categorias PASS`, exit=0.
- `pytest` **no está instalado** en la distro WSL (existe `pytest.ini`, pero la
  suite es `unittest` y la corre `validate_repo.py`); se usó el runner nativo.

### H.4 Desvíos respecto a §E

- Disco real del artefacto: **3.58 GiB** (estimado 2.0–2.5 GiB) porque la capa
  gráfica medida fue de 2.13 GiB de rootfs, no 0.40 GiB.
- Tiempo real de paquetes+rootfs: **343 s**; empaquetado: **352 s** (estimado
  "10–20 min" para el conjunto: se cumplió).
- RAM: el preflight encontró **~3 GiB de swap activo** en WSL, contra el «sin
  swap activo» de §C/§E. No bloqueó el build (fue a favor del margen), pero las
  cifras de §C quedan corregidas arriba.
- Árbol de trabajo: al arrancar el build, `git status` listaba 5 `.md` de raíz
  con metadata normalizada y **sin diff de contenido**; se preservaron sin tocar
  y el commit 6c47ac1 cerró con el árbol limpio.
- Las sondas de arranque del Escenario C (`tools/testing/lab-*.sh`,
  `qemu-lab-qmp.py`, `lab-type.py`, `png-ascii.py`) quedaron versionadas en el
  repo; el arranque gráfico **sigue sin certificarse** en este informe.
- El arranque gráfico en QEMU (Escenario C) **sigue pendiente**: este informe
  sólo certifica que la imagen es internamente coherente y arrancable en lo
  estructural (GPT + EFI + kernel + `root=`), no que el escritorio levante.
