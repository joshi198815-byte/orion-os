// ORION OS — pruebas de la logica de seguimiento de ventanas (sin D-Bus).
//
// El backend real se sustituye por uno de prueba que captura los avisos que el
// modelo registra y anota las activaciones pedidas. Asi se verifica lo que
// depende del modelo y NO del compositor: deduplicado por id, transiciones de
// activo, agrupado por aplicacion, exclusion de lo fijado al dock, ciclo entre
// varias ventanas de la misma app, caudal de errores hacia QML y el contador de
// eventos que demuestra que no hay sondeo.
//
// Uso: ./test-windowtracker

#include "windowtracker.h"

#include <QCoreApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStringList>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-70s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

class FakeBackend : public WindowBackend
{
public:
    QString name() const override { return QStringLiteral("fake"); }

    bool subscribe(const Sink &sink) override
    {
        m_sink = sink;
        ++subscribes;
        return canSubscribe;
    }

    bool activate(const QString &id, QString *error) override
    {
        requested.append(id);
        if (!canActivate) {
            if (error)
                *error = failureReason;
            return false;
        }
        return true;
    }

    bool minimize(const QString &id, QString *error) override
    {
        minimizedRequested.append(id);
        if (!canActivate) {
            if (error)
                *error = failureReason;
            return false;
        }
        return true;
    }

    bool close(const QString &id, QString *error) override
    {
        closedRequested.append(id);
        if (!canActivate) {
            if (error)
                *error = failureReason;
            return false;
        }
        return true;
    }

    // Empuja eventos como lo haria el script de KWin.
    void open(const WindowInfo &info) { m_sink.windowOpened(info); }
    void update(const WindowInfo &info) { m_sink.windowChanged(info); }
    void close(const QString &id) { m_sink.windowClosed(id); }
    void active(const QString &id) { m_sink.activeChanged(id); }
    void availability(bool available, const QString &reason)
    {
        m_sink.availabilityChanged(available, reason);
    }

    Sink m_sink;
    QStringList requested;
    QStringList minimizedRequested;
    QStringList closedRequested;
    bool canSubscribe = true;
    bool canActivate = true;
    QString failureReason = QStringLiteral("el compositor rechazo la activacion");
    int subscribes = 0;
};

WindowInfo makeWindow(const QString &id, const QString &appId, const QString &title,
                      bool active = false, bool minimized = false)
{
    WindowInfo info;
    info.id = id;
    info.appId = appId;
    info.title = title;
    info.active = active;
    info.minimized = minimized;
    return info;
}

QStringList ids(const QVariantList &apps)
{
    QStringList list;
    for (const QVariant &value : apps)
        list.append(value.toMap().value(QStringLiteral("appId")).toString());
    return list;
}

