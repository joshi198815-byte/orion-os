#include "kwinwindows.h"

#include <QCoreApplication>
#include <QDBusConnectionInterface>
#include <QDBusError>
#include <QDBusVariant>
#include <QDir>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonValue>
#include <QSettings>
#include <QStandardPaths>
#include <QStringList>
#include <QTimer>

namespace {

// Variantes de nombre de interfaz que se han visto en la familia KWin. Se
// prueban en orden; el error real de cada intento se acumula para QML.
const QStringList kScriptingInterfaces = {
    QStringLiteral("org.kde.kwin.Scripting"),
    QStringLiteral("org.kde.KWin.Scripting"),
    QString(),
};

const QStringList kScriptInterfaces = {
    QStringLiteral("org.kde.kwin.Script"),
    QStringLiteral("org.kde.KWin.Script"),
    QString(),
};

const QStringList kKWinInterfaces = {
    QStringLiteral("org.kde.KWin"),
    QString(),
};

bool isUnknown(const QDBusError &error)
{
    const QString name = error.name();
    return name == QLatin1String("org.freedesktop.DBus.Error.UnknownMethod")
        || name == QLatin1String("org.freedesktop.DBus.Error.UnknownInterface")
        || name == QLatin1String("org.freedesktop.DBus.Error.UnknownObject")
        || name == QLatin1String("org.freedesktop.DBus.Error.InvalidArgs")
        || name == QLatin1String("org.freedesktop.DBus.Error.NotSupported");
}

// QDBusMessage no expone error(): el error se extrae con QDBusError(reply).
QDBusError errorOf(const QDBusMessage &reply)
{
    return QDBusError(reply);
}

QString describeError(const QDBusMessage &reply)
{
    const QDBusError error = errorOf(reply);
    if (error.isValid())
        return QStringLiteral("%1: %2").arg(error.name(), error.message());
    return QStringLiteral("respuesta inesperada del compositor");
}

// Habilita un plugin de scripting de KWin en kwinrc ([Plugins] <Id>Enabled=true).
// Es la unica via que EJECUTA el JS: `loadScript`+`start`/`run` por D-Bus
// contestan OK y no corren nada (medido in-guest 2026-12-10: script id=1
// cargado, lastError vacio, total=0 y ni un print del JS).
bool enableKwinScriptPlugin(const QString &kwinrcPath, const QString &pluginId, QString *error)
{
    if (kwinrcPath.isEmpty() || pluginId.isEmpty()) {
        if (error)
            *error = QStringLiteral("sin ruta de kwinrc o sin id de plugin");
        return false;
    }

    QSettings ini(kwinrcPath, QSettings::IniFormat);
    ini.setValue(QStringLiteral("Plugins/%1Enabled").arg(pluginId), true);
    ini.sync();
    if (ini.status() != QSettings::NoError) {
        if (error)
            *error = QStringLiteral("no se pudo escribir %1 ([Plugins] %2Enabled)")
                         .arg(kwinrcPath, pluginId);
        return false;
    }
    return true;
}

} // namespace

KWinWindowsBackend::KWinWindowsBackend(const QDBusConnection &connection, QObject *parent)
    : QObject(parent)
    , m_bus(connection)
{
}

KWinWindowsBackend::~KWinWindowsBackend()
{
    stopPublisher();
    if (m_registered) {
        m_bus.unregisterObject(trackerPath());
        m_bus.unregisterService(m_trackerService);
        m_registered = false;
    }
}

namespace {

// Rutas donde puede vivir el publicador de ventanas, en orden de preferencia.
// Existe como funcion aparte porque el mensaje de fallo tambien las necesita:
// cuando el script falta, el serial del guest solo decia "no se encontro el
// script" sin decir DONDE se busco, y diagnosticarlo costo una corrida de QEMU
// entera (P7, 2026-12-10: la imagen de runtime no traia ninguna de las seis).
QStringList scriptCandidates()
{
    // Orden: primero el sitio donde KWin busca los scripts de usuario
    // ($XDG_DATA_DIRS/kwin/scripts/<id> y ~/.local/share/kwin/scripts/<id>),
    // porque esa ruta ademas se puede habilitar con [Plugins] <id>Enabled=true.
    // La copia propia en share/orion/kwin queda como respaldo.
    return {
        QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation)
            + QStringLiteral("/kwin/scripts/orion-windows"),
        QStringLiteral("/usr/local/share/kwin/scripts/orion-windows"),
        QStringLiteral("/usr/share/kwin/scripts/orion-windows"),
        QCoreApplication::applicationDirPath() + QStringLiteral("/../share/orion/kwin/orion-windows"),
        QStringLiteral("/usr/local/share/orion/kwin/orion-windows"),
        QStringLiteral("/usr/share/orion/kwin/orion-windows"),
    };
}

} // namespace

