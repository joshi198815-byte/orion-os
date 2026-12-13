# Paridad visual contra la referencia del usuario (2026-12-13)

Referencia: `real arquitectura/Interfaz futurista de ORION OS en el espacio.png` (1672x941).
Frame actual: `docs/evidence/desktop-mvp/escritorio/in-guest/escritorio.png` (1280x800, 17:42Z).

Regla: cada componente se cierra con frame in-guest propio, no con "se ve parecido".
Un componente se da por bueno solo si el PNG publicado corresponde a la corrida de hoy.

## Delta medido (referencia vs frame actual)

| # | Componente | Referencia | Hoy | Archivo |
|---|---|---|---|---|
| V1 | Wallpaper | planeta al amanecer, logo ORION OS centrado, "Guided by Intelligence" | constelacion hexagonal + marca abajo a la izquierda | asset (AssetPaths.wallpaper) |
| V2 | Barra superior — marca | logo + "ORION OS" texto, izquierda | no existe | `TopBar.qml` |
| V3 | Barra superior — escritorios | 4 pills con icono+nombre (Escritorio, Trabajo, Entretenimiento, Estudio) + boton `+` | contador "1/4" y chips "Ventana" | `TopBar.qml`, `DesktopSwitcher.qml` |
| V4 | Barra superior — estado | wifi, bluetooth, volumen, bateria icono a icono; reloj 24h grande + fecha en 2a linea | iconos genericos + reloj una linea | `TopBar.qml`, `QuickSettings.qml` |
| V5 | Iconos de escritorio | columna izq: Mis Archivos, Imagenes, Videos, Musica, Descargas | no existen | nuevo `DesktopIcons.qml` |
| V6 | Dock | 7 slots + separador + papelera, punto indicador del activo, pill glass | 3 iconos, sin indicador | `Dock.qml` |
| V7 | Launcher | panel ~560px: saludo+avatar, buscador Ctrl+K, sidebar 8 categorias, "Aplicaciones Destacadas" 3x2, "Espacios de Trabajo" 3 tiles, footer Apagar/Reiniciar | existe `Launcher.qml` sin ese layout | `Launcher.qml` |
| V8 | Asistente ORION | panel flotante derecha: avatar, nombre, "Tu asistente inteligente", burbuja sugerencia, visualizador + mic | no existe | nuevo `AssistantPanel.qml` |

## Orden de ejecucion (barato -> caro, cada uno con su frame)

- **V1** — ubicar el wallpaper del kit (`ORION_OS_Desktop_Visual_Final_1.0.zip`) y publicarlo por
  `AssetPaths`. Sin QML nuevo. Verify: hash del asset + frame con `COMPUESTO=SI`.
- **V2+V4** — marca y estado en `TopBar.qml` sobre tokens de `Theme.qml`.
  Verify: `qmltestrunner tests/qml/tst_topbar.qml` + `test_topbar_*` en pytest.
- **V3** — pills de escritorio con nombre e icono, alimentadas por el modelo de escritorios.
- **V6** — `Dock.qml` a 7 slots con indicador activo.
- **V5** — `DesktopIcons.qml` + contrato de doble clic.
- **V7** — reorganizar `Launcher.qml` al layout de la referencia.
- **V8** — `AssistantPanel.qml` (depende de decision: ¿asistente real o solo UI?).

## Bloqueante real

V8 necesita backend de asistente. Si no hay, se entrega como UI declarada y sin promesa de respuesta.
V1 depende de que el kit traiga el arte con el logo centrado; si no lo trae, se compone en QML
(logo SVG del Brand Kit sobre el wallpaper), nunca se inventa un raster.

## Regla de honestidad

El frame actual prueba que el escritorio se pinta (FASE 0), **no** que se parezca a esta referencia.
Son dos criterios distintos y este documento mide el segundo.
