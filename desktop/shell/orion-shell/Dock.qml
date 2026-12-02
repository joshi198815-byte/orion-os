import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — dock inferior flotante, centrado y compacto.
// Auto-ocultado: se muestra al acercar el puntero al borde inferior y se oculta
// cuando el puntero sale (comportamiento aprobado en la spec visual §7).
// Solo lista aplicaciones reales cargadas de los .desktop del sistema.
Rectangle {
    id: dock

    signal launcherRequested()
    signal orionRequested()

    // Cuantas apps entran depende del ancho real del output (Theme.dockMaxItems):
    // 6 en 640-1024, 8 en 1280-1800, 10 en pantallas anchas.
    readonly property int maxItems: Theme.dockMaxItems
    // Favoritos fijados (AppLauncher::dockEntries). El dock NO lista el catalogo
    // entero de .desktop: eso convertia el dock en las N primeras entradas
    // alfabeticas del sistema, no en una barra de favoritos.
    readonly property var pinnedEntries: AppLauncherModel.dockEntries
    readonly property int pinnedCount: pinnedEntries.length
    // Ultimo error real de lanzamiento (AppLauncher::launchFailed). Se muestra
    // en el dock: si una app no arranca, el usuario lo ve.
    property string launchError: ""
    // El dock arranca VISIBLE. Antes `revealed: false` dejaba opacity 0 al
    // primer frame, asi que la superficie no se pintaba nunca en una captura
    // sin interaccion de puntero y la verificacion daba DOCK_AUSENTE. El
    // auto-ocultado se activa recien cuando el puntero abandona el dock.
    property bool revealed: true

    // Ancho SIEMPRE > 0: el binding anterior podia resolver a 0 mientras
    // contentRow no estaba medido (modelo de apps aun vacio). Una superficie
    // layer-shell con ancho 0 hace que KWin cierre la conexion
    // (`the layer surface has a width of 0`) y con ella la sesion completa.
    width: Math.max(Theme.scale(240), Math.min(contentRow.width + Theme.spacingM * 2,
                                  Math.max(320, Theme.outputWidth) - Theme.spacingL * 2))
    height: Theme.dockHeight
    radius: Theme.panelRadius
    color: Theme.panelBackground
    border.width: 1
    border.color: Theme.divider
    opacity: revealed ? 1.0 : 0.0
    visible: opacity > 0.01

    // El desplazamiento del auto-ocultado va por transform, no por `y`:
    // `y: revealed ? y : y + Theme.spacingL` es una referencia a si mismo y Qt
    // lo reporta como "Binding loop detected for property y" (kwin.log de
    // docs/evidence/phase4-virgl/VIRGL-20261201T045845Z). Asi el dock conserva
    // el `y` que le fija el contenedor y solo se traslada al ocultarse.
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

    // Errores reales de lanzamiento: AppLauncher solo ejecuta Exec de entradas
    // que ya cargo, asi que un fallo casi siempre es un binario ausente.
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

        DockButton {
            glyph: "\u25A6"
            label: qsTr("Aplicaciones")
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
            delegate: DockButton {
                required property int index
                required property var modelData
                visible: index < dock.maxItems
                glyph: ""
                label: modelData.name
                tooltipSuffix: qsTr(" · clic derecho: quitar del dock")
                iconSource: modelData.icon !== "" && modelData.icon.charAt(0) === "/"
                            ? "file://" + modelData.icon : Theme.appIcon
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

        DockButton {
            glyph: "\u2726"
            label: qsTr("ORIÓN (no conectado en Fase 4)")
            onActivated: dock.orionRequested()
        }
    }

    component DockButton: Rectangle {
        id: button
        property string glyph: ""
        property string label: ""
        property string tooltipSuffix: ""
        property string iconSource: ""
        signal activated()
        signal secondaryActivated()

        width: Theme.dockItemSize
        height: Theme.dockItemSize
        anchors.verticalCenter: parent.verticalCenter
        radius: Theme.cornerRadius
        color: buttonHover.containsMouse ? Theme.hoverFill : "transparent"

        Image {
            id: icon
            anchors.centerIn: parent
            width: 24
            height: 24
            source: button.iconSource
            fillMode: Image.PreserveAspectFit
            visible: button.iconSource !== "" && status === Image.Ready
        }

        Text {
            anchors.centerIn: parent
            visible: !icon.visible
            text: button.glyph
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeL
        }

        MouseArea {
            id: buttonHover
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: (mouse) => {
                if (mouse.button === Qt.RightButton)
                    button.secondaryActivated();
                else
                    button.activated();
            }
        }

        ToolTip.visible: buttonHover.containsMouse && button.label !== ""
        ToolTip.text: button.label + button.tooltipSuffix
        ToolTip.delay: 400
    }
}
