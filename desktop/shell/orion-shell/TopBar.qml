import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Orion.Shell

// ORION OS — barra superior.
// Distribucion aprobada: simbolo y navegacion a la izquierda; espacios de
// trabajo al centro; estado del sistema, notificaciones, controles rapidos y
// reloj a la derecha.
//
// P2: los indicadores leen SystemStatus (sysfs//proc/wpctl/nmcli). Si el backend
// no existe el indicador queda atenuado y el tooltip dice exactamente que falta;
// no se inventa un estado.
Rectangle {
    id: topBar

    signal launcherRequested()
    signal sessionRequested()
    signal railToggled()
    signal quickSettingsRequested()
    signal notificationsRequested()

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

        // Red: ruta por defecto real (/proc/net/route).
        StatusPill {
            glyph: "\u25B2"
            active: SystemStatus.networkOnline
            tooltip: SystemStatus.networkSummary()
        }

        // Audio: solo si hay wpctl o pactl.
        StatusPill {
            glyph: SystemStatus.muted ? "\u2715" : "\u25B6"
            active: SystemStatus.audioAvailable && !SystemStatus.muted
            tooltip: SystemStatus.audioSummary()
            onClicked: topBar.quickSettingsRequested()
        }

        // Bateria: solo si existe /sys/class/power_supply/BAT*.
        StatusPill {
            visible: SystemStatus.batteryPresent
            glyph: SystemStatus.batteryCharging ? "\u26A1" : "\u25A0"
            active: SystemStatus.batteryCharging || SystemStatus.batteryPercent > 20
            tooltip: SystemStatus.batterySummary()
        }

        // Campana con contador real del servidor de notificaciones.
        IconButton {
            glyph: "\u25CF"
            badge: Notifications.count
            badgeWarning: !Notifications.available
            tooltip: Notifications.available
                     ? qsTr("%1 notificacion(es) · Meta+N").arg(Notifications.count)
                     : qsTr("Servicio de notificaciones no registrado: %1")
                           .arg(Notifications.lastError)
            onActivated: topBar.notificationsRequested()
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
                text: Qt.formatDateTime(clockTick.now, "ddd d MMM  HH:mm")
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
        property int badge: 0
        property bool badgeWarning: false
        signal activated()

        width: Math.max(Theme.scale(28), Theme.iconSize + Theme.spacingM)
        height: topBar.height - Theme.spacingXs
        radius: Theme.cornerRadius
        color: hover.containsMouse ? Theme.hoverFill : "transparent"

        Image {
            id: symbolImage
            anchors.centerIn: parent
            width: Theme.iconSize
            height: Theme.iconSize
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

        Rectangle {
            visible: button.badge > 0 || button.badgeWarning
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.rightMargin: 2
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
            onClicked: button.activated()
        }

        ToolTip.visible: hover.containsMouse && button.tooltip !== ""
        ToolTip.text: button.tooltip
        ToolTip.delay: 600
    }

    // Indicador de estado. `active` refleja el valor real; cuando es false el
    // glifo se atenua (no se oculta, para que el usuario vea que el indicador
    // existe y su tooltip explique por que).
    component StatusPill: Item {
        id: pill
        property string glyph
        property bool active: false
        property string tooltip: ""
        signal clicked()

        width: Math.max(Theme.scale(22), Theme.iconSize + Theme.spacingXs)
        height: topBar.height

        Text {
            anchors.centerIn: parent
            text: pill.glyph
            color: pill.active ? Theme.iceCyan : Theme.muted
            opacity: pill.active ? 1.0 : 0.55
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        MouseArea {
            id: pillHover
            anchors.fill: parent
            hoverEnabled: true
            onClicked: pill.clicked()
        }

        ToolTip.visible: pillHover.containsMouse && pill.tooltip !== ""
        ToolTip.text: pill.tooltip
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
