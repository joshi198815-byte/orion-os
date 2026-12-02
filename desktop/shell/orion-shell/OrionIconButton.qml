import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — boton de icono (barra superior, dock, cabeceras de panel).
//
// Un solo tipo para todos los botones-icono del escritorio. Reemplaza las
// copias locales `IconButton` de TopBar.qml y `DockButton` de Dock.qml.
Rectangle {
    id: button

    property string glyph: ""
    property string iconSource: ""
    property string tooltip: ""
    property bool active: false
    property int badge: 0
    property bool badgeWarning: false
    // Ancho del area clicable. Por defecto, el minimo comodo del sistema.
    property int buttonSize: Math.max(Theme.scale(28), Theme.iconSize + Theme.spacingM)

    signal activated()
    signal secondaryActivated()

    implicitWidth: buttonSize
    implicitHeight: Math.max(Theme.scale(24), Theme.iconSize + Theme.spacingXs)
    radius: Theme.cornerRadius
    color: hover.containsMouse ? Theme.hoverFill
                               : (button.active ? Theme.activeFill : "transparent")

    OrionIcon {
        anchors.centerIn: parent
        size: Math.min(Theme.iconSize, Math.round(button.height * 0.7))
        glyph: button.glyph
        source: button.iconSource
        color: button.active ? Theme.iceCyan : Theme.text
    }

    // Punto de "en ejecucion / fijado": 3 px bajo el icono, sin texto.
    Rectangle {
        visible: button.active && !button.badge
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Theme.spacingXs / 2
        width: Math.max(3, Theme.scale(4))
        height: width
        radius: width / 2
        color: Theme.electricBlue
    }

    Rectangle {
        id: badgeBox
        visible: button.badge > 0 || button.badgeWarning
        anchors.right: parent.right
        anchors.top: parent.top
        width: Math.max(Theme.scale(14), badgeLabel.implicitWidth + 4)
        height: Math.max(Theme.scale(14), badgeLabel.implicitHeight + 2)
        radius: height / 2
        color: button.badgeWarning ? Theme.danger : Theme.electricBlue

        Text {
            id: badgeLabel
            anchors.centerIn: parent
            text: button.badge > 0 ? (button.badge > 9 ? "9+" : button.badge) : "!"
            color: Theme.midnight
            font.family: Theme.fontFamily
            font.pixelSize: Math.max(8, Theme.fontSizeXs - 2)
            font.bold: true
        }
    }

    MouseArea {
        id: hover
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: (mouse) => {
            if (mouse.button === Qt.RightButton)
                button.secondaryActivated();
            else
                button.activated();
        }
    }

    ToolTip.visible: hover.containsMouse && button.tooltip !== ""
    ToolTip.text: button.tooltip
    ToolTip.delay: 600
}
