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

    // El panel se acota a Theme.sidePanelMaxHeight. Cuando el contenido no entra
    // (1920x1080 con la seccion Escritorio completa, los deslizadores del dock
    // quedaban fuera del marco) no habia ninguna senal de que hubiera mas abajo:
    // se veian "Servicios del sistema" y nada indicaba scroll. El indicador es
    // puro QtQuick (sin QtQuick.Controls) y solo aparece si hace falta.
    Rectangle {
        id: scrollHint
        readonly property real viewport: Math.max(1, flick.height - Theme.spacingL * 2)
        visible: flick.contentHeight > viewport + 1
        z: 2
        width: Theme.scale(3)
        height: Math.max(Theme.scale(24), viewport * viewport / Math.max(1, flick.contentHeight))
        radius: width / 2
        color: Theme.text
        opacity: 0.35
        x: settingsPanel.width - width - Theme.spacingXs
        y: Theme.spacingL + (viewport - height)
           * (flick.contentY / Math.max(1, flick.contentHeight - viewport))
    }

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

            // 5.3 del maestro: posicion del dock. El dock es horizontal, asi que
            // el backend solo acepta bottom/top; cualquier otra cosa se rechaza
            // con el motivo real en lastError. La fila muestra lo que quedó.
            OrionMenuRow {
                width: parent.width
                label: qsTr("Posición del dock")
                detail: Settings.dockPosition === "top" ? qsTr("arriba de la pantalla")
                                                       : qsTr("abajo de la pantalla")
                onActivated: Settings.setDockPosition(Settings.dockPosition === "top"
                                                      ? "bottom" : "top")
            }

            // 5.3 del maestro: tamaño y espaciado del dock. Los valores fuera de
            // rango los recorta el backend y lo dice por lastError; la fila
            // muestra el valor REALMENTE aplicado, no el que se pidió.
            OrionSliderRow {
                width: parent.width
                label: qsTr("Tamaño del dock")
                detail: qsTr("%1 % de lo oficial").arg(Math.round(Settings.dockScale * 100))
                from: 70
                to: 160
                stepSize: 5
                value: Math.round(Settings.dockScale * 100)
                onMoved: Settings.setDockScale(value / 100)
            }

            OrionSliderRow {
                width: parent.width
                label: qsTr("Espaciado del dock")
                detail: qsTr("%1 % de lo oficial").arg(Math.round(Settings.dockSpacing * 100))
                from: 50
                to: 200
                stepSize: 10
                value: Math.round(Settings.dockSpacing * 100)
                onMoved: Settings.setDockSpacing(value / 100)
            }

            // --- Servicios del sistema (PARTE 2) ------------------------------
            // Red, audio, energía y brillo leídos del host por SystemServices.
            // Cada fila muestra el dato real; si el host no expone el servicio,
            // se dice el motivo en vez de pintar un control inerte.
            Text {
                width: parent.width
                text: qsTr("Servicios del sistema")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
                font.bold: true
            }

            // Red
            Text {
                id: networkSection
                width: parent.width
                text: SystemServices.networkState.available
                      ? qsTr("Red · %1").arg(SystemServices.networkState.connection
                                             || SystemServices.networkState.device
                                             || qsTr("sin conexión"))
                      : qsTr("Red · no disponible")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
                elide: Text.ElideRight
            }
            Text {
                width: parent.width
                text: SystemServices.networkState.available
                      ? qsTr("%1 · conectividad %2 · %3")
                            .arg(SystemServices.networkState.device)
                            .arg(SystemServices.networkState.connectivity)
                            .arg(SystemServices.networkState.ipv4 || qsTr("sin IPv4"))
                      : SystemServices.networkState.detail
                color: SystemServices.networkState.available ? Theme.muted : Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            OrionMenuRow {
                width: parent.width
                label: qsTr("Desactivar la red")
                detail: SystemServices.networkState.tool
                enabled: SystemServices.networkState.tool !== ""
                onActivated: SystemServices.setNetworkEnabled(false)
            }

            // Audio
            Text {
                id: audioSection
                width: parent.width
                text: SystemServices.audioState.available
                      ? qsTr("Audio · %1 · volumen %2%")
                            .arg(SystemServices.audioState.server)
                            .arg(SystemServices.audioState.volumePercent)
                      : qsTr("Audio · no disponible")
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
                elide: Text.ElideRight
            }
            Text {
                width: parent.width
                text: SystemServices.audioState.available
                      ? (SystemServices.audioState.muted ? qsTr("silenciado") : qsTr("con sonido"))
                        + " · " + SystemServices.audioState.tool
                      : SystemServices.audioState.detail
                color: SystemServices.audioState.available ? Theme.muted : Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            Row {
                width: parent.width
                spacing: Theme.spacingS
                visible: SystemServices.audioState.available

                OrionButton {
                    text: qsTr("−5%")
                    onActivated: SystemServices.adjustAudioVolume(-5)
                }
                OrionButton {
                    text: qsTr("+5%")
                    onActivated: SystemServices.adjustAudioVolume(5)
                }
                OrionButton {
                    text: SystemServices.audioState.muted ? qsTr("Quitar silencio")
                                                          : qsTr("Silenciar")
                    onActivated: SystemServices.toggleAudioMute()
                }
            }

            // Energía y sesión
            Text {
                id: energySection
                width: parent.width
                text: SystemServices.powerState.battery
                      ? qsTr("Batería · %1% · %2")
                            .arg(SystemServices.powerState.percent)
                            .arg(SystemServices.powerState.status)
                      : qsTr("Energía · %1").arg(SystemServices.powerState.detail)
                color: Theme.text
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Row {
                width: parent.width
                spacing: Theme.spacingS

                OrionButton {
                    text: qsTr("Suspender")
                    // El verbo va por `systemctl` (SessionManager), no por la
                    // deteccion de `loginctl` de SystemServices: gatear con
                    // `capabilities` mataba el boton en un host con systemctl y
                    // sin loginctl. El fallo se informa por `lastError`.
                    onActivated: SessionManager.suspend()
                }
                OrionButton {
                    text: qsTr("Apagar")
                    onActivated: SessionManager.powerOff()
                }
            }
            Text {
                width: parent.width
                visible: SessionManager.lastError.length > 0
                text: SessionManager.lastError
                color: Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            Text {
                width: parent.width
                text: qsTr("Sesión logind · %1 · %2 · %3 sesión(es)")
                      .arg(SystemServices.powerState.session || qsTr("sin XDG_SESSION_ID"))
                      .arg(SystemServices.powerState.sessionState || qsTr("estado desconocido"))
                      .arg(SystemServices.powerState.sessions)
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            // Brillo y térmica (sysfs)
            Text {
                id: brightnessSection
                width: parent.width
                text: SystemServices.hardwareState.backlight
                      ? qsTr("Brillo · %1%").arg(SystemServices.hardwareState.percent)
                      : qsTr("Brillo · %1").arg(SystemServices.hardwareState.detail)
                color: SystemServices.hardwareState.backlight ? Theme.text : Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Row {
                width: parent.width
                spacing: Theme.spacingS
                visible: SystemServices.hardwareState.backlight

                OrionButton {
                    text: qsTr("−10%")
                    onActivated: SystemServices.setBrightness(
                                     Math.max(0, SystemServices.hardwareState.percent - 10))
                }
                OrionButton {
                    text: qsTr("+10%")
                    onActivated: SystemServices.setBrightness(
                                     Math.min(100, SystemServices.hardwareState.percent + 10))
                }
            }
            Text {
                width: parent.width
                text: SystemServices.hardwareState.thermal
                      ? qsTr("Térmica · %1 °C").arg(SystemServices.hardwareState.temperatureC.toFixed(1))
                      : qsTr("Térmica · sin /sys/class/thermal")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            Text {
                width: parent.width
                visible: SystemServices.lastError.length > 0
                text: SystemServices.lastError
                color: Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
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

            // Teclado y ratón (P15): dispositivos reales de /proc/bus/input/devices
            // y layout real de `localectl`. Los botones escriben por polkit y, si
            // el sistema rechaza, el mensaje es el stderr del comando.
            Text {
                id: inputSection
                width: parent.width
                text: SystemServices.inputState.available
                      ? qsTr("Teclado y ratón · %1/%2").arg(SystemServices.inputState.keyboards)
                                                       .arg(SystemServices.inputState.pointers)
                      : qsTr("Teclado y ratón · %1").arg(SystemServices.inputState.detail)
                color: SystemServices.inputState.available ? Theme.text : Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Text {
                width: parent.width
                visible: SystemServices.inputState.layout.length > 0
                text: qsTr("Distribución actual: %1").arg(SystemServices.inputState.layout)
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            Row {
                width: parent.width
                spacing: Theme.spacingS

                OrionButton {
                    text: qsTr("Teclado ES")
                    onActivated: SystemServices.setKeyboardLayout("es")
                }
                OrionButton {
                    text: qsTr("Teclado US")
                    onActivated: SystemServices.setKeyboardLayout("us")
                }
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

            // Actualizaciones (M12): conteo real de `apt-get -s upgrade` (simulacion
            // sin root) y antiguedad del indice en disco. El boton refresca con
            // `apt-get update` por polkit; si el sistema lo rechaza, el motivo que
            // se muestra es el stderr real del comando.
            Text {
                id: updatesSection
                width: parent.width
                text: qsTr("Actualizaciones · %1").arg(SystemServices.updatesState.detail)
                color: SystemServices.updatesState.available ? Theme.text : Theme.danger
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Text {
                width: parent.width
                visible: (SystemServices.updatesState.updatedAt || "").length > 0
                text: qsTr("Índice de paquetes: %1").arg(SystemServices.updatesState.updatedAt)
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            Text {
                width: parent.width
                visible: (SystemServices.updatesState.pending || []).length > 0
                text: qsTr("Pendientes: %1").arg((SystemServices.updatesState.pending || []).join(" · "))
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            OrionButton {
                // Asincrono: mientras `apt-get update` corre el boton queda
                // deshabilitado y avisa; el shell no se congela esperandolo.
                text: SystemServices.updatesRefreshing
                      ? qsTr("Buscando actualizaciones…")
                      : qsTr("Buscar actualizaciones")
                enabled: !SystemServices.updatesRefreshing
                onClicked: SystemServices.refreshUpdates()
            }

            // Bluetooth (P17, M5): adaptadores de /sys/class/bluetooth y estado de
            // rfkill. El boton escribe con `rfkill block|unblock` por polkit; si el
            // adaptador sigue bloqueado por hardware, se dice.
            Text {
                id: bluetoothSection
                width: parent.width
                text: qsTr("Bluetooth · %1").arg(SystemServices.bluetoothState.detail)
                color: SystemServices.bluetoothState.available ? Theme.text : Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Row {
                spacing: Theme.spacingS
                visible: SystemServices.bluetoothState.available
                OrionButton {
                    text: qsTr("Encender")
                    enabled: !SystemServices.bluetoothState.enabled
                    onClicked: SystemServices.setBluetoothEnabled(true)
                }
                OrionButton {
                    text: qsTr("Apagar")
                    enabled: SystemServices.bluetoothState.enabled
                    onClicked: SystemServices.setBluetoothEnabled(false)
                }
            }

            // Usuarios (P18, M9): cuentas humanas de /etc/passwd (UID 1000-59999
            // con shell real) y sesiones abiertas segun logind. Solo lectura: crear
            // o borrar cuentas no es algo que el panel haga hoy.
            Text {
                id: accountsSection
                width: parent.width
                text: qsTr("Usuarios · %1").arg(SystemServices.accountsState.detail)
                color: SystemServices.accountsState.available ? Theme.text : Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }

            // Seguridad y privacidad (P19, M10): AppArmor del kernel, cortafuegos
            // ufw y polkit. Lo que el host no expone se informa como tal.
            Text {
                id: securitySection
                width: parent.width
                text: qsTr("Seguridad · %1").arg(SystemServices.securityState.detail)
                color: SystemServices.securityState.available ? Theme.text : Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }

            // Aplicaciones (P20, M11): entradas .desktop instaladas, sin las
            // NoDisplay=true.
            Text {
                id: applicationsSection
                width: parent.width
                text: qsTr("Aplicaciones · %1").arg(SystemServices.applicationsState.detail)
                color: SystemServices.applicationsState.available ? Theme.text : Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Text {
                width: parent.width
                visible: (SystemServices.applicationsState.apps || []).length > 0
                text: (SystemServices.applicationsState.apps || []).join(" · ")
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            // Fondo de escritorio (P22, T2.3 / 5.1): las variantes son los archivos
            // que existen en la carpeta de fondos, no una lista escrita a mano.
            // Cada tarjeta muestra el fondo real y elegirla la persiste; el
            // escritorio y la pantalla de bloqueo la aplican al instante.
            Column {
                id: wallpaperSection
                width: parent.width
                spacing: Theme.spacingXs
                visible: (AssetPaths.wallpapers || []).length > 0
                Text {
                    width: parent.width
                    text: qsTr("Fondo de escritorio · %1").arg(Settings.wallpaper)
                    color: Theme.text
                    wrapMode: Text.WordWrap
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeSm
                }
                Flow {
                    width: parent.width
                    spacing: Theme.spacingS
                    Repeater {
                        model: AssetPaths.wallpapers
                        Column {
                            id: wallpaperCard
                            required property string modelData
                            readonly property bool active: Settings.wallpaper === modelData
                            width: 168
                            spacing: 4
                            Rectangle {
                                width: parent.width
                                height: 90
                                radius: Theme.cornerRadius
                                color: wallpaperCard.active
                                       ? Theme.activeFill
                                       : (wallpaperHover.hovered ? Theme.hoverFill : "transparent")
                                border.width: wallpaperCard.active ? 2 : 1
                                border.color: wallpaperCard.active ? Theme.accent : Theme.divider
                                Image {
                                    anchors.fill: parent
                                    anchors.margins: wallpaperCard.active ? 5 : 4
                                    source: AssetPaths.wallpaperFor(wallpaperCard.modelData)
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                    cache: true
                                }
                                HoverHandler {
                                    id: wallpaperHover
                                }
                                TapHandler {
                                    onTapped: Settings.setWallpaper(wallpaperCard.modelData)
                                }
                            }
                            Text {
                                width: parent.width
                                text: wallpaperCard.modelData.replace("ORION_OS_Wallpaper_", "")
                                color: wallpaperCard.active ? Theme.text : Theme.muted
                                elide: Text.ElideRight
                                font.family: Theme.fontFamily
                                font.pixelSize: Theme.fontSizeXs
                            }
                        }
                    }
                }
            }

            // Dispositivos (P21, M7 / 8.1): inventario de CPU, RAM, GPU y discos
            // leido de /proc/cpuinfo, /proc/meminfo, /sys/class/drm y /sys/block,
            // mas el panel (/sys/class/backlight) y el sensor termico. Solo
            // lectura: el panel no cambia hardware.
            Text {
                id: devicesSection
                width: parent.width
                text: qsTr("Dispositivos · %1").arg(SystemServices.hardwareState.inventory)
                color: Theme.text
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeSm
            }
            Text {
                width: parent.width
                visible: (SystemServices.hardwareState.disks || []).length > 0
                text: qsTr("Discos: %1").arg((SystemServices.hardwareState.disks || []).join(" · "))
                color: Theme.muted
                wrapMode: Text.WordWrap
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
            Text {
                width: parent.width
                text: qsTr("Kernel: %1 · %2")
                          .arg(SystemServices.hardwareState.kernel)
                          .arg(SystemServices.hardwareState.detail)
                color: Theme.muted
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

            // --- Información de ORION (M14) ---------------------------------
            // Solo lectura: versión del shell (context property `OrionVersion`,
            // main.cpp:478) y kernel real (systemservices.cpp:390). El nombre de
            // la imagen no lo expone el backend, así que no se muestra inventado.
            Text {
                id: orionInfo
                width: parent.width
                text: qsTr("ORION %1").arg(OrionVersion)
                color: Theme.text
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }

            Text {
                width: parent.width
                text: qsTr("Kernel · %1").arg(SystemServices.hardwareState.kernel)
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeXs
            }
        }
    }
}
