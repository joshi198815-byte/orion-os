import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Orion.Shell

// ORION OS — barra superior.
// Distribucion aprobada: espacios de trabajo al centro; estado del sistema y
// reloj a la derecha; boton simbolico del sistema a la izquierda.
// Los indicadores de red/Bluetooth/audio/bateria existen en el sistema pero el
// shell todavia NO los consulta: se muestran atenuados y el tooltip lo declara.

Rectangle {
    id: topBar

    signal launcherRequested()
    signal sessionRequested()
    signal railToggled()

    implicitHeight: Theme.topBarHeight
    color: Theme.panelBackground

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 1
        color: Theme.divider
    }

    Row {
        id: leftCluster
        anchors.left: parent.left
        anchors.leftMargin: Theme.spacingS
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.spacingXs

        IconButton {
            symbol: true
            tooltip: qsTr("Aplicaciones (Ctrl+K)")
            onActivated: topBar.launcherRequested()
        }

        IconButton {
            glyph: "\u2261"
            tooltip: qsTr("Navegacion contextual")
            onActivated: topBar.railToggled()
        }
    }

    WorkspaceIndicator {
        id: workspaces
        anchors.centerIn: parent
    }

    Row {
        id: rightCluster
        anchors.right: parent.right
        anchors.rightMargin: Theme.spacingS
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.spacingXs

        StatusPill { glyph: "\u25B2"; label: qsTr("Red") }
        StatusPill { glyph: "\u25C6"; label: qsTr("Bluetooth") }
        StatusPill { glyph: "\u25B6"; label: qsTr("Audio") }
        StatusPill { glyph: "\u25A0"; label: qsTr("Bateria") }

        Rectangle {
            width: clockLabel.implicitWidth + Theme.spacingM
            height: topBar.height
            color: "transparent"

            Text {
                id: clockLabel
                anchors.centerIn: parent
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeS
                text: Qt.formatDateTime(clockTick.now, "ddd d MMM  HH:mm")
            }

            QtObject {
                id: clockTick
                property var now: new Date()
            }

            Timer {
                interval: 10000
                running: true
                repeat: true
                onTriggered: clockTick.now = new Date()
            }
        }

        IconButton {
            glyph: "\u23FB"
            tooltip: qsTr("Sesion de ORION OS")
            onActivated: topBar.sessionRequested()
        }
    }

    // --- componentes locales ------------------------------------------------

    // Boton simbolico compacto. `symbol: true` muestra el simbolo del brand kit;
    // si el SVG no esta instalado cae a un glifo de texto.
    component IconButton: Rectangle {
        id: button
        property string glyph: ""
        property string tooltip: ""
        property bool symbol: false
        signal activated()

        width: 28
        height: topBar.height - Theme.spacingXs
        radius: Theme.cornerRadius
        color: hover.containsMouse ? Theme.hoverFill : "transparent"

        Image {
            id: symbolImage
            anchors.centerIn: parent
            width: 16
            height: 16
            source: Theme.symbol
            fillMode: Image.PreserveAspectFit
            visible: button.symbol && status === Image.Ready
        }

        Text {
            anchors.centerIn: parent
            visible: !symbolImage.visible
            text: button.glyph !== "" ? button.glyph : "\u25CF"
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeM
        }

        MouseArea {
            id: hover
            anchors.fill: parent
            hoverEnabled: true
            onClicked: button.activated()
        }

        ToolTip.visible: hover.containsMouse && button.tooltip !== ""
        ToolTip.text: button.tooltip
        ToolTip.delay: 600
    }

    component StatusPill: Item {
        id: pill
        property string glyph
        property string label

        width: 22
        height: topBar.height

        Text {
            anchors.centerIn: parent
            text: pill.glyph
            color: Theme.muted
            opacity: 0.55
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        MouseArea {
            id: pillHover
            anchors.fill: parent
            hoverEnabled: true
        }

        // Fase 4: indicador sin servicio conectado. No se muestra un estado
        // falso: el tooltip dice exactamente que no esta implementado.
        ToolTip.visible: pillHover.containsMouse
        ToolTip.text: qsTr("%1 — indicador no conectado en Fase 4").arg(pill.label)
        ToolTip.delay: 500
    }

    // Espacios de trabajo: KWin es el duenio de los escritorios virtuales.
    // El shell solo indica cuantos hay para no duplicar la gestion.
    component WorkspaceIndicator: Rectangle {
        width: indicatorLabel.implicitWidth + Theme.spacingL
        height: topBar.height - Theme.spacingM
        radius: Theme.cornerRadius
        color: Theme.hoverFill

        Text {
            id: indicatorLabel
            anchors.centerIn: parent
            text: qsTr("Escritorio 1")
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        MouseArea {
            id: indicatorHover
            anchors.fill: parent
            hoverEnabled: true
        }

        ToolTip.visible: indicatorHover.containsMouse
        ToolTip.text: qsTr("Los espacios de trabajo los gestiona KWin; el shell no los duplica")
        ToolTip.delay: 500
    }
}
