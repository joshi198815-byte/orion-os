import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as P5Support

// Panel de configuración de ORION OS.
//
// Contrato: NINGUNA fila inventa datos. Cada sección declara
//   leer    -> comando orion-* que devuelve el estado real (sale impreso en pantalla)
//   aplicar -> comando orion-* que cambia el estado (pkexec cuando necesita root)
// Los binarios viven en /usr/local/bin y son los que instala el perfil
// (orion-profile/airootfs/usr/local/bin). El contrato ejecutable está en
// tests/test_configuracion_panel.py: falla si una fila no tiene leer+aplicar
// o si un binario citado no existe en el perfil.
PlasmoidItem {
    id: raiz

    readonly property color azul: "#2f7dff"
    readonly property color textoSuave: "#9fb4d6"

    // Cada fila = una sección real del sistema.
    readonly property var secciones: [
        {
            "id": "seguridad",
            "titulo": "Seguridad y firewall",
            "icono": "security-high",
            "leer": "orion-firewall --estado",
            "aplicar": "pkexec orion-firewall --activar",
            "accion": "Activar firewall"
        },
        {
            "id": "copias",
            "titulo": "Copias y punto de restauración",
            "icono": "document-save-all",
            "leer": "orion-copias --listar",
            "aplicar": "pkexec orion-copias --crear panel",
            "accion": "Crear copia"
        },
        {
            "id": "drivers",
            "titulo": "Controladores de vídeo",
            "icono": "video-display",
            "leer": "orion-drivers --detectar",
            "aplicar": "pkexec orion-drivers --instalar",
            "accion": "Instalar controlador"
        },
        {
            "id": "actualizaciones",
            "titulo": "Actualizaciones del sistema",
            "icono": "system-software-update",
            "leer": "orion-actualizar --estado",
            "aplicar": "orion-actualizar --aplicar",
            "accion": "Actualizar ahora"
        },
        {
            "id": "apariencia",
            "titulo": "Fondo de escritorio",
            "icono": "preferences-desktop-wallpaper",
            "leer": "orion-wallpaper --estado",
            "aplicar": "orion-wallpaper",
            "accion": "Aplicar fondo de ORION"
        },
        {
            "id": "energia",
            "titulo": "Energía",
            "icono": "system-shutdown",
            "leer": "orion-energia --estado",
            "aplicar": "orion-energia reiniciar",
            "accion": "Reiniciar equipo"
        }
    ]

    property var salidas: ({})
    property string ultimoComando: ""

    P5Support.DataSource {
        id: ejecutor
        engine: "executable"
        connectedSources: []
        onNewData: function (source, data) {
            var copia = raiz.salidas
            copia[source] = (data["stdout"] || "") + (data["stderr"] || "")
            raiz.salidas = copia
            disconnectSource(source)
        }
    }

    function correr(comando) {
        if (!comando || comando.length === 0) {
            return
        }
        raiz.ultimoComando = comando
        ejecutor.connectSource(comando)
    }

    preferredRepresentation: compactRepresentation

    // El click lo maneja un MouseArea (mismo patron probado del menu): con el
    // ToolButton solo, el click dejaba foco y tooltip pero el popup no se abria
    // (medido en el live 1.0.0: captura con tooltip de 2% y panel ausente).
    compactRepresentation: Item {
        implicitWidth: 34
        implicitHeight: 34

        PlasmaComponents.ToolButton {
            anchors.fill: parent
            icon.name: "preferences-system"
            text: "Configuración"
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: raiz.expanded = !raiz.expanded
        }
    }

    fullRepresentation: Rectangle {
        // Tamano explicito: un ColumnLayout con Repeater no siempre calcula su
        // implicitHeight, y el popup salia vacio (el click no cambiaba la
        // captura mas alla del tooltip).
        visible: raiz.expanded
        implicitWidth: 440
        implicitHeight: 540
        color: "transparent"

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 10
            spacing: 6

            PlasmaComponents.Label {
                text: "Configuración de ORION"
                color: "white"
                font.pixelSize: 15
                font.weight: Font.DemiBold
            }

            Repeater {
                model: raiz.secciones
                delegate: Rectangle {
                    required property var modelData
                    readonly property string lectura: raiz.salidas[modelData.leer] || ""
                    Layout.fillWidth: true
                    implicitWidth: 420
                    implicitHeight: 68
                    radius: 8
                    color: Qt.rgba(0.10, 0.14, 0.26, 0.85)
                    border.width: 1
                    border.color: Qt.rgba(0.25, 0.35, 0.55, 0.55)

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            PlasmaComponents.Label {
                                text: modelData.titulo
                                color: "white"
                                font.pixelSize: 13
                                font.weight: Font.DemiBold
                            }
                            Item { Layout.fillWidth: true }
                            PlasmaComponents.Button {
                                text: "Ver estado"
                                onClicked: raiz.correr(modelData.leer)
                            }
                            PlasmaComponents.Button {
                                text: modelData.accion
                                highlighted: true
                                onClicked: raiz.correr(modelData.aplicar)
                            }
                        }

                        PlasmaComponents.Label {
                            Layout.fillWidth: true
                            text: lectura.length > 0 ? lectura.trim().split("\n").slice(-4).join(" | ")
                                                     : "Sin leer todavía — pulsa «Ver estado»."
                            color: raiz.textoSuave
                            font.pixelSize: 11
                            elide: Text.ElideRight
                            maximumLineCount: 2
                            wrapMode: Text.NoWrap
                        }
                    }
                }
            }

            PlasmaComponents.Button {
                text: "Cerrar"
                onClicked: raiz.expanded = false
            }
        }
    }
}
