import QtQuick
import QtQuick.Controls
import QtQuick.Window
import Orion.Shell

// ORION OS — raiz del shell.
//
// Superficies Wayland independientes:
//   1. escritorio: fondo + navegacion contextual opcional (layer-shell background)
//   2. paneles: barra superior + dock (layer-shell panel)
//   3. overlay: launcher, ORION, menu de sesion, controles rapidos y
//      notificaciones (solo visible al invocarse)
//   4. bloqueo: pantalla de bloqueo (layer-shell overlay, solo cuando se bloquea)
//
// La gestion de ventanas de las aplicaciones NO se implementa aqui: la hace
// KWin. El shell solo lanza procesos, muestra estado y cierra sesion.

Item {
    id: root

    property bool launcherOpen: false
    property bool orionOpen: false
    property bool sessionMenuOpen: false
    property bool quickSettingsOpen: false
    property bool notificationsOpen: false
    property bool desktopSwitcherOpen: false
    property bool settingsOpen: false
    property bool railVisible: false

    // Tamano del output a prueba de 0. Las CUATRO superficies layer-shell
    // enlazan su width/height aqui: un binding a Screen.width/height puede
    // re-resolverse a 0 mientras KWin no publica el output, y eso reescribe el
    // tamano (>0) que layershell::configure() acaba de fijar. El resultado es
    // `zwlr_layer_surface_v1: error 1: the layer surface has a width of 0`,
    // que KWin castiga cerrando la conexion Wayland del cliente: el shell sale
    // con 255 y la sesion entera cae a `orion login:`.
    readonly property int outputWidth: Screen.width > 0 ? Screen.width : 1280
    readonly property int outputHeight: Screen.height > 0 ? Screen.height : 800

    // P1: los tokens de geometria se derivan del output real. Se aplica con el
    // tamanio publicado por el compositor y en cada cambio de tamanio.
    Component.onCompleted: Theme.applyOutput(outputWidth, outputHeight)
    onOutputWidthChanged: {
        Theme.applyOutput(outputWidth, outputHeight);
        Qt.callLater(root.reconfigureSurfaces);
    }
    onOutputHeightChanged: {
        Theme.applyOutput(outputWidth, outputHeight);
        Qt.callLater(root.reconfigureSurfaces);
    }

    // KWin crea la salida en el modo que dejo el firmware (640x480) y despues
    // aplica el modo EDID (1280x800). Las superficies layer-shell conservan el
    // tamano del primer configure si no se vuelven a configurar: medido en
    // docs/evidence/desktop-mvp/dock-favs-1280/guest-probe.txt, barra 640x28 y
    // dock 640x56 sobre una pantalla de 1280x800 (media pantalla sin pintar).
    function reconfigureSurfaces() {
        if (desktopWindow)
            LayerShell.configure(desktopWindow, OrionLayerShell.Background);
        if (topBarWindow)
            LayerShell.configure(topBarWindow, OrionLayerShell.TopPanel);
        if (dockWindow)
            LayerShell.configure(dockWindow, OrionLayerShell.DockPanel);
        if (overlayWindow)
            LayerShell.configure(overlayWindow, OrionLayerShell.Overlay);
        if (lockWindow)
            LayerShell.configure(lockWindow, OrionLayerShell.Overlay);
    }

    function closeOverlays() {
        launcherOpen = false;
        orionOpen = false;
        sessionMenuOpen = false;
        quickSettingsOpen = false;
        notificationsOpen = false;
        desktopSwitcherOpen = false;
        settingsOpen = false;
    }

    // El overlay layer-shell nace OCULTO y se muestra recien despues de la
    // llamada de configuracion layer-shell: show() con anclaje sin tamano es la carrera que
    // produjo `the layer surface has a width of 0`. Se sincroniza aca porque
    // `visible:` bindeado a los flags mostraria la ventana antes de
    // que la superficie tenga rol/anclaje.
    function syncOverlay() {
        const wanted = launcherOpen || orionOpen || sessionMenuOpen || quickSettingsOpen
                       || notificationsOpen || desktopSwitcherOpen || settingsOpen;
        if (wanted && !overlayWindow.visible)
            overlayWindow.show();
        else if (!wanted && overlayWindow.visible)
            overlayWindow.hide();
    }

    onLauncherOpenChanged: syncOverlay()
    onOrionOpenChanged: syncOverlay()
    onSessionMenuOpenChanged: syncOverlay()
    onQuickSettingsOpenChanged: syncOverlay()
    onNotificationsOpenChanged: syncOverlay()
    onDesktopSwitcherOpenChanged: syncOverlay()
    onSettingsOpenChanged: syncOverlay()

    Connections {
        target: ShellBridge
        function onToggleLauncher() { root.launcherOpen = !root.launcherOpen }
        function onToggleSession() { root.sessionMenuOpen = !root.sessionMenuOpen }
        function onToggleOrion() { root.orionOpen = !root.orionOpen }
        function onToggleDesktops() {
            const wasOpen = root.desktopSwitcherOpen;
            root.closeOverlays();
            root.desktopSwitcherOpen = !wasOpen;
        }
    }

    // --- 1. Escritorio -------------------------------------------------------
    Window {
        id: desktopWindow
        // La superficie layer-shell se configura ANTES de exponer la ventana:
        // visible:true en la declaracion la mostraria con anclaje 0 y el
        // compositor cerraria la conexion ("layer surface has a width of 0").
        visible: false
        width: root.outputWidth
        height: root.outputHeight
        flags: Qt.Window | Qt.FramelessWindowHint
        color: Theme.midnight
        title: qsTr("ORION Desktop")

        Image {
            id: wallpaperImage
            anchors.fill: parent
            source: Theme.wallpaper
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            smooth: true
            // Si el JPG no esta instalado se usa la base SVG del paquete
            // Desktop Visual Final (no se inventa un fondo).
            onStatusChanged: {
                if (status === Image.Error && source !== Theme.wallpaperFallback)
                    source = Theme.wallpaperFallback;
            }
        }

        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.10) }
                GradientStop { position: 1.0; color: Qt.rgba(0.02, 0.04, 0.09, 0.55) }
            }
        }

        ContextRail {
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.topMargin: Theme.topBarHeight
            visible: root.railVisible
        }

        Component.onCompleted: {
            LayerShell.configure(desktopWindow, OrionLayerShell.Background);
            desktopWindow.show();
        }
    }

    // --- 2. Paneles ----------------------------------------------------------
    // Una superficie layer-shell por banda. La version anterior usaba UNA sola
    // superficie de 1280x800 para barra + dock: esa superficie se pintaba
    // encima del escritorio con el fondo del shell y el resultado en pantalla
    // era un degradado azul sin barra visible.
    Window {
        id: topBarWindow
        visible: false
        // Nunca 0: si Screen.width aun no esta publicado el binding reescribiria
        // el tamano que layershell::configure() acaba de fijar (>0) y KWin
        // cerraria la conexion con "the layer surface has a width of 0".
        width: root.outputWidth
        height: Theme.topBarHeight
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        color: "transparent"
        title: qsTr("ORION Top Bar")

        // TopBar pintaba solo texto y el divider inferior: la superficie
        // quedaba transparente y el escritorio se veia como un degradado sin
        // barra. El fondo del panel va aca, en la raiz de la banda, para que
        // cubra el ancho que asigna el compositor.
        Rectangle {
            anchors.fill: parent
            color: Theme.panelBackground
            border.width: 1
            border.color: Theme.divider

            TopBar {
                id: topBar
                anchors.fill: parent
                onLauncherRequested: root.launcherOpen = !root.launcherOpen
                onSessionRequested: root.sessionMenuOpen = !root.sessionMenuOpen
                onQuickSettingsRequested: {
                    const wasOpen = root.quickSettingsOpen;
                    root.closeOverlays();
                    root.quickSettingsOpen = !wasOpen;
                }
                onNotificationsRequested: {
                    const wasOpen = root.notificationsOpen;
                    root.closeOverlays();
                    root.notificationsOpen = !wasOpen;
                }
                onRailToggled: root.railVisible = !root.railVisible
                onDesktopSwitcherRequested: {
                    const wasOpen = root.desktopSwitcherOpen;
                    root.closeOverlays();
                    root.desktopSwitcherOpen = !wasOpen;
                }
            }
        }

        // El ancho de la superficie lo decide el compositor (top+left+right
        // anclados): el QWindow queda en 0 de ancho a proposito. El problema
        // era la ALTURA: sin height explicito la banda se resolvia con el
        // height() del QWindow antes de ser dimensionado y KWin recibia una
        // superficie de alto 0, que no se compone.
        Component.onCompleted: {
            LayerShell.configure(topBarWindow, OrionLayerShell.TopPanel);
            topBarWindow.show();
        }
    }

    Window {
        id: dockWindow
        visible: false
        width: root.outputWidth
        height: Theme.dockHeight + Theme.spacingS * 2
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        color: "transparent"
        title: qsTr("ORION Dock")

        Dock {
            id: dock
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Theme.spacingS
            onLauncherRequested: root.launcherOpen = !root.launcherOpen
            onOrionRequested: root.orionOpen = !root.orionOpen
        }

        Component.onCompleted: {
            LayerShell.configure(dockWindow, OrionLayerShell.DockPanel);
            dockWindow.show();
        }
    }

    // --- 3. Overlay ----------------------------------------------------------
    Window {
        id: overlayWindow
        // Sin Window.FullScreen: con layer-shell el tamano/anclaje lo fija
        // layershell::configure() y fullscreen lo reescribe despues.
        visible: false
        width: root.outputWidth
        height: root.outputHeight
        flags: Qt.Window | Qt.FramelessWindowHint
        color: "transparent"
        title: qsTr("ORION Overlay")

        Rectangle {
            anchors.fill: parent
            color: Theme.overlayScrim
            MouseArea {
                anchors.fill: parent
                onClicked: root.closeOverlays()
            }
        }

        Launcher {
            visible: root.launcherOpen
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: Math.max(Theme.topBarHeight + Theme.spacingL,
                                       Math.round(root.outputHeight * 0.12))
            onCloseRequested: root.closeOverlays()
        }

        OrionPanel {
            visible: root.orionOpen
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.rightMargin: Theme.spacingL
            onCloseRequested: root.orionOpen = false
        }

        SessionMenu {
            visible: root.sessionMenuOpen
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: Theme.topBarHeight + Theme.spacingS
            anchors.rightMargin: Theme.spacingS
            onCloseRequested: root.sessionMenuOpen = false
        }

        QuickSettings {
            visible: root.quickSettingsOpen
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: Theme.topBarHeight + Theme.spacingS
            anchors.rightMargin: Theme.spacingS
            onCloseRequested: root.quickSettingsOpen = false
            onSettingsRequested: {
                root.quickSettingsOpen = false;
                root.settingsOpen = true;
            }
        }

        NotificationCenter {
            visible: root.notificationsOpen
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: Theme.topBarHeight + Theme.spacingS
            anchors.rightMargin: Theme.spacingS
            onCloseRequested: root.notificationsOpen = false
        }

        // Escritorios virtuales: superficie propia centrada bajo la barra.
        DesktopSwitcher {
            visible: root.desktopSwitcherOpen
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: Theme.topBarHeight + Theme.spacingS
            onCloseRequested: root.desktopSwitcherOpen = false
        }

        // Componente #10: configuración del sistema, centrada bajo la barra.
        // `Settings` es el SettingsService inyectado por main.cpp.
        SettingsPanel {
            visible: root.settingsOpen
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: Theme.topBarHeight + Theme.spacingS
            onCloseRequested: root.settingsOpen = false
        }

        Shortcut {
            sequence: "Escape"
            enabled: overlayWindow.visible
            onActivated: {
                if (root.orionOpen)
                    root.orionOpen = false;
                else if (root.sessionMenuOpen)
                    root.sessionMenuOpen = false;
                else if (root.quickSettingsOpen)
                    root.quickSettingsOpen = false;
                else if (root.desktopSwitcherOpen)
                    root.desktopSwitcherOpen = false;
                else if (root.settingsOpen)
                    root.settingsOpen = false;
                else if (root.notificationsOpen)
                    root.notificationsOpen = false;
                else
                    root.closeOverlays();
            }
        }

        Shortcut {
            sequences: ["Ctrl+K", "Meta+K"]
            onActivated: {
                const wasOpen = root.launcherOpen;
                root.closeOverlays();
                root.launcherOpen = !wasOpen;
            }
        }

        Shortcut {
            sequences: ["Meta+N"]
            onActivated: {
                const wasOpen = root.notificationsOpen;
                root.closeOverlays();
                root.notificationsOpen = !wasOpen;
            }
        }

        Shortcut {
            sequences: ["Meta+L", "Ctrl+Alt+L"]
            onActivated: LockManager.lock()
        }

        Component.onCompleted: {
            LayerShell.configure(overlayWindow, OrionLayerShell.Overlay);
            // Se muestra y se oculta en el acto: la superficie ya tiene rol y
            // tamano, y queda lista para syncOverlay().
            overlayWindow.show();
            overlayWindow.hide();
        }
    }

    // --- 4. Pantalla de bloqueo ---------------------------------------------
    // Superficie layer-shell propia: cubre el output y toma el teclado. Se
    // muestra solo cuando LockManager confirma el bloqueo; el desbloqueo pasa
    // por el helper PAM setuid.
    Window {
        id: lockWindow
        visible: false
        width: root.outputWidth
        height: root.outputHeight
        flags: Qt.Window | Qt.FramelessWindowHint
        color: "transparent"
        title: qsTr("ORION Lock Screen")

        LockScreen {
            anchors.fill: parent
            onLogoutRequested: SessionManager.logout()
        }

        Component.onCompleted: {
            LayerShell.configure(lockWindow, OrionLayerShell.Overlay);
            lockWindow.show();
            lockWindow.hide();
        }

        Connections {
            target: LockManager
            function onLockedChanged() {
                if (LockManager.locked) {
                    root.closeOverlays();
                    lockWindow.show();
                } else {
                    lockWindow.hide();
                }
            }
        }
    }

    // Navegacion contextual: discreta, opcional y contraible (spec visual §2.3).
    component ContextRail: Rectangle {
        id: rail
        width: Math.min(Theme.scale(180), Math.round(Theme.outputWidth * 0.2))
        color: Theme.panelBackground

        Column {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: Theme.spacingS
            spacing: Theme.spacingXs

            Repeater {
                model: [qsTr("Espacios"), qsTr("Archivos"), qsTr("Actividad")]

                Rectangle {
                    required property string modelData
                    width: rail.width - Theme.spacingM
                    height: Theme.scale(30)
                    radius: Theme.cornerRadius
                    color: railItemHover.containsMouse ? Theme.hoverFill : "transparent"

                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.spacingS
                        anchors.verticalCenter: parent.verticalCenter
                        text: parent.modelData
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeS
                    }

                    MouseArea {
                        id: railItemHover
                        anchors.fill: parent
                        hoverEnabled: true
                    }
                }
            }
        }
    }
}
