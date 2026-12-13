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

## Decisión tomada (datos reales del 2026-12-13)

| Dato | Valor | Consecuencia |
|---|---|---|
| RAM | **16 GB** | `plasma-desktop` es correcto: Plasma entra sin problema. El límite no es la RAM |
| Respaldo disponible | **celular Android por USB** | Sirve para copiar documentos, **no para arrancar** |
| Windows | **se borra** (solo ORION) | Exige respaldo verificado **y** un medio de arranque |

Con 16 GB de RAM el perfil liviano (XFCE/LXQt) **no hace falta por memoria**. Si la
máquina se siente lenta, el cuello está en el CPU o en el disco (HDD vs SSD), no en
escribir el escritorio de nuevo. Antes de bajar a XFCE hay que medir eso.

### El hueco que queda: el celular no arranca el sistema

Un Android por USB es almacenamiento, no un dispositivo de arranque. Para instalar
hacen falta **dos** cosas distintas:

1. **Copia de los archivos** → el celular sirve.
2. **Medio de arranque del ISO** → el celular **no** sirve.

Opciones para (2), de mejor a peor:

- **Pendrive de 8-16 GB** (prestado o comprado). Resuelve (1) y (2) a la vez.
- **Grabar el ISO en el mismo disco** y arrancar por loopback desde GRUB. Se puede
  preparar desde el WSL Ubuntu ya instalado, montando la partición EFI. Es frágil:
  si la entrada de arranque queda mal, la PC no arranca ni Windows ni ORION hasta
  recuperarla con otro medio.
- **DriveDroid** en el celular: emula un pendrive, pero requiere **root**. No se asume.

**No se recomienda borrar Windows sin un pendrive.** No es burocracia: si el arranque
por loopback falla, no queda sistema desde donde recuperar, y los documentos ya no
están en Windows.

---

## 1. El riesgo real: sin copia verificada no se borra nada

**Regla que no se negocia: mientras los documentos existan en una sola copia, no se
formatea ni se reparticiona nada.**

El paso concreto, con el celular:

1. `python tools/verificar-respaldo.py generar --hash`
   → **sin `--origen`**: usa las carpetas del perfil (`Documents`, `Desktop`,
   `Downloads`, `Pictures`, `Videos`, `Music`, `OneDrive`, `AppData/Roaming`), que son
   exactamente las que después se copian. Pasar `--origen C:\Users\<vos>` incluía todo
   `AppData\Local` y el paso 3 fallaba con miles de `FALTA` (archivos que nunca se
   copiaron), enseñando a ignorar la única señal que protege los datos.
   La salida dice también `NO_RESPALDADO=<n>`: si ese número es grande, revisá qué
   quedó afuera antes de seguir.
2. Copiar esas mismas carpetas al celular por USB, con el explorador o con:
   `robocopy "%USERPROFILE%\Documents" "D:\Respaldo\Documents" /E /R:1 /W:1`
   (y lo mismo para Desktop, Downloads, Pictures, Videos, Music, OneDrive).
3. `python tools/verificar-respaldo.py verificar --manifiesto respaldo.json --destino D:\Respaldo`
4. **Solo si imprime `RESPALDO=OK`** se continúa. Si sale `ILEGIBLES=n`, cerrá la app que
   tiene ese archivo abierto (Outlook, una base de datos) y volvé a generar.

El verificador detecta los cuatro fallos que el explorador de Windows no avisa: archivo
que falta, archivo cortado a mitad (mismo nombre, distinto tamaño), contenido cambiado
cuando se usó `--hash`, y archivo ilegible que quedó sin respaldar. Con 31 tests de
contrato (`tests/test_verificar_respaldo.py`).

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

Con **16 GB de RAM** confirmados, Plasma es la elección correcta aunque el usuario
lo viva como "pocos recursos": el perfil liviano (XFCE `~450 MB`, LXQt `~250 MB`)
solo se justifica con ≤4 GB. Si la PC se siente lenta con 16 GB, el problema es
CPU o disco, y cambiar de escritorio no lo arregla.

Lo que sí pesa en cualquier máquina es el arranque: `squashfs` con `xz` comprime más
pero descomprime lento y consume CPU al bootear. En disco mecánico conviene cambiarlo
a `zstd` en `profiledef.sh`. Queda como ajuste medible, no como suposición.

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

Para ese resto hay dos caminos, y uno de ellos **ya quedó descartado por decisión**:

- **Dual boot**: Windows queda instalado y ORION en otra partición. Cumple "tengo apps
  de Windows" al 100 %. **Descartado: el usuario eligió borrar Windows.**
- **Máquina virtual** de Windows dentro de ORION con 16 GB de RAM: viable (4 GB para la
  VM dejan 12 GB). Es la única forma de conservar esas apps si Windows se borra.

**Recomendación con la decisión tomada (solo ORION)**: antes de borrar Windows,
**identificar qué apps concretas son imprescindibles** y probarlas en Wine una por una
desde el live, antes de instalar. Las que no pasen, se resuelven con una VM de Windows
o se declaran como pérdida. Borrar Windows sin esa lista es descubrir el faltante
después, sin vuelta atrás.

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

## Lo que falta del usuario (1 dato, el resto ya está)

Los datos 1 y 3 ya están: **16 GB de RAM**, **celular Android por USB**, **Windows se
borra**. Falta uno solo:

- **Espacio libre** en el disco donde vive Windows (para saber si la partición de ORION
  entra sin tocar nada más y cuánto queda para los documentos).

Y un pendrive sigue siendo lo único que destraba el arranque. Sin medio de arranque no
hay instalación: solo repo y respaldo.

## Orden de ejecución (una vez haya medio de arranque)

1. Respaldo verificado al celular → `RESPALDO=OK` (script en `tools/verificar-respaldo.py`).
2. Lista de apps de Windows imprescindibles probadas en Wine desde el live.
3. Arrancar el ISO, copiar documentos a la partición destino con `rsync`.
4. Instalar con Calamares **sobre la partición de Windows**, sin tocar la de documentos.
5. Primer arranque: verificar español, red, GPU y que los documentos están ahí.
6. Recién entonces, borrar el respaldo del celular.
