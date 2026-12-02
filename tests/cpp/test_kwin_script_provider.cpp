// ORION OS — pruebas del publicador de ventanas que corre DENTRO de KWin.
//
// El script real (kwin/orion-windows/contents/code/main.js) se evalua en un
// QJSEngine con los globals que KWin le da (workspace, callDBus, readConfig,
// print) instrumentados. Asi se verifica el proveedor en si —el JSON que
// publica, las senales que escucha y el canal de activacion— sin necesidad de
// un compositor vivo.
//
// Lo que se comprueba:
//   - TrackerHello + Snapshot inicial al cargar.
//   - Forma exacta del payload por ventana (id, appId normalizado, titulo,
//     activo, minimizado, escritorio, pid) y exclusion de skipTaskbar.
//   - Alta, cambio (titulo/minimizado), activacion y cierre por senal.
//   - Una ventana ya seguida NO se republica como alta (sin filas duplicadas).
//   - Re-ejecucion (lo que hace Script.run) no reconecta senales ni republica
//     el snapshot: los eventos no se duplican.
//   - Peticion de activacion por readConfig("ActivateId") -> TrackerActivated,
//     desminimiza y activa; id inexistente responde con el motivo real.
//   - El script no tiene temporizadores (no hay sondeo).
//
// Uso: ./test-kwin-script-provider <ruta a main.js>

#include <QCoreApplication>
#include <QFile>
#include <QJSEngine>
#include <QJSValue>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QPair>
#include <QString>
#include <QStringList>
#include <QVariant>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-70s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

// Senal de KWin vista desde JS: `signal.connect(fn)` y disparo desde el test.
class FakeSignal : public QObject
{
    Q_OBJECT

public:
    Q_INVOKABLE void connect(QJSValue handler)
    {
        if (handler.isCallable())
            m_handlers.append(handler);
        ++m_connects;
    }

    void fire(const QJSValue &argument = QJSValue())
    {
        QJSValueList arguments;
        if (!argument.isUndefined())
            arguments.append(argument);
        for (const QJSValue &handler : m_handlers)
            handler.call(arguments);
    }

    int connectCount() const { return m_connects; }

private:
    QList<QJSValue> m_handlers;
    int m_connects = 0;
};

// Ventana tal como la expone KWin 6 (propiedades + senales por ventana).
class FakeWindow : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString internalId READ internalId CONSTANT)
    Q_PROPERTY(QString desktopFileName READ desktopFileName CONSTANT)
    Q_PROPERTY(QString resourceClass READ resourceClass CONSTANT)
    Q_PROPERTY(QString caption READ caption)
    Q_PROPERTY(bool minimized READ minimized WRITE setMinimized)
    Q_PROPERTY(bool active READ active)
    Q_PROPERTY(QVariant desktops READ desktops CONSTANT)
    Q_PROPERTY(int pid READ pid CONSTANT)
    Q_PROPERTY(bool normalWindow READ normalWindow CONSTANT)
    Q_PROPERTY(bool skipTaskbar READ skipTaskbar CONSTANT)
    Q_PROPERTY(FakeSignal *captionChanged READ sigCaption CONSTANT)
    Q_PROPERTY(FakeSignal *minimizedChanged READ sigMinimized CONSTANT)
    Q_PROPERTY(FakeSignal *activeChanged READ sigActive CONSTANT)
    Q_PROPERTY(FakeSignal *desktopsChanged READ sigDesktops CONSTANT)
    Q_PROPERTY(FakeSignal *desktopFileNameChanged READ sigDesktopFileName CONSTANT)
    Q_PROPERTY(FakeSignal *skipTaskbarChanged READ sigSkipTaskbar CONSTANT)

