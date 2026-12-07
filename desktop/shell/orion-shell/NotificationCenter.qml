import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — centro de notificaciones.
// La lista sale del servidor D-Bus propio (org.freedesktop.Notifications). Si el
// servicio no pudo registrarse, el panel lo dice con el error real del bus en
// lugar de mostrar una lista vacia como si no hubiera notificaciones.
OrionSurface {
    id: center

    signal closeRequested()

    width: Theme.sidePanelWidth
    height: Math.min(column.implicitHeight + Theme.spacingL * 2, Theme.sidePanelMaxHeight)
    // La altura de la lista se calcula de forma independiente al Column para no
    // crear un binding circular.
    readonly property int listHeight: Math.min(Theme.scale(360),
        Math.max(Theme.rowHeight, Notifications.count * (Theme.rowHeight + Theme.spacingS)))

    Column {
        id: column
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingM

        Item {
            width: parent.width
            height: Theme.rowHeight

            Text {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("Notificaciones")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.titleSize
                font.bold: true
            }

            Row {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.spacingXs

                OrionIconButton {
                    visible: Notifications.count > 0
                    glyph: Theme.glyph.close
                    tooltip: qsTr("Limpiar todas")
                    onActivated: Notifications.dismissAll()
                }

                OrionIconButton {
                    glyph: Theme.glyph.close
                    tooltip: qsTr("Cerrar")
                    onActivated: center.closeRequested()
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
            text: qsTr("Sin notificaciones. El servicio %1 está registrado en el bus de sesión.")
                  .arg("org.freedesktop.Notifications")
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        ListView {
            id: list
            width: parent.width
            height: Notifications.count > 0 ? center.listHeight : 0
            clip: true
            spacing: Theme.spacingS
            model: Notifications
            boundsBehavior: Flickable.StopAtBounds

            delegate: Rectangle {
                required property int index
                required property int notificationId
                required property string appName
                required property string summary
                required property string body
                required property int urgency
                required property var actions
                required property bool hasActions

                width: list.width
                height: itemColumn.implicitHeight + Theme.spacingM
                radius: Theme.cornerRadius
                color: urgency >= 2 ? Theme.activeFill : Theme.deepSpace
                border.width: 1
                border.color: Theme.divider

                // Filas con botones: el clic sobre el cuerpo descarta; el clic
                // sobre un boton invoca esa accion y NO descarta (salvo que la
                // accion sea la implicita, caso que resuelve el servidor).
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: Notifications.dismiss(index)
                }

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

                    // Botones de accion: solo las acciones etiquetadas. Una
                    // notificacion sin acciones (o solo con "default") no
                    // muestra una fila vacia.
                    Flow {
                        width: parent.width - Theme.spacingM
                        spacing: Theme.spacingXs
                        visible: actionButtons.count > 0
                        height: visible ? Math.max(Theme.scale(24), Theme.fontSizeXs + Theme.spacingM) : 0

                        Repeater {
                            id: actionButtons

                            // `actions` trae {key,label,isDefault}. "default" es
                            // la accion del clic en el cuerpo, no un boton.
                            model: {
                                const result = [];
                                for (let i = 0; i < actions.length; ++i) {
                                    if (!actions[i].isDefault)
                                        result.push(actions[i]);
                                }
                                return result;
                            }

                            OrionActionButton {
                                required property var modelData
                                label: modelData.label
                                onActivated: Notifications.invokeAction(index, modelData.key)
                            }
                        }
                    }
                }
            }
        }
    }
}
