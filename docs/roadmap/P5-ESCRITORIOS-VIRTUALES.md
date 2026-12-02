# ORION OS — P5: escritorios virtuales de KWin

Fecha: 2026-12-02. Objetivo: que el escritorio propio de ORION lea, muestre y
cambie los escritorios virtuales reales del compositor, sin reimplementarlos.

Regla que se respetó: **KWin es el único dueño de los escritorios**. El shell
consulta el estado, lo refleja y pide cambios; no crea, no borra y no mantiene
una lista paralela.

---

## 1. API real, medida en el guest

Evidencia: `docs/evidence/desktop-mvp/p5-escritorios/guest-p5.txt`
(sonda `.jarvis/scripts/guest-p5-probe.sh`, KWin `4:6.6.7-0ubuntu0.1`).

| Dato | Resultado medido |
|---|---|
| Nombre en el bus | `org.kde.KWin` → dueño `:1.0`, pid 724 |
| Objeto | `/VirtualDesktopManager` (introspección real incluida) |
| `count` | `u` readonly → **4** |
| `current` | `s` **readwrite** → uuid del escritorio activo |
| `desktops` | `a(iss)` readonly → (numero, uuid, nombre) de los 4 |
| `rows` | `u` readwrite → 1 |
| `navigationWrappingAround` | `b` readwrite → false |
| Señales | `currentChanged(s)`, `countChanged(u)`, `desktopCreated`, `desktopRemoved`, `desktopDataChanged` |
| Métodos | `createDesktop(u,s)`, `setDesktopName(s,s)`, `removeDesktop(s)` |
| **`setCurrent`** | **NO EXISTE**: `UnknownMethod 'setCurrent'` |
| `/VirtualDesktop/1` | **NO EXISTE**: `UnknownObject` (KWin 6 no publica esos objetos) |

Consecuencias de diseño, no supuestos:

1. Cambiar de escritorio = **`org.freedesktop.DBus.Properties.Set`** sobre
   `current` con el uuid destino. La documentación que habla de `setCurrent()`
   no aplica a esta versión.
2. La lista y los nombres sólo se obtienen de `desktops` (`a(iss)`); no hay
   objetos por escritorio en KWin 6.
3. `createDesktop`/`removeDesktop` existen, pero administrarlos es decisión del
   usuario en la configuración de KWin: el shell no los usa.

## 2. Integración C++

Dos capas, para poder probar la política sin D-Bus:

| Archivo | Rol |
|---|---|
| `src/virtualdesktops.h/.cpp` | `VirtualDesktopBackend` (interfaz) + `VirtualDesktops` (estado y política para QML, sin QtDBus) |
| `src/kwindesktops.h/.cpp` | `KWinDesktopBackend`: implementación D-Bus real |

Qué hace:

- **Consulta** `GetAll` una vez al arrancar (`main.cpp` → `desktops.refresh()`);
  `reads()` cuenta las lecturas para auditar que no hay sondeo.
- **Recibe cambios por señal**: suscribe `currentChanged` y `countChanged` en
  `/VirtualDesktopManager`. Un `currentChanged` de un id conocido mueve el
  estado sin consultar de nuevo (1 lectura total).
- **Cambia** con `Properties.Set("current", uuid)`; `next()`, `previous()`,
  `activate(n)` y `activateId(uuid)` comparten un único camino
  (`switchTo`), así que hay una sola escritura D-Bus por cambio.
- **Detecta desconexión**: `watchServiceOwner()` (señal `NameOwnerChanged` del
  bus) emite `availabilityChanged(false, motivo)`; `available` queda en false y
  `lastError` lleva el texto del bus.
- **Errores reales a QML**: se propaga el `errorName: errorMessage` de D-Bus
  (p. ej. `org.kde.KWin.Error`), nunca un mensaje inventado.
- **Sin consultas innecesarias**: no hay `QTimer` en el módulo; si el cambio
  pedido es al escritorio ya activo, no se toca el bus.
- **Sin movimiento optimista**: si KWin rechaza el cambio, el estado local no se
  mueve (el panel sigue mostrando el escritorio que el compositor confirma).
- **Timeout** de 800 ms por llamada: el shell no se cuelga si el compositor no
  responde.

Hallazgo que apareció al probar (y que quedó arreglado en el código de
producción, no en la prueba): en Qt 6, el array `a(iss)` que viene **anidado
dentro del `a{sv}`** de `GetAll` se entrega marcado como *read-only* y la API de
lectura manual (`beginArray()`/`beginStructure()`) no sirve — avisa
`write from a read-only object` o directamente segfaultea. La lectura correcta es
con un tipo registrado en QtDBus y `qdbus_cast` (`KWinDesktopData` /
`KWinDesktopDataList`, firma `(iss)`).

## 3. Interfaz

- **Top Bar** (`TopBar.qml`, `WorkspaceIndicator`): un punto por escritorio real
  (`model: VirtualDesktops.count`), el activo se agranda y toma el acento
  (`VirtualDesktops.current === index + 1`), resumen `"2 / 4"` desde
  `VirtualDesktops.summary()`, y cuando no hay compositor muestra `sin KWin` en
  color de error con el motivo en el tooltip. Rueda del ratón = anterior/siguiente;
  clic = selector. Nada de texto fijo: el `"Escritorio 1"` anterior desapareció.
