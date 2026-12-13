// Tema de login de ORION OS para SDDM.
//
// Deliberadamente minimo: fondo de marca + titulo + usuario + contrasena. Un tema
// con animaciones consume RAM en el momento de arranque, que es justo cuando la
// maquina tiene menos disponible. Mantenerlo chico es parte del objetivo.
//
// El campo de contrasena NO puede estar oculto: con autologin de root el login
// funciona de casualidad, pero al primer fallo de autologin (o al cerrar sesion)
// la pantalla queda muerta y no hay forma de entrar.
//
// `sddm.login(usuario, clave, sesion)` no devuelve valor; el error se conoce por
// la senal `loginFailed`, que se conecta para limpiar la contrasena.
import QtQuick 2.15
import SddmComponents 2.0

Rectangle {
    id: root
    width: 1280
    height: 800
    color: "#101418"

    property string fondo: config.background || "file:///usr/share/wallpapers/orion/ORION_OS_Wallpaper_Interfaz.jpg"
    property string acento: config.accent || "#3D8BFF"
    property string titulo: config.title || "ORION OS"
    property string subtitulo: config.subtitle || ""
    property string sesion: "plasma"

    function entrar() {
        sddm.login(usuario.text, clave.text, root.sesion);
    }

    function limpiar() {
        clave.text = "";
        clave.forceActiveFocus();
    }

    Image {
        anchors.fill: parent
        source: root.fondo
        // PreserveAspectCrop: cubre la pantalla sin deformar el arte.
        fillMode: Image.PreserveAspectCrop
    }

    // Velo oscuro para que el texto se lea sobre cualquier wallpaper.
    Rectangle {
        anchors.fill: parent
        color: "#101418"
        opacity: 0.55
    }

    Column {
        anchors.centerIn: parent
        spacing: 14

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.titulo
            color: "#E8EEF8"
            font.family: "Inter"
            font.pixelSize: 42
            font.letterSpacing: 8
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.subtitulo
            color: "#96A3B7"
            font.family: "Inter"
            font.pixelSize: 14
            visible: text.length > 0
        }

        Item { width: 1; height: 24 }

        TextBox {
            id: usuario
            anchors.horizontalCenter: parent.horizontalCenter
            width: 320
            height: 46
            text: userModel.lastUser || "root"
            font.pointSize: 12
            color: "#E8EEF8"
            focusColor: root.acento
            hoverColor: root.acento
            KeyNavigation.tab: clave
            KeyNavigation.backtab: clave
        }

        PasswordBox {
            id: clave
            anchors.horizontalCenter: parent.horizontalCenter
            width: 320
            height: 46
            font.pointSize: 12
            focusColor: root.acento
            hoverColor: root.acento
            KeyNavigation.tab: usuario
            KeyNavigation.backtab: usuario
            // Enter en el campo de contrasena es el camino normal para entrar.
            Keys.onReturnPressed: root.entrar()
            Keys.onEnterPressed: root.entrar()
            onAccepted: root.entrar()
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Enter para iniciar sesion"
            color: root.acento
            font.family: "Inter"
            font.pixelSize: 12
        }
    }

    Connections {
        target: sddm
        function onLoginFailed() { root.limpiar(); }
    }

    Component.onCompleted: usuario.forceActiveFocus()
}
