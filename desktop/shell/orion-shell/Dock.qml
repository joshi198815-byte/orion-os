import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — dock inferior flotante, centrado y compacto.
//
// Solo lista FAVORITOS fijados (AppLauncher::dockEntries), nunca el catalogo
// entero de .desktop: eso convertia el dock en las N primeras entradas
// alfabeticas del sistema. Clic izquierdo lanza, clic derecho quita del dock.
//
// Estado que muestra:
//   * punto azul  = entrada fijada al dock (dato real: esta en dock.json)
//   * texto rojo  = ultimo error real de lanzamiento (AppLauncher::launchFailed)
// NO hay indicador de "aplicacion en ejecucion": en Wayland ninguna aplicacion
// puede enumerar las ventanas de otras, y el shell no va a pintar un estado que
// no puede leer (ver DESKTOP-MVP-STATUS.md, componente 6).
OrionSurface {
    id: dock

    signal launcherRequested()
    signal orionRequested()

    // Cuantas apps entran depende del ancho real del output (Theme.dockMaxItems).
    readonly property int maxItems: Theme.dockMaxItems
    readonly property var pinnedEntries: AppLauncherModel.dockEntries
    readonly property int pinnedCount: pinnedEntries.length
    property string launchError: ""
    property bool revealed: true

    // Ancho SIEMPRE > 0: una superficie layer-shell con ancho 0 hace que KWin
    // cierre la conexion (`the layer surface has a width of 0`) y con ella la
    // sesion completa.
    width: Math.max(Theme.scale(240), Math.min(contentRow.width + Theme.spacingM * 2,
                                  Math.max(320, Theme.outputWidth) - Theme.spacingL * 2))
    height: Theme.dockHeight
    opacity: revealed ? 1.0 : 0.0
    visible: opacity > 0.01

    // El auto-ocultado se anima por transform, no por `y`: `y: revealed ? y : ...`
    // es una referencia a si mismo y Qt lo reporta como binding loop.
    transform: Translate {
        y: dock.revealed ? 0 : Theme.spacingL
        Behavior on y { NumberAnimation { duration: Theme.animationBase } }
    }

    Behavior on opacity { NumberAnimation { duration: Theme.animationBase } }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onEntered: dock.revealed = true
        onExited: dock.revealed = false
        acceptedButtons: Qt.NoButton
    }

    // Zona sensible en el borde inferior para revelar el dock con el puntero.
    MouseArea {
        id: revealZone
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        width: parent.width + Theme.spacingL * 4
        height: Theme.dockHeight + Theme.spacingL
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onEntered: dock.revealed = true
        onExited: dock.revealed = false
    }

    Connections {
        target: AppLauncherModel
        function onLaunchFailed(exec, reason) {
            dock.launchError = qsTr("No se pudo lanzar %1: %2").arg(exec).arg(reason);
            launchErrorTimer.restart();
        }
    }

    Timer {
        id: launchErrorTimer
        interval: 6000
        onTriggered: dock.launchError = ""
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.top
        anchors.bottomMargin: Theme.spacingXs
        visible: dock.launchError !== ""
        text: dock.launchError
        color: Theme.danger
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
    }

    Row {
        id: contentRow
        anchors.centerIn: parent
        spacing: Theme.spacingXs

        OrionIconButton {
            glyph: Theme.glyph.apps
            buttonSize: Theme.dockItemSize
            tooltip: qsTr("Menú ORION")
            onActivated: dock.launcherRequested()
        }

        Rectangle {
            visible: dock.pinnedCount > 0
            width: 1
            height: Theme.dockHeight - Theme.spacingM * 2
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        Repeater {
            model: dock.pinnedCount > 0 ? dock.pinnedEntries : []

            OrionIconButton {
                required property int index
                required property var modelData

                visible: index < dock.maxItems
                buttonSize: Theme.dockItemSize
                active: true
                iconSource: modelData.icon !== "" && modelData.icon.charAt(0) === "/"
                            ? "file://" + modelData.icon : ""
                glyph: Theme.glyph.apps
                tooltip: modelData.name + qsTr(" · clic derecho: quitar del dock")
                onActivated: AppLauncherModel.launch(modelData.index)
                onSecondaryActivated: AppLauncherModel.unpinFromDock(modelData.id)
            }
        }

        Rectangle {
            visible: dock.pinnedCount > 0
            width: 1
            height: Theme.dockHeight - Theme.spacingM * 2
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        OrionIconButton {
            glyph: Theme.glyph.orion
            buttonSize: Theme.dockItemSize
            tooltip: qsTr("ORIÓN (asistente no conectado)")
            onActivated: dock.orionRequested()
        }
    }
}