QString KWinWindowsBackend::scriptPath() const
{
    if (!m_scriptPath.isEmpty())
        return m_scriptPath;

    const QByteArray override = qgetenv("ORION_KWIN_SCRIPT");
    if (!override.isEmpty())
        return QString::fromLocal8Bit(override);

    const QStringList candidates = scriptCandidates();
    for (const QString &candidate : candidates) {
        const QString clean = QDir::cleanPath(candidate);
        if (QFileInfo::exists(clean + QStringLiteral("/metadata.json")))
            return clean;
    }
    return {};
}

QString KWinWindowsBackend::configFilePath() const
{
    const QByteArray override = qgetenv("ORION_KWINRC");
    if (!override.isEmpty())
        return QString::fromLocal8Bit(override);
    const QString base = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
    return base + QStringLiteral("/kwinrc");
}

QDBusMessage KWinWindowsBackend::call(const QString &path, const QString &interface,
                                      const QString &method,
                                      const QVariantList &arguments) const
{
    // Interfaz vacia = el bus resuelve por nombre de metodo. Se usa como ultimo
    // recurso porque KWin publica la misma interfaz con dos capitalizaciones.
    QDBusMessage message = QDBusMessage::createMethodCall(m_service, path, interface, method);
    if (!arguments.isEmpty())
        message.setArguments(arguments);
    return m_bus.call(message, QDBus::Block, m_timeout);
}

bool KWinWindowsBackend::ensureRegistration(QString *error)
{
    if (m_registered)
        return true;
    if (!m_bus.isConnected()) {
        if (error)
            *error = QStringLiteral("no hay bus de sesion");
        return false;
    }
    if (!m_bus.registerService(m_trackerService)) {
        if (error) {
            *error = QStringLiteral("no se pudo registrar %1 en el bus: %2")
                         .arg(m_trackerService,
                              m_bus.lastError().isValid() ? m_bus.lastError().message()
                                                          : QStringLiteral("nombre ocupado"));
        }
        return false;
    }
    if (!m_bus.registerObject(trackerPath(), this, QDBusConnection::ExportAllSlots)) {
        if (error) {
            *error = QStringLiteral("no se pudo exportar %1: %2")
                         .arg(trackerPath(), m_bus.lastError().message());
        }
        m_bus.unregisterService(m_trackerService);
        return false;
    }
    m_registered = true;
    return true;
}

bool KWinWindowsBackend::subscribe(const Sink &sink)
{
    m_sink = sink;
    QString error;
    if (!ensureRegistration(&error)) {
        setLastError(error);
        return false;
    }

    // Desconexion/reconexion del compositor: se informa a QML en vez de dejar
    // un dock con datos viejos.
    m_bus.connect(QStringLiteral("org.freedesktop.DBus"), QStringLiteral("/org/freedesktop/DBus"),
                  QStringLiteral("org.freedesktop.DBus"), QStringLiteral("NameOwnerChanged"),
                  this, SLOT(onNameOwnerChanged(QString, QString, QString)));
    return true;
}

void KWinWindowsBackend::onNameOwnerChanged(const QString &name, const QString &oldOwner,
                                            const QString &newOwner)
{
    if (name != m_service)
        return;
    if (newOwner.isEmpty()) {
        m_ready = false;
        m_scriptId = -1;
        publishAvailability(false, QStringLiteral("%1 desaparecio del bus").arg(m_service));
        return;
    }
    if (oldOwner.isEmpty()) {
        // KWin volvio (o arranco despues que el shell): se recarga el publicador.
        QString reason;
        if (!startPublisher(&reason))
            publishAvailability(false, reason);
    }
}

