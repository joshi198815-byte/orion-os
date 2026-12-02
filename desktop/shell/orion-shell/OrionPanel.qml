import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — panel contextual de ORIÓN.
// Entrega el punto de invocacion y la superficie, NO un asistente conectado: el
// campo dice por que el envio esta deshabilitado y el panel lo declara (no se
// simula funcionalidad conversacional).
OrionSurface {
    id: orionPanel

    signal closeRequested()

    width: Theme.sidePanelWidth
    height: column.implicitHeight + Theme.spacingL * 2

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

            Row {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.spacingS

                Rectangle {
                    width: Theme.scale(18)
                    height: Theme.scale(18)
                    radius: width / 2
                    color: Theme.orionViolet
                    anchors.verticalCenter: parent.verticalCenter
                }

                Text {
                    text: qsTr("ORIÓN")
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.titleSize
                    font.bold: true
                    font.letterSpacing: 1.0
                    anchors.verticalCenter: parent.verticalCenter
                }
            }

            OrionIconButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.glyph.close
                tooltip: qsTr("Cerrar")
                onActivated: orionPanel.closeRequested()
            }
        }

        Text {
            width: parent.width
            text: qsTr("Asistente no conectado: la integración con los servicios de ORIÓN es una fase posterior. El panel existe para dejar el punto de invocación en su lugar.")
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        OrionTextField {
            width: parent.width
            height: Theme.rowHeight
            placeholderText: qsTr("Mensaje (envío deshabilitado)")
            enabled: false
            compact: true
            opacity: 0.6
        }

        OrionMenuRow {
            width: parent.width
            label: qsTr("Enviar")
            detail: qsTr("Sin backend de ORIÓN conectado")
            enabledAction: false
        }
    }
}
