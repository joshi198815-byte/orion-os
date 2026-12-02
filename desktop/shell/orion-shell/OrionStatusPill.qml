import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — indicador de estado de la barra superior.
//
// `active` refleja el valor real del backend. Cuando esta en false el glifo se
// atenua pero NO se oculta: el usuario ve que el indicador existe y el tooltip
// explica exactamente que falta.
Item {
    id: pill

    property string glyph: ""
    property bool active: false
    property string tooltip: ""
    property color activeColor: Theme.iceCyan

    signal clicked()

    implicitWidth: Math.max(Theme.scale(22), Theme.iconSize + Theme.spacingXs)
    implicitHeight: Theme.iconSize + Theme.spacingXs

    Text {
        anchors.centerIn: parent
        text: pill.glyph
        color: pill.active ? pill.activeColor : Theme.muted
        opacity: pill.active ? 1.0 : 0.55
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
    }

    MouseArea {
        id: hover
        anchors.fill: parent
        hoverEnabled: true
        onClicked: pill.clicked()
    }

    ToolTip.visible: hover.containsMouse && pill.tooltip !== ""
    ToolTip.text: pill.tooltip
    ToolTip.delay: 500
}
