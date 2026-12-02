// ORION OS — verificación funcional del lanzador del Menú ORION.
//
// No es un test de UI: instancia el AppLauncher real contra un directorio de
// .desktop de prueba y comprueba el comportamiento observable (clasificación
// por categoría, ranking de búsqueda, favoritos persistidos y allowlist de
// lanzamiento). Se ejecuta sin GPU, sin compositor y sin sesión: sólo QtCore.
//
// Uso: ./test-applauncher   (exit 0 = todo el contrato se cumple)

#include "applauncher.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QTemporaryDir>
#include <QTextStream>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-58s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

bool writeFile(const QString &path, const QString &contents)
{
    QFile file(path);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Text))
        return false;
    QTextStream out(&file);
    out << contents;
    return true;
}

QString entry(const char *id, const char *name, const char *categories, const char *keywords)
{
    return QStringLiteral("[Desktop Entry]\nType=Application\nName=%1\nComment=prueba %1\n"
                          "Exec=/bin/true %1\nIcon=/usr/share/pixmaps/%1.png\n"
                          "Categories=%2\nKeywords=%3\n")
        .arg(QString::fromUtf8(name), QString::fromUtf8(categories),
             QString::fromUtf8(keywords))
        + QStringLiteral("X-Orion-Id=") + QString::fromUtf8(id) + QLatin1Char('\n');
}

QVariantMap firstResult(const QVariantList &list)
{
    return list.isEmpty() ? QVariantMap() : list.first().toMap();
}

QString categoryOf(const QVariantList &categories, const QString &id)
{
    for (const QVariant &value : categories) {
        const QVariantMap map = value.toMap();
        if (map.value(QStringLiteral("id")).toString() == id)
            return QString::number(map.value(QStringLiteral("count")).toInt());
    }
    return QStringLiteral("ausente");
}

} // namespace