void KWinWindowsBackend::publishAvailability(bool available, const QString &reason)
{
    if (m_sink.availabilityChanged)
        m_sink.availabilityChanged(available, reason);
}

void KWinWindowsBackend::setLastError(const QString &message)
{
    m_lastError = message;
}

bool KWinWindowsBackend::parseWindow(const QString &payload, WindowInfo *info,
                                     QString *error) const
{
    QJsonParseError parseError{};
    const QJsonDocument document = QJsonDocument::fromJson(payload.toUtf8(), &parseError);
    if (parseError.error != QJsonParseError::NoError) {
        if (error)
            *error = QStringLiteral("JSON invalido del script de KWin: %1")
                         .arg(parseError.errorString());
        return false;
    }
    if (!document.isObject()) {
        if (error)
            *error = QStringLiteral("el evento de ventana no es un objeto JSON");
        return false;
    }
    QString reason;
    *info = WindowInfo::fromJson(document.object(), &reason);
    if (!info->isValid()) {
        if (error)
            *error = reason;
        return false;
    }
    return true;
}

bool KWinWindowsBackend::startPublisher(QString *error)
{
    const QString path = scriptPath();
    if (path.isEmpty()) {
        // Se listan las rutas probadas: sin eso, el serial solo dice "no esta"
        // y hay que adivinar si el build no lo copio o si quedo en otro sitio.
        QStringList checked;
        const QStringList candidates = scriptCandidates();
        for (const QString &candidate : candidates)
            checked.append(QDir::cleanPath(candidate));
        const QString reason = QStringLiteral(
            "no se encontro el script de KWin (orion-windows); se busco en: %1 "
            "(definir ORION_KWIN_SCRIPT apuntando a un directorio con metadata.json)")
            .arg(checked.join(QStringLiteral(", ")));
        if (error)
            *error = reason;
        setLastError(reason);
        return false;
    }
    if (!m_bus.isConnected()) {
        const QString reason = QStringLiteral("no hay bus de sesion");
        if (error)
            *error = reason;
        setLastError(reason);
        return false;
    }

    QStringList failures;
    int id = -1;

    // --- Camino A: script instalado en kwin/scripts y habilitado en kwinrc ----
    // KWin solo ejecuta los scripts que descubre en $XDG_DATA_DIRS/kwin/scripts
    // (o ~/.local/share/kwin/scripts) y que estan habilitados en [Plugins]. Si
    // el script esta ahi, se habilita y se pide `reconfigure`: KWin lo carga sin
    // reiniciar sesion y llama a TrackerHello. Si no saluda, se informa el fallo
    // en vez de dejar available=false con lastError vacio.
    const QString scriptsMarker = QStringLiteral("/kwin/scripts/");
    const int markerAt = path.indexOf(scriptsMarker);
    if (markerAt >= 0) {
        const QString pluginId = path.mid(markerAt + scriptsMarker.length());
        QString rcError;
        if (enableKwinScriptPlugin(configFilePath(), pluginId, &rcError)) {
            m_scriptPlugin = pluginId;
            QStringList reconfigureFailures;
            bool reconfigured = false;
            for (const QString &interface : kKWinInterfaces) {
                QDBusMessage reply = call(QStringLiteral("/KWin"), interface,
                                          QStringLiteral("reconfigure"));
                if (reply.type() == QDBusMessage::ErrorMessage) {
                    reconfigureFailures.append(describeError(reply));
                    continue;
                }
                QTimer::singleShot(5000, this, [this, pluginId]() {
                    if (m_ready)
                        return;
                    const QString reason = QStringLiteral(
                        "el script %1 esta habilitado en kwinrc pero no saludo "
                        "(TrackerHello): KWin no lo ejecuto").arg(pluginId);
                    setLastError(reason);
                    publishAvailability(false, reason);
                });
                // Sin `return`: el reconfigure deja el plugin habilitado, pero
                // KWin 6 normalmente ignora los plugins nuevos hasta reiniciar
                // la sesion. Se sigue con la carga directa (camino B), que es la
                // que ejecuta el script AHORA.
                reconfigured = true;
                break;
            }
            if (!reconfigured)
                failures.append(QStringLiteral("reconfigure: %1")
                                    .arg(reconfigureFailures.join(QStringLiteral(" | "))));
        } else {
            failures.append(rcError);
        }
    }

    // --- Camino B: carga por D-Bus (KWin 5 y respaldo) ------------------------
    // `loadScript(filePath, pluginName)` espera el NOMBRE DEL PLUGIN de
    // scripting ("javascript"), no el id del script. Pasar el id hacia que KWin
    // aceptara la llamada y no ejecutara nada: el shell quedaba con
    // `available=false` y sin un solo error visible. Se prueban las variantes
    // porque la firma cambio entre KWin 5 y 6.
    // `loadScript` espera el ARCHIVO del script, no el directorio del paquete.
    // Pasarle el directorio hace que KWin cree el Script, conteste un id y
    // ejecute NADA: sintoma exacto medido in-guest (id=1, run() OK, ni un print
    // del JS, available=false). Si el camino trae un paquete (meta.json +
    // contents/code/main.js) se carga ese archivo.
    QString scriptFile = path;
    if (QFileInfo(path).isDir())
        scriptFile = QDir(path).filePath(QStringLiteral("contents/code/main.js"));
    if (!QFileInfo::exists(scriptFile)) {
        const QString reason = QStringLiteral(
            "el paquete de KWin no tiene el script ejecutable (%1)").arg(scriptFile);
        failures.append(reason);
    }

    const QList<QStringList> argumentVariants = {
        {scriptFile, m_scriptPlugin},
        {scriptFile, QStringLiteral("javascript")},
        {scriptFile},
    };
    for (const QString &interface : kScriptingInterfaces) {
        for (const QStringList &args : argumentVariants) {
            QDBusMessage reply = call(QStringLiteral("/Scripting"), interface,
                                      QStringLiteral("loadScript"), QVariantList(args.begin(), args.end()));
            if (reply.type() == QDBusMessage::ErrorMessage) {
                failures.append(describeError(reply));
                continue;
            }
            id = reply.arguments().isEmpty() ? -1 : reply.arguments().first().toInt();
            if (id > 0)
                break;
            failures.append(QStringLiteral("loadScript devolvio %1").arg(id));
        }
        if (id > 0)
            break;
    }

    if (id <= 0) {
        if (error) {
            *error = QStringLiteral("KWin no acepto el script: %1").arg(failures.join(" | "));
        }
        setLastError(error ? *error : QString());
        return false;
    }
    m_scriptId = id;

    // `start()` arranca TODOS los scripts cargados por la via D-Bus y en KWin 6
    // contesta OK sin ejecutar nada si el script se cargo con loadScript (medido
    // 2026-12-10: `publicador de KWin cargado (script id=1)`, lastError vacio y
    // aun asi available=false / total=0 / ni un print del JS). La via correcta
    // es `org.kde.kwin.Script.run()` sobre /Scripting/Script<id>; `start()` queda
    // como respaldo para KWin 5.
    const QStringList runInterfaces = {
        QStringLiteral("org.kde.kwin.Script"),
        QStringLiteral("org.kde.KWin.Script"),
    };
    const QString scriptObject = QStringLiteral("/Scripting/Script%1").arg(id);
    QStringList startFailures;
    bool started = false;
    for (const QString &interface : runInterfaces) {
        QDBusMessage reply = call(scriptObject, interface, QStringLiteral("run"));
        if (reply.type() == QDBusMessage::ErrorMessage) {
            startFailures.append(describeError(reply));
            continue;
        }
        started = true;
        break;
    }
    if (!started) {
        for (const QString &interface : kScriptingInterfaces) {
            QDBusMessage reply = call(QStringLiteral("/Scripting"), interface,
                                      QStringLiteral("start"));
            if (reply.type() == QDBusMessage::ErrorMessage) {
                startFailures.append(describeError(reply));
                if (!isUnknown(errorOf(reply)))
                    break;
                continue;
            }
            started = true;
            break;
        }
    }
    if (!started) {
        if (error) {
            *error = QStringLiteral("KWin no arranco el script %1: %2")
                         .arg(id)
                         .arg(startFailures.join(" | "));
        }
        setLastError(error ? *error : QString());
        return false;
    }

    // El script publica TrackerHello al ejecutarse: con eso `ready` pasa a true
    // y el modelo sabe que los eventos son reales.
    return true;
}

