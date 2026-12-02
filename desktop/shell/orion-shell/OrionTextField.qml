import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — campo de texto del sistema de diseno.
// Fondo propio, borde de foco en azul electrico y padding derivado de tokens.
// Lo usan el menu ORION y la pantalla de bloqueo: un solo look de campo.
TextField {
    id: field

    property bool compact: false

    color: Theme.text
    placeholderTextColor: Theme.muted
    font.family: Theme.fontFamily
    font.pixelSize: compact ? Theme.fontSizeS : Theme.fontSizeM
    selectByMouse: true
    leftPadding: Theme.spacingM
    rightPadding: Theme.spacingM
    topPadding: 0
    bottomPadding: 0

    background: Rectangle {
        radius: Theme.cornerRadius
        color: Theme.deepSpace
        border.width: 1
        border.color: field.activeFocus ? Theme.electricBlue : Theme.divider
    }
}
