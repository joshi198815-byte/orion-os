// ORION OS — integracion D-Bus del seguimiento de ventanas.
//
// No simula el dock: publica un KWin SIMULADO en el bus de sesion con las
// mismas piezas que se midieron en la imagen (org.kde.kwin.Scripting con
// loadScript/start, org.kde.KWin con activateWindow, org.kde.kwin.Script con
// run()) y comprueba el ciclo completo: shell registra org.orion.WindowTracker,
// KWin acepta el script, los eventos del script entran al MODELO REAL
// (WindowTracker), la activacion sale por la via que exista y la desconexion del
// compositor se informa con el motivo real.
//
// El sink que se comprueba es el del modelo (WindowTracker::setBackend), no uno
// paralelo: asi se verifica la cadena backend -> modelo -> QML de punta a punta.
//
// Uso: dbus-run-session -- ./test-kwinwindows-dbus

#include "kwinwindows.h"
#include "windowtracker.h"

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDir>
#include <QEventLoop>
#include <QFile>
#include <QTemporaryDir>
#include <QTimer>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-72s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

void pump(int ms)
{
    QEventLoop loop;
    QTimer::singleShot(ms, &loop, &QEventLoop::quit);
    loop.exec();
}

// --- KWin simulado ----------------------------------------------------------

class FakeScripting : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.kwin.Scripting")
public slots:
    int loadScript(const QString &filePath, const QString &pluginName)
    {
        loadedPath = filePath;
        loadedPlugin = pluginName;
        return scriptId;
    }
    void start() { started = true; }

public:
    QString loadedPath;
    QString loadedPlugin;
    bool started = false;
    int scriptId = 7;
};

class FakeKWin : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.KWin")
public slots:
    void activateWindow(const QString &id) { activated.append(id); }

public:
    QStringList activated;
};

class FakeScript : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.kwin.Script")
public slots:
    void run() { ++runs; }
    void stop() { ++stops; }

public:
    int runs = 0;
    int stops = 0;
};

// Objeto sin metodos: representa al KWin sin activateWindow ni activeWindow.
class SilentObject : public QObject
{
    Q_OBJECT
};

const char *kFakeKWin = "org.orion.Test.KWin";
const char *kTracker = "org.orion.WindowTracker.Test";

QString makeScriptDir(const QTemporaryDir &dir)
{
    const QString root = dir.path() + QStringLiteral("/orion-windows");
    QDir().mkpath(root + QStringLiteral("/contents/code"));
    QFile metadata(root + QStringLiteral("/metadata.json"));
    if (metadata.open(QIODevice::WriteOnly)) {
        metadata.write("{\"KPlugin\":{\"Id\":\"orion-windows\"},"
                       "\"X-Plasma-API\":\"javascript\","
                       "\"X-Plasma-MainScript\":\"code/main.js\"}");
        metadata.close();
    }
    // El ejecutable tambien tiene que existir: startPublisher() carga el
    // ARCHIVO, no el directorio (pasar el directorio hace que KWin acepte la
    // llamada, devuelva un id y no ejecute nada). Sin main.js el backend ni
    // siquiera intenta cargar y el fixture no representa un paquete real.
    QFile script(root + QStringLiteral("/contents/code/main.js"));
    if (script.open(QIODevice::WriteOnly)) {
        script.write("// fixture: publicador de ventanas de prueba\n");
        script.close();
    }
    return root;
}

