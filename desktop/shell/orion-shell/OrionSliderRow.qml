import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — fila de control continuo (volumen, brillo).
// `enabledControl` en false deja el control atenuado y `detail` dice por que
// no hay backend. No se pinta un deslizador que no hace nada.
Column {
    id: row

    property string label: ""
    property real value: 0
    property bool enabledControl: true
    property string detail: ""
    property string trailingGlyph: ""

    signal moved(real value)
    signal trailingActivated()

    width: parent ? parent.width : 0
    spacing: Theme.spacingXs

    Row {
        width: row.width
        spacing: Theme.spacingS

        Text {
            text: row.label
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
            anchors.verticalCenter: parent.verticalCenter
        }

        Item { width: Math.max(0, row.width - Theme.scale(150)); height: 1 }

        Text {
            text: row.trailingGlyph
            visible: row.trailingGlyph !== ""
            color: row.enabledControl ? Theme.text : Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
            anchors.verticalCenter: parent.verticalCenter

            MouseArea {
                anchors.fill: parent
                enabled: row.enabledControl
                onClicked: row.trailingActivated()
            }
        }

        Text {
            text: Math.round(row.value) + "%"
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    Slider {
        width: row.width
        from: 0
        to: 100
        value: row.value
        enabled: row.enabledControl
        opacity: row.enabledControl ? 1.0 : 0.45
        onMoved: row.moved(value)
    }

    Text {
        width: row.width
        text: row.detail
        color: row.enabledControl ? Theme.muted : Theme.danger
        wrapMode: Text.WordWrap
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
    }
}
