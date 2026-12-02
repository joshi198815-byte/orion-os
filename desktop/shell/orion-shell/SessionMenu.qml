import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — menu de sesion.
// Cierra sesion / reinicia el shell / reinicia o apaga el sistema delegando en
// systemd. El shell nunca corre como root: si la operacion falla se muestra el
// error real devuelto por SessionManager.

Rectangle {
    id: sessionMenu

    signal closeRequested()

    width: Math.min(Theme.scale(240), Theme.outputWidth - Theme.spacingL * 2)
    height: column.height + Theme.spacingL * 2
    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: 1
    border.color: Theme.divider

    Column {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingXs

        Text {
            text: qsTr("Sesion ORION OS")
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeM
            font.bold: true
        }

        Text {
            width: parent.width
            text: qsTr("Version %1").arg(OrionVersion)
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        Item { width: 1; height: Theme.spacingS }

        // Bloqueo real: LockManager valida la contraseña con el helper PAM
        // setuid. Si no esta instalado, la accion queda deshabilitada con el
        // motivo real en el subtitulo (no se finge un bloqueo).
        MenuAction {
            label: LockManager.available ? qsTr("Bloquear pantalla")
                                         : qsTr("Bloquear pantalla (no disponible)")
            enabledAction: LockManager.available
            detail: LockManager.available ? "" : LockManager.status
            onActivated: {
                LockManager.lock();
                sessionMenu.closeRequested();
            }
        }

        MenuAction {
            label: qsTr("Cerrar sesion")
            onActivated: {
                SessionManager.logout();
                sessionMenu.closeRequested();
            }
        }

        MenuAction {
            label: qsTr("Reiniciar el shell")
            onActivated: {
                SessionManager.restartShell();
                sessionMenu.closeRequested();
            }
        }

        MenuAction {
            label: qsTr("Reiniciar el sistema")
            onActivated: {
                SessionManager.reboot();
                sessionMenu.closeRequested();
            }
        }

        MenuAction {
            label: qsTr("Apagar")
            onActivated: {
                SessionManager.powerOff();
                sessionMenu.closeRequested();
            }
        }

        Text {
            width: parent.width
            visible: SessionManager.lastError !== ""
            text: SessionManager.lastError
            color: "#FF8080"
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }
    }

    component MenuAction: Rectangle {
        id: action
        property string label: ""
        property string detail: ""
        property bool enabledAction: true
        signal activated()

        width: column.width
        height: detail !== "" ? Theme.scale(46) : Theme.scale(32)
        radius: Theme.cornerRadius
        opacity: enabledAction ? 1.0 : 0.5
        color: actionHover.containsMouse && enabledAction ? Theme.hoverFill : "transparent"

        Text {
            anchors.left: parent.left
            anchors.leftMargin: Theme.spacingS
            anchors.top: action.detail !== "" ? parent.top : undefined
            anchors.topMargin: action.detail !== "" ? Theme.spacingXs : 0
            anchors.verticalCenter: action.detail === "" ? parent.verticalCenter : undefined
            text: action.label
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
        }

        Text {
            anchors.left: parent.left
            anchors.leftMargin: Theme.spacingS
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Theme.spacingXs
            visible: action.detail !== ""
            text: action.detail
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        MouseArea {
            id: actionHover
            anchors.fill: parent
            hoverEnabled: true
            onClicked: {
                if (action.enabledAction)
                    action.activated();
            }
        }
    }
}
