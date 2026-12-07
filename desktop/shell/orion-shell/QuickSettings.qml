import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — controles rapidos.
// Cada control lee y escribe el estado REAL que publica SystemStatus. Si el
// backend no existe (sin nmcli, sin wpctl/pactl, sin brightnessctl) el control
// se muestra deshabilitado y el subtitulo dice exactamente que falta: no se
// pinta un interruptor que no hace nada.
OrionSurface {
    id: quickSettings

    signal closeRequested()
    // Abrir la configuración del sistema (componente #10). La raíz cierra este
    // panel y abre SettingsPanel sobre la misma superficie overlay.
    signal settingsRequested()

    width: Theme.sidePanelWidth
    height: Math.min(column.implicitHeight + Theme.spacingL * 2, Theme.sidePanelMaxHeight)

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
                text: qsTr("Controles rápidos")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.titleSize
                font.bold: true
            }

            OrionIconButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.glyph.close
                tooltip: qsTr("Cerrar")
                onActivated: quickSettings.closeRequested()
            }
        }

        // --- Red ------------------------------------------------------------
        Rectangle {
            width: parent.width
            height: Theme.dockItemSize + Theme.spacingM
            radius: Theme.cornerRadius
            color: Theme.deepSpace

            Column {
                anchors.left: parent.left
                anchors.leftMargin: Theme.spacingM
                anchors.right: wifiToggle.left
                anchors.rightMargin: Theme.spacingM
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                Text {
                    text: SystemStatus.networkOnline ? qsTr("Red conectada") : qsTr("Sin conexión")
                    color: SystemStatus.networkOnline ? Theme.iceCyan : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeS
                    font.bold: true
                }
                Text {
                    width: parent.width
                    text: SystemStatus.networkSummary()
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                    elide: Text.ElideRight
                }
                Text {
                    width: parent.width
                    visible: !SystemStatus.wifiAvailable
                    text: qsTr("nmcli no instalado: sin control de radio Wi-Fi")
                    color: Theme.danger
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                    elide: Text.ElideRight
                }
            }

            Rectangle {
                id: wifiToggle
                anchors.right: parent.right
                anchors.rightMargin: Theme.spacingM
                anchors.verticalCenter: parent.verticalCenter
                width: Theme.scale(46)
                height: Theme.scale(24)
                radius: height / 2
                color: SystemStatus.wifiEnabled ? Theme.electricBlue : Theme.divider
                opacity: SystemStatus.wifiAvailable ? 1.0 : 0.4

                Rectangle {
                    // `height: height - 4` era una referencia al propio height:
                    // Qt lo reportaba como "Binding loop detected".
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

        // --- Audio ----------------------------------------------------------
        OrionSliderRow {
            label: qsTr("Volumen")
            value: SystemStatus.volume
            enabledControl: SystemStatus.audioAvailable
            detail: SystemStatus.audioSummary()
            onMoved: SystemStatus.setVolume(Math.round(value * 100))
            trailingGlyph: SystemStatus.muted ? Theme.glyph.muted : Theme.glyph.audio
            onTrailingActivated: SystemStatus.toggleMute()
        }

        // --- Brillo ---------------------------------------------------------
        OrionSliderRow {
            label: qsTr("Brillo")
            value: SystemStatus.brightness
            enabledControl: SystemStatus.brightnessAvailable
            detail: SystemStatus.brightnessSummary()
            onMoved: SystemStatus.setBrightness(Math.round(value * 100))
        }

        // --- Bateria --------------------------------------------------------
        Text {
            width: parent.width
            text: SystemStatus.batterySummary()
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        OrionMenuRow {
            width: parent.width
            label: qsTr("Configuración del sistema")
            detail: qsTr("nombre, zona horaria, NTP y escritorio")
            onActivated: quickSettings.settingsRequested()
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
}
