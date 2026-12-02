import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Orion.Shell

// ORION OS — barra superior.
//
// Distribucion: simbolo y navegacion a la izquierda; espacio de trabajo al
// centro; estado real del sistema, notificaciones, reloj y sesion a la derecha.
//
// Sistema de diseno: la barra NO dibuja botones ni indicadores propios. Usa
// OrionIconButton / OrionStatusPill y los glifos semanticos de Theme.glyph, de
// modo que un cambio de identidad se hace en un solo lugar.
//
// Adaptabilidad: en salidas angostas se recortan los elementos secundarios
// (bateria, fecha del reloj) en vez de comprimir todo hasta lo ilegible.
Rectangle {
    id: topBar

    signal launcherRequested()
    signal sessionRequested()
    signal railToggled()
    signal quickSettingsRequested()
    signal notificationsRequested()

    implicitHeight: Theme.topBarHeight
    color: Theme.panelBackground

    // Umbral de "barra angosta": por debajo se ocultan los indicadores
    // secundarios. Sale del ancho real del output, no de una resolucion fija.
    readonly property bool compact: Theme.outputWidth < 900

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

        OrionIconButton {
            iconSource: Theme.symbol
            glyph: Theme.glyph.orion
            tooltip: qsTr("Menú ORION (Meta)")
            onActivated: topBar.launcherRequested()
        }

        OrionIconButton {
            glyph: Theme.glyph.menu
            tooltip: qsTr("Navegación contextual")
            visible: !topBar.compact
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

        // Red: ruta por defecto real (/proc/net/route).
        OrionStatusPill {
            glyph: Theme.glyph.network
            active: SystemStatus.networkOnline
            tooltip: SystemStatus.networkSummary()
        }

        // Audio: solo si hay wpctl o pactl.
        OrionStatusPill {
            glyph: SystemStatus.muted ? Theme.glyph.muted : Theme.glyph.audio
            active: SystemStatus.audioAvailable && !SystemStatus.muted
            tooltip: SystemStatus.audioSummary()
            onClicked: topBar.quickSettingsRequested()
        }

        // Bateria: solo si existe /sys/class/power_supply/BAT*.
        OrionStatusPill {
            visible: SystemStatus.batteryPresent
            glyph: SystemStatus.batteryCharging ? Theme.glyph.charging : Theme.glyph.battery
            active: SystemStatus.batteryCharging || SystemStatus.batteryPercent > 20
            tooltip: SystemStatus.batterySummary()
        }

        // Campana con el contador real del servidor de notificaciones.
        OrionIconButton {
            glyph: Theme.glyph.bell
            badge: Notifications.count
            badgeWarning: !Notifications.available
            tooltip: Notifications.available
                     ? qsTr("%1 notificación(es) · Meta+N").arg(Notifications.count)
                     : qsTr("Servicio de notificaciones no registrado: %1")
                           .arg(Notifications.lastError)
            onActivated: topBar.notificationsRequested()
        }

        OrionIconButton {
            glyph: Theme.glyph.power
            tooltip: qsTr("Sesión de ORION OS")
            onActivated: topBar.sessionRequested()
        }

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
                text: topBar.compact
                      ? Qt.formatDateTime(clockTick.now, "HH:mm")
                      : Qt.formatDateTime(clockTick.now, "ddd d MMM  HH:mm")
            }

            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                onClicked: topBar.quickSettingsRequested()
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

        OrionIconButton {
            glyph: Theme.glyph.brightness
            tooltip: SystemStatus.brightnessSummary()
            onActivated: topBar.quickSettingsRequested()
        }
    }

    // --- componentes locales ------------------------------------------------

    // Espacio de trabajo. KWin es el duenio de los escritorios virtuales: el
    // shell solo indica cual se esta viendo cuando puede leerlo del compositor
    // (ver el estado en docs/roadmap/DESKTOP-MVP-STATUS.md). No inventa un
    // numero ni dibuja escritorios que no existen.
    component WorkspaceIndicator: Rectangle {
        width: indicatorLabel.implicitWidth + Theme.spacingL
        height: topBar.height - Theme.spacingM
        radius: Theme.cornerRadius
        color: Theme.hoverFill

        Text {
            id: indicatorLabel
            anchors.centerIn: parent
            text: Theme.glyph.workspace + "  " + qsTr("Escritorio 1")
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
        ToolTip.text: qsTr("Los escritorios virtuales los gestiona KWin; el shell no los duplica")
        ToolTip.delay: 500
    }
}