- **Selector** (`DesktopSwitcher.qml`, superficie `overlay` del propio shell):
  grilla de escritorios con nombre, número, marca de activo; clic selecciona
  (`VirtualDesktops.activate(index + 1)`), flechas y `Esc`. Es una superficie
  layer-shell más del shell — no crea ventanas ni estados ficticios.

## 4. Pruebas

| Prueba | Comando | Resultado |
|---|---|---|
| Política sin D-Bus | `.jarvis/scripts/p5-verify.sh tests` → `test-virtualdesktops` | `EXIT=0`, `PASS: 0 fallo(s)` |
| Backend contra un KWin simulado en un bus privado | idem → `test-virtualdesktops-dbus` | `EXIT=0`, `PASS: 0 fallo(s)` (28 comprobaciones) |
| Lanzador (no regresión) | idem → `test-applauncher` | `EXIT=0`, `RESULTADO: OK (0 fallo(s))` |
| Contrato P5 (QML + C++ + evidencia) | `python3 -m unittest tests.unit.test_virtual_desktops` | `Ran 22 tests ... OK` |
| Build del shell + smoke | `bash .jarvis/scripts/orion-shell-build.sh` | `BUILD_EXIT=0`, `SMOKE=PASS (vivo y con superficies)` |
| **Visual real** con el binario de producción y KWin con la firma medida | `bash .jarvis/scripts/p5-visual-fake.sh` | `RESULT=DONE`, `GetAll=1 Set=1 signal_currentChanged=2 intentos_setCurrent=0`, `sondeo (GetAll > 3): NO` |

La corrida visual (`p5-visual-fake.sh`) levanta un bus privado, publica
`org.kde.KWin` con la firma exacta medida (`count` u, `current` s rw, `desktops`
a(iss), `navigationWrappingAround` b, señales, **sin `setCurrent`**) y ejecuta el
`orion-shell` real en modo captura. Deja tres hechos en
`docs/evidence/desktop-mvp/p5-escritorios/fake-kwin/fake-kwin.log`:

1. `GetAll` **una sola vez** al arrancar (no hay sondeo).
2. El simulado emite `currentChanged` y la barra se vuelve a pintar sin volver a
   consultar (`05-bar-escritorios.png` ≠ `01-...-top-bar.png`).
3. `next()` del shell produce
   `Set(org.kde.KWin.VirtualDesktopManager, current, <uuid del 3.>)` y el estado
   queda en `3 / 4` (`diag`: `captura: escritorio siguiente ok=1 estado=3 / 4`).

El selector abierto está en `05-selector-escritorios.png` y la barra con el
escritorio siguiente en `06-bar-tras-siguiente.png`. Además el disparador es
real, no un truco de la prueba: `orion-shell --toggle-desktops` habla con
`ShellBridge` (`QLocalSocket`) y es el mismo camino que el clic en la Top Bar.

El backend simulado publica exactamente la firma medida (`count` u, `current`
uuid, `desktops` a(iss), `navigationWrappingAround` b) y **rechaza**
`setCurrent` como KWin real, de modo que la prueba falla si alguien reintroduce
la API supuesta.

`tests/unit/test_virtual_desktops.py` fija el contrato: no `setCurrent`, sí
`Properties.Set` sobre `current`; sin `createDesktop`/`removeDesktop`; señales
suscriptas y ningún `QTimer`; un rechazo no mueve el estado; la barra y el
selector no tienen texto fijo ni ventanas, y la evidencia in-guest sostiene la
versión de KWin.

## 5. Estado y deuda

- Responsable de los escritorios: **KWin** (sin cambios en su configuración).
- Verificado: compilación, contrato, comportamiento del backend contra un
  compositor simulado con la firma real, y la API in-guest.
- **Deuda declarada**: la corrida visual dentro del guest con el binario nuevo
  se intentó en esta pasada (`desktop-visible-run.sh`, 2026-12-01T19:38Z) y el
  guest volvió a fbcon antes de las capturas: los tres frames (`desk-1..3.ppm`)
  son consola (`FB_PALETA_VGA`), con `DESKTOP_PROVE=DONE desktop=FAIL
  session=DOWN` y sin una sola línea de parada de `orion-session` en el serial;
  el diagnóstico del propio shell, en ese mismo arranque
  (`/home/orion/.local/state/orion/shell-diag.log`), sí muestra las cinco
  superficies expuestas a 1024x768. Es el colapso de sesión ya conocido del
  laboratorio (VT/fbcon), no un fallo del módulo de escritorios.
  Se compensó con la corrida `p5-visual-fake.sh`: binario real, QtDBus real,
  compositor simulado con la firma medida y captura del selector.
  Queda pendiente: captura del framebuffer del guest con el compositor vivo.
  Para eso la sonda visual ya está inyectada en la imagen
  (`.jarvis/scripts/img-inject-p5-visual.sh` → `orion-p5-visual.service`,
  habilitado en `orion-graphical.target.wants`) y sólo falta una corrida en la
  que la sesión sobreviva a las capturas.
- Crear/quitar escritorios desde ORION: fuera de alcance (lo administra KWin).
