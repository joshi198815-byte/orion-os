import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — panel contextual de ORIÓN (T2.5).
//
// El widget responde con datos REALES del sistema: cada rama de `responder()`
// lee una propiedad publicada por los servicios inyectados en main.cpp
// (SystemStatus, WindowTracker, VirtualDesktops, Settings). No hay respuestas
// prefabricadas ni texto de ejemplo: si el servicio no tiene el dato, la rama
// devuelve el motivo (`lastError`, `batteryReason`, ...) en vez de inventar un
// valor.
//
// Lo que este widget NO hace: conversación abierta ni envío a un modelo. No
// existe cliente de IA en el guest, así que la entrada solo resuelve el catálogo
// declarado en `comandos` y lo dice cuando no reconoce la consulta.
OrionSurface {
    id: orionPanel

    signal closeRequested()

    // Catálogo de consultas. Es la lista que recorre `responder()`; el test
    // `tests/unit/test_orion_widget.py` verifica que cada propiedad que tocan
    // las ramas exista en el servicio C++ correspondiente.
    readonly property var comandos: [
        { clave: "red", detalle: "estado de la conexión y la dirección IP" },
        { clave: "volumen", detalle: "nivel y silencio del audio" },
        { clave: "batería", detalle: "carga y motivo si no hay batería" },
        { clave: "brillo", detalle: "nivel de brillo y fuente del dato" },
        { clave: "ventanas", detalle: "ventanas abiertas ahora" },
        { clave: "escritorio", detalle: "escritorio virtual activo" },
        { clave: "equipo", detalle: "nombre y sistema del equipo" },
        { clave: "hora", detalle: "hora local del equipo" }
    ]

    property var conversacion: []

    width: Theme.sidePanelWidth
    height: Math.min(Theme.sidePanelMaxHeight, contenido.implicitHeight + Theme.spacingL * 2)

    function horaLocal() {
        var d = new Date();
        var hh = d.getHours() < 10 ? "0" + d.getHours() : "" + d.getHours();
        var mm = d.getMinutes() < 10 ? "0" + d.getMinutes() : "" + d.getMinutes();
        return hh + ":" + mm;
    }

    function agregar(quien, texto) {
        var lista = orionPanel.conversacion.slice();
        lista.push({ quien: quien, texto: texto });
        orionPanel.conversacion = lista;
    }

    // Resuelve una consulta contra los servicios vivos. Devuelve siempre texto
    // construido con datos leídos, nunca una constante de ejemplo.
    function responder(consulta) {
        var q = ("" + consulta).toLowerCase();
        if (q.indexOf("ayuda") !== -1) {
            var partes = [];
            for (var i = 0; i < comandos.length; i++)
                partes.push(comandos[i].clave + " — " + comandos[i].detalle);
            return partes.join("\n");
        }
        if (q.indexOf("red") !== -1 || q.indexOf("conex") !== -1) {
            if (SystemStatus.networkOnline)
                return qsTr("Red activa por %1 (%2).")
                    .arg(SystemStatus.networkInterface)
                    .arg(SystemStatus.networkAddress);
            return qsTr("Sin red: %1").arg(SystemStatus.lastError);
        }
        if (q.indexOf("volumen") !== -1 || q.indexOf("audio") !== -1) {
            if (!SystemStatus.audioAvailable)
                return qsTr("Audio sin backend (%1).").arg(SystemStatus.audioBackend);
            if (SystemStatus.muted)
                return qsTr("Audio silenciado (%1).").arg(SystemStatus.audioBackend);
            return qsTr("Volumen %1% en %2.")
                .arg(SystemStatus.volume)
                .arg(SystemStatus.audioBackend);
        }
        if (q.indexOf("bater") !== -1) {
            if (!SystemStatus.batteryPresent)
                return qsTr("Sin batería: %1").arg(SystemStatus.batteryReason);
            return qsTr("Batería %1%%%2")
                .arg(SystemStatus.batteryPercent)
                .arg(SystemStatus.batteryCharging ? qsTr(" (cargando)") : "");
        }
        if (q.indexOf("brillo") !== -1 || q.indexOf("pantalla") !== -1) {
            if (!SystemStatus.brightnessAvailable)
                return qsTr("Brillo no disponible: %1").arg(SystemStatus.brightnessReason);
            return qsTr("Brillo %1% (fuente %2).")
                .arg(SystemStatus.brightness)
                .arg(SystemStatus.hardwareSource);
        }
        if (q.indexOf("ventana") !== -1) {
            var total = WindowTracker.windows.length;
            if (total === 0)
                return qsTr("No hay ventanas abiertas.");
            var titulos = [];
            for (var w = 0; w < total && w < 5; w++) {
                var v = WindowTracker.windows[w];
                titulos.push(v.title ? v.title : qsTr("ventana sin título"));
            }
            return qsTr("%1 ventanas: %2").arg(total).arg(titulos.join(", "));
        }
        if (q.indexOf("escritorio") !== -1) {
            return qsTr("Escritorio %1 de %2.")
                .arg(VirtualDesktops.current + 1)
                .arg(VirtualDesktops.count);
        }
        if (q.indexOf("equipo") !== -1 || q.indexOf("host") !== -1) {
            return qsTr("%1 · %2 · NTP %3")
                .arg(Settings.staticHostname)
                .arg(Settings.timezone)
                .arg(Settings.ntpEnabled ? qsTr("activo") : qsTr("inactivo"));
        }
        if (q.indexOf("hora") !== -1) {
            return qsTr("Hora local %1 (%2).").arg(horaLocal()).arg(Settings.timezone);
        }
        return qsTr("No reconozco «%1». Escribí «ayuda» para ver las consultas que resuelvo.").arg(consulta);
    }

    function enviar() {
        var texto = entrada.text.trim();
        if (texto.length === 0)
            return;
        agregar(qsTr("Vos"), texto);
        agregar(qsTr("ORIÓN"), responder(texto));
        entrada.text = "";
    }

    Column {
        id: contenido
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingM

        Item {
            width: parent.width
            height: Theme.rowHeight

            Row {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.spacingS

                Rectangle {
                    width: Theme.scale(18)
                    height: Theme.scale(18)
                    radius: width / 2
                    color: Theme.orionViolet
                    anchors.verticalCenter: parent.verticalCenter
                }

                Text {
                    text: qsTr("ORIÓN")
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.titleSize
                    font.bold: true
                    font.letterSpacing: 1.0
                    anchors.verticalCenter: parent.verticalCenter
                }
            }

            OrionIconButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.glyph.close
                tooltip: qsTr("Cerrar")
                onActivated: orionPanel.closeRequested()
            }
        }

        // Respuesta de bienvenida con el estado real del equipo, no un saludo fijo.
        Text {
            width: parent.width
            text: orionPanel.conversacion.length === 0
                  ? qsTr("Consultas sobre este equipo. Escribí «ayuda» para ver el catálogo: %1")
                        .arg(orionPanel.comandos.length)
                  : qsTr("%1 mensajes en esta sesión").arg(orionPanel.conversacion.length)
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        Repeater {
            model: orionPanel.conversacion
            delegate: Column {
                required property var modelData
                width: contenido.width
                spacing: 2

                Text {
                    text: modelData.quien
                    color: modelData.quien === qsTr("ORIÓN") ? Theme.accent : Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                    font.bold: true
                }

                Text {
                    width: parent.width
                    text: modelData.texto
                    color: Theme.text
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeS
                }
            }
        }

        OrionTextField {
            id: entrada
            width: parent.width
            height: Theme.rowHeight
            placeholderText: qsTr("Consultá: red, volumen, batería, brillo, ventanas…")
            compact: true
            onAccepted: orionPanel.enviar()
        }

        OrionMenuRow {
            width: parent.width
            label: qsTr("Enviar")
            detail: qsTr("Resuelve el catálogo con datos del sistema")
            enabledAction: entrada.text.trim().length > 0
            onActivated: orionPanel.enviar()
        }
    }
}
