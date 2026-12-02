import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — selector de escritorios virtuales.
//
// No crea ni destruye escritorios: KWin es el duenio. Cada fila es un escritorio
// que el compositor publica en `desktops`; la activa sale de `current`. Si el
// compositor no esta (KWin cerrado, sin bus de sesion), el panel lo dice con el
// error real de D-Bus y no dibuja filas inventadas.
OrionSurface {
    id: switcher

    signal closeRequested()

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

            Column {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                Text {
                    text: qsTr("Escritorios")
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.titleSize
                    font.bold: true
                }

                Text {
                    text: VirtualDesktops.available
                          ? qsTr("Activo %1 de %2 · %3")
                                .arg(VirtualDesktops.current)
                                .arg(VirtualDesktops.count)
                                .arg(VirtualDesktops.currentName)
                          : qsTr("KWin no publica escritorios")
                    color: VirtualDesktops.available ? Theme.muted : Theme.danger
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                    elide: Text.ElideRight
                    width: parent.width
                }
            }

            OrionIconButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.glyph.close
                tooltip: qsTr("Cerrar")
                onActivated: switcher.closeRequested()
            }
        }

        // Filas reales. El resaltado es el escritorio que KWin tiene activo ahora.
        Repeater {
            model: VirtualDesktops.ids

            Rectangle {
                id: desktopRow
                required property int index
                required property string modelData

                readonly property bool isCurrent: VirtualDesktops.currentId === modelData

                width: column.width
                height: Theme.rowHeight + Theme.spacingS
                radius: Theme.cornerRadius
                color: isCurrent ? Theme.accentSoft
                                 : (rowHover.containsMouse ? Theme.hoverFill : "transparent")
                border.width: isCurrent ? 1 : 0
                border.color: Theme.accent

                Rectangle {
                    id: numberBadge
                    anchors.left: parent.left
                    anchors.leftMargin: Theme.spacingS
                    anchors.verticalCenter: parent.verticalCenter
                    width: Theme.scale(24)
                    height: Theme.scale(24)
                    radius: width / 2
                    color: desktopRow.isCurrent ? Theme.accent : Theme.deepSpace

                    Text {
                        anchors.centerIn: parent
                        text: desktopRow.index + 1
                        color: desktopRow.isCurrent ? Theme.midnight : Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                        font.bold: desktopRow.isCurrent
                    }
                }

                Text {
                    anchors.left: numberBadge.right
                    anchors.leftMargin: Theme.spacingS
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.spacingS
                    anchors.verticalCenter: parent.verticalCenter
                    text: VirtualDesktops.names[desktopRow.index] !== undefined
                          ? VirtualDesktops.names[desktopRow.index]
                          : qsTr("Escritorio %1").arg(desktopRow.index + 1)
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeS
                    elide: Text.ElideRight
                }

                MouseArea {
                    id: rowHover
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: VirtualDesktops.activate(desktopRow.index + 1)
                }
            }
        }

        // Navegacion secuencial. next()/previous() respetan
        // navigationWrappingAround de KWin: sin envolver, el boton no miente.
        Row {
            width: parent.width
            spacing: Theme.spacingS

            OrionIconButton {
                glyph: Theme.glyph.chevronLeft
                tooltip: qsTr("Escritorio anterior")
                onActivated: VirtualDesktops.previous()
            }

            OrionIconButton {
                glyph: Theme.glyph.chevronRight
                tooltip: qsTr("Escritorio siguiente")
                onActivated: VirtualDesktops.next()
            }
        }

        Text {
            width: parent.width
            text: VirtualDesktops.summary()
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        // Error real del compositor: nombre D-Bus incluido, sin traducciones
        // decorativas que oculten la causa.
        Text {
            visible: !VirtualDesktops.available || VirtualDesktops.lastError.length > 0
            width: parent.width
            text: VirtualDesktops.lastError
            color: VirtualDesktops.available ? Theme.muted : Theme.danger
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
            wrapMode: Text.WordWrap
        }
    }
}
