import QtQuick
import QtQuick.Controls
import Orion.Shell

// ORION OS — fila de control continuo (volumen, brillo).
// `enabledControl` en false deja el control atenuado y `detail` dice por que
// no hay backend. No se pinta un deslizador que no hace nada.
Column {
    id: row

    property string label: ""
    property real value: 0
    property bool enabledControl: true
    property string detail: ""
    property string trailingGlyph: ""
    // Rango y paso del control. El consumidor fija estos valores (p. ej. el
    // tamano del dock va de 70 a 160 %); sin declararlos, fijarlos en QML era
    // un error de propiedad inexistente y el deslizador quedaba con 0..100 fijo.
    property real from: 0
    property real to: 100
    property real stepSize: 1

    signal moved(real value)
    signal trailingActivated()

    width: parent ? parent.width : 0
    spacing: Theme.spacingXs

    Row {
        id: header
        width: row.width
        spacing: Theme.spacingS

        Text {
            id: labelText
            text: row.label
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
            anchors.verticalCenter: parent.verticalCenter
        }

        // El hueco se calcula con los anchos REALES de los textos; con una
        // constante (era `row.width - scale(150)`) la etiqueta del valor se
        // salia del ancho disponible y se recortaba ("1(" en vez de "100 %").
        Item {
            width: Math.max(0, header.width
                               - labelText.implicitWidth
                               - (trailingText.visible ? trailingText.implicitWidth : 0)
                               - valueText.implicitWidth
                               - header.spacing * (trailingText.visible ? 3 : 2))
            height: 1
        }

        Text {
            id: trailingText
            text: row.trailingGlyph
            visible: row.trailingGlyph !== ""
            color: row.enabledControl ? Theme.text : Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeS
            anchors.verticalCenter: parent.verticalCenter

            MouseArea {
                anchors.fill: parent
                enabled: row.enabledControl
                onClicked: row.trailingActivated()
            }
        }

        Text {
            id: valueText
            // T7: sin backend no se muestra un porcentaje de relleno. El valor solo
            // se pinta cuando el control esta habilitado; si no, "no disponible" y
            // el motivo real viaja en `detail` (p.ej. "Sin control de brillo: ...").
            text: row.enabledControl ? Math.round(row.value) + "%" : qsTr("no disponible")
            color: Theme.muted
            font.family: Theme.fontFamily
            font.pixelSize: Theme.fontSizeXs
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    Slider {
        id: slider

        width: row.width
        from: row.from
        to: row.to
        stepSize: row.stepSize
        value: row.value
        enabled: row.enabledControl
        opacity: row.enabledControl ? 1.0 : 0.45
        onMoved: {
            row.moved(value)
            // El consumidor puede recortar el valor (el backend acota el tamano
            // del dock). Arrastrar rompe el binding de `value`, asi que se
            // re-sincroniza aqui: sin esto el control quedaria mostrando el
            // numero que el puntero pidio y no el que el sistema aplico.
            slider.value = row.value
        }

        // Pista y tirador con tokens del sistema de diseno. Sin estas dos
        // propiedades el aspecto del Slider lo decide el estilo de turno
        // (Basic/Fusion/desktop), que se resuelve por entorno: mismo QML,
        // distinto guest. Es el unico control del shell que arrastraba esa
        // dependencia ademas de los botones de la pantalla de bloqueo.
        background: Rectangle {
            x: slider.leftPadding
            y: slider.topPadding + slider.availableHeight / 2 - height / 2
            width: slider.availableWidth
            height: Theme.scale(3)
            radius: height / 2
            color: Theme.divider

            Rectangle {
                width: slider.visualPosition * parent.width
                height: parent.height
                radius: parent.height / 2
                color: row.enabledControl ? Theme.accent : Theme.muted
            }
        }

        handle: Rectangle {
            x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
            y: slider.topPadding + slider.availableHeight / 2 - height / 2
            implicitWidth: Theme.scale(12)
            implicitHeight: Theme.scale(12)
            radius: width / 2
            color: slider.pressed ? Theme.iceCyan
                                  : (row.enabledControl ? Theme.accent : Theme.muted)
            border.width: 1
            border.color: Theme.deepSpace
        }
    }

    Text {
        width: row.width
        text: row.detail
        color: row.enabledControl ? Theme.muted : Theme.danger
        wrapMode: Text.WordWrap
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSizeXs
    }
}
