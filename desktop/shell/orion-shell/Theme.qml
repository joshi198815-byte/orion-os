pragma Singleton
import QtQuick

// ORION OS — tokens visuales oficiales.
// Fuente: ORION_OS_Brand_Kit/04_Guia/GUIA_IDENTIDAD_ORION_OS.md y
//         ORION_OS_Desktop_Visual_Final/ESPECIFICACION_VISUAL.md
// No cambiar los valores sin crear una variante documentada (regla 3 del kit).
QtObject {
    // Paleta del escritorio (Desktop Visual Final 1.0).
    readonly property color midnight: "#050A18"
    readonly property color deepSpace: "#07142E"
    readonly property color glass: Qt.rgba(8 / 255, 16 / 255, 35 / 255, 0.68)
    readonly property color electricBlue: "#39A9FF"
    readonly property color iceCyan: "#79E5FF"
    readonly property color orionViolet: "#8D73FF"
    readonly property color text: "#EDF3FF"
    readonly property color muted: "#91A3C4"

    // Paleta de marca (Brand Kit 1.0) para acentos sobre fondo opaco.
    readonly property color brandMidnightNavy: "#050A1B"
    readonly property color brandDeepNavy: "#0A1230"
    readonly property color brandElectricBlue: "#16A8FF"

    // Superficies.
    readonly property color panelBackground: Qt.rgba(8 / 255, 16 / 255, 35 / 255, 0.82)
    readonly property color overlayScrim: Qt.rgba(5 / 255, 10 / 255, 24 / 255, 0.45)
    readonly property color hoverFill: Qt.rgba(57 / 255, 169 / 255, 255 / 255, 0.16)
    readonly property color activeFill: Qt.rgba(57 / 255, 169 / 255, 255 / 255, 0.26)
    readonly property color divider: Qt.rgba(233 / 255, 241 / 255, 255 / 255, 0.14)

    // Geometría.
    readonly property int spacingXs: 4
    readonly property int spacingS: 8
    readonly property int spacingM: 12
    readonly property int spacingL: 20
    readonly property int topBarHeight: 34
    readonly property int dockHeight: 56
    readonly property int cornerRadius: 10
    readonly property int panelRadius: 14

    // Tipografía (pila sans-serif del sistema, como indica el brand kit).
    readonly property string fontFamily: "Inter, Noto Sans, DejaVu Sans, sans-serif"
    readonly property int fontSizeXs: 10
    readonly property int fontSizeS: 12
    readonly property int fontSizeM: 13
    readonly property int fontSizeL: 18

    // Movimiento: moderado, sin decoración que cueste rendimiento.
    readonly property int animationFast: 120
    readonly property int animationBase: 180

    // Recursos de marca instalados por tools/graphical/install-graphical.sh
    readonly property string assetRoot: "file:///usr/share/orion/assets"
    readonly property string wallpaper: assetRoot + "/wallpapers/ORION_OS_Wallpaper_Base.svg"
    readonly property string wallpaperFallback: assetRoot + "/wallpapers/ORION_OS_Wallpaper_Base.svg"
    readonly property string symbol: assetRoot + "/logos/ORION_Simbolo.svg"
    readonly property string appIcon: "file:///usr/share/icons/hicolor/64x64/apps/orion.png"
}
