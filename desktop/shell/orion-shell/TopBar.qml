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
    signal desktopSwitcherRequested()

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

    Row {
        id: centerCluster
        anchors.centerIn: parent
        spacing: Theme.spacingS

        WorkspaceIndicator {
            id: workspaces
            anchors.verticalCenter: parent.verticalCenter
        }

        Taskbar {
            id: taskbar
            anchors.verticalCenter: parent.verticalCenter
        }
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
                // Formato 24 h / 12 h: preferencia real del shell
                // (`Settings.time24h`, persistida en settings.json).
                text: {
                    const fmt = Settings.time24h ? "HH:mm" : "h:mm AP";
                    return topBar.compact
                        ? Qt.formatDateTime(clockTick.now, fmt)
                        : Qt.formatDateTime(clockTick.now, "ddd d MMM  " + fmt);
                }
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

    // Espacio de trabajo. KWin es el duenio de los escritorios virtuales: la
    // barra muestra el que KWin tiene activo (VirtualDesktops lee
    // org.kde.KWin.VirtualDesktopManager) y un punto por escritorio publicado.
    // Si el compositor no responde, el texto lo dice con el error real y no se
    // dibuja ningun escritorio inventado.
    component WorkspaceIndicator: Rectangle {
        id: indicator
        width: indicatorRow.implicitWidth + Theme.spacingM * 2
        height: topBar.height - Theme.spacingM
        radius: Theme.cornerRadius
        color: indicatorHover.containsMouse ? Theme.hoverFill : "transparent"

        Row {
            id: indicatorRow
            anchors.centerIn: parent
            spacing: Theme.spacingS

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: Theme.glyph.workspace
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            // Un punto por escritorio; el activo va en acento.
            Row {
                id: dotsRow
                anchors.verticalCenter: parent.verticalCenter
                visible: VirtualDesktops.available
                spacing: Theme.spacingXs

                Repeater {
                    model: VirtualDesktops.count

                    Rectangle {
                        required property int index
                        width: VirtualDesktops.current === index + 1
                               ? Theme.scale(14) : Theme.scale(6)
                        height: Theme.scale(6)
                        radius: height / 2
                        color: VirtualDesktops.current === index + 1
                               ? Theme.accent : Theme.muted
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }

            Text {
                id: indicatorLabel
                anchors.verticalCenter: parent.verticalCenter
                text: VirtualDesktops.available
                      ? VirtualDesktops.summary()
                      : qsTr("sin KWin")
                color: VirtualDesktops.available ? Theme.text : Theme.danger
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
        }

        MouseArea {
            id: indicatorHover
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: topBar.desktopSwitcherRequested()
            onWheel: (wheel) => {
                // Rueda sobre el indicador: anterior/siguiente, como el propio
                // KWin. El ShellBridge de KWin no se duplica: el cambio lo
                // ejecuta el compositor por D-Bus.
                if (wheel.angleDelta.y > 0)
                    VirtualDesktops.previous();
                else if (wheel.angleDelta.y < 0)
                    VirtualDesktops.next();
            }
        }

        ToolTip.visible: indicatorHover.containsMouse
        ToolTip.text: VirtualDesktops.available
                     ? qsTr("%1 escritorio(s) · activo %2 de %3 · rueda para cambiar")
                           .arg(VirtualDesktops.count)
                           .arg(VirtualDesktops.current)
                           .arg(VirtualDesktops.count)
                     : VirtualDesktops.lastError
        ToolTip.delay: 500
    }
}
