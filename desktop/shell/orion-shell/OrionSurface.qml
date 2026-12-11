import QtQuick
import Orion.Shell

// ORION OS — superficie de panel del sistema de diseño.
//
// Todos los paneles flotantes (launcher, menu de sesion, controles rapidos,
// centro de notificaciones, ORIÓN, dock) se dibujan con este tipo: un unico
// radio, un unico borde y un unico fondo. Antes cada archivo repetia
// `radius: Theme.panelRadius; color: Theme.panelBackground; border.width: 1`
// y las tres lineas podian divergir entre paneles.
//
// No fija tamanio: el consumidor decide ancho/alto con tokens de Theme.
Rectangle {
    id: surface

    // Filo superior claro: da profundidad sin sombras (barato en swrast).
    property bool elevated: true

    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: Theme.surfaceBorderWidth
    border.color: Theme.divider

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 1
        height: 1
        visible: surface.elevated
        color: Qt.rgba(1, 1, 1, 0.06)
    }
}