public:
    FakeWindow(const QString &id, const QString &appId, const QString &title,
               const QString &desktopId, const QString &desktopName, int pid,
               QObject *parent = nullptr)
        : QObject(parent)
        , m_id(id)
        , m_desktopFileName(appId)
        , m_caption(title)
        , m_desktopId(desktopId)
        , m_desktopName(desktopName)
        , m_pid(pid)
    {
    }

    QString internalId() const { return m_id; }
    QString desktopFileName() const { return m_desktopFileName; }
    QString resourceClass() const { return m_desktopFileName.section(QLatin1Char('.'), -1); }
    QString caption() const { return m_caption; }
    bool minimized() const { return m_minimized; }
    bool active() const { return m_active; }
    int pid() const { return m_pid; }
    bool normalWindow() const { return m_normalWindow; }
    bool skipTaskbar() const { return m_skipTaskbar; }

    QVariant desktops() const
    {
        QVariantMap desktop;
        desktop.insert(QStringLiteral("id"), m_desktopId);
        desktop.insert(QStringLiteral("name"), m_desktopName);
        return QVariantList{desktop};
    }

    void setCaption(const QString &title)
    {
        m_caption = title;
        sigCaption()->fire();
    }

    void setMinimized(bool value)
    {
        m_minimized = value;
        sigMinimized()->fire();
    }

    void setActive(bool value) { m_active = value; }
    void setSkipTaskbar(bool value) { m_skipTaskbar = value; }
    void setNormalWindow(bool value) { m_normalWindow = value; }

    FakeSignal *sigCaption() { return &m_captionSignal; }
    FakeSignal *sigMinimized() { return &m_minimizedSignal; }
    FakeSignal *sigActive() { return &m_activeSignal; }
    FakeSignal *sigDesktops() { return &m_desktopsSignal; }
    FakeSignal *sigDesktopFileName() { return &m_desktopFileNameSignal; }
    FakeSignal *sigSkipTaskbar() { return &m_skipTaskbarSignal; }

private:
    QString m_id;
    QString m_desktopFileName;
    QString m_caption;
    QString m_desktopId;
    QString m_desktopName;
    int m_pid = 0;
    bool m_minimized = false;
    bool m_active = false;
    bool m_normalWindow = true;
    bool m_skipTaskbar = false;
    FakeSignal m_captionSignal;
    FakeSignal m_minimizedSignal;
    FakeSignal m_activeSignal;
    FakeSignal m_desktopsSignal;
    FakeSignal m_desktopFileNameSignal;
    FakeSignal m_skipTaskbarSignal;
};

class FakeWorkspace : public QObject
{
    Q_OBJECT
    Q_PROPERTY(FakeSignal *windowAdded READ sigWindowAdded CONSTANT)
    Q_PROPERTY(FakeSignal *windowRemoved READ sigWindowRemoved CONSTANT)
    Q_PROPERTY(FakeSignal *windowActivated READ sigWindowActivated CONSTANT)
    Q_PROPERTY(QObject *activeWindow READ activeWindow WRITE setActiveWindow)

public:
    explicit FakeWorkspace(QJSEngine *engine, QObject *parent = nullptr)
        : QObject(parent)
        , m_engine(engine)
    {
    }

    void addWindow(FakeWindow *window)
    {
        m_windows.append(window);
        m_proxies.append(QJSValue());
        m_proxies.last() = m_engine->newQObject(window);
    }

    // KWin 6: workspace.windowList() devuelve un array de ventanas.
    Q_INVOKABLE QJSValue windowList()
    {
        QJSValue array = m_engine->newArray(quint32(m_proxies.size()));
        for (int i = 0; i < m_proxies.size(); ++i)
            array.setProperty(quint32(i), m_proxies.at(i));
        return array;
    }

    QJSValue proxyFor(const QString &id)
    {
        for (int i = 0; i < m_windows.size(); ++i) {
            if (m_windows.at(i)->internalId() == id)
                return m_proxies.at(i);
        }
        return QJSValue();
    }

