import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — popup transitorio de notificacion (toast).
//
// Se dibuja en la superficie layer-shell `Toast` de Main.qml, no en la del
// overlay, y la diferencia es funcional, no estetica:
//  1. La superficie overlay solo existe mientras hay un panel abierto
//     (root.syncOverlay() la oculta al cerrar) y su fondo a pantalla completa se
//     come los clics: un toast ahi no se veria "sin abrir nada" ni dejaria pasar
//     el clic al escritorio.
//  2. El toast necesita reservar solo su banda inferior derecha; con el rol
//     overlay la superficie es de 1280x800 y tapa la barra y el dock.
// Lo que SI se reutiliza es el sistema de diseno: `OrionSurface` para el fondo,
// `OrionIconButton` para el cierre, `OrionActionButton` para las acciones y
// todos los tamanios/colores de `Theme`.
//
// El tiempo de vida lo lleva el servidor (NotificationServer::resolveTimeout):
// este archivo NO corre un Timer propio, asi el aviso en pantalla y la razon que
// viaja en NotificationClosed (1 = expirada) no pueden discrepar.
OrionSurface {
    id: toast

    signal closeRequested()
    // Clic sobre el cuerpo: el consumidor abre el centro y dispara, si existe,
    // la accion implicita de la notificacion.
    signal activated()

    // Acciones etiquetadas de la notificacion mostrada. "default" queda fuera:
    // es la accion implicita del clic sobre el cuerpo, no un boton.
    readonly property var buttons: {
        const list = Notifications.toastActions;
        const result = [];
        for (let i = 0; i < list.length; ++i) {
            const entry = list[i];
            if (!entry.isDefault)
                result.push(entry);
        }
        return result;
    }

    width: Math.min(Theme.scale(380), Theme.sidePanelWidth)
    height: content.implicitHeight + Theme.spacingM * 2

    // Clic en el cuerpo (fuera de los botones): abre el centro.
    MouseArea {
        anchors.fill: parent
        z: -1
        onClicked: toast.activated()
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
                text: Notifications.toastAppName !== ""
                      ? Notifications.toastAppName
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
                // Descartar el aviso NO borra la notificacion: queda en el
                // centro. Se apaga el popup, no el hecho.
                onActivated: {
                    Notifications.hideToast();
                    toast.closeRequested();
                }
            }
        }

        Text {
            width: parent.width
            visible: Notifications.toastSummary !== ""
            text: Notifications.toastSummary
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
            visible: Notifications.toastBody !== ""
            text: Notifications.toastBody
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
            height: toast.buttons.length > 0
                    ? Math.max(Theme.scale(24), Theme.fontSizeXs + Theme.spacingM) : 0
            visible: toast.buttons.length > 0

            Repeater {
                model: toast.buttons

                OrionActionButton {
                    required property var modelData
                    label: modelData.label
                    onActivated: {
                        Notifications.invokeAction(Notifications.indexForId(Notifications.toastId),
                                                   modelData.key);
                        toast.closeRequested();
                    }
                }
            }
        }
    }
}
