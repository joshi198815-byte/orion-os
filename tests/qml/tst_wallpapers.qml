// ORION OS — fondos de escritorio decodificados por Qt, no solo por el test.
//
// `tests/unit/test_wallpapers.py` verifica el archivo en disco (cabecera JPEG,
// medidas, que no este deformado). Eso no prueba que Qt pueda decodificarlo ni
// que el tamano que reporta sea el que el escritorio va a pintar. Este caso
// carga cada variante con un `Image` real y exige `status === Image.Ready` y
// `sourceSize` 1920x1080.
//
// Se ejecuta con:
//   xvfb-run -a /usr/lib/qt6/bin/qmltestrunner -input tests/qml

import QtQuick
import QtTest

TestCase {
    id: caso
    name: "Wallpapers"

    // Misma carpeta que enumera el shell (`AssetPaths::wallpapers`).
    readonly property url carpetaFondos: Qt.resolvedUrl("../../desktop/ORION_OS_Desktop_Visual_Final/assets/")

    readonly property var variantes: [
        "ORION_OS_Wallpaper_Espacial.jpg",
        "ORION_OS_Wallpaper_Amanecer.jpg",
        "ORION_OS_Wallpaper_Identidad.jpg",
        "ORION_OS_Wallpaper_Interfaz.jpg"
    ]

    Image {
        id: fondo
        asynchronous: false
    }

    function test_cada_variante_se_decodifica_1920x1080() {
        for (var i = 0; i < variantes.length; ++i) {
            var archivo = variantes[i];
            fondo.source = carpetaFondos + archivo;
            tryCompare(fondo, "status", Image.Ready, 5000,
                       archivo + " no se pudo decodificar (status=" + fondo.status + ")");
            compare(fondo.sourceSize.width, 1920, archivo + ": ancho");
            compare(fondo.sourceSize.height, 1080, archivo + ": alto");
            verify(fondo.progress === 1.0, archivo + ": la carga no termino");
        }
    }

    function test_el_fondo_base_svg_tambien_se_decodifica() {
        fondo.source = carpetaFondos + "ORION_OS_Wallpaper_Base.svg";
        tryCompare(fondo, "status", Image.Ready, 5000, "el SVG base no se decodifica");
        verify(fondo.sourceSize.width > 0 && fondo.sourceSize.height > 0,
               "el SVG base no reporta tamano");
    }

    function test_una_variante_inexistente_no_se_declara_lista() {
        // El shell nunca debe pintar una imagen rota en silencio: si el archivo
        // no existe, Qt lo reporta como Error y `wallpaperFor` cae al base.
        fondo.source = carpetaFondos + "ORION_OS_Wallpaper_NoExiste.jpg";
        tryCompare(fondo, "status", Image.Error, 5000,
                   "un fondo inexistente tendria que dar Error, no Ready");
    }
}
