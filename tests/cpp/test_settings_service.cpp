// ORION OS — persistencia real de las preferencias del shell (T1.6, 5.3 del maestro).
//
// No es un test de UI ni un mock: instancia el MISMO SettingsService que corre el
// shell, escribe con sus setters reales (Q_INVOKABLE) y verifica que un proceso
// nuevo —simulado por una segunda instancia, que es exactamente lo que hace
// `loadPreferences()` al arrancar la sesión— lea lo escrito desde el JSON en disco.
//
// Qué contrato fija:
//   1. Los defaults no dependen de un archivo previo.
//   2. Lo escrito persiste: position, scale, spacing y autohide sobreviven al
//      reinicio del shell (el JSON existe y un segundo servicio lo relee).
//   3. La allowlist de posición es cerrada: "left"/"right"/basura se rechazan con
//      motivo en lastError y no cambian el estado.
//   4. Los valores fuera de rango se recortan y lo que devuelve el setter es lo
//      que quedó en disco, no lo que se pidió.
//   5. Un settings.json editado a mano con una posición imposible no se acepta.
//
// Uso: ./test-settings-service   (exit 0 = todo el contrato se cumple)

#include "settingsservice.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStandardPaths>
#include <QTemporaryDir>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-64s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

void checkBetween(qreal value, qreal low, qreal high, const char *what, bool inclusive = true)
{
    const bool ok = inclusive ? (value >= low && value <= high) : (value > low && value < high);
    std::printf("%-64s %s (%.3f)\n", what, ok ? "PASS" : "FAIL", static_cast<double>(value));
    if (!ok)
        ++g_failures;
}

QJsonObject readJson(const QString &path)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        return {};
    const QJsonDocument doc = QJsonDocument::fromJson(file.readAll());
    return doc.isObject() ? doc.object() : QJsonObject{};
}

bool writeJson(const QString &path, const QJsonObject &object)
{
    QDir().mkpath(QFileInfo(path).absolutePath());
    QFile file(path);
    if (!file.open(QIODevice::WriteOnly))
        return false;
    file.write(QJsonDocument(object).toJson(QJsonDocument::Indented));
    return true;
}

} // namespace

