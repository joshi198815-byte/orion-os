# ORION OS — Desktop Visual Specification 1.0

## Dirección aprobada
Escritorio minimalista, espacial y funcional. La interfaz prioriza el espacio libre y la jerarquía visual, no la decoración.

## Decisiones de diseño
1. Se elimina el logotipo grande del fondo de pantalla.
2. Se elimina el wordmark fijo de la esquina superior izquierda. El acceso al sistema es un pequeño botón simbólico, discreto.
3. Se elimina la columna permanente de accesos directos a carpetas y medios. Se conserva una barra contextual mínima para espacios, archivos y actividad; deberá poder ocultarse.
4. ORIÓN no mantiene un panel abierto permanentemente. Se representa como un punto de invocación; al activarlo aparece una interfaz contextual.
5. La barra superior contiene espacios de trabajo y estado del sistema (red, Bluetooth, audio, batería, hora y fecha).
6. El dock inferior es flotante, centrado, compacto y configurable; se oculta automáticamente cuando una ventana lo necesita.
7. El centro de aplicaciones es un panel de búsqueda y favoritos, no un clon del menú Inicio de Windows.
8. No se colocan widgets, accesos ni información redundante en el escritorio por defecto.

## Distribución
- Barra superior: espacios de trabajo en el centro; indicadores y reloj a la derecha.
- Navegación contextual: lateral discreto, opcional y contraíble.
- Área principal: limpia, sin iconos sueltos por defecto.
- ORIÓN: punto de invocación contextual, lado derecho.
- Búsqueda: acceso rápido en esquina inferior izquierda y atajo Ctrl/Meta+K.
- Dock: centro inferior.

## Paleta
- Midnight: #050A18
- Deep Space: #07142E
- Glass: rgba(8,16,35,.68)
- Electric Blue: #39A9FF
- Ice Cyan: #79E5FF
- Orion Violet: #8D73FF
- Text: #EDF3FF
- Muted: #91A3C4

## Comportamiento esperado
- Dock: auto-hide configurable; aparece al acercar el puntero al borde inferior.
- Barra lateral: ocultable y contextual; no fija iconos de papelera o carpetas.
- Launcher: invocable por botón o Ctrl/Meta+K; se cierra con Escape.
- ORIÓN: al invocarse abre un panel pequeño de voz/texto; no ocupa pantalla sin solicitud.
- Ventanas: esquinas moderadas, sombras discretas, títulos compactos y snap layouts propios.
- Modo accesible: reducir transparencia, animación y efectos; aumentar contraste.

## Alcance de este entregable
Incluye una maqueta HTML/CSS interactiva de presentación, una base SVG de wallpaper y esta especificación visual. No es todavía un escritorio Linux funcional ni implementa servicios del sistema, ventanas reales, red, batería o asistente conectado.
