pragma Singleton
import QtQuick
import Orion.Assets

// ORION OS — tokens visuales oficiales.
// Fuente: ORION_OS_Brand_Kit/04_Guia/GUIA_IDENTIDAD_ORION_OS.md y
//         ORION_OS_Desktop_Visual_Final/ESPECIFICACION_VISUAL.md
// No cambiar los valores sin crear una variante documentada (regla 3 del kit).
//
// Resolucion (P1): los tamaños base estan especificados para 1280x800. Main.qml
// llama a applyOutput() con el tamaño real del output y todos los tokens de
// geometria se derivan de `uiScale`, de modo que la barra y el dock mantienen
// proporciones en 640x480, 1024x768, 1280x800, 1920x1080 y 2560x1440. Ningun
// componente debe fijar pixeles absolutos: usa Theme.scale() o los tokens.
QtObject {
    // --- Salida real (la fija Main.qml; nunca 0) -----------------------------
    property int outputWidth: 1280
    property int outputHeight: 800

    // Escala acotada: por debajo de 0.75 los textos de 10 px dejan de ser
    // legibles y por encima de 1.6 el dock se come el escritorio.
    readonly property real uiScale: Math.max(0.75, Math.min(1.6,
        Math.min(outputWidth / 1280.0, outputHeight / 800.0)))

    function scale(px) {
        return Math.round(px * uiScale);
    }

    function applyOutput(width, height) {
        if (width > 0 && width !== outputWidth)
            outputWidth = width;
        if (height > 0 && height !== outputHeight)
            outputHeight = height;
    }

    // Paleta del escritorio (Desktop Visual Final 1.0).
    readonly property color midnight: "#050A18"
    readonly property color deepSpace: "#07142E"
    readonly property color glass: Qt.rgba(8 / 255, 16 / 255, 35 / 255, 0.68)
    readonly property color electricBlue: "#39A9FF"
    readonly property color iceCyan: "#79E5FF"
    readonly property color orionViolet: "#8D73FF"
    readonly property color text: "#EDF3FF"
    readonly property color muted: "#91A3C4"
    readonly property color danger: "#FF8080"

    // Paleta de marca (Brand Kit 1.0) para acentos sobre fondo opaco.
    readonly property color brandMidnightNavy: "#050A1B"
    readonly property color brandDeepNavy: "#0A1230"
    readonly property color brandElectricBlue: "#16A8FF"

    // Acento semantico: ningun panel debe nombrar un color de marca. El acento
    // es el azul electrico y su version tenue es el relleno activo.
    readonly property color accent: electricBlue
    readonly property color accentSoft: Qt.rgba(57 / 255, 169 / 255, 255 / 255, 0.26)

    // Superficies.
    readonly property color panelBackground: Qt.rgba(8 / 255, 16 / 255, 35 / 255, 0.82)
    readonly property color overlayScrim: Qt.rgba(5 / 255, 10 / 255, 24 / 255, 0.45)
    readonly property color hoverFill: Qt.rgba(57 / 255, 169 / 255, 255 / 255, 0.16)
    readonly property color activeFill: Qt.rgba(57 / 255, 169 / 255, 255 / 255, 0.26)
    readonly property color divider: Qt.rgba(233 / 255, 241 / 255, 255 / 255, 0.14)

    // Geometria (derivada de uiScale; topes para que no se degrade).
    readonly property int spacingXs: Math.max(3, scale(4))
    readonly property int spacingS: Math.max(5, scale(8))
    readonly property int spacingM: Math.max(8, scale(12))
    readonly property int spacingL: Math.max(12, scale(20))
    readonly property int spacingXl: Math.max(16, scale(28))
    readonly property int topBarHeight: Math.max(28, scale(34))
    readonly property int dockHeight: Math.max(44, scale(56))
    readonly property int cornerRadius: Math.max(6, scale(10))
    readonly property int panelRadius: Math.max(9, scale(14))
    readonly property int iconSize: Math.max(14, scale(18))
    readonly property int dockItemSize: Math.max(30, scale(42))
    readonly property int dockMaxItems: outputWidth >= 1800 ? 10 : (outputWidth >= 1280 ? 8 : 6)
    // Medidas semanticas de los componentes compartidos. Ningun panel debe
    // inventar alturas de fila: usa estas.
    readonly property int rowHeight: Math.max(28, scale(34))
    readonly property int titleSize: Math.max(12, scale(14))

    // Elevacion (T2.2). Medible: `python tools/graphical/widget-diff.py --crop`
    // reporta la intensidad de sombra en niveles 0-255 y el radio de esquina.
    // Si un panel inventa su propio blur, el recorte deja de coincidir con estos
    // valores; el test de design system ata los dos lados.
    readonly property int shadowBlurSmall: Math.max(10, scale(16))
    readonly property int shadowBlurLarge: Math.max(18, scale(28))
    readonly property real shadowOpacitySmall: 0.28
    readonly property real shadowOpacityLarge: 0.42
    readonly property int shadowOffsetY: Math.max(2, scale(4))
    readonly property int surfaceBorderWidth: 1

    // Paneles flotantes: nunca mas anchos que el output menos margenes.
    readonly property int launcherWidth: Math.min(scale(560), Math.max(320, outputWidth - spacingL * 2))
    readonly property int launcherMaxHeight: Math.min(scale(460), Math.max(220, Math.round(outputHeight * 0.66)))
    readonly property int sidePanelWidth: Math.min(scale(360), Math.max(260, outputWidth - spacingL * 2))
    // Alto maximo del panel lateral: el espacio REAL entre barra superior y dock,
    // con holgura. Antes era `outputHeight * 0.72`, un numero arbitrario que en
    // 1920x1080 cortaba la seccion Escritorio (los deslizadores del dock quedaban
    // fuera del marco) teniendo pantalla de sobra.
    readonly property int sidePanelMaxHeight: Math.max(scale(240),
        outputHeight - topBarHeight - dockHeight - spacingL * 4)

    // Tipografia (pila sans-serif del sistema, como indica el brand kit).
    readonly property string fontFamily: "Inter, Noto Sans, DejaVu Sans, sans-serif"
    readonly property int fontSizeXs: Math.max(10, scale(10))
    readonly property int fontSizeS: Math.max(11, scale(12))
    readonly property int fontSizeM: Math.max(12, scale(13))
    readonly property int fontSizeL: Math.max(15, scale(18))
    readonly property int fontSizeXl: Math.max(28, scale(44))

    // Movimiento: moderado, sin decoracion que cueste rendimiento.
    readonly property int animationFast: 120
    readonly property int animationBase: 180

    // Iconografia oficial: un solo nombrado semantico para todo el escritorio.
    // Son glifos de la pila sans del sistema (DejaVu/Noto los cubren), asi el
    // shell no depende de una fuente de iconos instalada. Ningun panel debe
    // escribir un glifo suelto: usa Theme.glyph.<nombre>.
    readonly property QtObject glyph: QtObject {
        readonly property string apps: "\u25A6"
        readonly property string menu: "\u2261"
        readonly property string search: "\u2315"
        readonly property string network: "\u25B2"
        readonly property string audio: "\u25B6"
        readonly property string muted: "\u2715"
        readonly property string battery: "\u25A0"
        readonly property string charging: "\u26A1"
        readonly property string bell: "\u25CF"
        readonly property string power: "\u23FB"
        readonly property string orion: "\u2726"
        readonly property string favorite: "\u2605"
        readonly property string favoriteOff: "\u2606"
        readonly property string close: "\u2715"
        readonly property string chevron: "\u203A"
        readonly property string chevronRight: "\u203A"
        readonly property string chevronLeft: "\u2039"
        readonly property string check: "\u2713"
        readonly property string brightness: "\u25D1"
        readonly property string workspace: "\u25A3"
    }

    // Recursos de marca: la raiz la resuelve AssetPaths (src/assetpaths.cpp)
    // por orden ORION_ASSET_ROOT -> /usr/share/orion/assets -> monorepo. Antes
    // estaba fija en /usr/share/orion/assets y fuera de la imagen el shell
    // mostraba el escritorio sin fondo ni logo.
    readonly property string assetRoot: AssetPaths.root.toString()
    readonly property string wallpaper: AssetPaths.wallpaper.toString()
    readonly property string wallpaperFallback: AssetPaths.wallpaper.toString()
    readonly property string symbol: AssetPaths.symbol.toString()
    readonly property string appIcon: AssetPaths.appIcon.toString()
}
