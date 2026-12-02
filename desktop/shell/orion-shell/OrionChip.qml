import QtQuick
import Orion.Shell

// ORION OS — chip seleccionable (categorias del menu ORION, filtros).
// Pill de una linea: seleccionado lleva borde azul y fondo activo; si no,
// queda transparente y solo se marca al pasar el puntero.
Rectangle {
    id: chip

    property string text: ""
    property bool selected: false

    signal clicked()

    implicitWidth: label.implicitWidth + Theme.spacingL
    implicitHeight: Math.max(Theme.scale(20), Theme.fontSizeXs + Theme.spacingM)
    radius: height / 2
    color: chip.selected ? Theme.activeFill
                         : (hover.containsMouse ? Theme.hoverFill : "transparent")
    border.width: chip.selected ? 1 : 0
    border.color: Theme.electricBlue

    Text {
        id: label
        anchors.centerIn: parent
        text: chip.text
        color: chip.selected ? Theme.text : Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
    }

    MouseArea {
        id: hover
        anchors.fill: parent
        hoverEnabled: true
        onClicked: chip.clicked()
    }
}
