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

    width: 240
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
        signal activated()

        width: column.width
        height: 32
        radius: Theme.cornerRadius
        color: actionHover.containsMouse ? Theme.hoverFill : "transparent"

        Text {
            anchors.left: parent.left
            anchors.leftMargin: Theme.spacingS
            anchors.verticalCenter: parent.verticalCenter
            text: action.label
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
        }

        MouseArea {
            id: actionHover
            anchors.fill: parent
            hoverEnabled: true
            onClicked: action.activated()
        }
    }
}
