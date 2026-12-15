import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: root
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation

    // El tamaño del applet de escritorio se pide por los DOS caminos: Plasma 6
    // respeta las Layout.* del PlasmoidItem (contrato del rediseño) y, cuando el
    // applet no está dentro de un Layout, usa implicitWidth/implicitHeight.
    // Medido en el run 49423554120: sin tamaño, Plasma le daba una caja chica y
    // la tarjeta se recortaba (se veía sólo el orbe).
    Layout.minimumWidth: 240
    Layout.minimumHeight: 420
    Layout.preferredWidth: 260
    Layout.preferredHeight: 440
    implicitWidth: 260
    implicitHeight: 440
    width: 260
    height: 440

    fullRepresentation: Card {
        anchors.fill: parent
    }
}
