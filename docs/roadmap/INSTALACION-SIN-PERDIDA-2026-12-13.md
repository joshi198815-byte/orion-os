# Instalar ORION sin perder archivos — y con la PC que hay (2026-12-13)

Restricciones reales del usuario, textuales:

1. La PC tiene **pocos recursos**.
2. **No quiere perder sus archivos** y **no tiene dónde copiarlos** (sin pendrive).
3. El sistema es para **trabajar en código con Jarvis**.
4. Usa **apps de Windows** que tiene instaladas.
5. Las **fotos de `real arquitectura/`** son el objetivo visual.

Esto cambia el plan anterior en un punto crítico: **no se puede instalar como
estaba previsto**. Este documento resuelve las cinco, en orden de riesgo.

---

## 1. El riesgo real: sin copia de seguridad no se instala

Estado actual, medido: `wsl -l -q` → `Ubuntu-26.04`; `docker`/`podman` ausentes.
No hay pendrive, no hay disco externo, no hay segundo equipo confirmado.

**Regla que no se negocia: mientras los documentos existan en una sola copia,
no se formatea ni se reparticiona nada.**

Hay tres caminos para conseguir la copia. Cualquiera sirve; el orden es por costo:

| Camino | Sirve para | Costo | Riesgo |
|---|---|---|---|
| **Nube** (OneDrive/Drive gratis, 5-15 GB) | Documentos, fotos, código | $0 | Lento si son muchos GB; requiere internet |
| **Celular Android por USB** | Copia temporal de documentos | $0 | El teléfono puede quedarse sin espacio; no sirve para bootear |
| **Pendrive 16 GB** | Copia **y** arranque del ISO | Bajo | Ninguno |

El pendrive resuelve dos problemas a la vez (respaldo + medio de arranque). Es la
opción que evita todo lo demás. Si no se consigue ninguno de los tres, **el trabajo
sigue en el repo pero la instalación no se hace**.

### Red de seguridad dentro del mismo disco (no es backup)

Si hay espacio libre suficiente, se puede **reducir la partición de Windows** y
crear una partición nueva sin tocar los archivos:

1. En Windows: `Administración de discos` → reducir volumen NTFS (deja intactos los
   datos, solo mueve el final de la partición).
2. Copiar los documentos a la partición nueva con `rsync` desde el live.
3. Instalar ORION en la otra partición.

Esto protege contra un error de instalación, **no contra una falla del disco**. Se
declara así: "copia en el mismo disco" no es respaldo.

### Arranque sin pendrive

`archiso` puede arrancar desde el propio disco duro: se copia el contenido del ISO
a una partición FAT32 y se agrega una entrada en GRUB/systemd-boot. Es un camino
válido pero **frágil**: un error en la entrada de arranque deja la PC sin Windows y
sin ORION hasta recuperarla con otro medio. No se recomienda como primera opción.

---

## 2. Pocos recursos: qué se cambió

`packages.x86_64` pasó de `plasma-meta` (Discover, KDE Games, stack completo,
**~1,2 GB de RAM en idle**) a `plasma-desktop` (mismo look, sin el resto).

Perfiles según RAM, para decidir con el dato en mano:

| RAM | Escritorio | Navegador | Idle esperado |
|---:|---|---|---:|
| 2 GB | **LXQt** | Falkon | ~250 MB |
| 4 GB | **XFCE** | Firefox | ~450 MB |
| 8 GB+ | Plasma (`plasma-desktop`) | Firefox | ~800 MB |

**Decisión pendiente**: hace falta la RAM real de la PC para fijar el perfil. No se
adivina: un perfil pesado en 2 GB hace que el sistema sea inusable, y uno liviano en
8 GB deja la máquina sin el look moderno que pediste.

También pesa el arranque: `squashfs` con `xz` comprime más pero descomprime lento;
en Pocos recursos conviene `zstd`. Se cambia en `profiledef.sh` cuando se sepa la RAM.

---

## 3. Herramientas para código con Jarvis

Agregadas al perfil, todas en repos oficiales de Arch (nada de AUR, para que
`mkarchiso` no falle en una máquina limpia):

`base-devel` (compilador/make), `git`, `nodejs`, `npm`, `python-pip`,
`python-virtualenv`, `neovim`, `code` (VS Code OSS), `tmux`, `ripgrep`, `jq`,
`podman`, `openssh`.

Jarvis es una app **Node/Next**, así que `nodejs` + `npm` son obligatorios en el
sistema destino: sin ellos el asistente no arranca aunque el repo esté clonado.

---

## 4. Apps de Windows: hasta dónde llega Wine

Se agregó `wine`, `wine-mono`, `wine-gecko` y `winetricks`.

Funciona razonablemente: Notepad++, WinRAR, 7-Zip, apps .NET simples, juegos viejos
y muchos .exe de trabajo.

**No funciona** (y no se va a prometer): apps que necesitan drivers de kernel o
antivirus, Adobe Creative Cloud, Microsoft Office moderno con licencia OEM, apps con
DRM anticheat de kernel.

Para ese resto hay dos caminos honestos, y ambos conservan Windows:

- **Dual boot**: Windows queda instalado en su partición y ORION en la otra. Arrancás
  en uno u otro. Es la opción que cumple "tengo apps de Windows" al 100 %.
- **Máquina virtual** de Windows dentro de ORION: imposible de recomendar en una PC de
  pocos recursos (necesita 4 GB solo para la VM).

**Recomendación**: dual boot. Instalar ORION **no borra Windows** si se elige la
partición correcta; y es la única forma de no perder ni archivos ni apps.

---

## 5. Que quede como las fotos

Las referencias están en `real arquitectura/` (4 PNG) y la marca ya está extraída en
`branding/` (12 logos/iconos + 5 wallpapers, 2,56 MB).

El look se logra con: wallpaper `ORION_OS_Wallpaper_Interfaz.jpg`, tema oscuro,
acento `#3D8BFF`, tipografía Inter. **Con Plasma** se aplica casi directo
(`kdeglobals` ya lo declara). **Con XFCE/LXQt** hay que armar el panel a mano: más
trabajo, pero el resultado visual es el mismo y consume la mitad.

Aviso honesto: las fotos muestran un dock de 7 iconos y un panel de asistente que en
Plasma se aproximan con Latte/plasmoides, no se copian pixel a pixel. La paridad
exacta sería volver a escribir el shell QML, que es justo lo que se abandonó.

---

## Lo que necesito para seguir (3 datos)

1. **RAM** de la PC (`Ctrl+Shift+Esc` → Rendimiento → Memoria).
2. **Espacio libre** en el disco donde vive Windows.
3. **Con qué contás**: pendrive, celular, nube, o ninguno.

Con eso se fija el perfil (XFCE/LXQt/Plasma), el tipo de compresión y el
procedimiento de instalación exacto. Sin el dato 3, no hay instalación: solo repo.