    FakeSignal *sigWindowAdded() { return &m_added; }
    FakeSignal *sigWindowRemoved() { return &m_removed; }
    FakeSignal *sigWindowActivated() { return &m_activated; }
    QObject *activeWindow() const { return m_active; }
    void setActiveWindow(QObject *window) { m_active = window; }

private:
    QJSEngine *m_engine = nullptr;
    QList<FakeWindow *> m_windows;
    QList<QJSValue> m_proxies;
    QObject *m_active = nullptr;
    FakeSignal m_added;
    FakeSignal m_removed;
    FakeSignal m_activated;
};

// Globals que KWin inyecta en el script, instrumentados.
class Recorder : public QObject
{
    Q_OBJECT

public:
    struct Call
    {
        QString service;
        QString path;
        QString interface;
        QString method;
        QString argument;
    };

    QStringList prints;
    QList<Call> calls;
    QString activateId;
    bool failReadConfig = false;

public slots:
    void print(const QString &message) { prints.append(message); }

    void callDBus(const QString &service, const QString &path, const QString &interface,
                  const QString &method, const QString &argument)
    {
        calls.append(Call{service, path, interface, method, argument});
    }

    QString readConfig(const QString &key, const QString &fallback) const
    {
        if (key == QStringLiteral("ActivateId"))
            return activateId.isEmpty() ? fallback : activateId;
        return fallback;
    }

public:
    QStringList methods() const
    {
        QStringList result;
        for (const Call &call : calls)
            result.append(call.method);
        return result;
    }

    int countMethod(const QString &method) const { return methods().count(method); }

    QString lastArgument(const QString &method) const
    {
        for (int i = calls.size() - 1; i >= 0; --i) {
            if (calls.at(i).method == method)
                return calls.at(i).argument;
        }
        return QString();
    }

    QJsonArray lastSnapshot() const
    {
        return QJsonDocument::fromJson(lastArgument(QStringLiteral("Snapshot")).toUtf8()).array();
    }
};

