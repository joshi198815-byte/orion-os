import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasma5support as P5Support

Item {
    id: tarjeta
    implicitWidth: 300
    implicitHeight: 340

    readonly property color azul: "#2f7dff"
    readonly property color violeta: "#7a5cff"
    readonly property color textoSuave: "#9fb4d6"

    P5Support.DataSource {
        id: ejecutor
        engine: "executable"
        connectedSources: []
        onNewData: function (sourceName, data) {
            ejecutor.disconnectSource(sourceName)
        }
        function lanzar(comando) {
            ejecutor.connectSource(comando)
        }
    }

    Rectangle {
        anchors.fill: parent
        radius: 20
        color: Qt.rgba(0.035, 0.06, 0.14, 0.90)
        border.width: 1
        border.color: Qt.rgba(0.18, 0.49, 1.0, 0.55)

        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(0.10, 0.18, 0.40, 0.55) }
                GradientStop { position: 1.0; color: Qt.rgba(0.03, 0.05, 0.12, 0.05) }
            }
        }
        Rectangle {
            width: parent.width - 2
            height: 2
            radius: 1
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: 1
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "transparent" }
                GradientStop { position: 0.5; color: Qt.rgba(0.48, 0.80, 1.0, 0.85) }
                GradientStop { position: 1.0; color: "transparent" }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 8

        Text {
            text: "¡Hola!"
            color: "white"
            font.pixelSize: 22
            font.bold: true
            Layout.alignment: Qt.AlignHCenter
        }
        Text {
            text: "¿En qué puedo ayudarte?"
            color: tarjeta.textoSuave
            font.pixelSize: 12
            Layout.alignment: Qt.AlignHCenter
        }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            Item {
                id: anillo
                width: 96
                height: 96
                anchors.centerIn: parent

                Rectangle {
                    anchors.centerIn: parent
                    width: 108
                    height: 108
                    radius: 54
                    color: "transparent"
                    border.width: 1
                    border.color: Qt.rgba(0.18, 0.49, 1.0, 0.28)
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 96
                    height: 96
                    radius: 48
                    color: "transparent"
                    border.width: 2
                    border.color: tarjeta.azul
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 74
                    height: 74
                    radius: 37
                    color: "transparent"
                    border.width: 2
                    border.color: Qt.rgba(0.48, 0.36, 1.0, 0.85)
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 30
                    height: 30
                    radius: 15
                    color: "#eaf2ff"
                }
                Rectangle {
                    width: 9
                    height: 9
                    radius: 4.5
                    color: "#bfe0ff"
                    x: anillo.width / 2 - width / 2
                    y: -3
                }
                RotationAnimation on rotation {
                    from: 0
                    to: 360
                    duration: 12000
                    loops: Animation.Infinite
                    running: true
                }
            }
        }

        Text {
            text: "ORIÓN"
            color: "white"
            font.pixelSize: 15
            font.bold: true
            font.letterSpacing: 2
            Layout.alignment: Qt.AlignHCenter
        }

        Row {
            Layout.alignment: Qt.AlignHCenter
            spacing: 3
            Repeater {
                model: 21
                Rectangle {
                    width: 3
                    radius: 1.5
                    color: index % 2 === 0 ? tarjeta.azul : tarjeta.violeta
                    height: 8 + Math.abs(Math.sin(index * 1.35)) * 18
                    anchors.verticalCenter: parent.verticalCenter
                    SequentialAnimation on height {
                        loops: Animation.Infinite
                        NumberAnimation {
                            to: 6 + Math.abs(Math.sin(index * 2.1)) * 22
                            duration: 380 + index * 25
                            easing.type: Easing.InOutSine
                        }
                        NumberAnimation {
                            to: 8 + Math.abs(Math.sin(index * 1.1)) * 20
                            duration: 380 + index * 25
                            easing.type: Easing.InOutSine
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 168
            Layout.preferredHeight: 34
            radius: 17
            color: Qt.rgba(0.18, 0.45, 1.0, 0.25)
            border.width: 1
            border.color: Qt.rgba(0.35, 0.62, 1.0, 0.7)

            Text {
                anchors.centerIn: parent
                text: "Abrir asistente"
                color: "#dce9ff"
                font.pixelSize: 12
                font.bold: true
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: tarjeta.ejecutor.lanzar("konsole --hold -e orion-asistente")
            }
        }
    }
}
