import QtQuick
import Orion.Shell

// ORION OS — fila accionable de menu (menu de sesion, panel de ORIÓN).
// `detail` es el motivo real cuando la accion esta deshabilitada: nunca se
// deja un item mudo.
Rectangle {
    id: row

    property string label: ""
    property string detail: ""
    property string glyph: ""
    property string trailingGlyph: ""
    property bool enabledAction: true
    property bool highlighted: false

    signal activated()

    implicitHeight: row.detail !== ""
                    ? Theme.rowHeight + Theme.spacingM
                    : Theme.rowHeight
    radius: Theme.cornerRadius
    opacity: row.enabledAction ? 1.0 : 0.5
    color: (hover.containsMouse && row.enabledAction) || row.highlighted
           ? Theme.hoverFill : "transparent"

    Row {
        anchors.left: parent.left
        anchors.leftMargin: Theme.spacingS
        anchors.right: parent.right
        anchors.rightMargin: Theme.spacingS
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.spacingS

        OrionIcon {
            anchors.verticalCenter: parent.verticalCenter
            size: Theme.iconSize
            glyph: row.glyph
            visible: row.glyph !== ""
        }

        Column {
            width: Math.max(Theme.scale(48), parent.width
                            - (row.glyph !== "" ? Theme.iconSize + Theme.spacingS : 0)
                            - (row.trailingGlyph !== "" ? Theme.iconSize + Theme.spacingS : 0))
            anchors.verticalCenter: parent.verticalCenter
            spacing: 1

            Text {
                text: row.label
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeS
                elide: Text.ElideRight
                width: parent.width
            }
            Text {
                visible: row.detail !== ""
                text: row.detail
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                width: parent.width
            }
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: row.trailingGlyph !== ""
            text: row.trailingGlyph
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
        }
    }

    MouseArea {
        id: hover
        anchors.fill: parent
        hoverEnabled: true
        onClicked: {
            if (row.enabledAction)
                row.activated();
        }
    }
}
