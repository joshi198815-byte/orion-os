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
    // Toast de notificaciones: tiene su propia superficie (ver §5) porque debe
    // verse SIN abrir nada y no puede compartir el scrim ni el ciclo de vida de
    // los overlays. El tiempo de vida y la razon de cierre los lleva el
    // servidor D-Bus (NotificationServer), no este archivo.
    property bool toastOpen: false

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
        if (toastWindow)
            LayerShell.configure(toastWindow, OrionLayerShell.ToastPanel);
        if (lockWindow)
            LayerShell.configure(lockWindow, OrionLayerShell.OverlayKeyboard);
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
        // Rastro para diagnosticar in-guest: el canal de control puede confirmar
        // el comando (ACK ok) y aun asi no haber panel en pantalla, y desde
        // fuera ambos casos se ven igual. Este log va a shell-stderr.log.
        console.info("orion-shell: syncOverlay wanted=" + wanted
                     + " visible=" + overlayWindow.visible
                     + " settings=" + settingsOpen)
        if (wanted && !overlayWindow.visible) {
            // Layer-shell: la superficie queda configurada cuando la ventana se
            // crea. Si nace oculta y se muestra mas tarde, el compositor puede
            // conservar la configuracion previa (sin anchors ni tamaño) y el
            // panel no aparece aunque el estado diga "abierto" — medido
            // in-guest 2026-12-09: canal de control con ACK ok, TOGGLE_OK=1 y
            // frame sin panel. Se re-configura justo antes de mostrar.
            LayerShell.configure(overlayWindow, OrionLayerShell.Overlay);
            overlayWindow.visible = true;
            overlayWindow.show();
            overlayWindow.requestActivate();
        }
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

    // Toast: aparecer sin abrir el centro, desaparecer cuando la notificacion
    // deja de existir (expirada, descartada o invocada) y no competir con un
    // panel abierto ni con la pantalla de bloqueo.
    function syncToast() {
        if (root.notificationsOpen || LockManager.locked)
            root.toastOpen = false;
        const wanted = root.toastOpen && Notifications.toastCount > 0;
        if (wanted) {
            // La superficie es del tamanio de la PILA, no de un aviso suelto: al
            // entrar o salir uno, el QWindow se reacomoda en el acto (ver
            // onWidthChanged/onHeightChanged de toastItem). Si el tamanio se
            // fijara solo al crear la ventana, el segundo aviso quedaria cortado.
            if (toastWindow.width !== Math.max(1, toastItem.width))
                toastWindow.width = Math.max(1, toastItem.width);
            if (toastWindow.height !== Math.max(1, toastItem.height))
                toastWindow.height = Math.max(1, toastItem.height);
                toastWindow.show();
        } else if (toastWindow.visible) {
            toastWindow.hide();
        }
    }

    onToastOpenChanged: syncToast()

    Connections {
        target: Notifications
        // La llegada de una notificacion enciende el toast; la salida de un
        // aviso de la pila (expirado, descartado o invocado) reacomoda el resto.
        function onToastsChanged() {
            if (Notifications.toastCount > 0)
                root.toastOpen = true;
            root.syncToast();
        }
        function onCountChanged() { root.syncToast() }
    }

    // Clic sobre el cuerpo de un aviso de la pila: abre el centro. Si esa
    // notificacion declaro una accion implicita ("default"), esa accion se
    // ejecuta antes con su clave real; el servidor decide si eso cierra la
    // notificacion (resident) o no. El id identifica CUAL aviso se toco: con la
    // pila, el de arriba no es necesariamente el que recibio el clic.
    function openNotificationsFromToast(id) {
        const row = Notifications.indexForId(id);
        if (row >= 0)
            Notifications.invokeDefaultAction(row);
        // Si la notificacion sigue viva (accion "default" con resident=true) se
        // retira el aviso mostrado, no la notificacion: hideToast(id) solo saca
        // el popup de la pila.
        Notifications.hideToast(id);
        root.toastOpen = false;
        root.closeOverlays();
        root.notificationsOpen = true;
    }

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
        // Configuracion por linea de comandos: `orion-shell --toggle-settings`
        // abre el panel en la sesion viva (lo usa la evidencia in-guest y sirve
        // para atarlo a un atajo sin tocar el codigo). `--open-settings` es
        // idempotente: dos entregas del toggle dejaban el panel cerrado.
        function onToggleSettings() {
            const wasOpen = root.settingsOpen;
            root.closeOverlays();
            root.settingsOpen = !wasOpen;
        }
        function onSetSettingsOpen(open) {
            root.closeOverlays();
            root.settingsOpen = open;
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
            source: AssetPaths.wallpaperFor(Settings.wallpaper)
            fillMode: Image.PreserveAspectCrop
            // NO asincrono a proposito: con `asynchronous: true` el primer frame
            // se pinta con la superficie vacia y el fondo aparece despues. Medido
            // con `tools/graphical/visual-diff.py` sobre la captura a 1920x1080:
            // el escritorio salia plano (#050A18, bordes=0.0000, colorfulness=5.6)
            // mientras el SVG base pesa 1329 bytes y tarda menos que un frame.
            // La asincronia no ahorraba nada y costaba la carrera.
            asynchronous: false
            smooth: true
            // `status` pasa por 2 (Loading, size 0x0) antes de 1 (Ready,
            // 1920x1080) aunque `asynchronous` sea false: lo midio el propio log
            // del shell en el guest el 2026-13-12. Si la superficie ya se compuso
            // durante ese Loading, el compositor conserva el frame vacio y no
            // pide otro. `repintar` cambia el Item de padre cuando la imagen esta
            // lista, lo que genera un arbol nuevo y fuerza un commit con contenido.
            onStatusChanged: {
                console.info("orion-shell: wallpaper source=" + source
                             + " status=" + status + " size=" + sourceSize.width
                             + "x" + sourceSize.height)
                if (status === Image.Error && source !== Theme.wallpaperFallback) {
                    source = Theme.wallpaperFallback;
                    return;
                }
                // Cuando la imagen termina de decodificar, el compositor YA pudo
                // haber compuesto la superficie con el buffer vacio y no pedir
                // otro. Medido en el guest el 2026-12-13:
                //   wallpaper ... status=2 size=0x0     (Loading, buffer vacio)
                //   wallpaper ... status=1 size=1920x1080 (Ready)
                //   ORION Desktop ... expuesta=1
                // y el frame seguia sin wallpaper (UI=SI, FONDO=NO). Se pide un
                // frame nuevo de forma explicita al quedar Ready.
                if (status === Image.Ready) {
                    desktopWindow.requestUpdate()
                    wallpaperImage.update()
                    console.info("orion-shell: wallpaper listo, repintado pedido")
                }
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
            // El background puede quedar sin mapear si el compositor recibe la
            // configuracion antes de conocer el output; se re-configura y se
            // reasegura visible-1 en el primer ciclo, cuando el output virtual
            // ya tiene tamano. El log hace visible cual de los dos caminos mapeo.
            Qt.callLater(function() {
                LayerShell.configure(desktopWindow, OrionLayerShell.Background);
                desktopWindow.show();
                console.info("orion-shell: desktop background visible="
                             + desktopWindow.visible + " geo="
                             + desktopWindow.width + "x" + desktopWindow.height)
            })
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
            // 5.3: el dock es horizontal; arriba o abajo, segun Settings.
            anchors.bottom: Settings.dockPosition === "bottom" ? parent.bottom : undefined
            anchors.bottomMargin: Theme.spacingS
            anchors.top: Settings.dockPosition === "top" ? parent.top : undefined
            anchors.topMargin: Theme.spacingS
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
            // Las secciones que corren procesos (apt, rfkill, loginctl, .desktop)
            // se releen al abrir el panel, no en el arranque del shell ni en cada
            // setter: el constructor las encola y cada apertura las refresca.
            onVisibleChanged: if (visible) SystemServices.refreshSections()
        }

        // Atajo directo a Configuración. Existe por dos motivos: es el camino
        // normal para un usuario con teclado y hace determinista la evidencia
        // in-guest (no depende de acertar un click en los controles rápidos).
        Shortcut {
            sequence: "Ctrl+,"
            onActivated: root.settingsOpen = !root.settingsOpen
        }

        // F10: misma acción, tecla simple. La usa la evidencia in-guest, que
        // sólo puede enviar una tecla por vez por QMP.
        Shortcut {
            sequence: "F10"
            onActivated: root.settingsOpen = !root.settingsOpen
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

    // --- 3b. Toast de notificaciones ----------------------------------------
    // Superficie PROPIA y no la del overlay. La del overlay solo existe mientras
    // hay un panel abierto (syncOverlay la oculta al cerrar) y su scrim de
    // pantalla completa se come los clics: un aviso ahi no se veria "sin abrir
    // nada". El toast necesita ademas una superficie del tamano del aviso
    // (ToastPanel = bottom+right), no de 1280x800.
    Window {
        id: toastWindow
        visible: false
        color: "transparent"
        flags: Qt.Window | Qt.FramelessWindowHint
        title: qsTr("ORION Toast")

        NotificationToast {
            id: toastItem
            x: 0
            y: 0

            // Con la pila, el alto (y el ancho) cambia cuando entra o sale un
            // aviso. El QWindow es layer-shell y su superficie toma el tamanio de
            // la ventana: sin estas dos lineas, el segundo aviso se dibujaria
            // fuera de la superficie y el resto de la pila quedaria invisible.
            onWidthChanged: root.syncToast()
            onHeightChanged: root.syncToast()

            // Cerrar (✕) apaga ESE aviso, no la notificacion: sigue en el centro.
            onCloseRequested: function(id) {
                Notifications.hideToast(id);
                root.syncToast();
            }
            onActivated: function(id) { root.openNotificationsFromToast(id) }
            onActionRequested: function(id, key) {
                Notifications.invokeAction(Notifications.indexForId(id), key);
                Notifications.hideToast(id);
                root.syncToast();
            }
        }

        Component.onCompleted: {
            // El tamano del QWindow sigue al del toast: la superficie layer-shell
            // se crea con ese rectangulo y nunca cubre el escritorio entero.
            width = Math.max(1, toastItem.width);
            height = Math.max(1, toastItem.height);
            LayerShell.configure(toastWindow, OrionLayerShell.ToastPanel);
            toastWindow.show();
            toastWindow.hide();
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
            // OverlayKeyboard, no Overlay: la pantalla de bloqueo necesita el
            // teclado reclamado o la contrasena no se puede escribir.
            LayerShell.configure(lockWindow, OrionLayerShell.OverlayKeyboard);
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
