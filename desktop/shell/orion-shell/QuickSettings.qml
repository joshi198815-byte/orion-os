import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — controles rapidos.
// Cada control lee y escribe el estado REAL que publica SystemStatus. Si el
// backend no existe (sin nmcli, sin wpctl/pactl, sin brightnessctl) el control
// se muestra deshabilitado y el subtitulo dice exactamente que falta: no se
// pinta un interruptor que no hace nada.
Rectangle {
    id: quickSettings

    signal closeRequested()

    width: Theme.sidePanelWidth
    height: Math.min(column.height + Theme.spacingL * 2, Theme.sidePanelMaxHeight)
    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: 1
    border.color: Theme.divider

    function clamp01(value) {
        return Math.max(0, Math.min(1, value));
    }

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
                text: qsTr("Controles rapidos")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeM
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
            }
            Item { width: parent.width - 180; height: 1 }
            Text {
                text: qsTr("cerrar")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                anchors.verticalCenter: parent.verticalCenter
                MouseArea {
                    anchors.fill: parent
                    onClicked: quickSettings.closeRequested()
                }
            }
        }

        // --- Red -------------------------------------------------------------
        Rectangle {
            width: parent.width
            height: Theme.dockItemSize + Theme.spacingM
            radius: Theme.cornerRadius
            color: Theme.deepSpace

            Column {
                anchors.left: parent.left
                anchors.leftMargin: Theme.spacingM
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                Text {
                    text: SystemStatus.networkOnline
                          ? qsTr("Red conectada")
                          : qsTr("Sin conexion")
                    color: SystemStatus.networkOnline ? Theme.iceCyan : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeS
                    font.bold: true
                }
                Text {
                    text: SystemStatus.networkSummary()
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                }
                Text {
                    visible: !SystemStatus.wifiAvailable
                    text: qsTr("nmcli no instalado: sin control de radio Wi-Fi")
                    color: Theme.danger
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                }
            }

            Rectangle {
                anchors.right: parent.right
                anchors.rightMargin: Theme.spacingM
                anchors.verticalCenter: parent.verticalCenter
                width: Theme.scale(46)
                height: Theme.scale(24)
                radius: height / 2
                color: SystemStatus.wifiEnabled ? Theme.electricBlue : Theme.divider
                opacity: SystemStatus.wifiAvailable ? 1.0 : 0.4

                Rectangle {
                    // `height: height - 4` era una referencia al propio
                    // height: Qt lo reportaba como "Binding loop detected for
                    // property height" (QuickSettings.qml:109 en el smoke test).
                    height: parent.height - 4
                    width: height
                    radius: height / 2
                    y: 2
                    x: SystemStatus.wifiEnabled ? parent.width - width - 2 : 2
                    color: Theme.text
                    Behavior on x { NumberAnimation { duration: Theme.animationFast } }
                }

                MouseArea {
                    anchors.fill: parent
                    enabled: SystemStatus.wifiAvailable
                    onClicked: SystemStatus.setWifi(!SystemStatus.wifiEnabled)
                }
            }
        }

        // --- Audio -----------------------------------------------------------
        SliderRow {
            label: qsTr("Volumen")
            value: SystemStatus.volume
            enabledControl: SystemStatus.audioAvailable
            detail: SystemStatus.audioSummary()
            onMoved: SystemStatus.setVolume(Math.round(value * 100))
            trailingGlyph: SystemStatus.muted ? "\u2715" : "\u25B6"
            onTrailingActivated: SystemStatus.toggleMute()
        }

        // --- Brillo ----------------------------------------------------------
        SliderRow {
            label: qsTr("Brillo")
            value: SystemStatus.brightness
            enabledControl: SystemStatus.brightnessAvailable
            detail: SystemStatus.brightnessSummary()
            onMoved: SystemStatus.setBrightness(Math.round(value * 100))
        }

        // --- Bateria ---------------------------------------------------------
        Text {
            width: parent.width
            text: SystemStatus.batterySummary()
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        // --- Error real del backend -----------------------------------------
        Text {
            width: parent.width
            visible: SystemStatus.lastError !== ""
            text: SystemStatus.lastError
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }
    }

    component SliderRow: Column {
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
            Item {
                width: Math.max(0, row.width - 150)
                height: 1
            }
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
}