void KWinWindowsBackend::stopPublisher()
{
    if (m_scriptId <= 0)
        return;
    const QString path = QStringLiteral("/Script/%1").arg(m_scriptId);
    for (const QString &interface : kScriptInterfaces) {
        QDBusMessage reply = call(path, interface, QStringLiteral("stop"));
        if (reply.type() != QDBusMessage::ErrorMessage)
            break;
        if (!isUnknown(errorOf(reply)))
            break;
    }
    m_scriptId = -1;
    m_ready = false;
}

bool KWinWindowsBackend::activateDirect(const QString &id, QString *error)
{
    QStringList failures;
    for (const QString &interface : kKWinInterfaces) {
        QDBusMessage reply = call(QStringLiteral("/KWin"), interface,
                                  QStringLiteral("activateWindow"), {id});
        if (reply.type() != QDBusMessage::ErrorMessage)
            return true;
        failures.append(describeError(reply));
        if (!isUnknown(errorOf(reply))) {
            // El metodo existe pero rechazo la peticion: no se insiste.
            if (error)
                *error = failures.join(" | ");
            m_directBlocked = true;
            return false;
        }
    }
    m_directBlocked = true;
    if (error)
        *error = failures.join(" | ");
    return false;
}

bool KWinWindowsBackend::activateViaProperty(const QString &id, QString *error)
{
    // Properties.Set se envia al SERVICIO del compositor (no al bus): es la
    // misma forma en que KWin 6 acepta el cambio de escritorio activo.
    QDBusMessage message = QDBusMessage::createMethodCall(
        m_service, QStringLiteral("/KWin"), QStringLiteral("org.freedesktop.DBus.Properties"),
        QStringLiteral("Set"));
    message.setArguments({QStringLiteral("org.kde.KWin"), QStringLiteral("activeWindow"),
                          QVariant::fromValue(QDBusVariant(QVariant(id)))});
    const QDBusMessage reply = m_bus.call(message, QDBus::Block, m_timeout);
    if (reply.type() != QDBusMessage::ErrorMessage)
        return true;
    if (error)
        *error = describeError(reply);
    if (isUnknown(errorOf(reply)))
        m_propertyBlocked = true;
    return false;
}

