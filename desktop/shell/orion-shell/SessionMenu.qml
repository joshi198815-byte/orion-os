import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — menu de sesion.
// Cierra sesion / reinicia el shell / reinicia o apaga el sistema delegando en
// systemd. El shell nunca corre como root: si la operacion falla se muestra el
// error real devuelto por SessionManager.
OrionSurface {
    id: sessionMenu

    signal closeRequested()

    width: Math.min(Theme.scale(260), Theme.outputWidth - Theme.spacingL * 2)
    height: column.implicitHeight + Theme.spacingL * 2

    Column {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingXs

        Row {
            width: parent.width
            spacing: Theme.spacingS

            OrionIcon {
                anchors.verticalCenter: parent.verticalCenter
                size: Theme.iconSize
                glyph: Theme.glyph.orion
                color: Theme.iceCyan
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter

                Text {
                    text: qsTr("Sesión ORION OS")
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.titleSize
                    font.bold: true
                }
                Text {
                    text: qsTr("Versión %1").arg(OrionVersion)
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                }
            }
        }

        Item { width: 1; height: Theme.spacingS }

        // Bloqueo real: LockManager valida la contraseña con el helper PAM
        // setuid. Si no esta instalado, la accion queda deshabilitada con el
        // motivo real en `detail` (no se finge un bloqueo).
        OrionMenuRow {
            width: column.width
            label: LockManager.available ? qsTr("Bloquear pantalla") : qsTr("Bloquear pantalla")
            detail: LockManager.available ? "" : LockManager.status
            glyph: Theme.glyph.check
            enabledAction: LockManager.available
            onActivated: {
                LockManager.lock();
                sessionMenu.closeRequested();
            }
        }

        OrionMenuRow {
            width: column.width
            label: qsTr("Cerrar sesión")
            glyph: Theme.glyph.power
            onActivated: {
                SessionManager.logout();
                sessionMenu.closeRequested();
            }
        }

        OrionMenuRow {
            width: column.width
            label: qsTr("Reiniciar el shell")
            glyph: Theme.glyph.chevron
            onActivated: {
                SessionManager.restartShell();
                sessionMenu.closeRequested();
            }
        }

        OrionMenuRow {
            width: column.width
            label: qsTr("Reiniciar el sistema")
            glyph: Theme.glyph.chevron
            onActivated: {
                SessionManager.reboot();
                sessionMenu.closeRequested();
            }
        }

        OrionMenuRow {
            width: column.width
            label: qsTr("Apagar")
            glyph: Theme.glyph.power
            onActivated: {
                SessionManager.powerOff();
                sessionMenu.closeRequested();
            }
        }

        Text {
            width: parent.width
            visible: SessionManager.lastError !== ""
            text: SessionManager.lastError
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }
    }
}