QString readScript(const QString &path)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
        return QString();
    return QString::fromUtf8(file.readAll());
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication application(argc, argv);

    const QString scriptPath = argc > 1
        ? QString::fromLocal8Bit(argv[1])
        : QStringLiteral("desktop/shell/orion-shell/kwin/orion-windows/contents/code/main.js");
    const QString source = readScript(scriptPath);
    if (source.isEmpty()) {
        std::printf("FALLO: no se pudo leer el script en %s\n", qPrintable(scriptPath));
        return 2;
    }

    QJSEngine engine;
    Recorder recorder;
    FakeWorkspace workspace(&engine);

    auto makeWindow = [&](const QString &id, const QString &appId, const QString &title,
                          const QString &desktopName, int pid) {
        auto *window = new FakeWindow(id, appId, title, QStringLiteral("desktop-" ) + desktopName,
                                      desktopName, pid, &workspace);
        workspace.addWindow(window);
        return window;
    };

    FakeWindow *dolphin = makeWindow(QStringLiteral("uuid-dolphin"), QStringLiteral("org.kde.dolphin"),
                                     QStringLiteral("Dolphin — Inicio"), QStringLiteral("Escritorio 1"), 4321);
    dolphin->setActive(true);
    FakeWindow *konsole = makeWindow(QStringLiteral("uuid-konsole"), QStringLiteral("org.kde.Konsole"),
                                     QStringLiteral("Konsole"), QStringLiteral("Escritorio 2"), 5555);
    konsole->setMinimized(true);
    FakeWindow *panel = makeWindow(QStringLiteral("uuid-panel"), QStringLiteral("orion.panel"),
                                   QStringLiteral("ORION Top Bar"), QStringLiteral("Escritorio 1"), 900);
    panel->setSkipTaskbar(true);

    engine.globalObject().setProperty(QStringLiteral("__rec"), engine.newQObject(&recorder));
    engine.globalObject().setProperty(QStringLiteral("workspace"), engine.newQObject(&workspace));

    // Shims de los globals: el script los llama como funciones normales.
    engine.evaluate(QStringLiteral(
        "function print(message) { __rec.print(String(message)); }\n"
        "function callDBus(service, path, iface, method, argument) {\n"
        "    __rec.callDBus(service, path, iface, method, argument === undefined ? '' : String(argument));\n"
        "}\n"
        "function readConfig(key, fallback) { return __rec.readConfig(key, fallback === undefined ? '' : String(fallback)); }\n"));

    const QJSValue firstRun = engine.evaluate(source, scriptPath);
    check(!firstRun.isError(), "el script de KWin se evalua sin error");
    if (firstRun.isError())
        std::printf("  error JS: %s\n", qPrintable(firstRun.toString()));

    // --- arranque -----------------------------------------------------------
    check(recorder.countMethod(QStringLiteral("TrackerHello")) == 1,
          "publica TrackerHello al cargar");

    const QJsonArray snapshot = recorder.lastSnapshot();
    check(recorder.countMethod(QStringLiteral("Snapshot")) == 1,
          "publica un Snapshot inicial");
    check(snapshot.size() == 2, "el snapshot excluye las ventanas con skipTaskbar");

    const QJsonObject first = snapshot.at(0).toObject();
    check(first.value(QStringLiteral("id")).toString() == QStringLiteral("uuid-dolphin"),
          "el payload lleva el id estable (internalId)");
    check(first.value(QStringLiteral("appId")).toString() == QStringLiteral("org.kde.dolphin"),
          "el payload lleva el app_id de Wayland");
    check(first.value(QStringLiteral("title")).toString() == QStringLiteral("Dolphin — Inicio"),
          "el payload lleva el titulo real");
    check(first.value(QStringLiteral("active")).toBool() == true,
          "el payload marca la ventana activa");
    check(first.value(QStringLiteral("minimized")).toBool() == false,
          "el payload marca el estado minimizado");
    check(first.value(QStringLiteral("desktopName")).toString() == QStringLiteral("Escritorio 1"),
          "el payload lleva el escritorio virtual asociado");
    check(first.value(QStringLiteral("pid")).toInt() == 4321,
          "el payload lleva el pid");
    check(snapshot.at(1).toObject().value(QStringLiteral("appId")).toString()
              == QStringLiteral("org.kde.konsole"),
          "el app_id se normaliza a minusculas");
    check(snapshot.at(1).toObject().value(QStringLiteral("minimized")).toBool() == true,
          "el payload respeta el estado minimizado de cada ventana");

    check(workspace.sigWindowAdded()->connectCount() == 1,
          "se suscribe una sola vez al alta de ventanas");
    check(workspace.sigWindowActivated()->connectCount() == 1,
          "se suscribe una sola vez a la activacion de ventanas");
    check(workspace.sigWindowRemoved()->connectCount() == 1,
          "se suscribe una sola vez al cierre de ventanas");
    check(dolphin->sigCaption()->connectCount() == 1,
          "se suscribe una sola vez al titulo de cada ventana");

    // --- alta ---------------------------------------------------------------
    FakeWindow *kate = makeWindow(QStringLiteral("uuid-kate"), QStringLiteral("org.kde.kate"),
                                  QStringLiteral("Kate — notas.md"), QStringLiteral("Escritorio 1"), 777);
    workspace.sigWindowAdded()->fire(workspace.proxyFor(QStringLiteral("uuid-kate")));
    const QJsonObject opened = QJsonDocument::fromJson(
        recorder.lastArgument(QStringLiteral("WindowOpened")).toUtf8()).object();
    check(opened.value(QStringLiteral("id")).toString() == QStringLiteral("uuid-kate"),
          "windowAdded publica WindowOpened de la ventana nueva");
    check(recorder.countMethod(QStringLiteral("WindowOpened")) == 1,
          "el alta se publica una sola vez");

    // Una ventana ya seguida que vuelve a emitir windowAdded no es un alta.
    workspace.sigWindowAdded()->fire(workspace.proxyFor(QStringLiteral("uuid-kate")));
    check(recorder.countMethod(QStringLiteral("WindowOpened")) == 1,
          "una ventana ya seguida no se republica como alta");
    check(recorder.countMethod(QStringLiteral("WindowUpdated")) == 1,
          "esa reemision entra como cambio, no como fila nueva");
    check(kate->sigCaption()->connectCount() == 1,
          "reemitir el alta no duplica las senales de la ventana");

    // --- cambios ------------------------------------------------------------
    dolphin->setCaption(QStringLiteral("Dolphin — /tmp"));
    const QJsonObject updated = QJsonDocument::fromJson(
        recorder.lastArgument(QStringLiteral("WindowUpdated")).toUtf8()).object();
    check(updated.value(QStringLiteral("id")).toString() == QStringLiteral("uuid-dolphin"),
          "captionChanged publica WindowUpdated con el id");
    check(updated.value(QStringLiteral("title")).toString() == QStringLiteral("Dolphin — /tmp"),
          "el cambio lleva el titulo nuevo");

    konsole->setMinimized(false);
    const QJsonObject restored = QJsonDocument::fromJson(
        recorder.lastArgument(QStringLiteral("WindowUpdated")).toUtf8()).object();
    check(restored.value(QStringLiteral("minimized")).toBool() == false,
          "minimizedChanged publica el estado minimizado nuevo");

    workspace.sigWindowActivated()->fire(workspace.proxyFor(QStringLiteral("uuid-konsole")));
    check(recorder.lastArgument(QStringLiteral("WindowActivated")) == QStringLiteral("uuid-konsole"),
          "windowActivated publica el id de la ventana activa");

    workspace.sigWindowRemoved()->fire(workspace.proxyFor(QStringLiteral("uuid-dolphin")));
    check(recorder.lastArgument(QStringLiteral("WindowClosed")) == QStringLiteral("uuid-dolphin"),
          "windowRemoved publica el id de la ventana cerrada");

    // --- re-ejecucion (Script.run) -----------------------------------------
    const int snapshotsBefore = recorder.countMethod(QStringLiteral("Snapshot"));
    const QJSValue secondRun = engine.evaluate(source, scriptPath);
    check(!secondRun.isError(), "la re-ejecucion no rompe el script");
    check(workspace.sigWindowAdded()->connectCount() == 1,
          "la re-ejecucion NO vuelve a conectar las senales del workspace");
    check(dolphin->sigCaption()->connectCount() == 1,
          "la re-ejecucion NO vuelve a conectar las senales de las ventanas");
    check(recorder.countMethod(QStringLiteral("Snapshot")) == snapshotsBefore,
          "la re-ejecucion no republica el snapshot");

    // --- activacion pedida por el shell ------------------------------------
    recorder.activateId = QStringLiteral("uuid-konsole");
    konsole->setMinimized(true);
    const QJSValue activateRun = engine.evaluate(source, scriptPath);
    check(!activateRun.isError(), "el script atiende la peticion de activacion");
    check(recorder.lastArgument(QStringLiteral("TrackerActivated"))
              == QStringLiteral("uuid-konsole|ok"),
          "la activacion confirmada responde <id>|ok");
    check(konsole->minimized() == false, "activar desminimiza la ventana");
    check(workspace.activeWindow() == konsole,
          "activar pone la ventana como activeWindow del compositor");

    recorder.activateId = QStringLiteral("uuid-fantasma");
    engine.evaluate(source, scriptPath);
    check(recorder.lastArgument(QStringLiteral("TrackerActivated"))
              == QStringLiteral("uuid-fantasma|no existe esa ventana"),
          "un id inexistente responde con el motivo real");

    // --- sin sondeo ---------------------------------------------------------
    check(!source.contains(QStringLiteral("setInterval")),
          "el script no usa setInterval (sin sondeo)");
    check(!source.contains(QStringLiteral("QTimer")) && !source.contains(QStringLiteral("new Timer")),
          "el script no crea temporizadores (sin sondeo)");

    std::printf("\nRESULTADO=%s fallos=%d\n", g_failures == 0 ? "PASS" : "FALLO", g_failures);
    return g_failures == 0 ? 0 : 1;
}

#include "test_kwin_script_provider.moc"
