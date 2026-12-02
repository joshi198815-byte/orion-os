import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — centro de notificaciones.
// La lista sale del servidor D-Bus propio (org.freedesktop.Notifications). Si el
// servicio no pudo registrarse, el panel lo dice con el error real del bus en
// lugar de mostrar una lista vacia como si no hubiera notificaciones.
Rectangle {
    id: center

    signal closeRequested()

    width: Theme.sidePanelWidth
    height: Math.min(column.height + Theme.spacingL * 2, Theme.sidePanelMaxHeight)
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
        spacing: Theme.spacingM

        Row {
            width: parent.width
            spacing: Theme.spacingS

            Text {
                text: qsTr("Notificaciones")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeM
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
            }
            Item { width: Math.max(0, parent.width - 190); height: 1 }
            Text {
                text: qsTr("limpiar")
                visible: Notifications.count > 0
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                anchors.verticalCenter: parent.verticalCenter
                MouseArea {
                    anchors.fill: parent
                    onClicked: Notifications.dismissAll()
                }
            }
            Text {
                text: qsTr("cerrar")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                anchors.verticalCenter: parent.verticalCenter
                MouseArea {
                    anchors.fill: parent
                    onClicked: center.closeRequested()
                }
            }
        }

        Text {
            width: parent.width
            visible: !Notifications.available
            text: qsTr("Servicio no registrado: %1").arg(Notifications.lastError)
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        Text {
            width: parent.width
            visible: Notifications.available && Notifications.count === 0
            text: qsTr("Sin notificaciones. El servicio %1 esta registrado en el bus de sesion.")
                  .arg("org.freedesktop.Notifications")
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        ListView {
            id: list
            width: parent.width
            height: Math.min(contentHeight, Math.round(Theme.sidePanelMaxHeight * 0.62))
            clip: true
            spacing: Theme.spacingS
            model: Notifications

            delegate: Rectangle {
                required property int index
                required property string appName
                required property string summary
                required property string body
                required property int urgency

                width: list.width
                height: itemColumn.height + Theme.spacingM
                radius: Theme.cornerRadius
                color: urgency >= 2 ? Theme.activeFill : Theme.deepSpace
                border.width: 1
                border.color: Theme.divider

                Column {
                    id: itemColumn
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Theme.spacingS
                    spacing: 2

                    Text {
                        width: parent.width - Theme.spacingM
                        text: appName + " · " + summary
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeS
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width - Theme.spacingM
                        visible: body !== ""
                        text: body
                        color: Theme.muted
                        wrapMode: Text.WordWrap
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: Notifications.dismiss(index)
                }
            }
        }
    }
}