void sendToTracker(const QString &method, const QStringList &arguments)
{
    QDBusMessage message = QDBusMessage::createMethodCall(
        QString::fromLatin1(kTracker), QStringLiteral("/org/orion/WindowTracker"),
        QStringLiteral("org.orion.WindowTracker"), method);
    QVariantList payload;
    for (const QString &argument : arguments)
        payload.append(argument);
    if (!payload.isEmpty())
        message.setArguments(payload);
    const QDBusMessage reply = QDBusConnection::sessionBus().call(message, QDBus::Block, 500);
    if (reply.type() == QDBusMessage::ErrorMessage)
        std::printf("  (aviso) %s: %s\n", method.toLocal8Bit().constData(),
                    reply.errorMessage().toLocal8Bit().constData());
}

} // namespace

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);
    QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) {
        std::printf("FALTA bus de sesion: ejecutar con dbus-run-session\nRESULTADO=FAIL\n");
        return 1;
    }

    QTemporaryDir scriptDir;
    QTemporaryDir configDir;
    const QString scriptPath = makeScriptDir(scriptDir);
    // El canal de vuelta escribe [Script-orion-windows] ActivateId en kwinrc.
    qputenv("ORION_KWINRC", (configDir.path() + QStringLiteral("/kwinrc")).toLocal8Bit());

    FakeScripting scripting;
    FakeKWin kwin;
    FakeScript script;
    check(bus.registerService(QString::fromLatin1(kFakeKWin)), "se publica el KWin simulado");
    check(bus.registerObject(QStringLiteral("/Scripting"), &scripting,
                             QDBusConnection::ExportAllSlots),
          "objeto /Scripting exportado");
    check(bus.registerObject(QStringLiteral("/KWin"), &kwin, QDBusConnection::ExportAllSlots),
          "objeto /KWin exportado");
    check(bus.registerObject(QStringLiteral("/Script/7"), &script,
                             QDBusConnection::ExportAllSlots),
          "objeto /Script/7 exportado");

    KWinWindowsBackend backend(bus);
    backend.setServiceName(QString::fromLatin1(kFakeKWin));
    backend.setTrackerService(QString::fromLatin1(kTracker));
    backend.setScriptPath(scriptPath);
    backend.setTimeout(400);

    WindowTracker tracker;
    tracker.setBackend(&backend); // suscribe el sink DEL MODELO

    check(tracker.backend() == &backend,
          "el shell registra org.orion.WindowTracker y suscribe el modelo");
    check(bus.interface()->isServiceRegistered(QString::fromLatin1(kTracker)),
          "el nombre org.orion.WindowTracker existe en el bus");
    check(!tracker.available(), "sin eventos todavia el compositor no se da por disponible");

    // --- carga del publicador ------------------------------------------------
    QString error;
    check(backend.startPublisher(&error), "KWin acepta el script (loadScript + start)");
    if (!error.isEmpty())
        std::printf("  motivo: %s\n", error.toLocal8Bit().constData());
    // loadScript recibe el ARCHIVO del paquete, no el directorio: con el
    // directorio KWin crea el Script, contesta un id y no ejecuta nada.
    const QString expectedScriptFile = scriptPath + QStringLiteral("/contents/code/main.js");
    check(scripting.loadedPath == expectedScriptFile,
          "loadScript recibe contents/code/main.js del paquete");
    check(scripting.loadedPlugin == QLatin1String("orion-windows"),
          "loadScript recibe el nombre de plugin orion-windows");
    check(scripting.started, "start() se llama tras cargar");
    check(backend.scriptId() == 7, "el backend conserva el id de script que devolvio KWin");

    // --- eventos del script -> modelo ---------------------------------------
    sendToTracker(QStringLiteral("TrackerHello"), {QStringLiteral("1.0")});
    pump(60);
    check(tracker.available(), "TrackerHello marca el compositor como disponible");

    sendToTracker(QStringLiteral("WindowOpened"),
                  {QStringLiteral("{\"id\":\"w1\",\"appId\":\"org.kde.dolphin\","
                                  "\"title\":\"Inicio\",\"active\":true,\"pid\":42}")});
    sendToTracker(QStringLiteral("WindowOpened"),
                  {QStringLiteral("{\"id\":\"w2\",\"appId\":\"firefox\",\"title\":\"ORION\"}")});
    pump(80);
    check(tracker.count() == 2, "dos WindowOpened entran al modelo como dos filas");
    check(tracker.activeAppId() == QLatin1String("org.kde.dolphin"),
          "la ventana activa del evento es la activa del modelo");
    check(tracker.countForApp(QStringList{QStringLiteral("dolphin")}) == 1,
          "el dock puede contar ventanas por candidata .desktop");

    sendToTracker(QStringLiteral("WindowUpdated"),
                  {QStringLiteral("{\"id\":\"w1\",\"appId\":\"org.kde.dolphin\","
                                  "\"title\":\"Inicio renombrado\",\"minimized\":true,"
                                  "\"active\":true,\"pid\":42}")});
    pump(80);
    check(tracker.count() == 2, "WindowUpdated no crea filas nuevas");
    check(tracker.data(tracker.index(0), WindowTracker::TitleRole).toString()
              == QLatin1String("Inicio renombrado"),
          "el cambio actualiza el titulo en el modelo");
    check(tracker.data(tracker.index(0), WindowTracker::MinimizedRole).toBool(),
          "el cambio actualiza el estado minimizado");

    sendToTracker(QStringLiteral("WindowActivated"), {QStringLiteral("w2")});
    pump(60);
    check(tracker.activeAppId() == QLatin1String("firefox"),
          "WindowActivated cambia la ventana activa del modelo");

    sendToTracker(QStringLiteral("WindowClosed"), {QStringLiteral("w2")});
    pump(60);
    check(tracker.count() == 1, "WindowClosed quita la ventana del modelo");
    check(tracker.activeAppId().isEmpty() || tracker.activeAppId() != QLatin1String("firefox"),
          "una ventana cerrada no queda como activa");

    // --- payload invalido y hostil ------------------------------------------
    sendToTracker(QStringLiteral("WindowOpened"), {QStringLiteral("{no es json")});
    pump(60);
    check(tracker.count() == 1, "un JSON invalido NO crea ventanas");
    check(backend.lastError().contains(QLatin1String("JSON")),
          "el JSON invalido deja el error real en lastError");

    sendToTracker(QStringLiteral("WindowOpened"),
                  {QStringLiteral("{\"id\":\"; rm -rf /\",\"appId\":\"$(reboot)\","
                                  "\"title\":\"$(reboot)\"}")});
    pump(60);
    check(tracker.count() == 2, "un payload hostil se procesa como DATO");
    check(tracker.windowsForApp(QStringList{QStringLiteral("$(reboot)")}).size() == 1,
          "el id/appId hostil se guarda como texto, sin ejecutar nada");

    // --- snapshot inicial ----------------------------------------------------
    sendToTracker(QStringLiteral("Snapshot"),
                  {QStringLiteral("[{\"id\":\"s1\",\"appId\":\"kate\",\"title\":\"a\"},"
                                  "{\"id\":\"s2\",\"appId\":\"kate\",\"title\":\"b\"}]")});
    pump(80);
    check(tracker.countForApp(QStringList{QStringLiteral("kate")}) == 2,
          "el snapshot inicial se incorpora al modelo");

    // --- activacion por D-Bus directo ---------------------------------------
    const QString dolphinId = tracker.windowsForApp(QStringList{QStringLiteral("dolphin")}).value(0);
    check(!dolphinId.isEmpty(), "se conoce el id real de la ventana de Dolphin");
    check(backend.activate(dolphinId, &error), "activate() encuentra una via valida");
    pump(40);
    check(kwin.activated.contains(dolphinId),
          "activateWindow llega al compositor con el id correcto");
    check(backend.activationStrategy() == QLatin1String("dbus-activateWindow"),
          "la via directa se registra como estrategia usada");

    // --- sin activateWindow: cae a la via del script ------------------------
    {
        SilentObject silent;
        bus.unregisterObject(QStringLiteral("/KWin"));
        check(bus.registerObject(QStringLiteral("/KWin"), &silent,
                                 QDBusConnection::ExportAllSlots),
              "/KWin queda sin metodos (simula un KWin sin activateWindow)");
        const int runsBefore = script.runs;
        QString reason;
        const bool requested = backend.activate(dolphinId, &reason);
        pump(60);
        check(requested, "sin activateWindow la activacion se pide por el script");
        if (!requested)
            std::printf("  motivo: %s\n", reason.toLocal8Bit().constData());
        check(script.runs > runsBefore, "se ejecuta org.kde.kwin.Script.run()");
        QFile config(configDir.path() + QStringLiteral("/kwinrc"));
        const bool opened = config.open(QIODevice::ReadOnly);
        const QString content = opened ? QString::fromUtf8(config.readAll()) : QString();
        if (opened)
            config.close();
        check(opened, "se escribe kwinrc para la peticion");
        check(content.contains(QLatin1String("ActivateId")), "kwinrc lleva la clave ActivateId");
        check(content.contains(dolphinId), "kwinrc lleva el id exacto de la ventana");
        // El resultado real lo devuelve el script por D-Bus.
        sendToTracker(QStringLiteral("TrackerActivated"), {dolphinId + QStringLiteral("|ok")});
        pump(40);
        check(backend.lastError().isEmpty(), "el script confirma la activacion sin error");
    }

    // --- desconexion del compositor -----------------------------------------
    bus.unregisterService(QString::fromLatin1(kFakeKWin));
    pump(250);
    check(!tracker.available(), "al irse el compositor el modelo queda no disponible");
    check(tracker.count() == 0, "sin compositor no se conservan ventanas viejas");
    check(tracker.lastError().contains(QLatin1String("desaparecio")),
          "el motivo de la desconexion llega a QML en lastError");
    check(!backend.ready(), "el backend deja de declararse listo");

    std::printf("\nRESULTADO=%s fallos=%d\n", g_failures == 0 ? "PASS" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}

#include "test_kwinwindows_dbus.moc"