int countOf(const QVariantList &apps, const QString &appId)
{
    for (const QVariant &value : apps) {
        const QVariantMap map = value.toMap();
        if (map.value(QStringLiteral("appId")).toString() == appId)
            return map.value(QStringLiteral("count")).toInt();
    }
    return 0;
}

} // namespace

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);

    // --- normalizacion y emparejamiento de app_id ---------------------------
    check(normalizeAppId(QStringLiteral("  ORG.KDE.Dolphin.DESKTOP ")) == QLatin1String("org.kde.dolphin"),
          "normalizeAppId: minusculas y sin sufijo .desktop");
    check(appIdMatches(QStringLiteral("org.kde.dolphin"),
                       QStringList{QStringLiteral("dolphin")}),
          "appIdMatches: StartupWMClass 'dolphin' contra app_id 'org.kde.dolphin'");
    check(appIdMatches(QStringLiteral("firefox"),
                       QStringList{QStringLiteral("firefox.desktop")}),
          "appIdMatches: entrada 'firefox.desktop' contra app_id 'firefox'");
    check(!appIdMatches(QStringLiteral("firefox"),
                        QStringList{QStringLiteral("org.gnome.Nautilus")}),
          "appIdMatches: apps distintas no se emparejan");
    check(!appIdMatches(QString(), QStringList{QStringLiteral("dolphin")}),
          "appIdMatches: app_id vacio nunca empareja");

    // --- parseo del JSON del script (dato, no codigo) -----------------------
    {
        const QJsonObject object = QJsonDocument::fromJson(
            "{\"id\":\"a1\",\"appId\":\"ORG.KDE.DOLPHIN\",\"title\":\"  Carpeta   personal \","
            "\"active\":true,\"minimized\":false,\"desktopId\":\"d1\",\"desktopName\":\"Uno\","
            "\"pid\":1234}").object();
        QString error;
        const WindowInfo info = WindowInfo::fromJson(object, &error);
        check(info.isValid() && info.id == QLatin1String("a1"), "fromJson: id estable");
        check(info.appId == QLatin1String("org.kde.dolphin"), "fromJson: appId normalizado");
        check(info.title == QLatin1String("Carpeta personal"), "fromJson: titulo sin espacios de mas");
        check(info.active && !info.minimized, "fromJson: estado activo/minimizado");
        check(info.desktopName == QLatin1String("Uno") && info.pid == 1234,
              "fromJson: escritorio y pid");

        const QJsonObject sinId = QJsonDocument::fromJson("{\"title\":\"x\"}").object();
        const WindowInfo invalid = WindowInfo::fromJson(sinId, &error);
        check(!invalid.isValid() && !error.isEmpty(), "fromJson: sin id se rechaza con motivo");

        // Un id con metacaracteres de shell se acepta como DATO y no se ejecuta:
        // el modelo solo lo compara, jamas lo pasa a un interprete.
        const QJsonObject hostile = QJsonDocument::fromJson(
            "{\"id\":\"x; rm -rf / #\",\"appId\":\"evil\",\"title\":\"$(reboot)\"}").object();
        const WindowInfo hostileInfo = WindowInfo::fromJson(hostile, &error);
        check(hostileInfo.id == QLatin1String("x; rm -rf / #"),
              "fromJson: payload hostil se conserva como texto");
    }

    // --- modelo --------------------------------------------------------------
    FakeBackend backend;
    WindowTracker tracker;
    tracker.setBackend(&backend);
    check(backend.subscribes == 1, "el modelo registra los avisos del backend una vez");

    backend.availability(true, QString());
    check(tracker.available(), "disponible cuando el compositor avisa");

    backend.open(makeWindow(QStringLiteral("w1"), QStringLiteral("org.kde.dolphin"),
                            QStringLiteral("Inicio"), true));
    backend.open(makeWindow(QStringLiteral("w2"), QStringLiteral("org.kde.dolphin"),
                            QStringLiteral("Descargas")));
    backend.open(makeWindow(QStringLiteral("w3"), QStringLiteral("firefox"),
                            QStringLiteral("ORION OS")));
    check(tracker.count() == 3, "tres ventanas abiertas => 3 filas");
    check(tracker.countForApp(QStringList{QStringLiteral("dolphin")}) == 2,
          "countForApp: dos ventanas de Dolphin");
    check(tracker.isAppActive(QStringList{QStringLiteral("org.kde.dolphin")}),
          "isAppActive: Dolphin tiene la ventana activa");
    check(tracker.activeAppId() == QLatin1String("org.kde.dolphin"),
          "activeAppId sigue a la ventana activa");

    // Taskbar: lista PLANA, una entrada por ventana (no agrupada por app).
    const QVariantList flat = tracker.windows();
    check(flat.size() == 3, "windows(): una entrada por ventana, sin agrupar");
    bool sawActiveTitle = false;
    bool sawFirstId = false;
    for (const QVariant &entry : flat) {
        const QVariantMap map = entry.toMap();
        if (map.value(QStringLiteral("id")).toString() == QLatin1String("w1")) {
            sawFirstId = true;
            sawActiveTitle = map.value(QStringLiteral("title")).toString()
                                 == QLatin1String("Inicio")
                             && map.value(QStringLiteral("active")).toBool();
        }
    }
    check(sawFirstId, "windows(): cada entrada lleva su id de ventana");
    check(sawActiveTitle, "windows(): expone titulo y estado activo por ventana");

    // Acciones de la taskbar: se reenvian al backend con el id de ESA ventana
    // (no "la app"), y un rechazo del compositor NO se da por hecho.
    check(tracker.minimizeWindow(QStringLiteral("w2")), "minimizeWindow reenvia al backend");
    check(backend.minimizedRequested == QStringList{QStringLiteral("w2")},
          "minimizeWindow usa el id de la ventana pedida");
    check(tracker.closeWindow(QStringLiteral("w3")), "closeWindow reenvia al backend");
    check(backend.closedRequested == QStringList{QStringLiteral("w3")},
          "closeWindow usa el id de la ventana pedida");
    check(!tracker.minimizeWindow(QString()), "minimizeWindow rechaza un id vacio");
    backend.canActivate = false;
    check(!tracker.closeWindow(QStringLiteral("w1")),
          "closeWindow devuelve false si el compositor rechaza");
    check(tracker.lastError() == backend.failureReason,
          "closeWindow deja el motivo del rechazo en lastError");
    backend.canActivate = true;

    // Duplicado: mismo id no crea fila nueva y actualiza el titulo.
    backend.open(makeWindow(QStringLiteral("w2"), QStringLiteral("org.kde.dolphin"),
                            QStringLiteral("Descargas (2)")));
    check(tracker.count() == 3, "un id repetido NO duplica la fila");
    check(tracker.data(tracker.index(1), WindowTracker::TitleRole).toString()
              == QLatin1String("Descargas (2)"),
          "el evento repetido actualiza el titulo");

    // Cambio de activo: solo una ventana activa a la vez.
    backend.active(QStringLiteral("w3"));
    check(tracker.activeAppId() == QLatin1String("firefox"), "el cambio de activo se aplica");
    check(!tracker.isAppActive(QStringList{QStringLiteral("dolphin")}),
          "la ventana anterior deja de estar activa");
    check(tracker.data(tracker.index(0), WindowTracker::ActiveRole).toBool() == false,
          "el rol Active de la fila anterior queda en false");

    // Ciclo entre varias ventanas de la misma app.
    backend.active(QStringLiteral("w2"));
    check(tracker.activateApp(QStringList{QStringLiteral("dolphin")}),
          "activateApp de una app con ventanas devuelve true");
    // w2 esta activa; la siguiente de Dolphin es w1 (ciclo).
    check(backend.requested.takeLast() == QLatin1String("w1"),
          "activateApp cicla a la ventana siguiente de la misma app");

    // Exclusion de lo fijado: el dock no duplica un favorito.
    tracker.setExcludedApps(QStringList{QStringLiteral("firefox.desktop")});
    const QVariantList running = tracker.unpinnedApps();
    check(ids(running) == QStringList{QStringLiteral("org.kde.dolphin")},
          "unpinnedApps excluye la app fijada al dock");
    check(countOf(running, QStringLiteral("org.kde.dolphin")) == 2,
          "unpinnedApps informa cuantas ventanas tiene la app");

    // Cierre: se quita la fila y el activo se recalcula.
    backend.close(QStringLiteral("w2"));
    check(tracker.count() == 2, "cerrar una ventana quita su fila");
    check(tracker.countForApp(QStringList{QStringLiteral("dolphin")}) == 1,
          "countForApp baja tras el cierre");
    backend.close(QStringLiteral("inexistente"));
    check(tracker.count() == 2, "cerrar un id desconocido no rompe el modelo");

    // Errores reales de activacion hacia QML.
    backend.canActivate = false;
    check(!tracker.activateApp(QStringList{QStringLiteral("firefox")}),
          "activateApp devuelve false si el compositor rechaza");
    check(tracker.lastError() == backend.failureReason,
          "lastError lleva el motivo real del backend");
    backend.canActivate = true;

    // Contador de eventos: prueba de que el estado llega por eventos.
    const int before = tracker.events();
    backend.update(makeWindow(QStringLiteral("w1"), QStringLiteral("org.kde.dolphin"),
                              QStringLiteral("Inicio")));
    check(tracker.events() == before + 1, "cada evento del compositor incrementa `events`");

    // Caida del compositor: el modelo no miente.
    backend.availability(false, QStringLiteral("org.kde.KWin desaparecio del bus"));
    check(!tracker.available(), "sin compositor, available queda en false");
    check(tracker.count() == 0, "sin compositor no se conservan ventanas viejas");
    check(tracker.lastError().contains(QLatin1String("desaparecio")),
          "lastError explica la desconexion");

    // Backend que no puede suscribirse: se informa en vez de fingir.
    FakeBackend broken;
    broken.canSubscribe = false;
    WindowTracker brokenTracker;
    brokenTracker.setBackend(&broken);
    check(!brokenTracker.available(), "si el transporte no se suscribe, no se declara disponible");

    std::printf("\nRESULTADO=%s fallos=%d\n", g_failures == 0 ? "PASS" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}
