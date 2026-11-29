import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — centro de aplicaciones.
// Panel de busqueda y resultados (spec visual §7): no es un clon del menu Inicio.
// Los resultados salen exclusivamente de los .desktop reales del sistema.

Rectangle {
    id: launcher

    signal closeRequested()

    property var results: []

    width: 520
    height: Math.min(460, header.height + list.height + Theme.spacingL * 2)
    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: 1
    border.color: Theme.divider
    focus: true

    function refresh() {
        results = AppLauncherModel.searchEntries(queryField.text);
    }

    onVisibleChanged: {
        if (visible) {
            queryField.text = "";
            refresh();
            queryField.forceActiveFocus();
        }
    }

    Column {
        id: layout
        anchors.fill: parent
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingM

        Item {
            id: header
            width: parent.width
            height: 34

            TextField {
                id: queryField
                anchors.fill: parent
                placeholderText: qsTr("Buscar aplicaciones…")
                color: Theme.text
                placeholderTextColor: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeM
                selectByMouse: true
                background: Rectangle {
                    radius: Theme.cornerRadius
                    color: Theme.deepSpace
                    border.width: 1
                    border.color: queryField.activeFocus ? Theme.electricBlue : Theme.divider
                }
                onTextChanged: launcher.refresh()
                onAccepted: {
                    if (launcher.results.length > 0)
                        AppLauncherModel.launch(launcher.results[0].index);
                    launcher.closeRequested();
                }
                Keys.onEscapePressed: launcher.closeRequested()
            }
        }

        ListView {
            id: list
            width: parent.width
            height: Math.max(0, launcher.height - header.height - Theme.spacingL * 2 - Theme.spacingM)
            clip: true
            model: launcher.results
            spacing: Theme.spacingXs

            delegate: Rectangle {
                required property var modelData
                width: list.width
                height: 44
                radius: Theme.cornerRadius
                color: itemHover.containsMouse ? Theme.hoverFill : "transparent"

                Column {
                    anchors.left: parent.left
                    anchors.leftMargin: Theme.spacingS
                    anchors.verticalCenter: parent.verticalCenter

                    Text {
                        text: modelData.name
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeM
                    }
                    Text {
                        text: modelData.comment
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                        visible: text !== ""
                    }
                }

                MouseArea {
                    id: itemHover
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: {
                        AppLauncherModel.launch(parent.modelData.index);
                        launcher.closeRequested();
                    }
                }
            }
        }

        Text {
            width: parent.width
            visible: launcher.results.length === 0
            text: qsTr("Sin resultados. Se buscan las entradas .desktop instaladas en el sistema.")
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }
    }
}