int main(int argc, char *argv[])
{
    QTemporaryDir sandbox;
    if (!sandbox.isValid()) {
        std::printf("no se pudo crear el sandbox temporal\n");
        return 2;
    }

    const QDir root(sandbox.path());
    const QString appsDir = root.filePath(QStringLiteral("applications"));
    const QString configDir = root.filePath(QStringLiteral("config"));
    QDir().mkpath(appsDir);
    QDir().mkpath(configDir);

    // QStandardPaths se resuelve al construir AppLauncher, así que el entorno se
    // fija ANTES de crear la aplicación.
    qputenv("XDG_DATA_HOME", sandbox.path().toLocal8Bit());
    qputenv("XDG_DATA_DIRS", sandbox.path().toLocal8Bit());
    qputenv("XDG_CONFIG_HOME", configDir.toLocal8Bit());

    writeFile(appsDir + "/alpha.desktop",
              entry("alpha", "Alpha Editor", "Development;TextEditor;", "code;ide;"));
    writeFile(appsDir + "/beta.desktop",
              entry("beta", "Beta Web", "Network;WebBrowser;", "internet;navegador;"));
    writeFile(appsDir + "/gamma.desktop",
              entry("gamma", "Gamma Viewer", "Graphics;", "imagen;"));
    // Debe quedar fuera del catálogo:
    writeFile(appsDir + "/hidden.desktop",
              QStringLiteral("[Desktop Entry]\nType=Application\nName=Oculto\n"
                             "Exec=/bin/true\nNoDisplay=true\n"));
    writeFile(appsDir + "/link.desktop",
              QStringLiteral("[Desktop Entry]\nType=Link\nName=Enlace\nURL=http://x\n"));

    QCoreApplication app(argc, argv);

    AppLauncher launcher;

    std::printf("== catalogo ==\n");
    check(launcher.count() == 3, "solo carga aplicaciones visibles (3 de 5)");
    check(!launcher.searchEntries(QStringLiteral("Oculto"), QString(), 60).isEmpty() == false,
          "NoDisplay queda excluido de la busqueda");

    std::printf("== categorias ==\n");
    const QVariantList categories = launcher.categories();
    check(!categories.isEmpty()
              && categories.first().toMap().value(QStringLiteral("id")).toString()
                     == QStringLiteral("todos"),
          "la primera categoria es 'todos'");
    check(categoryOf(categories, QStringLiteral("todos")) == QStringLiteral("3"),
          "todos cuenta las 3 entradas");
    check(categoryOf(categories, QStringLiteral("desarrollo")) == QStringLiteral("1"),
          "Development -> desarrollo");
    check(categoryOf(categories, QStringLiteral("internet")) == QStringLiteral("1"),
          "Network -> internet");
    check(categoryOf(categories, QStringLiteral("graficos")) == QStringLiteral("1"),
          "Graphics -> graficos");
    check(categories.size() == 4, "las categorias vacias no se listan");

    std::printf("== busqueda y ranking ==\n");
    const QVariantList byPrefix = launcher.searchEntries(QStringLiteral("Alpha"), QString(), 60);
    check(firstResult(byPrefix).value(QStringLiteral("id")).toString()
              == QStringLiteral("alpha"),
          "prefijo del nombre encuentra Alpha primero");
    check(firstResult(byPrefix).value(QStringLiteral("categoryLabel")).toString()
              == QStringLiteral("Desarrollo"),
          "el resultado lleva la etiqueta de categoria");

    const QVariantList byKeyword = launcher.searchEntries(QStringLiteral("navegador"), QString(), 60);
    check(firstResult(byKeyword).value(QStringLiteral("id")).toString()
              == QStringLiteral("beta"),
          "Keywords entra en la busqueda");

    const QVariantList byComment = launcher.searchEntries(QStringLiteral("prueba Gamma"), QString(), 60);
    check(firstResult(byComment).value(QStringLiteral("id")).toString()
              == QStringLiteral("gamma"),
          "el comentario entra en la busqueda");

    const QVariantList exact = launcher.searchEntries(QStringLiteral("Beta Web"), QString(), 60);
    check(!exact.isEmpty()
              && firstResult(exact).value(QStringLiteral("score")).toInt() >= 80,
          "la coincidencia exacta/personal va al frente con score alto");

    const QVariantList filtered =
        launcher.searchEntries(QString(), QStringLiteral("desarrollo"), 60);
    check(filtered.size() == 1
              && firstResult(filtered).value(QStringLiteral("id")).toString()
                     == QStringLiteral("alpha"),
          "el filtro por categoria devuelve solo esa categoria");

    const QVariantList unknown =
        launcher.searchEntries(QStringLiteral("zzzz"), QString(), 60);
    check(unknown.isEmpty(), "una busqueda sin coincidencias devuelve lista vacia");

    std::printf("== favoritos (mismo almacen que el dock) ==\n");
    check(launcher.favorites().isEmpty(), "arranca sin favoritos propios");
    check(launcher.pinToDock(QStringLiteral("beta")), "fija una entrada instalada");
    check(launcher.dockEntries().size() == 1, "el dock ve el favorito");
    const QVariantList favorites = launcher.favorites();
    check(favorites.size() == 1
              && firstResult(favorites).value(QStringLiteral("category")).toString()
                     == QStringLiteral("internet"),
          "favorites() enriquece con la categoria");
    check(!launcher.pinToDock(QStringLiteral("no-instalada")),
          "no se puede fijar algo que no esta instalado");
    check(launcher.isPinned(QStringLiteral("beta")), "isPinned refleja el estado real");
    check(launcher.togglePin(QStringLiteral("beta")), "togglePin quita lo fijado");
    check(!launcher.isPinned(QStringLiteral("beta")), "togglePin deja el estado coherente");

    const QVariantList pinnedSearch =
        launcher.searchEntries(QStringLiteral("Alpha"), QString(), 60);
    check(firstResult(pinnedSearch).value(QStringLiteral("pinned")).toBool() == false,
          "pinned=false cuando la entrada no esta fijada");

    std::printf("== persistencia ==\n");
    check(launcher.pinToDock(QStringLiteral("gamma")), "fija gamma");
    {
        AppLauncher reloaded;
        check(reloaded.dockEntries().size() == 1
                  && firstResult(reloaded.dockEntries()).value(QStringLiteral("id")).toString()
                         == QStringLiteral("gamma"),
              "dock.json se relee en una instancia nueva");
    }

    std::printf("== allowlist de lanzamiento ==\n");
    bool failedEmitted = false;
    QObject::connect(&launcher, &AppLauncher::launchFailed,
                     [&failedEmitted](const QString &, const QString &) {
                         failedEmitted = true;
                     });
    check(!launcher.launchExec(QStringLiteral("/bin/false --peligroso")),
          "rechaza un Exec que el modelo no cargo");
    check(failedEmitted, "el rechazo emite launchFailed con motivo");
    check(!launcher.launch(999), "un indice inexistente no lanza nada");

    std::printf("\nRESULTADO: %s (%d fallo(s))\n", g_failures == 0 ? "OK" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}
