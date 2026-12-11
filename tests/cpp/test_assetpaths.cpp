// ORION OS — enumeracion real de fondos del shell (AssetPaths).
//
// Por que existe este binario: `AssetPaths::wallpapers()` es lo que alimenta el
// selector del panel de Configuracion. Si devuelve una lista vacia, el selector
// no aparece; si devuelve nombres que no resuelven a un archivo, el escritorio
// queda sin fondo. El test corre contra la carpeta REAL del monorepo (no un
// QTemporaryDir), asi que verifica los archivos que se entregan: el fondo base
// SVG y las variantes generadas desde las referencias visuales.
//
// Se compila con ORION_REPO_ROOT apuntando a la raiz del repo (lo define
// tests/cpp/CMakeLists.txt), que es el mismo mecanismo que usa el shell cuando
// corre sin instalar.

#include "assetpaths.h"

#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QStringList>
#include <QUrl>

#include <cstdio>

namespace {

int chequeos = 0;
int fallos = 0;

void check(bool condition, const char *what)
{
    ++chequeos;
    if (condition) {
        std::printf("ok   %s\n", what);
    } else {
        std::printf("FALLO %s\n", what);
        ++fallos;
    }
}

QStringList variantesEsperadas()
{
    return {
        QStringLiteral("ORION_OS_Wallpaper_Base"),
        QStringLiteral("ORION_OS_Wallpaper_Espacial"),
        QStringLiteral("ORION_OS_Wallpaper_Amanecer"),
        QStringLiteral("ORION_OS_Wallpaper_Identidad"),
        QStringLiteral("ORION_OS_Wallpaper_Interfaz"),
    };
}

QString carpeta(const QString &path)
{
    return QFileInfo(path).absolutePath();
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);

    AssetPaths assets;
    check(assets.resolved(), "los assets de marca se resuelven en el monorepo");
    check(!assets.source().isEmpty(), "la fuente de assets queda identificada");

    const QStringList lista = assets.wallpapers();
    std::printf("wallpapers detectados: %d\n", int(lista.size()));

    check(!lista.isEmpty(), "la carpeta de fondos no esta vacia");
    for (const QString &esperada : variantesEsperadas())
        check(lista.contains(esperada), qPrintable(QStringLiteral("se enumera ") + esperada));

    // Sin duplicados y ordenada: el panel pinta la lista tal cual llega, y dos
    // entradas iguales serian dos tarjetas identicas en pantalla.
    QStringList ordenada = lista;
    ordenada.sort(Qt::CaseSensitive);
    check(ordenada == lista, "la lista llega ordenada");
    QStringList unicos = lista;
    unicos.removeDuplicates();
    check(unicos.size() == lista.size(), "la lista no repite variantes");

    // Cada nombre tiene que resolver a un archivo que existe, y todos dentro de
    // la misma carpeta: si una entrada apunta afuera, el selector seria un
    // lanzador de rutas arbitrarias.
    const QString base = assets.wallpaper().toLocalFile();
    check(QFileInfo(base).isFile(), "el fondo base existe en disco");
    const QString dirFondos = carpeta(base);
    for (const QString &variante : lista) {
        const QString archivo = assets.wallpaperFor(variante).toLocalFile();
        const QFileInfo info(archivo);
        const bool ok = info.isFile() && carpeta(archivo) == dirFondos;
        check(ok, qPrintable(QStringLiteral("wallpaperFor(\"%1\") -> %2")
                                 .arg(variante, info.fileName())));
    }

    // Las 4 variantes son fotos 16:9 entregadas como JPEG.
    for (const QString &variante : variantesEsperadas()) {
        if (variante == QStringLiteral("ORION_OS_Wallpaper_Base"))
            continue;
        const QString archivo = assets.wallpaperFor(variante).toLocalFile();
        check(archivo.endsWith(QStringLiteral(".jpg")),
              qPrintable(variante + QStringLiteral(" se resuelve a un JPEG")));
        check(QFileInfo(archivo).size() > 100000,
              qPrintable(variante + QStringLiteral(" tiene contenido real")));
    }

    // Nombre invalido o intento de salida de la carpeta: siempre el base.
    const QUrl baseUrl = assets.wallpaper();
    check(assets.wallpaperFor(QStringLiteral("")) == baseUrl,
          "una variante vacia cae al fondo base");
    check(assets.wallpaperFor(QStringLiteral("../ORION_OS_Brand_Kit/03_Sistema/ORION_OS_Wallpaper_1920x1080"))
              == baseUrl,
          "un traversal cae al fondo base");
    check(assets.wallpaperFor(QStringLiteral("no-existe")) == baseUrl,
          "una variante inexistente cae al fondo base");
    check(assets.wallpaperFor(QStringLiteral("  ORION_OS_Wallpaper_Espacial  "))
              == assets.wallpaperFor(QStringLiteral("ORION_OS_Wallpaper_Espacial")),
          "los espacios alrededor del nombre no cambian el fondo");
    check(assets.wallpaperFor(QStringLiteral("../etc/passwd")) == baseUrl,
          "el traversal no devuelve un archivo del sistema");

    std::printf("CHECKS=%d FALLOS=%d\n", chequeos, fallos);
    std::printf("RESULTADO=%s\n", fallos == 0 ? "PASS" : "FALLO");
    return fallos == 0 ? 0 : 1;
}