bool KWinWindowsBackend::actionViaScript(const QString &action, const QString &id,
                                         QString *error)
{
    if (m_scriptId <= 0) {
        if (error)
            *error = QStringLiteral("el script de KWin no esta cargado (id %1)").arg(m_scriptId);
        return false;
    }

    // Canal de vuelta: la clave que el script lee con readConfig() al ejecutarse.
    const QString path = configFilePath();
    QSettings settings(path, QSettings::IniFormat);
    settings.beginGroup(QStringLiteral("Script-") + m_scriptPlugin);
    // `Action` dice que hacer con la ventana; `ActivateId` se sigue escribiendo
    // porque es la clave que ya lee el script publicado y lo que verifica
    // tests/cpp/test_kwinwindows_dbus.cpp.
    settings.setValue(QStringLiteral("Action"), action);
    settings.setValue(QStringLiteral("ActivateId"), id);
    settings.endGroup();
    settings.sync();
    if (settings.status() != QSettings::NoError) {
        if (error)
            *error = QStringLiteral("no se pudo escribir %1").arg(path);
        return false;
    }

    QStringList failures;
    const QString scriptPath = QStringLiteral("/Script/%1").arg(m_scriptId);
    for (const QString &interface : kScriptInterfaces) {
        QDBusMessage reply = call(scriptPath, interface, QStringLiteral("run"));
        if (reply.type() != QDBusMessage::ErrorMessage)
            return true;
        failures.append(describeError(reply));
        if (!isUnknown(errorOf(reply)))
            break;
    }
    if (error)
        *error = failures.join(" | ");
    return false;
}

bool KWinWindowsBackend::activateViaScript(const QString &id, QString *error)
{
    return actionViaScript(QStringLiteral("activate"), id, error);
}

bool KWinWindowsBackend::minimize(const QString &id, QString *error)
{
    if (id.isEmpty()) {
        if (error)
            *error = QStringLiteral("id de ventana vacio");
        return false;
    }
    QString reason;
    if (actionViaScript(QStringLiteral("minimize"), id, &reason))
        return true;
    if (error)
        *error = reason;
    setLastError(reason);
    return false;
}

