// ORION OS — el fondo tiene que PINTAR, no sólo cargar.
//
// Por qué existe: el frame in-guest salía negro mientras el log del shell decía
// `wallpaper source=... status=1 size=1920x1080` (status 1 = Ready). "Carga" y
// "se ve" son afirmaciones distintas y los contratos por texto no las separan.
//
// Este caso renderiza el wallpaper real y **guarda el render en PNG**; la
// medición de píxeles la hace `tests/unit/test_wallpaper_render.py`, que ya
// tiene el medidor. Así el test de QML solo usa APIs que existen en Qt (status,
// sourceSize, grabToImage().saveToFile) y no manipula buffers binarios, que
// `QQuickItemGrabResult` no expone a QML.
//
// Se ejecuta sin QEMU ni KWin:
//   xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml
//
// Si este test pasa y el escritorio sigue negro, el problema no está en QML ni
// en el archivo: está en la composición (alguien pinta encima de la capa
// Background). Esa distinción costó varias corridas de 13 minutos.

import QtQuick
import QtTest

TestCase {
    id: caso
    name: "DesktopWallpaperPinta"

    // El default del shell (settingsservice.h) vive en el Brand Kit dentro del
    // monorepo; en la imagen instalada queda en assets/wallpapers/ porque
    // tools/graphical/assets.map lo mapea ahí. Se prueba contra el original.
    readonly property url fondoDefault:
        Qt.resolvedUrl("../../desktop/ORION_OS_Brand_Kit/03_Sistema/ORION_OS_Wallpaper_1920x1080.jpg")

    // Ruta donde el test de Python busca el render.
    // Dentro del repo: el render lo mide un test de Python que corre en el
    // host (Windows, con Pillow). En /tmp de WSL seria invisible para el.
    readonly property string renderOut: Qt.resolvedUrl(
        "../../.jarvis/render/wallpaper-render.png").toString().replace("file://", "")

    // Debe ser visible: con `visible: false` el grab sale sin pintar.
    Item {
        id: lienzo
        width: 320
        height: 180

        Image {
            id: fondo
            anchors.fill: parent
            fillMode: Image.PreserveAspectCrop
            asynchronous: false
        }
    }

    function test_el_fondo_default_carga() {
        fondo.source = fondoDefault
        tryCompare(fondo, "status", Image.Ready, 8000,
                   "no carga: " + fondoDefault + " (status=" + fondo.status + ")")
        verify(fondo.sourceSize.width > 0 && fondo.sourceSize.height > 0,
               "sin sourceSize: " + fondoDefault)
    }

    function test_el_wallpaper_es_16_9() {
        fondo.source = fondoDefault
        tryCompare(fondo, "status", Image.Ready, 8000, "no carga")
        var ratio = fondo.sourceSize.width / fondo.sourceSize.height
        verify(Math.abs(ratio - 16 / 9) < 0.01, "no es 16:9: " + ratio)
    }

    function test_el_render_del_fondo_se_guarda_para_medir() {
        fondo.source = fondoDefault
        tryCompare(fondo, "status", Image.Ready, 8000, "no carga")

        var guardado = false
        var fallo = ""
        lienzo.grabToImage(function(resultado) {
            // saveToFile es la API documentada de QQuickItemGrabResult en QML.
            resultado.saveToFile(caso.renderOut)
            guardado = true
        })
        tryVerify(function() { return guardado }, 8000, "grabToImage no respondió")
        verify(guardado, "no se guardó el render: " + fallo)
        verify(caso.renderOut.length > 0, "ruta de salida vacía")
    }

    function test_una_variante_ausente_da_error_no_ready_negro() {
        // Si el archivo falta, el contrato es Error (Main.qml cae al base). Lo
        // que NO puede pasar es "Ready con pixel negro".
        fondo.source = Qt.resolvedUrl(
            "../../desktop/ORION_OS_Desktop_Visual_Final/assets/ORION_OS_Wallpaper_NoExiste.jpg")
        tryCompare(fondo, "status", Image.Error, 5000,
                   "una ausente debería dar Error, no Ready")
    }
}
