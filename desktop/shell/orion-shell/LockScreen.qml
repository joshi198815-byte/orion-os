import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Orion.Shell

// ORION OS — pantalla de bloqueo.
// Cubre el output completo. El desbloqueo lo decide LockManager, que valida la
// contraseña con el helper PAM setuid (/usr/bin/orion-lock). Sin ese helper la
// pantalla NO se puede desbloquear: se muestra el motivo y las alternativas
// reales (cerrar sesion), nunca un boton que "desbloquea" sin autenticar.
Rectangle {
    id: lockScreen

    property bool unlocking: false
    signal logoutRequested()

    color: Qt.rgba(5 / 255, 10 / 255, 24 / 255, 0.97)

    Image {
        anchors.fill: parent
        source: Theme.wallpaper
        fillMode: Image.PreserveAspectCrop
        opacity: 0.18
        asynchronous: true
    }

    Column {
        anchors.centerIn: parent
        width: Math.min(Theme.scale(420), parent.width - Theme.spacingL * 4)
        spacing: Theme.spacingM

        OrionIcon {
            anchors.horizontalCenter: parent.horizontalCenter
            size: Theme.scale(40)
            glyph: Theme.glyph.orion
            color: Theme.iceCyan
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.formatDateTime(clock.now, "HH:mm")
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXl
            font.bold: true
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.formatDateTime(clock.now, "dddd d MMMM yyyy")
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
        }

        Item { width: 1; height: Theme.spacingM }

        OrionTextField {
            id: passwordField
            width: parent.width
            height: Theme.scale(46)
            placeholderText: qsTr("Contraseña de la sesión")
            echoMode: TextInput.Password
            enabled: LockManager.available && !lockScreen.unlocking
            onAccepted: lockScreen.attemptUnlock()
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.spacingS

            Button {
                text: lockScreen.unlocking ? qsTr("Verificando…") : qsTr("Desbloquear")
                enabled: LockManager.available && !lockScreen.unlocking
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeS
                onClicked: lockScreen.attemptUnlock()
            }

            Button {
                text: qsTr("Cerrar sesión")
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeS
                onClicked: lockScreen.logoutRequested()
            }
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            visible: !LockManager.available
            text: qsTr("Bloqueo sin autenticación disponible.\n%1").arg(LockManager.status)
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            visible: LockManager.failedAttempts > 0
            text: qsTr("Intentos fallidos: %1 · %2")
                  .arg(LockManager.failedAttempts)
                  .arg(LockManager.status)
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }
    }

    QtObject {
        id: clock
        property var now: new Date()
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: clock.now = new Date()
    }

    function attemptUnlock() {
        if (!LockManager.available)
            return;
        unlocking = true;
        const ok = LockManager.unlock(passwordField.text);
        passwordField.text = "";
        unlocking = false;
        if (!ok)
            passwordField.forceActiveFocus();
    }

    onVisibleChanged: {
        if (visible) {
            passwordField.text = "";
            passwordField.forceActiveFocus();
        }
    }
}
