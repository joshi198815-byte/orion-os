import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

// Menu lateral de ORION OS (glassmorphism oscuro, bordes cian/violeta).
//
// En la barra superior y en el dock va como applet de panel: ahi Plasma usa
// `compactRepresentation` (el orbe) y abre `fullRepresentation` en un popup
// cuando se hace click (Plasmoid.expanded). Sin el orbe, un applet de panel sin
// compactRepresentation no tiene nada que dibujar.
PlasmoidItem {
    id: menu

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    // El applet vive en la barra y en el dock: la representacion por defecto
    // tiene que ser la COMPACTA (el orbe). Con preferredRepresentation:
    // fullRepresentation y switchWidth/switchHeight chicos, Plasma dibujaba el
    // menu entero (640x430) inline dentro del dock (medido en el run
    // 49420882472: el menu tapaba el escritorio y el dock quedaba con un solo
    // icono). El menu se abre en popup con Plasmoid.expanded.
    preferredRepresentation: compactRepresentation

    // --- datos ------------------------------------------------------------
    // Cada entrada: [etiqueta, icono, .desktop o accion].
    readonly property var categorias: [
        { nombre: "Inicio", icono: "go-home", destacada: true },
        { nombre: "Aplicaciones", icono: "applications-all" },
        { nombre: "Productividad", icono: "view-list-details" },
        { nombre: "Internet", icono: "internet-web-browser" },
        { nombre: "Multimedia", icono: "multimedia-player" },
        { nombre: "Juegos", icono: "games-config-tiles" },
        { nombre: "Sistema", icono: "computer" },
        { nombre: "Configuración", icono: "configure" }
    ]

    readonly property var destacadas: [
        { nombre: "Navegador ORIÓN", icono: "firefox", app: "firefox.desktop", categoria: "Internet" },
        { nombre: "Asistente ORIÓN", icono: "help-hint", app: "orion-asistente.desktop", categoria: "Productividad" },
        { nombre: "Tienda ORIÓN", icono: "system-software-install", app: "org.kde.discover.desktop", categoria: "Sistema" },
        { nombre: "Terminal", icono: "utilities-terminal", app: "org.kde.konsole.desktop", categoria: "Sistema" },
        { nombre: "Archivos", icono: "system-file-manager", app: "org.kde.dolphin.desktop", categoria: "Sistema" },
        { nombre: "Centro de Control", icono: "preferences-system", app: "systemsettings.desktop", categoria: "Configuración" }
    ]

    readonly property var espacios: [
        { nombre: "Trabajo", icono: "office-building" },
        { nombre: "Entretenimiento", icono: "applications-multimedia" },
        { nombre: "Estudio", icono: "accessories-text-editor" }
    ]

    readonly property color cian: "#38BDF8"
    readonly property color violeta: "#A855F7"
    readonly property color texto: "#F8FAFC"
    readonly property color textoSuave: "#94A3B8"
    readonly property color fondo: "#CC070B18"

    // Categoria elegida en el panel izquierdo. "Inicio" y "Aplicaciones"
    // muestran todas; el resto filtra la grilla de destacadas.
    property string categoriaActiva: "Inicio"

    readonly property var filtradas: {
        if (menu.categoriaActiva === "Inicio" || menu.categoriaActiva === "Aplicaciones") {
            return menu.destacadas
        }
        return menu.destacadas.filter(function (d) {
            return d.categoria === menu.categoriaActiva
        })
    }

    // DataSource "executable" (lo provee plasma5support): QML no puede ejecutar
    // comandos directo, asi que se corre orion-lanzar, que resuelve el .desktop
    // y ejecuta su Exec= en segundo plano.
    PlasmaCore.DataSource {
        id: lanzador
        engine: "executable"
        connectedSources: []
    }

    function lanzar(app) {
        if (!app) {
            return
        }
        try {
            lanzador.connectSource("/usr/local/bin/orion-lanzar " + app)
        } catch (e) {
            // respaldo: si el dataengine no esta disponible, el esquema de KDE
            Qt.openUrlExternally("applications:" + app)
        }
        menu.expanded = false
    }

    // Cambia al escritorio virtual con ese nombre. `workspace` es el objeto
    // global de Plasma: se consulta con typeof defensivo porque si la sesion no
    // tiene escritorios (o el objeto no existe) el menu tiene que seguir abriendo.
    function irAEspacio(nombre) {
        if (typeof workspace === "undefined" || !workspace.desktops) {
            return
        }
        for (var i = 0; i < workspace.desktops.length; i++) {
            if (workspace.desktops[i].name === nombre) {
                workspace.currentDesktop = workspace.desktops[i]
                break
            }
        }
        menu.expanded = false
    }

    // --- representacion compacta (boton del panel) ------------------------
    compactRepresentation: Item {
        implicitWidth: 34
        implicitHeight: 34

        Rectangle {
            anchors.centerIn: parent
            width: 30
            height: 30
            radius: 15
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#2563EB" }
                GradientStop { position: 1.0; color: "#7C3AED" }
            }
            border.width: 1.5
            border.color: "#7DD3FC"
            Text {
                anchors.centerIn: parent
                text: "✦"
                color: "#E0F2FE"
                font.pixelSize: 14
            }
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: menu.expanded = !menu.expanded
        }
    }

    // --- representacion completa (el menu) --------------------------------
    fullRepresentation: Rectangle {
        id: panel
        // El menu solo se pinta cuando el popup esta abierto. Sin esto, si el
        // applet se instancia en linea (panel), Plasma dibuja el menu entero
        // encimado sobre el escritorio al iniciar la sesion (medido en la
        // captura del run 49444055394: el menu aparecia desplegado solo).
        visible: menu.expanded
        implicitWidth: 640
        implicitHeight: 430
        radius: 24
        color: menu.fondo
        border.width: 1.5
        border.color: "#5538BDF8"

        Rectangle {
            anchors.fill: parent
            radius: 24
            color: "transparent"
            border.width: 1
            border.color: "#33A855F7"
            anchors.margins: -1
        }

        RowLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 14

            // ---------------- panel izquierdo ----------------
            Rectangle {
                Layout.preferredWidth: 210
                Layout.fillHeight: true
                radius: 18
                color: "#331E293B"
                border.width: 1
                border.color: "#3346B0F0"

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 10

                    // orbe
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        Rectangle {
                            width: 38
                            height: 38
                            radius: 19
                            gradient: Gradient {
                                GradientStop { position: 0.0; color: "#2563EB" }
                                GradientStop { position: 1.0; color: "#7C3AED" }
                            }
                            border.width: 1.5
                            border.color: "#7DD3FC"
                            Text {
                                anchors.centerIn: parent
                                text: "✦"
                                color: "#E0F2FE"
                                font.pixelSize: 18
                            }
                        }
                        ColumnLayout {
                            spacing: 0
                            Text {
                                text: "ORIÓN"
                                color: menu.texto
                                font.pixelSize: 15
                                font.bold: true
                                font.letterSpacing: 1.5
                            }
                            Text {
                                text: "Guided by Intelligence"
                                color: menu.textoSuave
                                font.pixelSize: 9
                            }
                        }
                        Item { Layout.fillWidth: true }
                    }

                    // categorias
                    Repeater {
                        model: menu.categorias
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 30
                            radius: 15
                            readonly property bool activa: modelData.nombre === menu.categoriaActiva
                            color: activa ? "#CC2563EB" : "transparent"
                            border.width: activa ? 1 : 0
                            border.color: "#7DD3FC"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 8
                                spacing: 8
                                Text {
                                    text: "›"
                                    color: activa ? "#E0F2FE" : "#64748B"
                                    font.pixelSize: 12
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.nombre
                                    color: activa ? "#FFFFFF" : "#CBD5E1"
                                    font.pixelSize: 12
                                    elide: Text.ElideRight
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: menu.categoriaActiva = modelData.nombre
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }

                    // apagar / reiniciar
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 30
                        radius: 15
                        color: "#221E293B"
                        border.width: 1
                        border.color: "#4494A3B8"
                        Text {
                            anchors.centerIn: parent
                            text: "Apagar / Reiniciar"
                            color: "#E2E8F0"
                            font.pixelSize: 11
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            // el .desktop propio abre un kdialog con
                            // Apagar / Reiniciar / Cancelar (orion-energia)
                            onClicked: menu.lanzar("orion-energia.desktop")
                        }
                    }
                }
            }

            // ---------------- panel derecho ----------------
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10

                Text {
                    text: "Hola, ¿en qué puedo ayudarte?"
                    color: menu.texto
                    font.pixelSize: 18
                    font.bold: true
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 34
                    radius: 17
                    color: "#331E293B"
                    border.width: 1
                    border.color: "#4494A3B8"

                    TextInput {
                        id: busqueda
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 60
                        verticalAlignment: TextInput.AlignVCenter
                        color: "#FFFFFF"
                        font.pixelSize: 12
                        clip: true
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "Buscar aplicaciones..."
                            color: menu.textoSuave
                            font.pixelSize: 12
                            visible: !busqueda.text && !busqueda.activeFocus
                        }
                        Keys.onEscapePressed: menu.expanded = false
                    }

                    Rectangle {
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        width: 42
                        height: 18
                        radius: 9
                        color: "#331E293B"
                        Text {
                            anchors.centerIn: parent
                            text: "Ctrl + K"
                            color: menu.textoSuave
                            font.pixelSize: 9
                        }
                    }
                }

                Text {
                    text: "Aplicaciones Destacadas"
                    color: menu.textoSuave
                    font.pixelSize: 11
                    font.bold: true
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: 3
                    columnSpacing: 10
                    rowSpacing: 10

                    Repeater {
                        model: menu.filtradas
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 62
                            radius: 14
                            color: "#261E293B"
                            border.width: 1
                            border.color: tarjeta.containsMouse ? "#7DD3FC" : "#33A855F7"

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 4
                                Text {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: "◆"
                                    color: "#7DD3FC"
                                    font.pixelSize: 16
                                }
                                Text {
                                    Layout.alignment: Qt.AlignHCenter
                                    Layout.fillWidth: true
                                    horizontalAlignment: Text.AlignHCenter
                                    text: modelData.nombre
                                    color: "#E2E8F0"
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                            }

                            MouseArea {
                                id: tarjeta
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: menu.lanzar(modelData.app)
                            }
                        }
                    }
                }

                Item { Layout.fillHeight: true }

                Text {
                    text: "Espacios de Trabajo"
                    color: menu.textoSuave
                    font.pixelSize: 11
                    font.bold: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Repeater {
                        model: menu.espacios
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 46
                            radius: 14
                            color: "#261E293B"
                            border.width: 1
                            border.color: "#33A855F7"

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 2
                                Text {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: "▣"
                                    color: "#C084FC"
                                    font.pixelSize: 12
                                }
                                Text {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: modelData.nombre
                                    color: "#CBD5E1"
                                    font.pixelSize: 10
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: menu.irAEspacio(modelData.nombre)
                            }
                        }
                    }
                }
            }
        }
    }
}
