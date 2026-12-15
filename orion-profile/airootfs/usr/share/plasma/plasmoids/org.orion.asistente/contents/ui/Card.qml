import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore

Item {
    id: cardRoot
    property bool listening: false

    // Sin tamano implicito Plasma da al applet un rectangulo chico y el
    // ColumnLayout se recorta: en el run 49423554120 la tarjeta salia como una
    // caja oscura con solo el orbe visible (el texto quedaba fuera del corte y
    // el mismo Card sirve de compactRepresentation, donde el tamano si es chico).
    implicitWidth: 260
    implicitHeight: 440

    Rectangle {
        id: glassBg
        anchors.fill: parent
        radius: 22
        color: "#66090E20"
        border.width: 1.5
        border.color: "#5538BDF8"
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#7A0D1530" }
            GradientStop { position: 1.0; color: "#55070B18" }
        }
    }

    Rectangle {
        anchors.fill: parent
        radius: 22
        color: "transparent"
        border.width: 1
        border.color: "#44A855F7"
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            Text {
                text: "—"
                color: "#94A3B8"
                font.pixelSize: 12
                MouseArea { anchors.fill: parent; onClicked: cardRoot.visible = false }
            }
            Text {
                text: "✕"
                color: "#94A3B8"
                font.pixelSize: 12
                Layout.leftMargin: 8
                MouseArea { anchors.fill: parent; onClicked: cardRoot.visible = false }
            }
        }

        Item {
            Layout.alignment: Qt.AlignHCenter
            width: 88
            height: 88
            Rectangle {
                anchors.centerIn: parent
                width: 80
                height: 80
                radius: 40
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#4438BDF8" }
                    GradientStop { position: 1.0; color: "#449333EA" }
                }
                border.width: 2
                border.color: "#38BDF8"
            }
            Text {
                anchors.centerIn: parent
                text: "✦"
                font.pixelSize: 42
                color: "#E0F2FE"
            }
        }

        ColumnLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 2
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: "ORIÓN"
                color: "#FFFFFF"
                font.pixelSize: 20
                font.bold: true
                font.letterSpacing: 1.5
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: "Tu asistente inteligente"
                color: "#CBD5E1"
                font.pixelSize: 12
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 38
            Layout.topMargin: 6
            radius: 19
            color: "#331E293B"
            border.width: 1
            border.color: "#4494A3B8"

            TextInput {
                id: promptInput
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                verticalAlignment: TextInput.AlignVCenter
                color: "#FFFFFF"
                font.pixelSize: 12
                clip: true
                Text {
                    anchors.centerIn: parent
                    text: "¿En qué puedo ayudarte?"
                    color: "#94A3B8"
                    font.pixelSize: 12
                    visible: !promptInput.text && !promptInput.activeFocus
                }
            }
        }

        Item { Layout.fillHeight: true }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            Layout.bottomMargin: 8
            spacing: 8

            Row {
                spacing: 3
                Repeater {
                    model: [8, 16, 24, 12, 20, 10]
                    Rectangle {
                        required property var modelData
                        width: 2.5
                        height: cardRoot.listening ? modelData * 1.3 : modelData
                        radius: 1.5
                        color: "#38BDF8"
                        anchors.verticalCenter: parent.verticalCenter
                        Behavior on height { NumberAnimation { duration: 150 } }
                    }
                }
            }

            Rectangle {
                width: 48
                height: 48
                radius: 24
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#2563EB" }
                    GradientStop { position: 1.0; color: "#7C3AED" }
                }
                border.width: 1.5
                border.color: "#7DD3FC"

                Kirigami.Icon {
                    anchors.centerIn: parent
                    source: "audio-input-microphone"
                    width: 22
                    height: 22
                    color: "#FFFFFF"
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: cardRoot.listening = !cardRoot.listening
                }
            }

            Row {
                spacing: 3
                Repeater {
                    model: [10, 20, 12, 24, 16, 8]
                    Rectangle {
                        required property var modelData
                        width: 2.5
                        height: cardRoot.listening ? modelData * 1.3 : modelData
                        radius: 1.5
                        color: "#38BDF8"
                        anchors.verticalCenter: parent.verticalCenter
                        Behavior on height { NumberAnimation { duration: 150 } }
                    }
                }
            }
        }
    }
}
