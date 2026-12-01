import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — dock inferior flotante, centrado y compacto.
// Auto-ocultado: se muestra al acercar el puntero al borde inferior y se oculta
// cuando el puntero sale (comportamiento aprobado en la spec visual §7).
// Solo lista aplicaciones reales cargadas de los .desktop del sistema.
Rectangle {
    id: dock

    signal launcherRequested()
    signal orionRequested()

    readonly property int maxItems: 6
    property bool revealed: false

    width: Math.min(contentRow.width + Theme.spacingM * 2, parent ? parent.width - Theme.spacingL * 2 : 600)
    height: Theme.dockHeight
    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: 1
    border.color: Theme.divider
    opacity: revealed ? 1.0 : 0.0
    visible: opacity > 0.01

    // El desplazamiento del auto-ocultado va por transform, no por `y`:
    // `y: revealed ? y : y + Theme.spacingL` es una referencia a si mismo y Qt
    // lo reporta como "Binding loop detected for property y" (kwin.log de
    // docs/evidence/phase4-virgl/VIRGL-20261201T045845Z). Asi el dock conserva
    // el `y` que le fija el contenedor y solo se traslada al ocultarse.
    transform: Translate {
        y: dock.revealed ? 0 : Theme.spacingL
        Behavior on y { NumberAnimation { duration: Theme.animationBase } }
    }

    Behavior on opacity { NumberAnimation { duration: Theme.animationBase } }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onEntered: dock.revealed = true
        onExited: dock.revealed = false
        acceptedButtons: Qt.NoButton
    }

    // Zona sensible en el borde inferior para revelar el dock con el puntero.
    MouseArea {
        id: revealZone
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        width: parent.width + Theme.spacingL * 4
        height: Theme.dockHeight + Theme.spacingL
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onEntered: dock.revealed = true
        onExited: dock.revealed = false
    }

    Row {
        id: contentRow
        anchors.centerIn: parent
        spacing: Theme.spacingXs

        DockButton {
            glyph: "\u25A6"
            label: qsTr("Aplicaciones")
            onActivated: dock.launcherRequested()
        }

        Rectangle {
            width: 1
            height: Theme.dockHeight - Theme.spacingM * 2
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        Repeater {
            model: AppLauncherModel
            delegate: DockButton {
                required property int index
                required property string name
                required property string icon
                visible: index < dock.maxItems
                glyph: ""
                label: name
                iconSource: icon !== "" && icon.charAt(0) === "/"
                            ? "file://" + icon : Theme.appIcon
                onActivated: AppLauncherModel.launch(index)
            }
        }

        Rectangle {
            width: 1
            height: Theme.dockHeight - Theme.spacingM * 2
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        DockButton {
            glyph: "\u2726"
            label: qsTr("ORIÓN (no conectado en Fase 4)")
            onActivated: dock.orionRequested()
        }
    }

    component DockButton: Rectangle {
        id: button
        property string glyph: ""
        property string label: ""
        property string iconSource: ""
        signal activated()

        width: 42
        height: 42
        anchors.verticalCenter: parent.verticalCenter
        radius: Theme.cornerRadius
        color: buttonHover.containsMouse ? Theme.hoverFill : "transparent"

        Image {
            id: icon
            anchors.centerIn: parent
            width: 24
            height: 24
            source: button.iconSource
            fillMode: Image.PreserveAspectFit
            visible: button.iconSource !== "" && status === Image.Ready
        }

        Text {
            anchors.centerIn: parent
            visible: !icon.visible
            text: button.glyph
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeL
        }

        MouseArea {
            id: buttonHover
            anchors.fill: parent
            hoverEnabled: true
            onClicked: button.activated()
        }

        ToolTip.visible: buttonHover.containsMouse && button.label !== ""
        ToolTip.text: button.label
        ToolTip.delay: 400
    }
}
