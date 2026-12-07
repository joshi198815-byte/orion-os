import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Orion.Shell

// ORION OS — MENU ORION (centro de aplicaciones).
//
// No es un clon del menu Inicio: es un panel de busqueda con categorias y
// favoritos. Todo lo que muestra sale del modelo C++ AppLauncher, que solo
// conoce los .desktop realmente instalados:
//
//   * busqueda con ranking (exacto > prefijo > contiene > palabra clave)
//   * categorias derivadas de la clave Categories= de cada .desktop
//   * favoritos = entradas fijadas, persistidas en el perfil del usuario
//   * teclado: escribir busca, ↑/↓ mueve, Enter abre, Esc cierra
//   * clic derecho fija o quita del dock (mismo almacen, sin duplicar estado)
//
// La altura del panel se calcula con alturas de partes independientes para no
// crear un binding circular entre el Column y el ListView.
OrionSurface {
    id: launcher

    signal closeRequested()

    property var results: []
    property var categoryList: []
    property var favoriteEntries: []
    property string activeCategory: "todos"
    // Ultimo error REAL de una accion del sistema. No hay OK optimista: si el
    // camino del shell devuelve false o deja un motivo, se muestra ese texto.
    property string lastActionError: ""

    function reloadCategories() {
        categoryList = AppLauncherModel.categories();
    }

    function refresh() {
        results = AppLauncherModel.searchEntries(queryField.text, launcher.activeCategory, 60);
        favoriteEntries = AppLauncherModel.favorites();
    }

    // Ejecuta una accion del sistema por el MISMO camino que el menu de sesion:
    // SessionManager (systemd/logind) y LockManager (helper PAM setuid). No se
    // construye ningun comando ni se reimplementa la logica privilegiada.
    function runAction(entry) {
        launcher.lastActionError = "";
        var ok = false;
        switch (entry.action) {
        case "lock":
            if (!LockManager.available) {
                launcher.lastActionError = LockManager.status;
                return;
            }
            ok = LockManager.lock();
            if (!ok)
                launcher.lastActionError = LockManager.status;
            break;
        case "logout":
            ok = SessionManager.logout();
            break;
        case "restart-shell":
            ok = SessionManager.restartShell();
            break;
        case "reboot":
            ok = SessionManager.reboot();
            break;
        case "poweroff":
            ok = SessionManager.powerOff();
            break;
        default:
            launcher.lastActionError = qsTr("Acción desconocida: %1").arg(entry.action);
            return;
        }
        if (!ok && launcher.lastActionError === "")
            launcher.lastActionError = SessionManager.lastError !== ""
                    ? SessionManager.lastError
                    : qsTr("No se pudo ejecutar «%1».").arg(entry.name);
    }

    function openItem(entry) {
        if (!entry)
            return;
        // Las acciones del sistema no tienen Exec ni fila en el modelo: van por
        // runAction. Las apps siguen saliendo por AppLauncher::launch.
        if (entry.kind === "action") {
            launcher.runAction(entry);
            if (launcher.lastActionError === "")
                launcher.closeRequested();
            return;
        }
        AppLauncherModel.launch(entry.index);
        launcher.closeRequested();
    }

    // Altura de la lista: funcion pura de la cantidad de resultados. Nunca se
    // lee `list.height`, asi el Column no depende de su propio hijo.
    readonly property int resultsHeight: Math.min(
        Math.min(Theme.scale(300), Math.max(Theme.rowHeight,
            Theme.outputHeight - Theme.topBarHeight - Theme.scale(300))),
        Math.max(Theme.rowHeight,
            launcher.results.length * (Theme.rowHeight + Theme.spacingXs)))
    readonly property int favoritesHeight: (launcher.favoriteEntries.length > 0
                                            && queryField.text === "")
                                           ? Theme.rowHeight + Theme.spacingM : 0

    width: Theme.launcherWidth
    height: Math.min(Theme.launcherMaxHeight,
                     contentColumn.implicitHeight + Theme.spacingL * 2)
    focus: true

    onVisibleChanged: {
        if (visible) {
            queryField.text = "";
            launcher.activeCategory = "todos";
            // El error de la sesion anterior no sobrevive a la reapertura: si no,
            // un fallo viejo se leeria como consecuencia de la proxima accion.
            launcher.lastActionError = "";
            reloadCategories();
            refresh();
            queryField.forceActiveFocus();
        }
    }

    Column {
        id: contentColumn
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Theme.spacingL
        spacing: Theme.spacingM

        // --- Marca + cierre ------------------------------------------------
        Item {
            width: parent.width
            height: Theme.rowHeight

            Row {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.spacingS

                OrionIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    size: Theme.iconSize
                    glyph: Theme.glyph.orion
                    color: Theme.iceCyan
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("Menú ORION")
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.titleSize
                    font.bold: true
                    font.letterSpacing: 0.5
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: AppLauncherModel.count > 0
                          ? qsTr("%1 aplicaciones").arg(AppLauncherModel.count) : ""
                    color: Theme.muted
                    font.family: Theme.fontFamily
                    font.pixelSize: Theme.fontSizeXs
                }
            }

            OrionIconButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                glyph: Theme.glyph.close
                tooltip: qsTr("Cerrar (Esc)")
                onActivated: launcher.closeRequested()
            }
        }

        // --- Busqueda ------------------------------------------------------
        OrionTextField {
            id: queryField
            width: parent.width
            height: Theme.rowHeight
            placeholderText: qsTr("Buscar aplicaciones, acciones o categorías…")
            onTextChanged: launcher.refresh()
            onAccepted: {
                const row = list.currentIndex >= 0 && list.currentIndex < launcher.results.length
                            ? list.currentIndex : 0;
                launcher.openItem(launcher.results[row]);
            }
            Keys.onDownPressed: {
                if (list.count > 0) {
                    list.currentIndex = Math.min(list.count - 1, list.currentIndex + 1);
                    list.positionViewAtIndex(list.currentIndex, ListView.Contain);
                }
            }
            Keys.onUpPressed: {
                if (list.count > 0) {
                    list.currentIndex = Math.max(0, list.currentIndex - 1);
                    list.positionViewAtIndex(list.currentIndex, ListView.Contain);
                }
            }
            Keys.onEscapePressed: launcher.closeRequested()
        }

        // --- Categorias ----------------------------------------------------
        Flow {
            id: chips
            width: parent.width
            spacing: Theme.spacingXs

            Repeater {
                model: launcher.categoryList

                OrionChip {
                    required property var modelData
                    text: modelData.label + "  " + modelData.count
                    selected: launcher.activeCategory === modelData.id
                    onClicked: {
                        launcher.activeCategory = modelData.id;
                        launcher.refresh();
                        queryField.forceActiveFocus();
                    }
                }
            }
        }

        // --- Favoritos -----------------------------------------------------
        Column {
            width: parent.width
            height: launcher.favoritesHeight
            spacing: Theme.spacingXs

            Text {
                text: qsTr("FAVORITOS")
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: Math.max(8, Theme.fontSizeXs - 1)
                font.letterSpacing: 1.0
            }

            Row {
                spacing: Theme.spacingXs

                Repeater {
                    model: launcher.favoriteEntries

                    OrionIconButton {
                        required property var modelData
                        buttonSize: Theme.dockItemSize
                        iconSource: modelData.icon !== "" && modelData.icon.charAt(0) === "/"
                                    ? "file://" + modelData.icon : ""
                        glyph: Theme.glyph.apps
                        tooltip: modelData.name + qsTr(" · clic derecho: quitar")
                        onActivated: launcher.openItem(modelData)
                        onSecondaryActivated: {
                            AppLauncherModel.unpinFromDock(modelData.id);
                            launcher.refresh();
                        }
                    }
                }
            }
        }

        // --- Resultados ----------------------------------------------------
        ListView {
            id: list
            width: parent.width
            height: launcher.resultsHeight
            clip: true
            model: launcher.results
            spacing: Theme.spacingXs
            boundsBehavior: Flickable.StopAtBounds
            currentIndex: launcher.results.length > 0 ? 0 : -1

            delegate: Rectangle {
                id: rowItem
                required property int index
                required property var modelData

                width: list.width
                height: Theme.rowHeight
                radius: Theme.cornerRadius
                color: (itemHover.containsMouse || list.currentIndex === rowItem.index)
                       ? Theme.hoverFill : (modelData.pinned ? Theme.activeFill : "transparent")

                OrionIcon {
                    id: rowIcon
                    anchors.left: parent.left
                    anchors.leftMargin: Theme.spacingS
                    anchors.verticalCenter: parent.verticalCenter
                    size: Theme.iconSize
                    // Una accion del sistema no tiene icono de app: lleva el
                    // glifo de encendido, no el icono generico de aplicacion.
                    source: rowItem.modelData.kind !== "action"
                            && rowItem.modelData.icon !== ""
                            && rowItem.modelData.icon.charAt(0) === "/"
                            ? "file://" + rowItem.modelData.icon : ""
                    glyph: rowItem.modelData.kind === "action"
                           ? Theme.glyph.power : Theme.glyph.apps
                    color: rowItem.modelData.kind === "action"
                           ? Theme.electricBlue : Theme.text
                }

                Column {
                    anchors.left: rowIcon.right
                    anchors.leftMargin: Theme.spacingS
                    anchors.right: rowMeta.left
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 1

                    Text {
                        width: parent.width
                        text: rowItem.modelData.name
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeM
                        elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width
                        visible: text !== ""
                        // Una accion que no puede ejecutarse dice POR QUE en la
                        // propia fila: si el helper PAM no esta, se lee su
                        // status real en vez de dejar un boton que parece activo.
                        readonly property bool blocked:
                            rowItem.modelData.kind === "action"
                            && rowItem.modelData.requiresLock && !LockManager.available
                        text: blocked ? LockManager.status : rowItem.modelData.comment
                        color: blocked ? Theme.danger : Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                        elide: Text.ElideRight
                    }
                }

                Row {
                    id: rowMeta
                    anchors.right: parent.right
                    anchors.rightMargin: Theme.spacingM
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Theme.spacingXs

                    Text {
                        visible: rowItem.modelData.pinned
                        text: Theme.glyph.favorite
                        color: Theme.electricBlue
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                    }

                    // Marca explicita: esto NO es una aplicacion. Se dice con
                    // una palabra, no solo con el color.
                    Text {
                        visible: rowItem.modelData.kind === "action"
                        text: qsTr("ACCIÓN")
                        color: Theme.electricBlue
                        font.family: Theme.fontFamily
                        font.pixelSize: Math.max(8, Theme.fontSizeXs - 1)
                        font.letterSpacing: 0.8
                    }

                    Text {
                        visible: rowItem.modelData.kind !== "action"
                        text: rowItem.modelData.categoryLabel
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Math.max(8, Theme.fontSizeXs - 1)
                    }
                    Text {
                        visible: rowItem.modelData.kind === "action"
                        text: rowItem.modelData.categoryLabel
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Math.max(8, Theme.fontSizeXs - 1)
                    }
                }

                MouseArea {
                    id: itemHover
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    onClicked: (mouse) => {
                        // Clic derecho fija o quita del dock y de favoritos: es
                        // el mismo almacen persistido, no un estado paralelo.
                        // Una accion del sistema no se puede fijar (no tiene
                        // .desktop ni id en el modelo), asi que ahi no hace nada.
                        if (mouse.button === Qt.RightButton) {
                            if (parent.modelData.kind === "action")
                                return;
                            if (parent.modelData.pinned)
                                AppLauncherModel.unpinFromDock(parent.modelData.id);
                            else
                                AppLauncherModel.pinToDock(parent.modelData.id);
                            launcher.refresh();
                        } else {
                            launcher.openItem(parent.modelData);
                        }
                    }
                }
            }

            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        }

        // Un solo mensaje, con el motivo real: si no hay .desktop instalados lo
        // dice, y si la busqueda no encontro nada tambien.
        Text {
            width: parent.width
            visible: launcher.results.length === 0
            text: AppLauncherModel.count === 0
                  ? qsTr("No hay entradas .desktop instaladas en el sistema.")
                  : qsTr("Sin resultados para «%1» en esta categoría.").arg(queryField.text)
            color: Theme.muted
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        // Error real de la ultima accion del sistema ejecutada desde el menu.
        // Se muestra tal cual lo devuelve SessionManager/LockManager: nunca un
        // OK falso cuando systemd/logind o el helper PAM rechazan la accion.
        Text {
            width: parent.width
            visible: launcher.lastActionError !== ""
            text: launcher.lastActionError
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
        }

        Text {
            width: parent.width
            text: qsTr("↑↓ navegar · Enter abre · clic derecho fija al dock · Esc cierra")
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
            opacity: 0.7
        }
    }
}
