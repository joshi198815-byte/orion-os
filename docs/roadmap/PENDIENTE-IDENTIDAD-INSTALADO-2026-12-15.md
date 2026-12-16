# Cerrado: la identidad ORION persiste en el sistema instalado

Fecha: 2026-12-15. Estado: **cerrado y medido en CI (2026-12-16)** - run
**49791341622** (HEAD `95711f9`, UEFI/OVMF): `INSTALADO=OK disco=/dev/vda
usuario=orion efi=si paquetes=154`, OVMF arranca `Boot0002 "ORION"` desde el disco
instalado y la captura del sistema instalado da `INTENTO=2 rc=0 DIM=1280x800
COLORES=4479 COBERTURA=93.18% VEREDICTO=IMAGEN_CON_CONTENIDO` ->
`INSTALACION=OK firmware=uefi paquetes=154 cobertura=93.18`. Evidencia en
`docs/evidence/instalado/` y `docs/roadmap/CIERRE-F7-1.0.0-2026-12-16.md`.
Existe la herramienta (`/usr/local/bin/orion-identidad`, commit `d4da22a`) y
`orion-instalar` la aplica sola (`orion-instalar-auto` la llama con
`--destino $MNT --usuario $USUARIO` tras instalar y configurar el disco; el
`orion-instalar` clasico detecta el destino montado y el primer usuario
uid>=1000 del passwd del destino; `ORION_AUTO_IDENTIDAD=0` lo desactiva).
La prueba real es la de arriba.

## Que copia hoy orion-identidad (cerrado en codigo)

Lista explicita (`IDENTIDAD=(...)` en el script), verificada en runtime contra
`PROHIBIDAS`:

- escritorio propio: `org.orion.menu`, `org.orion.asistente`, `org.orion.espacios`;
- marca: `ORION.colors`, `usr/share/orion`, `usr/share/wallpapers/orion` (los
  referencia el tema SDDM: sin ellos el login del instalado queda negro), tema
  `usr/share/sddm/themes/orion` **activado** con `etc/sddm.conf.d/10-orion-theme.conf`;
- sistema: `etc/os-release`, `etc/issue`, `etc/machine-info`;
- idioma y teclado: `etc/locale.conf`, `etc/vconsole.conf`, `etc/locale.gen`
  (+ `chroot <destino> locale-gen`), `etc/X11/xorg.conf.d/00-keyboard.conf`;
- DRM en VM: `etc/xdg/plasma-workspace/env/orion-vm.sh`;
- apps: `orion-asistente`, `orion-instalar`, `orion-bienvenida`,
  `orion-escritorio`, `orion-wallpaper`, `orion-identidad` + sus `.desktop`;
- config del usuario nuevo: `etc/skel/Desktop`, `etc/skel/.config`;
- bootloader del destino: titulo `Arch Linux` → `ORION OS` (systemd-boot y grub).

NO se copia a proposito: `etc/hostname` y `etc/machine-id` (los elige
archinstall), y nada del live (`orion-live-setup`, su unit, el preset,
`etc/sddm.conf.d` del live, autostart de root).

El autologin del instalado se GENERA en el destino (no se copia del live):
`orion-identidad --usuario <usr>` enmascara `sddm.service`, borra
`display-manager.service`, crea `etc/systemd/system/getty@tty1.service.d/autologin.conf`
y agrega a `~/.bash_profile` el `exec startplasma-wayland` de la consola 1. Es
el mismo mecanismo medido en el live (sddm + greeter X11 se queda con el seat en
KVM) y es lo que permite que el disco instalado llegue al escritorio sin login
para que el CI lo mida (`IDENTIDAD_AUTOLOGIN=OK usuario=<usr>`).

Contratos: `tests/test_identidad_instalado.py` (estructura),
`tests/test_identidad_funcional.py` (ejecuta el script con `--origen/--destino`
en /tmp y mira el efecto) y `tests/test_identidad_cobertura.py` (ninguna pieza de
marca del perfil puede quedar sin copiar).

## Lo que ya hay

