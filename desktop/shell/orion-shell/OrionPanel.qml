import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — panel contextual de ORIÓN.
// Fase 4 entrega el punto de invocacion y la superficie, NO un asistente
// conectado: el campo se puede escribir pero el envio esta deshabilitado y el
// panel lo declara explicitamente (no se simula funcionalidad).

Rectangle {
    id: orionPanel

    signal closeRequested()

    width: 340
    height: 220
    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: 1
    border.color: Theme.divider

    Column {
        anchors.fill: parent
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingM

        Row {
            spacing: Theme.spacingS

            Rectangle {
                width: 18
                height: 18
                radius: 9
                color: Theme.orionViolet
                anchors.verticalCenter: parent.verticalCenter
            }

            Text {
                text: qsTr("ORIÓN")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeM
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
            }
        }

        Text {
            width: parent.width
            text: qsTr("Asistente no conectado en Fase 4. La integracion con servicios de ORIÓN corresponde a una fase posterior.")
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        TextField {
            width: parent.width
            placeholderText: qsTr("Mensaje (envio deshabilitado)")
            enabled: false
            color: Theme.muted
            placeholderTextColor: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
            background: Rectangle {
                radius: Theme.cornerRadius
                color: Theme.deepSpace
                opacity: 0.6
                border.width: 1
                border.color: Theme.divider
            }
        }

        Row {
            spacing: Theme.spacingS

            Button {
                text: qsTr("Enviar")
                enabled: false
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeS
            }

            Button {
                text: qsTr("Cerrar")
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeS
                onClicked: orionPanel.closeRequested()
            }
        }
    }
}