int main(int argc, char **argv)
{
    // Aislamiento: la config del shell va a un directorio temporal, no al HOME
    // real de quien corre el test. XDG_CONFIG_HOME se lee al resolver
    // AppConfigLocation, por eso se fija ANTES de crear la aplicación.
    QTemporaryDir sandbox;
    if (!sandbox.isValid()) {
        std::printf("FALLO: no se pudo crear el directorio temporal\n");
        return 1;
    }
    qputenv("XDG_CONFIG_HOME", sandbox.path().toUtf8());

    QCoreApplication app(argc, argv);

    // Si otra parte del entorno resolvió AppConfigLocation a otro sitio, el test
    // no probaría nada: se corta en vez de pasar por el camino trivial.
    const QString expectedRoot = sandbox.path();
    {
        SettingsService probe;
        const QString path = probe.preferencesPath();
        if (!path.startsWith(expectedRoot)) {
            std::printf("FALLO: preferencesPath fuera del sandbox: %s\n", qPrintable(path));
            return 1;
        }
        std::printf("preferencesPath=%s\n", qPrintable(path));
    }

    // --- 1. Defaults sin archivo previo ------------------------------------
    {
        SettingsService settings;
        check(settings.dockPosition() == QStringLiteral("bottom"),
              "default: dockPosition == bottom");
        // El Dock arranca VISIBLE: con autohide el escritorio recien abierto se
        // veia sin Dock (captura del usuario, 2026-12-13).
        check(!settings.dockAutohide(), "default: dockAutohide == false");
        check(settings.dockScale() == 1.0, "default: dockScale == 1.0");
        check(settings.dockSpacing() == 1.0, "default: dockSpacing == 1.0");
        check(!QFile::exists(settings.preferencesPath()),
              "default: no escribe archivo sin cambios");
    }

    // --- 2. Escritura real + persistencia tras reinicio ---------------------
    QString configPath;
    {
        SettingsService settings;
        configPath = settings.preferencesPath();

        const QString appliedPos = settings.setDockPosition(QStringLiteral("top"));
        check(appliedPos == QStringLiteral("top"), "setDockPosition(top) aplica top");
        check(settings.dockPosition() == QStringLiteral("top"),
              "estado en memoria: dockPosition == top");

        settings.setDockAutohide(true);
        check(settings.dockAutohide(), "setDockAutohide(true) aplica");

        const qreal scale = settings.setDockScale(1.25);
        check(scale == 1.25, "setDockScale(1.25) aplica el valor pedido");
        const qreal spacing = settings.setDockSpacing(0.85);
        check(spacing == 0.85, "setDockSpacing(0.85) aplica el valor pedido");

        check(QFile::exists(configPath), "el archivo de preferencias existe en disco");

        const QJsonObject stored = readJson(configPath);
        check(stored.value(QStringLiteral("dockPosition")).toString() == QStringLiteral("top"),
              "JSON: dockPosition == top");
        check(stored.value(QStringLiteral("dockAutohide")).toBool(false) == true,
              "JSON: dockAutohide == true");
        check(stored.value(QStringLiteral("dockScale")).toDouble() == 1.25,
              "JSON: dockScale == 1.25");
        check(stored.value(QStringLiteral("dockSpacing")).toDouble() == 0.85,
              "JSON: dockSpacing == 0.85");
    }

    // Segunda instancia = arranque nuevo del shell leyendo el mismo archivo.
    {
        SettingsService restarted;
        check(restarted.preferencesPath() == configPath,
              "reinicio: misma ruta de preferencias");
        check(restarted.dockPosition() == QStringLiteral("top"),
              "reinicio: dockPosition sobrevive (top)");
        check(restarted.dockAutohide(), "reinicio: dockAutohide sobrevive (true)");
        check(restarted.dockScale() == 1.25, "reinicio: dockScale sobrevive (1.25)");
        check(restarted.dockSpacing() == 0.85, "reinicio: dockSpacing sobrevive (0.85)");
    }

    // --- 3. Allowlist de posición cerrada ----------------------------------
    {
        SettingsService settings;
        const QStringList rejected{QStringLiteral("left"), QStringLiteral("right"),
                                   QStringLiteral("bottom-left"), QString(),
                                   QStringLiteral("side")};
        for (const QString &candidate : rejected) {
            const QString before = settings.dockPosition();
            const QString applied = settings.setDockPosition(candidate);
            const QString label = QStringLiteral("rechaza posicion «%1»").arg(candidate);
            check(applied == before && settings.dockPosition() == before, qPrintable(label));
        }
        check(!settings.lastError().isEmpty(),
              "posicion rechazada deja motivo en lastError");

        // Case-insensitive y con espacios: normaliza en vez de rechazar.
        const QString normalized = settings.setDockPosition(QStringLiteral("  TOP "));
        check(normalized == QStringLiteral("top"),
              "setDockPosition normaliza «  TOP » a top");
        const QString backToBottom = settings.setDockPosition(QStringLiteral(" Bottom "));
        check(backToBottom == QStringLiteral("bottom") && settings.dockPosition() == backToBottom,
              "setDockPosition normaliza « Bottom » a bottom");
    }

    // --- 4. Recorte de rangos: devuelve lo aplicado, no lo pedido ----------
    // Los limites son los del servicio (settingsservice.cpp:35-38):
    // scale 0.70-1.60, spacing 0.50-2.00.
    {
        SettingsService settings;
        const qreal high = settings.setDockScale(9.0);
        check(qFuzzyCompare(high, 1.60), "setDockScale(9) recorta al maximo (1.60)");
        check(settings.dockScale() == high, "dockScale en memoria == valor devuelto");

        const qreal low = settings.setDockScale(0.0);
        check(qFuzzyCompare(low, 0.70), "setDockScale(0) recorta al minimo (0.70)");

        const qreal spacingHigh = settings.setDockSpacing(12.0);
        check(qFuzzyCompare(spacingHigh, 2.00), "setDockSpacing(12) recorta al maximo (2.00)");
        const qreal spacingLow = settings.setDockSpacing(-1.0);
        check(qFuzzyCompare(spacingLow, 0.50), "setDockSpacing(-1) recorta al minimo (0.50)");

        // Lo que quedó en disco es el valor recortado, no el pedido.
        const QJsonObject stored = readJson(settings.preferencesPath());
        check(qFuzzyCompare(stored.value(QStringLiteral("dockScale")).toDouble(0.0), low),
              "JSON: dockScale guardado == valor recortado (0.70)");
        check(qFuzzyCompare(stored.value(QStringLiteral("dockSpacing")).toDouble(0.0), spacingLow),
              "JSON: dockSpacing guardado == valor recortado (0.50)");
    }

    // --- 5. settings.json editado a mano con basura ------------------------
    {
        SettingsService settings;
        QJsonObject tampered = readJson(settings.preferencesPath());
        tampered.insert(QStringLiteral("dockPosition"), QStringLiteral("left"));
        tampered.insert(QStringLiteral("dockScale"), 99.0);
        tampered.insert(QStringLiteral("dockSpacing"), -4.0);
        check(writeJson(settings.preferencesPath(), tampered),
              "se pudo escribir un settings.json manipulado");

        SettingsService reloaded;
        check(reloaded.dockPosition() == QStringLiteral("bottom"),
              "hand-edit: posición imposible se descarta (queda bottom)");
        checkBetween(reloaded.dockScale(), 0.70, 1.60, "hand-edit: dockScale acotado al leer");
        checkBetween(reloaded.dockSpacing(), 0.50, 2.00, "hand-edit: dockSpacing acotado al leer");
    }

    // --- 6. Archivo corrupto: arrancar con defaults, nunca abortar ---------
    // loadPreferences() hace `return` si el JSON no es un objeto. Si eso
    // cambiara a un valor a medio leer, un settings.json truncado por un corte
    // de energía dejaría el dock en un estado imposible al iniciar sesión.
    {
        SettingsService settings;
        QFile broken(settings.preferencesPath());
        check(broken.open(QIODevice::WriteOnly), "se pudo corromper settings.json");
        broken.write("{ esto no es json ");
        broken.close();

        SettingsService afterCorruption;
        check(afterCorruption.dockPosition() == QStringLiteral("bottom"),
              "JSON corrupto: arranca con dockPosition bottom");
        check(afterCorruption.dockScale() == 1.0, "JSON corrupto: arranca con dockScale 1.0");
        check(afterCorruption.dockSpacing() == 1.0, "JSON corrupto: arranca con dockSpacing 1.0");
        check(!afterCorruption.dockAutohide(),
              "JSON corrupto: arranca con dockAutohide false (default)");
        check(afterCorruption.time24h(), "JSON corrupto: arranca con time24h true");
        check(afterCorruption.animationsEnabled(), "JSON corrupto: arranca con animaciones on");

        // Y el servicio sigue siendo usable: escribe de nuevo sin arrastrar el estado roto.
        check(afterCorruption.setDockPosition(QStringLiteral("top")) == QStringLiteral("top"),
              "JSON corrupto: el servicio sigue aceptando escrituras");
        const QJsonObject rewritten = readJson(afterCorruption.preferencesPath());
        check(rewritten.value(QStringLiteral("dockPosition")).toString() == QStringLiteral("top"),
              "JSON corrupto: se reescribe un archivo valido");
    }

    // --- 7. Fondo de escritorio (T2.3 / 5.1) -------------------------------
    // La variante se persiste y se relee; y un nombre con ruta se rechaza, porque
    // el fondo se resuelve contra una carpeta y `../` saldria de ella.
    {
        SettingsService settings;
        const QString before = settings.wallpaper();
        // El default es la imagen oficial 1920x1080, no el SVG base: con el
        // SVG casi plano el escritorio recien abierto se veia vacio
        // (captura del usuario, 2026-12-13).
        check(before == QStringLiteral("ORION_OS_Wallpaper_1920x1080"),
              "fondo: default es la imagen 1920x1080 del Brand Kit");

        check(settings.setWallpaper(QStringLiteral("Atardecer")) == QStringLiteral("Atardecer"),
              "fondo: setWallpaper aplica la variante");
        check(settings.wallpaper() == QStringLiteral("Atardecer"),
              "fondo: la variante queda en memoria");

        const QVariant rejected = settings.setWallpaper(QStringLiteral("../../etc/passwd"));
        check(rejected.toString() == QStringLiteral("Atardecer"),
              "fondo: rechaza traversal y devuelve la anterior");
        check(settings.wallpaper() == QStringLiteral("Atardecer"),
              "fondo: el traversal no cambia el estado");
        check(!settings.lastError().isEmpty(), "fondo: el rechazo deja motivo en lastError");

        check(settings.setWallpaper(QStringLiteral("   ")) == QStringLiteral("Atardecer"),
              "fondo: rechaza un nombre vacio");

        SettingsService restarted;
        check(restarted.wallpaper() == QStringLiteral("Atardecer"),
              "fondo: la variante sobrevive al reinicio del shell");
    }

    std::printf("\nFALLOS=%d\n", g_failures);
    return g_failures == 0 ? 0 : 1;
}