`orion-identidad --destino <raiz> [--usuario <nombre>]` copia SOLO la lista
explicita de identidad (plasmoids `org.orion.{menu,asistente,espacios}`,
`ORION.colors`, `usr/share/orion`, tema sddm `orion`, binarios `orion-*`,
entries `.desktop`, `etc/skel/Desktop`, `etc/skel/.config`). Valida el destino,
se niega contra el live (`archisobasedir`), contrasta la lista contra
`PROHIBIDAS` en runtime (nunca copia `etc/shadow`, `etc/passwd`, `etc/sddm.conf.d`,
`orion-live-setup`, `getty@tty1.d`) y, con `--usuario`, lleva la config al home
del usuario que creo archinstall usando el uid/gid del passwd del destino.
Contrato: `tests/test_identidad_instalado.py` (13 casos). `orion-instalar` avisa
al terminar como correrlo.

Falta el paso automatico: archinstall desmonta el destino al terminar, asi que
engancharse requiere su hook de `scripts` (o pedir el punto de montaje al
usuario).

## El hueco

Todo lo que hace ORION a ORION vive en el `airootfs` del **live**:

| Pieza | Ruta en el perfil |
|---|---|
| Plasmoids propios | `usr/share/plasma/plasmoids/org.orion.{menu,asistente,espacios}/` |
| Wallpapers y arte | `usr/share/orion/wallpapers/`, `usr/share/orion/iconos/` |
| Esquema de color | `usr/share/color-schemes/ORION.colors` |
| Binarios propios | `usr/local/bin/orion-{asistente,instalar,bienvenida,escritorio,wallpaper,live-setup}` |
| Entradas de menú / escritorio | `usr/share/applications/orion-*.desktop`, `etc/skel/Desktop/` |
| Config del escritorio | `etc/skel/.config/` (appletsrc, kwinrc, kdeglobals, autostart) |
| Tema de login | `usr/share/sddm/themes/orion/` |

`archinstall` instala Arch **desde los repos** (`base`, `plasma-desktop`, ...) y
copia el `/etc/skel` del paquete `filesystem` de Arch, no el de la ISO. Entonces
el sistema recién instalado arranca con Plasma de fábrica: sin menú ORION, sin
asistente, sin wallpaper, sin acentos ni esquema, sin `orion-instalar`. La
identidad se queda en la ISO.

Esto **no** rompe la instalación ni el arranque: el sistema instalado es Arch +
Plasma funcional. Es una perdida de marca y de las apps propias.

## Por que no se arreglo en este turno

Las tres formas conocidas de cerrarlo piden algo que no esta en el repo:

1. **Paquete propio** (`orion-branding`, repo pacman local publicado). Es lo que
   hacen las distros derivadas. Necesita un repo servido y firmado.
2. **`archinstall --config` con `custom-commands`**: el config de archinstall
   define la instalacion completa (discos, usuario, bootloader). Clavar un config
   fijo quita la eleccion de disco/usuario que el instalador justamente da.
3. **Segundo paso manual** (`arch-chroot` sobre el destino y copiar). archinstall
   desmonta el destino al terminar, asi que hay que engancharse antes: hace falta
   el hook de `scripts` de archinstall, con su propio contrato y su propia prueba.

Se deja declarado para no fingir que F4 esta completo.

## Plan concreto cuando se retome

1. Crear `orion-profile/airootfs/usr/local/bin/orion-identidad` con la lista
   EXPLICITA de rutas a copiar (no `rsync` del `airootfs` entero: eso meteria
   `etc/shadow`, `etc/live-setup` y cosas del live) y un `--destino <raiz>`.
2. Enganchar archinstall con un script en `/usr/share/archinstall/scripts/` que
   anada esa copia como comando post-instalacion (o pedir en `orion-instalar`
   `--identidad` y correr el paso con el destino montado).
3. Test de contrato en `tests/`: que la lista de rutas exista en el perfil, que
   NO incluya `etc/shadow`, `etc/passwd`, `usr/local/bin/orion-live-setup` ni
   nada de `etc/sddm.conf.d/` (ese es del live, donde sddm esta enmascarado).
4. Prueba real: instalar en la VM del CI con archinstall y capturar el escritorio
   desde el disco instalado, no desde la ISO.

## Mientras tanto

`README.md` lo declara en «Que falta» para que nadie asuma que el instalado ya
sale con la marca.
