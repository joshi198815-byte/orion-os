// Tema de login de ORION OS para SDDM.
//
// Deliberadamente minimo: fondo de marca + titulo + campo de usuario. Un tema
// con animaciones consume RAM en el momento de arranque, que es justo cuando la
// maquina tiene menos disponible. Mantenerlo chico es parte del objetivo.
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

    Image {
        anchors.fill: parent
        source: root.fondo
        // 1 = PreserveAspectCrop: cubre la pantalla sin deformar el arte.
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
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Enter para iniciar sesion"
            color: root.acento
            font.family: "Inter"
            font.pixelSize: 12
        }
    }

    PasswordBox {
        id: clave
        visible: false
        width: 320
        height: 46
        font.pointSize: 12
        focusColor: root.acento
    }

    Connections {
        target: sddm
        function onLoginSucceeded() {}
    }

    Component.onCompleted: usuario.forceActiveFocus()
}
