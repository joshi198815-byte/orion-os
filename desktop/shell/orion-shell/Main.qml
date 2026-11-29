import QtQuick
import QtQuick.Controls
import QtQuick.Window
import Orion.Shell

// ORION OS — raiz del shell.
//
// Tres superficies Wayland independientes:
//   1. escritorio: fondo + navegacion contextual opcional (layer-shell background)
//   2. paneles: barra superior + dock (layer-shell panel)
//   3. overlay: launcher, ORIÓN y menu de sesion (solo visible al invocarse)
//
// La gestion de ventanas de las aplicaciones NO se implementa aqui: la hace
// KWin. El shell solo lanza procesos, muestra estado y cierra sesion.

Item {
    id: root

    property bool launcherOpen: false
    property bool orionOpen: false
    property bool sessionMenuOpen: false
    property bool railVisible: false

    function closeOverlays() {
        launcherOpen = false;
        orionOpen = false;
        sessionMenuOpen = false;
    }

    Connections {
        target: ShellBridge
        function onToggleLauncher() { root.launcherOpen = !root.launcherOpen }
        function onToggleSession() { root.sessionMenuOpen = !root.sessionMenuOpen }
        function onToggleOrion() { root.orionOpen = !root.orionOpen }
    }

    // --- 1. Escritorio -------------------------------------------------------
    Window {
        id: desktopWindow
        visibility: Window.FullScreen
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
            desktopWindow.showFullScreen();
        }
    }

    // --- 2. Paneles ----------------------------------------------------------
    Window {
        id: panelWindow
        visibility: Window.FullScreen
        flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        color: "transparent"
        title: qsTr("ORION Panels")

        TopBar {
            id: topBar
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            onLauncherRequested: root.launcherOpen = !root.launcherOpen
            onSessionRequested: root.sessionMenuOpen = !root.sessionMenuOpen
            onRailToggled: root.railVisible = !root.railVisible
        }

        Dock {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Theme.spacingS
            onLauncherRequested: root.launcherOpen = !root.launcherOpen
            onOrionRequested: root.orionOpen = !root.orionOpen
        }

        Component.onCompleted: {
            LayerShell.configure(panelWindow, OrionLayerShell.Panel);
            panelWindow.showFullScreen();
        }
    }

    // --- 3. Overlay ----------------------------------------------------------
    Window {
        id: overlayWindow
        visibility: root.launcherOpen || root.orionOpen || root.sessionMenuOpen
                                 ? Window.FullScreen : Window.Hidden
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
            anchors.topMargin: 110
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

        Shortcut {
            sequence: "Escape"
            enabled: overlayWindow.visible
            onActivated: {
                if (root.orionOpen)
                    root.orionOpen = false;
                else if (root.sessionMenuOpen)
                    root.sessionMenuOpen = false;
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

        Component.onCompleted: {
            LayerShell.configure(overlayWindow, OrionLayerShell.Overlay);
        }
    }

    // Navegacion contextual: discreta, opcional y contraible (spec visual §2.3).
    component ContextRail: Rectangle {
        id: rail
        width: 180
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
                    height: 30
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
