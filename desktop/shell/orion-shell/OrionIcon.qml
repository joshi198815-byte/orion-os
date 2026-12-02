import QtQuick
import Orion.Shell

// ORION OS — icono del sistema de diseño.
//
// Prefiere una imagen real (icono del .desktop) y, si no existe, cae al glifo
// semantico de Theme.glyph. Asi nunca se dibuja un hueco: o hay icono de la
// aplicacion o hay el simbolo del sistema de diseno.
Item {
    id: icon

    property string source: ""
    property string glyph: ""
    property int size: Theme.iconSize
    property color color: Theme.text

    implicitWidth: size
    implicitHeight: size

    Image {
        id: image
        anchors.fill: parent
        source: icon.source
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        smooth: true
        visible: icon.source !== "" && status === Image.Ready
    }

    Text {
        anchors.centerIn: parent
        visible: !image.visible
        text: icon.glyph
        color: icon.color
        font.family: Theme.fontFamily
        font.pixelSize: Math.max(9, Math.round(icon.size * 0.86))
    }
}
