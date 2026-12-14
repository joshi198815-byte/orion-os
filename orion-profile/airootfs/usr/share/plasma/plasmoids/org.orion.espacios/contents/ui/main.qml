import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents

// Barra superior de ORION: "Espacios de Trabajo" + un chip por escritorio.
// Se apoya en el objeto global `workspace` de Plasma (currentDesktop/desktops):
// si el escritorio virtual no esta disponible, el plasmoid muestra solo la
// etiqueta y no rompe la barra (mismo criterio defensivo que Card.qml).
PlasmoidItem {
    id: raiz

    readonly property color azul: "#2f7dff"
    readonly property color textoSuave: "#9fb4d6"
    readonly property var escritorios: (typeof workspace !== "undefined" && workspace.desktops) ? workspace.desktops : []
    readonly property var actual: (typeof workspace !== "undefined") ? workspace.currentDesktop : null

    preferredRepresentation: compactRepresentation

    compactRepresentation: RowLayout {
        spacing: 8

        PlasmaComponents.Label {
            text: "Espacios de Trabajo"
            color: raiz.textoSuave
            font.pixelSize: 12
            font.weight: Font.DemiBold
            Layout.leftMargin: 10
        }

        Repeater {
            model: raiz.escritorios
            delegate: Rectangle {
                required property var modelData
                readonly property bool activo: raiz.actual && modelData.id === raiz.actual.id
                width: 26
                height: 20
                radius: 6
                color: activo ? Qt.rgba(0.18, 0.49, 1.0, 0.85) : Qt.rgba(0.12, 0.18, 0.34, 0.75)
                border.width: 1
                border.color: activo ? raiz.azul : Qt.rgba(0.25, 0.35, 0.55, 0.55)

                PlasmaComponents.Label {
                    anchors.centerIn: parent
                    text: modelData.name ? modelData.name.substring(0, 2) : ""
                    color: "white"
                    font.pixelSize: 10
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: if (typeof workspace !== "undefined") workspace.currentDesktop = modelData
                }
            }
        }
    }

    fullRepresentation: compactRepresentation
}
