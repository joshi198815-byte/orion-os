import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — taskbar: una entrada por VENTANA del compositor.
//
// El Dock agrupa por aplicacion y solo pinta fijadas + no fijadas. La taskbar es
// la lista completa: cada ventana abierta con su titulo real, activable por id.
// La fuente es `WindowTracker.windows` (modelo C++ alimentado por los eventos
// del script de KWin por D-Bus); no hay sondeo ni lista simulada. Sin
// compositor `WindowTracker.available` es false y el componente no se dibuja:
// preferimos no mostrar nada antes que inventar ventanas.
//
// Clic: activa esa ventana concreta (`activateWindow`), no salta a "la app":
// con varias ventanas del mismo programa cada entrada va a la suya.
Rectangle {
    id: taskbar

    readonly property var windows: WindowTracker.windows
    readonly property int total: windows.length
    // Salidas angostas: solo las 3 primeras y un contador de las que faltan.
    readonly property int visibleCount: Theme.outputWidth < 900
                                        ? Math.min(total, 3)
                                        : Math.min(total, 8)
    readonly property int hiddenCount: Math.max(0, total - visibleCount)

    visible: total > 0 && WindowTracker.available
    // Sin temporizadores ni sondeo: el diagnostico in-guest (el serial es la
    // unica salida del guest) lo emite el backend C++ en cada cambio de estado
    // (`ORION_TRACKER` en windowtracker.cpp). Un latido periodico aca
    // reintroduciria el sondeo que el diseno prohibe.
    implicitHeight: Theme.fontSizeS + Theme.spacingS
    implicitWidth: row.implicitWidth + overflow.implicitWidth
                   + (overflow.visible ? Theme.spacingXs : 0)
    radius: height / 2
    color: Qt.rgba(1, 1, 1, 0.06)

    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: parent.left
        anchors.leftMargin: Theme.spacingXs
        spacing: Theme.spacingXs

        Repeater {
            model: taskbar.visibleCount

            delegate: Rectangle {
                id: chip
                readonly property var entry: taskbar.windows[index] || ({})
                readonly property bool activeWindow: entry.active === true
                readonly property string label: {
                    const title = entry.title || "";
                    return title.length > 0 ? title : (entry.appId || qsTr("Ventana"));
                }

                height: taskbar.height - Theme.spacingXs
                width: Math.min(labelText.implicitWidth + Theme.spacingM * 2,
                                Theme.scale(190))
                radius: height / 2
                color: activeWindow
                       ? Theme.accent
                       : (hover.containsMouse ? Qt.rgba(1, 1, 1, 0.16)
                                              : Qt.rgba(1, 1, 1, 0.05))

                Text {
                    id: labelText
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, chip.width - Theme.spacingM * 2)
                    text: chip.label
                    elide: Text.ElideRight
                    color: chip.activeWindow ? "#08101F" : Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeS
                }

                MouseArea {
                    id: hover
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton
                    onClicked: WindowTracker.activateWindow(chip.entry.id)
                }

                ToolTip.visible: hover.containsMouse
                ToolTip.text: chip.activeWindow
                              ? qsTr("%1 · ventana activa").arg(chip.label)
                              : chip.label
                ToolTip.delay: 600
            }
        }
    }

    Text {
        id: overflow
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: row.right
        anchors.leftMargin: Theme.spacingXs
        visible: taskbar.hiddenCount > 0
        text: "+" + taskbar.hiddenCount
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
    }
}
