import QtQuick
import Orion.Shell

// ORION OS — boton de accion de una notificacion.
//
// Lo usan el toast y el centro de notificaciones para las acciones que declara
// cada Notify (despues de descartar "default", que es la accion implicita del
// clic sobre el cuerpo). Unico estilo de boton de texto del sistema: no repite
// colores ni radios en cada panel.
Rectangle {
    id: button

    property string label: ""
    property bool emphasized: false

    signal activated()

    implicitWidth: Math.max(Theme.scale(56), labelText.implicitWidth + Theme.spacingM * 2)
    implicitHeight: Math.max(Theme.scale(24), Theme.fontSizeXs + Theme.spacingM)
    radius: Theme.cornerRadius
    color: hover.containsMouse ? Theme.hoverFill
                               : (button.emphasized ? Theme.activeFill : "transparent")
    border.width: 1
    border.color: button.emphasized ? Theme.accent : Theme.divider

    Text {
        id: labelText
        anchors.centerIn: parent
        text: button.label
        color: button.emphasized ? Theme.iceCyan : Theme.text
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
        elide: Text.ElideRight
        width: Math.min(implicitWidth, button.width - Theme.spacingS)
        horizontalAlignment: Text.AlignHCenter
    }

    MouseArea {
        id: hover
        anchors.fill: parent
        hoverEnabled: true
        onClicked: button.activated()
    }
}
