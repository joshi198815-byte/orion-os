import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: root
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation
    Layout.minimumWidth: 270
    Layout.minimumHeight: 420
    Layout.preferredWidth: 280
    Layout.preferredHeight: 440

    fullRepresentation: Card {
        anchors.fill: parent
    }
}
