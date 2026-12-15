import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: root
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation

    // El tamano del applet en el escritorio sale de su tamano IMPLICITO: las
    // propiedades Layout.minimumWidth/preferredWidth no aplican aca (el applet
    // no vive dentro de un Layout). Medido en el run 49423554120: sin esto
    // Plasma le daba una caja chica y la tarjeta se recortaba (solo el orbe).
    implicitWidth: 280
    implicitHeight: 440
    width: 280
    height: 440

    fullRepresentation: Card {
        anchors.fill: parent
    }
}
