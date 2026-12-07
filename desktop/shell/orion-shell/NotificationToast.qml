import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — popup transitorio de notificacion (toast), apilable.
//
// Se dibuja en la superficie layer-shell `Toast` de Main.qml, no en la del
// overlay, y la diferencia es funcional, no estetica:
//  1. La superficie overlay solo existe mientras hay un panel abierto
//     (root.syncOverlay() la oculta al cerrar) y su fondo a pantalla completa se
//     come los clics: un toast ahi no se veria "sin abrir nada" ni dejaria pasar
//     el clic al escritorio.
//  2. El toast necesita reservar solo su banda inferior derecha; con el rol
//     overlay la superficie es de 1280x800 y tapa la barra y el dock.
// Lo que SI se reutiliza es el sistema de diseno: `OrionSurface` para el fondo
// de cada aviso, `OrionIconButton` para el cierre, `OrionActionButton` para las
// acciones y todos los tamanios/colores de `Theme`.
//
// PILA (no un solo aviso). El servidor mantiene hasta
// `NotificationServer::kMaxVisibleToasts` (3) avisos visibles —los mas nuevos
// arriba— y esta vista los dibuja tal cual los entrega en `Notifications.toasts`.
// Cada aviso tiene su propio `id`: al expirar uno, el servidor lo saca de la
// pila y el resto se reacomoda en el siguiente frame. No hay animacion ni
// temporizador por aviso: la vida la lleva el modelo (un solo lugar), asi el
// aviso en pantalla y la razon que viaja en `NotificationClosed` (1 = expirada)
// no pueden discrepar y no puede quedar un timer duplicado apuntando a un id ya
// muerto.
Item {
    id: toast

    // id del aviso que se toco. El consumidor resuelve la fila con
    // `Notifications.indexForId(id)`.
    signal closeRequested(int id)
    // Clic sobre el cuerpo: el consumidor abre el centro y dispara, si existe,
    // la accion implicita de ESA notificacion.
    signal activated(int id)
    signal actionRequested(int id, string key)

    // Pila visible, del mas nuevo al mas viejo (indice 0 = arriba).
    readonly property var stack: Notifications.toasts

    implicitWidth: Math.min(Theme.scale(380), Theme.sidePanelWidth)
    implicitHeight: column.implicitHeight
    width: implicitWidth
    height: implicitHeight

    Column {
        id: column
        width: parent.width
        spacing: Theme.spacingS

        Repeater {
            model: toast.stack

            delegate: OrionSurface {
                id: card

                // `modelData` es la entrada {id, appName, summary, body,
                // actions, hasActions, timeoutMs} que armo NotificationServer::toasts().
                required property var modelData

                // Acciones etiquetadas de ESTE aviso. "default" queda fuera: es
                // la accion implicita del clic sobre el cuerpo, no un boton.
                readonly property var buttons: {
                    const list = card.modelData.actions;
                    const result = [];
                    for (let i = 0; i < list.length; ++i) {
                        const entry = list[i];
                        if (!entry.isDefault)
                            result.push(entry);
                    }
                    return result;
                }

                width: column.width
                height: content.implicitHeight + Theme.spacingM * 2

                // Clic en el cuerpo (fuera de los botones): abre el centro.
                MouseArea {
                    anchors.fill: parent
                    z: -1
                    onClicked: toast.activated(card.modelData.id)
                }

                Column {
                    id: content
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Theme.spacingM
                    spacing: Theme.spacingXs

                    Item {
                        width: parent.width
                        height: Math.max(Theme.scale(20), Theme.fontSizeXs + Theme.spacingXs)

                        Text {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - closeButton.width - Theme.spacingS
                            text: card.modelData.appName !== ""
                                  ? card.modelData.appName
                                  : qsTr("Notificación")
                            color: Theme.muted
                            font.family: Theme.fontFamily
                            font.pixelSize: Theme.fontSizeXs
                            elide: Text.ElideRight
                        }

                        OrionIconButton {
                            id: closeButton
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            glyph: Theme.glyph.close
                            tooltip: qsTr("Descartar")
                            // Descartar el aviso NO borra la notificacion: queda
                            // en el centro. Se apaga el popup, no el hecho.
                            onActivated: toast.closeRequested(card.modelData.id)
                        }
                    }

                    Text {
                        width: parent.width
                        visible: card.modelData.summary !== ""
                        text: card.modelData.summary
                        color: Theme.text
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeS
                        font.bold: true
                        wrapMode: Text.WordWrap
                        elide: Text.ElideRight
                        maximumLineCount: 2
                    }

                    Text {
                        width: parent.width
                        visible: card.modelData.body !== ""
                        text: card.modelData.body
                        color: Theme.muted
                        font.family: Theme.fontFamily
                        font.pixelSize: Theme.fontSizeXs
                        wrapMode: Text.WordWrap
                        elide: Text.ElideRight
                        maximumLineCount: 3
                    }

                    Row {
                        width: parent.width
                        spacing: Theme.spacingXs
                        height: card.buttons.length > 0
                                ? Math.max(Theme.scale(24), Theme.fontSizeXs + Theme.spacingM) : 0
                        visible: card.buttons.length > 0

                        Repeater {
                            model: card.buttons

                            OrionActionButton {
                                required property var modelData
                                label: modelData.label
                                onActivated: toast.actionRequested(card.modelData.id,
                                                                   modelData.key)
                            }
                        }
                    }
                }
            }
        }
    }
}
