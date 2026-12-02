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

    // P1: ancho/alto derivados del output (Theme.launcherWidth / MaxHeight).
    width: Theme.launcherWidth
    height: Math.min(Theme.launcherMaxHeight,
                     header.height + list.height + Theme.spacingL * 2)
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
                    const row = list.currentIndex >= 0 && list.currentIndex < launcher.results.length
                                ? list.currentIndex : 0;
                    if (launcher.results.length > 0)
                        AppLauncherModel.launch(launcher.results[row].index);
                    launcher.closeRequested();
                }
                Keys.onDownPressed: {
                    if (list.count > 0) {
                        list.currentIndex = Math.min(list.count - 1, list.currentIndex + 1);
                        list.positionViewAtIndex(list.currentIndex, ListView.Contain);
                    }
                }
                Keys.onUpPressed: {
                    if (list.count > 0) {
                        list.currentIndex = Math.max(0, list.currentIndex - 1);
                        list.positionViewAtIndex(list.currentIndex, ListView.Contain);
                    }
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
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: (mouse) => {
                        // Clic derecho fija la entrada al dock (favoritos
                        // persistidos en AppLauncher::pinToDock).
                        if (mouse.button === Qt.RightButton)
                            AppLauncherModel.pinToDock(parent.modelData.id);
                        else {
                            AppLauncherModel.launch(parent.modelData.index);
                            launcher.closeRequested();
                        }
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

        Text {
            width: parent.width
            text: qsTr("Enter abre · clic derecho fija al dock")
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
            opacity: 0.7
        }
    }
}
