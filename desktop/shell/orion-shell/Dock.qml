import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — dock inferior flotante, centrado y compacto.
//
// Lista FAVORITOS fijados (AppLauncher::dockEntries) y, aparte, las aplicaciones
// ABIERTAS que no estan fijadas (WindowTracker.unpinnedApps). El estado de
// ejecucion NO se simula: sale del compositor por eventos D-Bus del script de
// KWin (org.orion.WindowTracker). Si KWin no esta o el script no cargo,
// WindowTracker.available queda en false y lastError dice el motivo real; el
// dock no dibuja indicadores que no puede leer.
//
// Estado que muestra:
//   * punto azul             = la aplicacion tiene ventanas abiertas
//   * barra+relleno de acento = la aplicacion esta activa (ventana con foco)
//   * texto rojo             = ultimo error real (lanzamiento o activacion)
//
// Clic izquierdo: si la app esta abierta ACTIVA su ventana (con varias ventanas
// de la misma app, cada clic pasa a la siguiente); si no esta abierta, la lanza.
// Clic derecho: quitar del dock (solo favoritos).
OrionSurface {
    id: dock

    signal launcherRequested()
    signal orionRequested()

    // Cuantas apps entran depende del ancho real del output (Theme.dockMaxItems).
    readonly property int maxItems: Theme.dockMaxItems
    readonly property var pinnedEntries: AppLauncherModel.dockEntries
    readonly property int pinnedCount: pinnedEntries.length
    // Apps abiertas que no estan fijadas. El tracker excluye por candidatas de
    // app_id las entradas fijadas, para no duplicar el mismo icono.
    readonly property var runningApps: WindowTracker.unpinnedApps
    readonly property int runningCount: runningApps.length
    readonly property bool tracking: WindowTracker.available
    property string launchError: ""
    property string activationError: ""
    property bool revealed: true

    // 5.3 del maestro: el dock es configurable. Theme.* sigue siendo el diseno
    // oficial (factor 1.0); Settings lo modula. Se derivan aca una sola vez para
    // que las superficies layer-shell, el contenido y los botones no puedan
    // quedar con tamanos distintos entre si.
    readonly property int barHeight: Math.max(36, Math.round(Theme.dockHeight * Settings.dockScale))
    readonly property int itemSize: Math.max(24, Math.round(Theme.dockItemSize * Settings.dockScale))
    readonly property int itemSpacing: Math.max(0, Math.round(Theme.spacingXs * Settings.dockSpacing))
    // 5.3: posicion. El dock es horizontal (un Row): lo unico que cambia es el
    // borde al que se pega y hacia donde se esconde.
    readonly property bool atTop: Settings.dockPosition === "top"

    // Ancho SIEMPRE > 0: una superficie layer-shell con ancho 0 hace que KWin
    // cierre la conexion (`the layer surface has a width of 0`) y con ella la
    // sesion completa.
    width: Math.max(Theme.scale(240), Math.min(contentRow.width + Theme.spacingM * 2,
                                  Math.max(320, Theme.outputWidth) - Theme.spacingL * 2))
    height: barHeight
    opacity: revealed ? 1.0 : 0.0
    visible: opacity > 0.01

    // El auto-ocultado se anima por transform, no por `y`: `y: revealed ? y : ...`
    // es una referencia a si mismo y Qt lo reporta como binding loop.
    transform: Translate {
        y: dock.revealed ? 0 : (dock.atTop ? -Theme.spacingL : Theme.spacingL)
        Behavior on y { NumberAnimation { duration: Theme.animationBase } }
    }

    Behavior on opacity { NumberAnimation { duration: Theme.animationBase } }

    // El dock no sondea al compositor: le pasa la lista de lo fijado para que el
    // tracker separe "abiertas" de "favoritas". Se reevalua cuando cambian los
    // favoritos y cuando llegan eventos de ventanas.
    Binding {
        target: WindowTracker
        property: "excludedApps"
        value: AppLauncherModel.pinnedAppIds
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onEntered: dock.revealed = true
        onExited: if (Settings.dockAutohide) dock.revealed = false
        acceptedButtons: Qt.NoButton
    }

    // Zona sensible en el borde inferior para revelar el dock con el puntero.
    MouseArea {
        id: revealZone
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        width: parent.width + Theme.spacingL * 4
        height: dock.barHeight + Theme.spacingL
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onEntered: dock.revealed = true
        onExited: if (Settings.dockAutohide) dock.revealed = false
    }

    // Preferencia real: con el autoocultado apagado el dock queda a la vista y
    // los dos MouseArea de arriba ya no lo esconden al salir el puntero.
    Connections {
        target: Settings
        function onChanged() {
            if (!Settings.dockAutohide)
                dock.revealed = true;
        }
    }

    Connections {
        target: AppLauncherModel
        function onLaunchFailed(exec, reason) {
            dock.launchError = qsTr("No se pudo lanzar %1: %2").arg(exec).arg(reason);
            errorTimer.restart();
        }
    }

    Connections {
        target: WindowTracker
        function onActivationFailed(id, reason) {
            dock.activationError = qsTr("No se pudo activar la ventana: %1").arg(reason);
            errorTimer.restart();
        }
    }

    Timer {
        id: errorTimer
        interval: 6000
        onTriggered: {
            dock.launchError = "";
            dock.activationError = "";
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.top
        anchors.bottomMargin: Theme.spacingXs
        visible: dock.launchError !== "" || dock.activationError !== ""
        text: dock.activationError !== "" ? dock.activationError : dock.launchError
        color: Theme.danger
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
        width: Math.min(implicitWidth, Theme.outputWidth - Theme.spacingL * 2)
        wrapMode: Text.WordWrap
        horizontalAlignment: Text.AlignHCenter
    }

    Row {
        id: contentRow
        anchors.centerIn: parent
        spacing: dock.itemSpacing

        OrionIconButton {
            glyph: Theme.glyph.apps
            buttonSize: dock.itemSize
            tooltip: qsTr("Menú ORION")
            onActivated: dock.launcherRequested()
        }

        Rectangle {
            visible: dock.pinnedCount + dock.runningCount > 0
            width: 1
            height: Math.max(1, dock.barHeight - Theme.spacingM * 2)
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        // --- Favoritos fijados -------------------------------------------------
        Repeater {
            model: dock.pinnedCount > 0 ? dock.pinnedEntries : []

            Item {
                id: pinnedSlot
                required property int index
                required property var modelData

                readonly property var appIds: modelData.appIds || []
                readonly property int openWindows: WindowTracker.countForApp(pinnedSlot.appIds)
                readonly property bool appActive: WindowTracker.isAppActive(pinnedSlot.appIds)
                readonly property bool appMinimized: WindowTracker.isAppMinimized(pinnedSlot.appIds)

                visible: index < dock.maxItems
                width: Theme.dockItemSize
                height: Theme.dockItemSize

                OrionIconButton {
                    anchors.fill: parent
                    active: true
                    iconSource: modelData.icon !== "" && modelData.icon.charAt(0) === "/"
                                ? "file://" + modelData.icon : ""
                    glyph: Theme.glyph.apps
                    tooltip: modelData.name
                             + (pinnedSlot.openWindows > 0
                                ? qsTr(" · %1 ventana(s) abierta(s)").arg(pinnedSlot.openWindows)
                                : qsTr(" · sin ventanas"))
                             + qsTr(" · clic derecho: quitar del dock")
                    onActivated: {
                        if (pinnedSlot.openWindows > 0)
                            WindowTracker.activateApp(pinnedSlot.appIds);
                        else
                            AppLauncherModel.launch(modelData.index);
                    }
                    onSecondaryActivated: AppLauncherModel.unpinFromDock(modelData.id)
                }

                // Indicador de ejecucion (punto) y de actividad (barra).
                Rectangle {
                    id: openDot
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -Theme.spacingXs
                    visible: pinnedSlot.openWindows > 0
                    width: pinnedSlot.appActive ? Theme.scale(12) : Theme.scale(5)
                    height: Theme.scale(3)
                    radius: height / 2
                    color: pinnedSlot.appActive ? Theme.accent
                                                : (pinnedSlot.appMinimized ? Theme.muted
                                                                           : Theme.accentSoft)
                    Behavior on width { NumberAnimation { duration: Theme.animationFast } }
                }
            }
        }

        // --- Aplicaciones abiertas no fijadas ---------------------------------
        Rectangle {
            visible: dock.pinnedCount > 0 && dock.runningCount > 0
            width: 1
            height: Math.max(1, dock.barHeight - Theme.spacingM * 2)
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        Repeater {
            model: dock.runningApps

            Item {
                id: runningSlot
                required property int index
                required property var modelData

                visible: dock.pinnedCount + index < dock.maxItems
                width: dock.itemSize
                height: dock.itemSize

                OrionIconButton {
                    anchors.fill: parent
                    active: true
                    glyph: Theme.glyph.apps
                    tooltip: (modelData.title !== "" ? modelData.title : modelData.appId)
                             + qsTr(" · %1 ventana(s) abierta(s)").arg(modelData.count)
                    onActivated: WindowTracker.activateApp([modelData.appId])
                }

                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -Theme.spacingXs
                    width: modelData.active ? Theme.scale(12) : Theme.scale(5)
                    height: Theme.scale(3)
                    radius: height / 2
                    color: modelData.active ? Theme.accent
                                            : (modelData.minimized ? Theme.muted
                                                                   : Theme.accentSoft)
                }
            }
        }

        Rectangle {
            visible: dock.pinnedCount + dock.runningCount > 0
            width: 1
            height: Math.max(1, dock.barHeight - Theme.spacingM * 2)
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.divider
        }

        OrionIconButton {
            glyph: Theme.glyph.orion
            buttonSize: dock.itemSize
            tooltip: qsTr("ORIÓN (asistente no conectado)")
            onActivated: dock.orionRequested()
        }
    }
}
