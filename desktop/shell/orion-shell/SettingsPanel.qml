import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — Configuración del sistema (componente #10 del Desktop MVP).
//
// Todo lo que muestra este panel lo publica SettingsService: nombre del equipo
// (`hostnamectl` / `/etc/hostname`), zona horaria (`timedatectl` / enlace de
// `/etc/localtime`), NTP (`timedatectl`), y las preferencias del propio shell
// persistidas en settings.json.
//
// Si el sistema rechaza una escritura (polkit, comando ausente), el panel
// muestra el stderr real en rojo y NO cierra: no hay estado optimista.
OrionSurface {
    id: settingsPanel

    signal closeRequested()

    width: Math.min(Theme.launcherWidth, Theme.sidePanelWidth * 2)
    height: Math.min(column.implicitHeight + Theme.spacingL * 2, Theme.sidePanelMaxHeight)

    // Copia local del nombre que el usuario está escribiendo: se envía al
    // sistema sólo al confirmar, para no disparar hostnamectl por tecla.
    property string draftName: Settings.staticHostname
    // Zona que el usuario está escribiendo. Se aplica al confirmar y se valida
    // contra /usr/share/zoneinfo en el backend, no en el QML.
    property string draftZone: Settings.timezone
    property bool editingName: false

    Component.onCompleted: {
        draftName = Settings.staticHostname;
        draftZone = Settings.timezone;
    }

    Connections {
        target: Settings
        function onChanged() {
            if (!settingsPanel.editingName)
                settingsPanel.draftName = Settings.staticHostname;
            settingsPanel.draftZone = Settings.timezone;
        }
    }

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.margins: Theme.spacingL
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: column
            width: flick.width
            spacing: Theme.spacingM

            // --- Cabecera ---------------------------------------------------
            Item {
                width: parent.width
                height: Theme.rowHeight

                Column {
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2

                    Text {
                        text: qsTr("Configuración")
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.titleSize
                        font.bold: true
                    }

                    Text {
                        text: Settings.systemSummary
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                        elide: Text.ElideRight
                        width: flick.width - Theme.scale(40)
                    }
                }

                OrionIconButton {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    glyph: Theme.glyph.close
                    tooltip: qsTr("Cerrar")
                    onActivated: settingsPanel.closeRequested()
                }
            }

            // --- Nombre del equipo ------------------------------------------
            Text {
                width: parent.width
                text: qsTr("Nombre del equipo")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                font.bold: true
            }

            Row {
                width: parent.width
                spacing: Theme.spacingS

                Rectangle {
                    width: parent.width - applyName.width - Theme.spacingS
                    height: Theme.rowHeight
                    radius: Theme.cornerRadius
                    color: Theme.deepSpace
                    border.width: nameField.activeFocus ? 1 : 0
                    border.color: Theme.accent

                    TextInput {
                        id: nameField
                        anchors.fill: parent
                        anchors.leftMargin: Theme.spacingM
                        anchors.rightMargin: Theme.spacingM
                        verticalAlignment: TextInput.AlignVCenter
                        text: settingsPanel.draftName
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeS
                        selectByMouse: true
                        onTextEdited: {
                            settingsPanel.editingName = true;
                            settingsPanel.draftName = text;
                        }
                        onActiveFocusChanged: {
                            if (!activeFocus)
                                settingsPanel.editingName = false;
                        }
                        Keys.onReturnPressed: applyName.activated()
                    }
                }

                OrionIconButton {
                    id: applyName
                    glyph: Theme.glyph.check
                    tooltip: qsTr("Aplicar nombre (hostnamectl)")
                    onActivated: {
                        Settings.setHostname(settingsPanel.draftName);
                        settingsPanel.editingName = false;
                    }
                }
            }

            Text {
                width: parent.width
                visible: !Settings.isValidHostname(settingsPanel.draftName)
                text: qsTr("Nombre inválido: letras, dígitos y guiones (RFC 1123)")
                color: Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            Rectangle {
                width: parent.width
                height: 1
                color: Theme.divider
            }

            // --- Hora y zona horaria ----------------------------------------
            Text {
                width: parent.width
                text: qsTr("Hora y zona horaria")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                font.bold: true
            }

            Row {
                width: parent.width
                spacing: Theme.spacingS

                Rectangle {
                    width: parent.width - applyZone.width - Theme.spacingS
                    height: Theme.rowHeight
                    radius: Theme.cornerRadius
                    color: Theme.deepSpace
                    border.width: zoneField.activeFocus ? 1 : 0
                    border.color: Theme.accent

                    TextInput {
                        id: zoneField
                        anchors.fill: parent
                        anchors.leftMargin: Theme.spacingM
                        anchors.rightMargin: Theme.spacingM
                        verticalAlignment: TextInput.AlignVCenter
                        text: settingsPanel.draftZone
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeS
                        selectByMouse: true
                        onTextEdited: settingsPanel.draftZone = text
                        Keys.onReturnPressed: applyZone.activated()
                    }
                }

                OrionIconButton {
                    id: applyZone
                    glyph: Theme.glyph.check
                    tooltip: qsTr("Aplicar zona (timedatectl set-timezone)")
                    onActivated: Settings.setTimezone(settingsPanel.draftZone)
                }
            }

            // Catálogo real: /usr/share/zoneinfo/zone.tab. La posición se calcula
            // en la propia expresión: una `property` declarada en la Column no es
            // visible desde las filas (el binding se resuelve en el contexto del
            // componente raíz y Qt aborta con "zoneIndex is not defined").
            Text {
                width: parent.width
                text: Settings.availableTimezones.indexOf(Settings.timezone) >= 0
                      ? qsTr("%1 zonas en el catálogo · la activa ocupa la posición %2")
                            .arg(Settings.availableTimezones.length)
                            .arg(Settings.availableTimezones.indexOf(Settings.timezone) + 1)
                      : qsTr("%1 zonas en el catálogo · la zona activa no figura en zone.tab")
                            .arg(Settings.availableTimezones.length)
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            // --- NTP ---------------------------------------------------------
            OrionMenuRow {
                width: parent.width
                label: qsTr("Sincronizar hora por NTP")
                detail: Settings.ntpEnabled ? qsTr("activo en timedatectl")
                                            : qsTr("inactivo · la hora puede desviarse")
                onActivated: Settings.setNtp(!Settings.ntpEnabled)
            }

            Rectangle {
                width: parent.width
                height: 1
                color: Theme.divider
            }

            // --- Preferencias del escritorio --------------------------------
            Text {
                width: parent.width
                text: qsTr("Escritorio")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                font.bold: true
            }

            OrionMenuRow {
                width: parent.width
                label: qsTr("Reloj en formato 24 h")
                detail: Settings.time24h ? qsTr("18:45") : qsTr("6:45 PM")
                onActivated: Settings.setTime24h(!Settings.time24h)
            }

            OrionMenuRow {
                width: parent.width
                label: qsTr("Animaciones")
                detail: Settings.animationsEnabled ? qsTr("transiciones activas")
                                                   : qsTr("sin transiciones")
                onActivated: Settings.setAnimationsEnabled(!Settings.animationsEnabled)
            }

            OrionMenuRow {
                width: parent.width
                label: qsTr("Ocultar el dock automáticamente")
                detail: Settings.dockAutohide ? qsTr("visible al acercar el puntero")
                                              : qsTr("siempre visible")
                onActivated: Settings.setDockAutohide(!Settings.dockAutohide)
            }

            // --- Diagnóstico -------------------------------------------------
            Text {
                width: parent.width
                visible: Settings.lastAction.length > 0 && Settings.lastError.length === 0
                text: qsTr("Aplicado: %1").arg(Settings.lastAction)
                color: Theme.iceCyan
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            Text {
                width: parent.width
                visible: Settings.lastError.length > 0
                text: Settings.lastError
                color: Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            Text {
                width: parent.width
                text: qsTr("Este host puede cambiar: %1").arg(Settings.capabilities.join(" · "))
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            Text {
                width: parent.width
                text: Settings.preferencesPath()
                color: Theme.muted
                elide: Text.ElideMiddle
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
        }
    }
}