bool KWinWindowsBackend::close(const QString &id, QString *error)
{
    if (id.isEmpty()) {
        if (error)
            *error = QStringLiteral("id de ventana vacio");
        return false;
    }
    QString reason;
    if (actionViaScript(QStringLiteral("close"), id, &reason))
        return true;
    if (error)
        *error = reason;
    setLastError(reason);
    return false;
}

bool KWinWindowsBackend::activate(const QString &id, QString *error)
{
    ++m_activationRequests;
    QString reason;
    if (error)
        error->clear();
    if (id.isEmpty()) {
        if (error)
            *error = QStringLiteral("id de ventana vacio");
        return false;
    }

    QStringList failures;
    if (!m_directBlocked) {
        QString reason1;
        if (activateDirect(id, &reason1)) {
            m_strategy = QStringLiteral("dbus-activateWindow");
            setLastError(QString());
            return true;
        }
        failures.append(reason1);
    }
    if (!m_propertyBlocked) {
        QString reason2;
        if (activateViaProperty(id, &reason2)) {
            m_strategy = QStringLiteral("dbus-property-activeWindow");
            setLastError(QString());
            return true;
        }
        failures.append(reason2);
    }
    QString reason3;
    if (actionViaScript(QStringLiteral("activate"), id, &reason3)) {
        // El resultado definitivo llega por TrackerActivated (el script
        // responde si pudo o no). Aqui solo consta que la peticion salio.
        m_strategy = QStringLiteral("kwin-script");
        setLastError(QString());
        return true;
    }
    failures.append(reason3);

    reason = QStringLiteral("no se pudo activar la ventana: %1").arg(failures.join(" | "));
    setLastError(reason);
    if (error)
        *error = reason;
    return false;
}

void KWinWindowsBackend::TrackerHello(const QString &version)
{
    m_version = version;
    m_ready = true;
    m_lastError.clear();
    publishAvailability(true, QString());
}

void KWinWindowsBackend::TrackerError(const QString &message)
{
    setLastError(QStringLiteral("script de KWin: %1").arg(message));
}

void KWinWindowsBackend::TrackerActivated(const QString &payload)
{
    const int separator = payload.lastIndexOf(QLatin1Char('|'));
    const QString result = separator >= 0 ? payload.mid(separator + 1) : payload;
    if (result == QLatin1String("ok")) {
        m_strategy = QStringLiteral("kwin-script");
        m_lastError.clear();
        return;
    }
    setLastError(QStringLiteral("el compositor no activo la ventana: %1").arg(result));
}

void KWinWindowsBackend::Snapshot(const QString &payload)
{
    QJsonParseError parseError{};
    const QJsonDocument document = QJsonDocument::fromJson(payload.toUtf8(), &parseError);
    if (!document.isArray()) {
        setLastError(QStringLiteral("snapshot invalido del script de KWin: %1")
                         .arg(parseError.errorString()));
        return;
    }
    const QJsonArray array = document.array();
    for (const QJsonValue &value : array) {
        if (!value.isObject())
            continue;
        QString reason;
        const WindowInfo info = WindowInfo::fromJson(value.toObject(), &reason);
        if (!info.isValid())
            continue;
        if (m_sink.windowOpened)
            m_sink.windowOpened(info);
    }
    m_ready = true;
    publishAvailability(true, QString());
}

void KWinWindowsBackend::WindowOpened(const QString &payload)
{
    WindowInfo info;
    QString error;
    if (!parseWindow(payload, &info, &error)) {
        setLastError(error);
        return;
    }
    if (m_sink.windowOpened)
        m_sink.windowOpened(info);
}

void KWinWindowsBackend::WindowUpdated(const QString &payload)
{
    WindowInfo info;
    QString error;
    if (!parseWindow(payload, &info, &error)) {
        setLastError(error);
        return;
    }
    if (m_sink.windowChanged)
        m_sink.windowChanged(info);
}

void KWinWindowsBackend::WindowClosed(const QString &id)
{
    if (id.isEmpty() || !m_sink.windowClosed)
        return;
    m_sink.windowClosed(id);
}

void KWinWindowsBackend::WindowActivated(const QString &id)
{
    if (m_sink.activeChanged)
        m_sink.activeChanged(id);
}
