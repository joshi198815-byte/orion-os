import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — boton de texto del sistema de diseno (QtQuick.Controls).
//
// Existe por una razon concreta: `Button` de QtQuick.Controls sin `background`
// ni `contentItem` toma su aspecto del ESTILO activo (Basic / Fusion /
// org.kde.desktop), que se resuelve por entorno. En la imagen el estilo es
// Basic y en un host con plasma-integration puede ser otro, con otras metricas
// y otro indicador de foco. Este componente pinta el boton con tokens de
// Theme.qml y deja el estilo como detalle de implementacion.
//
// Mismo look que OrionActionButton (boton de acciones de notificacion), que es
// un Rectangle+MouseArea; este es la version control para casos que necesitan
// `enabled`, foco por teclado y `down`.
Button {
    id: control

    // El shell conecta acciones con `onActivated` en todo el arbol QML (paneles,
    // menus, dock). `Button` de Controls solo expone `clicked`, asi que sin esta
    // señal SettingsPanel.qml fallaba al cargar con
    //   Cannot assign to non-existent property "onActivated"
    // y el panel de ajustes quedaba sin tipo asignable (Main.qml:415). Se declara
    // aca, en el componente base, para no repetir la traduccion en cada uso.
    signal activated()

    onClicked: control.activated()

    property bool emphasized: false

    font.family: Theme.fontFamily
    font.pixelSize: Theme.fontSizeS
    padding: 0
    leftPadding: Theme.spacingM
    rightPadding: Theme.spacingM
    implicitHeight: Math.max(Theme.scale(26), Theme.fontSizeM + Theme.spacingM)
    implicitWidth: Math.max(Theme.scale(64),
                            contentItem.implicitWidth + Theme.spacingM * 2)

    background: Rectangle {
        radius: Theme.cornerRadius
        opacity: control.enabled ? 1.0 : 0.45
        color: {
            if (!control.enabled)
                return "transparent";
            if (control.down)
                return Theme.activeFill;
            if (control.hovered)
                return Theme.hoverFill;
            return control.emphasized ? Theme.activeFill : "transparent";
        }
        border.width: 1
        border.color: control.emphasized ? Theme.accent : Theme.divider
    }

    contentItem: Text {
        text: control.text
        color: control.enabled
               ? (control.emphasized ? Theme.iceCyan : Theme.text)
               : Theme.muted
        font: control.font
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
