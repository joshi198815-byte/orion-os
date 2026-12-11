// ORION OS — Servicios del sistema (implementación).
//
// Ninguna lectura inventa datos: si la herramienta no está, `available` es
// false y `detail` dice por qué. Las acciones corren el comando real y, cuando
// falla, `lastError` lleva su stderr tal cual.

#include "systemservices.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QProcess>
#include <QRegularExpression>
#include <QStandardPaths>
#include <QStringList>
#include <QSysInfo>
#include <QTextStream>

#include <unistd.h>

#include <QProcess>
#include <QFileInfo>
#include <QDateTime>
#include <unistd.h>

namespace {

constexpr int kTimeoutMs = 4000;

QString programPath(const QString &name)
{
    return QStandardPaths::findExecutable(name);
}

// Sin shell de por medio: los argumentos van como lista.
bool run(const QString &program, const QStringList &args, QString *out, QString *errorOut)
{
    if (programPath(program).isEmpty()) {
        if (errorOut)
            *errorOut = QStringLiteral("%1 no está instalado").arg(program);
        return false;
    }
    QProcess process;
    process.setProgram(program);
    process.setArguments(args);
    process.start();
    if (!process.waitForStarted(kTimeoutMs)) {
        if (errorOut)
            *errorOut = QStringLiteral("%1 no arrancó").arg(program);
        return false;
    }
    if (!process.waitForFinished(kTimeoutMs)) {
        process.kill();
        process.waitForFinished(500);
        if (errorOut)
            *errorOut = QStringLiteral("%1 no respondió en %2 ms").arg(program).arg(kTimeoutMs);
        return false;
    }
    const QString stdoutText = QString::fromLocal8Bit(process.readAllStandardOutput()).trimmed();
    const QString stderrText = QString::fromLocal8Bit(process.readAllStandardError()).trimmed();
    if (out)
        *out = stdoutText;
    if (errorOut)
        *errorOut = stderrText;
    return process.exitStatus() == QProcess::NormalExit && process.exitCode() == 0;
}

QString readTextFile(const QString &path, bool *okOut = nullptr)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text)) {
        if (okOut)
            *okOut = false;
        return QString();
    }
    if (okOut)
        *okOut = true;
    return QString::fromLocal8Bit(file.readAll()).trimmed();
}

QString runtimeDir()
{
    const QByteArray runtime = qgetenv("XDG_RUNTIME_DIR");
    if (!runtime.isEmpty())
        return QString::fromLocal8Bit(runtime);
    return QStringLiteral("/run/user/%1").arg(QString::number(::getuid()));
}

} // namespace

SystemServices::SystemServices(QObject *parent)
    : QObject(parent)
{
    refresh();
}

void SystemServices::refresh()
{
    m_diagnostic.clear();
    readNetwork();
    readAudio();
    readPower();
    readHardware();
    readInput();
    readUpdates();
    m_capabilities = buildCapabilities();
    emit changed();
}

// --- Red ---------------------------------------------------------------------

void SystemServices::readNetwork()
{
    QVariantMap state;
    QStringList diagnostic;

    const bool hasNmcli = !programPath(QStringLiteral("nmcli")).isEmpty();
    state.insert(QStringLiteral("available"), false);
    state.insert(QStringLiteral("tool"), hasNmcli ? QStringLiteral("nmcli") : QStringLiteral("sysfs"));
    state.insert(QStringLiteral("enabled"), false);
    state.insert(QStringLiteral("connectivity"), QStringLiteral("unknown"));
    state.insert(QStringLiteral("device"), QString());
    state.insert(QStringLiteral("type"), QString());
    state.insert(QStringLiteral("connection"), QString());
    state.insert(QStringLiteral("ipv4"), QString());
    state.insert(QStringLiteral("detail"), QStringLiteral("NetworkManager no está instalado"));

    if (hasNmcli) {
        QString nmOut;
        QString nmErr;
        // `-t` = terse (sin cabecera); el separador es ':'.
        if (run(QStringLiteral("nmcli"),
                {QStringLiteral("-t"), QStringLiteral("-f"), QStringLiteral("DEVICE,TYPE,STATE,CONNECTION"),
                 QStringLiteral("device"), QStringLiteral("status")},
                &nmOut, &nmErr)) {
            diagnostic << QStringLiteral("nmcli device status");

            QString device;
            QString type;
            QString connection;
            const QStringList lines = nmOut.split(QLatin1Char('\n'), Qt::SkipEmptyParts);
            for (const QString &line : lines) {
                const QStringList fields = line.split(QLatin1Char(':'));
                if (fields.size() < 3)
                    continue;
                if (fields.at(2) == QLatin1String("connected")) {
                    device = fields.at(0);
                    type = fields.at(1);
                    connection = fields.mid(3).join(QLatin1Char(':'));
                    break;
                }
            }

            state.insert(QStringLiteral("available"), true);
            state.insert(QStringLiteral("device"), device);
            state.insert(QStringLiteral("type"), type);
            state.insert(QStringLiteral("connection"), connection);

            QString connectivity;
            QString connectivityErr;
            if (run(QStringLiteral("nmcli"),
                    {QStringLiteral("networking"), QStringLiteral("connectivity"), QStringLiteral("check")},
                    &connectivity, &connectivityErr)) {
                diagnostic << QStringLiteral("nmcli networking connectivity check");
                state.insert(QStringLiteral("connectivity"), connectivity);
                state.insert(QStringLiteral("enabled"), connectivity != QLatin1String("none"));
            }

            if (!device.isEmpty()) {
                QString ipOut;
                QString ipErr;
                if (run(QStringLiteral("nmcli"),
                        {QStringLiteral("-t"), QStringLiteral("-f"), QStringLiteral("IP4.ADDRESS"),
                         QStringLiteral("device"), QStringLiteral("show"), device},
                        &ipOut, &ipErr)) {
                    diagnostic << QStringLiteral("nmcli device show %1").arg(device);
                    for (const QString &line : ipOut.split(QLatin1Char('\n'), Qt::SkipEmptyParts)) {
                        const int sep = line.indexOf(QLatin1Char(':'));
                        if (sep > 0 && line.left(sep).startsWith(QLatin1String("IP4.ADDRESS"))) {
                            state.insert(QStringLiteral("ipv4"), line.mid(sep + 1));
                            break;
                        }
                    }
                }
            }
            state.insert(QStringLiteral("detail"), device.isEmpty()
                                                        ? QStringLiteral("sin dispositivo conectado")
                                                        : QStringLiteral("%1 · %2").arg(device, type));
        } else {
            state.insert(QStringLiteral("detail"),
                         nmErr.isEmpty() ? QStringLiteral("nmcli falló sin stderr") : nmErr);
        }
    }

    // Complemento honesto desde sysfs: operstate de las interfaces no-loopback.
    QStringList upInterfaces;
    const QDir netDir(QStringLiteral("/sys/class/net"));
    const QStringList interfaces = netDir.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    for (const QString &iface : interfaces) {
        if (iface == QLatin1String("lo"))
            continue;
        const QString operstate = readTextFile(netDir.filePath(iface + QStringLiteral("/operstate")));
        if (operstate == QLatin1String("up"))
            upInterfaces << iface;
    }
    state.insert(QStringLiteral("interfaces"), upInterfaces.join(QLatin1Char(' ')));
    if (!hasNmcli && !upInterfaces.isEmpty()) {
        state.insert(QStringLiteral("available"), true);
        state.insert(QStringLiteral("enabled"), true);
        state.insert(QStringLiteral("device"), upInterfaces.first());
        state.insert(QStringLiteral("detail"),
                     QStringLiteral("sysfs: %1 up (sin NetworkManager)").arg(upInterfaces.join(QLatin1Char(' '))));
    }

    m_diagnostic += diagnostic.join(QStringLiteral(" · "));
    m_network = state;
}

// --- Audio -------------------------------------------------------------------

void SystemServices::readAudio()
{
    QVariantMap state;
    state.insert(QStringLiteral("available"), false);
    state.insert(QStringLiteral("server"), QString());
    state.insert(QStringLiteral("sink"), QString());
    state.insert(QStringLiteral("volumePercent"), -1);
    state.insert(QStringLiteral("muted"), false);
    state.insert(QStringLiteral("tool"), QString());
    state.insert(QStringLiteral("detail"), QStringLiteral("sin servidor de audio en este host"));

    const QString runtime = runtimeDir();
    const bool pipewireSocket = QFileInfo::exists(runtime + QStringLiteral("/pipewire-0"));
    const bool pulseSocket = QFileInfo::exists(runtime + QStringLiteral("/pulse/native"));
    QString server;
    if (pipewireSocket)
        server = QStringLiteral("PipeWire");
    else if (pulseSocket)
        server = QStringLiteral("PulseAudio");

    const bool hasWpctl = !programPath(QStringLiteral("wpctl")).isEmpty();
    const bool hasPactl = !programPath(QStringLiteral("pactl")).isEmpty();

    if (hasWpctl) {
        QString out;
        QString err;
        if (run(QStringLiteral("wpctl"),
                {QStringLiteral("get-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@")},
                &out, &err)) {
            // Formato: "Volume: 0.50" o "Volume: 0.50 [MUTED]".
            static const QRegularExpression volumeRe(QStringLiteral("Volume:\\s*([0-9]*\\.?[0-9]+)"));
            const QRegularExpressionMatch match = volumeRe.match(out);
            int percent = -1;
            if (match.hasMatch()) {
                bool ok = false;
                const double ratio = match.captured(1).toDouble(&ok);
                if (ok)
                    percent = qBound(0, qRound(ratio * 100.0), 100);
            }
            state.insert(QStringLiteral("available"), true);
            state.insert(QStringLiteral("server"), server.isEmpty() ? QStringLiteral("PipeWire") : server);
            state.insert(QStringLiteral("tool"), QStringLiteral("wpctl"));
            state.insert(QStringLiteral("volumePercent"), percent);
            state.insert(QStringLiteral("muted"), out.contains(QLatin1String("[MUTED]")));
            state.insert(QStringLiteral("sink"), QStringLiteral("predeterminado"));
            state.insert(QStringLiteral("detail"), out);
            m_diagnostic += QStringLiteral(" · wpctl get-volume");
            m_audio = state;
            return;
        }
    }

    if (hasPactl) {
        QString out;
        QString err;
        if (run(QStringLiteral("pactl"),
                {QStringLiteral("get-sink-volume"), QStringLiteral("@DEFAULT_SINK@")},
                &out, &err)) {
            static const QRegularExpression percentRe(QStringLiteral("(\\d+)%"));
            const QRegularExpressionMatch match = percentRe.match(out);
            int percent = -1;
            if (match.hasMatch())
                percent = match.captured(1).toInt();

            QString muteOut;
            QString muteErr;
            bool muted = false;
            if (run(QStringLiteral("pactl"),
                    {QStringLiteral("get-sink-mute"), QStringLiteral("@DEFAULT_SINK@")},
                    &muteOut, &muteErr)) {
                muted = muteOut.contains(QLatin1String("yes"));
            }

            state.insert(QStringLiteral("available"), true);
            state.insert(QStringLiteral("server"), server.isEmpty() ? QStringLiteral("PulseAudio") : server);
            state.insert(QStringLiteral("tool"), QStringLiteral("pactl"));
            state.insert(QStringLiteral("volumePercent"), percent);
            state.insert(QStringLiteral("muted"), muted);
            state.insert(QStringLiteral("sink"), QStringLiteral("predeterminado"));
            state.insert(QStringLiteral("detail"), out);
            m_diagnostic += QStringLiteral(" · pactl get-sink-volume");
        }
    }

    m_audio = state;
}

// --- Energía / sesión --------------------------------------------------------

void SystemServices::readPower()
{
    QVariantMap state;
    state.insert(QStringLiteral("battery"), false);
    state.insert(QStringLiteral("percent"), -1);
    state.insert(QStringLiteral("status"), QString());
    state.insert(QStringLiteral("acOnline"), false);
    state.insert(QStringLiteral("session"), QString());
    state.insert(QStringLiteral("sessionState"), QString());
    state.insert(QStringLiteral("idleHint"), false);
    state.insert(QStringLiteral("sessions"), 0);
    state.insert(QStringLiteral("detail"), QStringLiteral("sin batería en este host"));

    const QDir powerDir(QStringLiteral("/sys/class/power_supply"));
    const QStringList supplies = powerDir.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    for (const QString &entry : supplies) {
        const QString type = readTextFile(powerDir.filePath(entry + QStringLiteral("/type")));
        if (type == QLatin1String("Battery")) {
            bool ok = false;
            const int capacity = readTextFile(powerDir.filePath(entry + QStringLiteral("/capacity")), &ok).toInt(&ok);
            if (ok) {
                state.insert(QStringLiteral("battery"), true);
                state.insert(QStringLiteral("percent"), capacity);
                state.insert(QStringLiteral("status"),
                             readTextFile(powerDir.filePath(entry + QStringLiteral("/status"))));
                state.insert(QStringLiteral("detail"), QStringLiteral("%1 · %2%").arg(entry).arg(capacity));
            }
            break;
        }
        if (type == QLatin1String("Mains") || type == QLatin1String("AC")) {
            const bool online =
                readTextFile(powerDir.filePath(entry + QStringLiteral("/online"))) == QLatin1String("1");
            state.insert(QStringLiteral("acOnline"), online);
        }
    }

    const bool hasLoginctl = !programPath(QStringLiteral("loginctl")).isEmpty();
    if (hasLoginctl) {
        const QString sessionId = QString::fromLocal8Bit(qgetenv("XDG_SESSION_ID"));
        if (!sessionId.isEmpty()) {
            QString out;
            QString err;
            if (run(QStringLiteral("loginctl"),
                    {QStringLiteral("show-session"), sessionId, QStringLiteral("-p"), QStringLiteral("Type"),
                     QStringLiteral("-p"), QStringLiteral("State"), QStringLiteral("-p"),
                     QStringLiteral("IdleHint")},
                    &out, &err)) {
                m_diagnostic += QStringLiteral(" · loginctl show-session %1").arg(sessionId);
                for (const QString &line : out.split(QLatin1Char('\n'), Qt::SkipEmptyParts)) {
                    const int sep = line.indexOf(QLatin1Char('='));
                    if (sep <= 0)
                        continue;
                    const QString key = line.left(sep);
                    const QString value = line.mid(sep + 1);
                    if (key == QLatin1String("Type"))
                        state.insert(QStringLiteral("session"), value);
                    else if (key == QLatin1String("State"))
                        state.insert(QStringLiteral("sessionState"), value);
                    else if (key == QLatin1String("IdleHint"))
                        state.insert(QStringLiteral("idleHint"), value == QLatin1String("yes"));
                }
            }
        }
        QString listOut;
        QString listErr;
        if (run(QStringLiteral("loginctl"),
                {QStringLiteral("list-sessions"), QStringLiteral("--no-legend")},
                &listOut, &listErr)) {
            state.insert(QStringLiteral("sessions"),
                         static_cast<int>(listOut.split(QLatin1Char('\n'), Qt::SkipEmptyParts).size()));
        }
    }

    m_power = state;
}

// --- Hardware (brillo / térmica) ---------------------------------------------

void SystemServices::readHardware()
{
    QVariantMap state;
    state.insert(QStringLiteral("backlight"), false);
    state.insert(QStringLiteral("brightness"), -1);
    state.insert(QStringLiteral("brightnessMax"), -1);
    state.insert(QStringLiteral("percent"), -1);
    state.insert(QStringLiteral("thermal"), false);
    state.insert(QStringLiteral("temperatureC"), -1.0);
    state.insert(QStringLiteral("kernel"), QSysInfo::kernelType() + QLatin1Char(' ') + QSysInfo::kernelVersion());
    state.insert(QStringLiteral("detail"), QStringLiteral("sin /sys/class/backlight (panel no controlable)"));

    const QDir backlightDir(QStringLiteral("/sys/class/backlight"));
    const QStringList devices = backlightDir.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    if (!devices.isEmpty()) {
        const QString device = devices.first();
        bool okBrightness = false;
        bool okMax = false;
        const int current =
            readTextFile(backlightDir.filePath(device + QStringLiteral("/brightness")), &okBrightness).toInt(&okBrightness);
        const int maximum =
            readTextFile(backlightDir.filePath(device + QStringLiteral("/max_brightness")), &okMax).toInt(&okMax);
        if (okBrightness && okMax && maximum > 0) {
            state.insert(QStringLiteral("backlight"), true);
            state.insert(QStringLiteral("device"), device);
            state.insert(QStringLiteral("brightness"), current);
            state.insert(QStringLiteral("brightnessMax"), maximum);
            state.insert(QStringLiteral("percent"), qBound(0, qRound(100.0 * current / maximum), 100));
            state.insert(QStringLiteral("detail"), QStringLiteral("%1 · %2/%3").arg(device).arg(current).arg(maximum));
            m_diagnostic += QStringLiteral(" · /sys/class/backlight/%1").arg(device);
        }
    }

    const QDir thermalDir(QStringLiteral("/sys/class/thermal"));
    const QStringList zones = thermalDir.entryList(QStringList{QStringLiteral("thermal_zone*")}, QDir::Dirs);
    double hottest = -1.0;
    for (const QString &zone : zones) {
        bool ok = false;
        const double milli = readTextFile(thermalDir.filePath(zone + QStringLiteral("/temp")), &ok).toDouble(&ok);
        if (!ok || milli <= 0.0)
            continue;
        const double celsius = milli / 1000.0;
        if (celsius > hottest)
            hottest = celsius;
    }
    if (hottest > 0.0) {
        state.insert(QStringLiteral("thermal"), true);
        state.insert(QStringLiteral("temperatureC"), hottest);
        m_diagnostic += QStringLiteral(" · /sys/class/thermal");
    }

    m_hardware = state;
}

// --- Entrada: teclado y ratón -------------------------------------------------

void SystemServices::readInput()
{
    QVariantMap state;
    state.insert(QStringLiteral("available"), false);
    state.insert(QStringLiteral("keyboards"), 0);
    state.insert(QStringLiteral("pointers"), 0);
    state.insert(QStringLiteral("devices"), QStringList());
    state.insert(QStringLiteral("layout"), QString());
    state.insert(QStringLiteral("layoutTool"), QString());
    state.insert(QStringLiteral("detail"), QStringLiteral("sin dispositivos de entrada declarados"));

    // Fuente del kernel, sin comandos externos: cada bloque trae
    // `N: Name="..."` y `H: Handlers=... kbd mouse ...`.
    bool ok = false;
    const QString table = readTextFile(QStringLiteral("/proc/bus/input/devices"), &ok);
    if (!ok) {
        state.insert(QStringLiteral("detail"), QStringLiteral("/proc/bus/input/devices ilegible"));
        m_input = state;
        return;
    }

    QStringList devices;
    QString name;
    QString handlers;
    int keyboards = 0;
    int pointers = 0;
    const auto flush = [&]() {
        if (name.isEmpty())
            return;
        devices << (handlers.isEmpty() ? name : QStringLiteral("%1 (%2)").arg(name, handlers));
        // El tipo lo decide el handler del kernel, no el nombre del producto.
        if (handlers.contains(QStringLiteral("kbd")))
            ++keyboards;
        if (handlers.contains(QStringLiteral("mouse")))
            ++pointers;
        name.clear();
        handlers.clear();
    };
    for (const QString &raw : table.split(QLatin1Char('\n'))) {
        const QString line = raw.trimmed();
        if (line.startsWith(QStringLiteral("N: Name="))) {
            flush();
            name = line.mid(9).remove(QLatin1Char('"'));
        } else if (line.startsWith(QStringLiteral("H: Handlers="))) {
            handlers = line.mid(13).trimmed();
        } else if (line.isEmpty()) {
            flush();
        }
    }
    flush();

    QString layout;
    QString layoutTool;
    if (!programPath(QStringLiteral("localectl")).isEmpty()) {
        QString out;
        QString err;
        if (run(QStringLiteral("localectl"), {QStringLiteral("status")}, &out, &err)) {
            for (const QString &raw : out.split(QLatin1Char('\n'))) {
                const QString line = raw.trimmed();
                if (line.startsWith(QStringLiteral("X11 Layout:"))) {
                    const QString value = line.mid(11).trimmed();
                    if (!value.isEmpty())
                        layout = value;
                } else if (line.startsWith(QStringLiteral("VC Keymap:")) && layout.isEmpty()) {
                    layout = line.mid(10).trimmed();
                }
            }
            layoutTool = QStringLiteral("localectl");
        }
    }

    const bool available = keyboards > 0 || pointers > 0;
    state.insert(QStringLiteral("available"), available);
    state.insert(QStringLiteral("keyboards"), keyboards);
    state.insert(QStringLiteral("pointers"), pointers);
    state.insert(QStringLiteral("devices"), devices);
    state.insert(QStringLiteral("layout"), layout);
    state.insert(QStringLiteral("layoutTool"), layoutTool);
    state.insert(QStringLiteral("detail"),
                 available
                     ? QStringLiteral("%1 teclado(s) y %2 puntero(s) en /proc/bus/input/devices")
                           .arg(keyboards)
                           .arg(pointers)
                     : QStringLiteral("sin teclado ni puntero en /proc/bus/input/devices"));
    m_input = state;
}

// --- Actualizaciones (M12) ---------------------------------------------------
//
// Dos fuentes reales, ninguna inventada por nosotros:
//   conteo : `apt-get -s -q upgrade` (simulacion: no instala nada y no necesita
//            root). Cada linea "Inst <paquete>" es un paquete que apt aplicaria
//            HOY con el indice que hay en disco.
//   indice : mtime de /var/lib/apt/periodic/update-success-stamp (lo escribe
//            `apt-get update`), con fallback al directorio /var/lib/apt/lists.
// Si apt no existe se publica available=false con el motivo: un "0 pendientes"
// se leeria como "el sistema esta al dia", que seria mentira.
void SystemServices::readUpdates()
{
    QVariantMap state;
    QString updatedAt;
    for (const QString &stamp : {QStringLiteral("/var/lib/apt/periodic/update-success-stamp"),
                                 QStringLiteral("/var/lib/apt/lists")}) {
        const QFileInfo info(stamp);
        if (info.exists()) {
            updatedAt = info.lastModified().toString(Qt::ISODate);
            break;
        }
    }

    const QString aptGet = QStandardPaths::findExecutable(QStringLiteral("apt-get"));
    if (aptGet.isEmpty()) {
        state.insert(QStringLiteral("available"), false);
        state.insert(QStringLiteral("count"), 0);
        state.insert(QStringLiteral("pending"), QStringList());
        state.insert(QStringLiteral("updatedAt"), updatedAt);
        state.insert(QStringLiteral("detail"),
                     QStringLiteral("apt-get no esta instalado en este host"));
        state.insert(QStringLiteral("reason"), QStringLiteral("sin apt-get"));
        m_updates = state;
        return;
    }

    QProcess process;
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("LC_ALL"), QStringLiteral("C"));
    env.insert(QStringLiteral("LANG"), QStringLiteral("C"));
    process.setProcessEnvironment(env);
    process.start(aptGet, {QStringLiteral("-s"), QStringLiteral("-q"), QStringLiteral("upgrade")});

    if (!process.waitForFinished(8000) || process.exitStatus() != QProcess::NormalExit
        || process.exitCode() != 0) {
        process.kill();
        const QString err = QString::fromUtf8(process.readAllStandardError()).trimmed();
        state.insert(QStringLiteral("available"), false);
        state.insert(QStringLiteral("count"), 0);
        state.insert(QStringLiteral("pending"), QStringList());
        state.insert(QStringLiteral("updatedAt"), updatedAt);
        state.insert(QStringLiteral("detail"),
                     err.isEmpty() ? QStringLiteral("apt-get -s upgrade no respondio")
                                   : err.split(QLatin1Char('\n')).first());
        state.insert(QStringLiteral("reason"), QStringLiteral("apt-get -s upgrade fallo"));
        m_updates = state;
        return;
    }

    QStringList pending;
    const QString output = QString::fromUtf8(process.readAllStandardOutput());
    for (const QString &line : output.split(QLatin1Char('\n'))) {
        const QString trimmed = line.trimmed();
        if (!trimmed.startsWith(QStringLiteral("Inst ")))
            continue;
        const QStringList fields = trimmed.split(QLatin1Char(' '), Qt::SkipEmptyParts);
        if (fields.size() >= 2)
            pending << fields.at(1);
    }

    const int total = pending.size();
    state.insert(QStringLiteral("available"), true);
    state.insert(QStringLiteral("count"), total);
    // La fila del panel no lista cientos de nombres: se muestran los primeros.
    state.insert(QStringLiteral("pending"), pending.mid(0, 12));
    state.insert(QStringLiteral("detail"),
                 total == 0 ? QStringLiteral("el sistema esta al dia")
                            : QStringLiteral("%1 paquetes por actualizar").arg(total));
    state.insert(QStringLiteral("updatedAt"), updatedAt);
    state.insert(QStringLiteral("reason"), QString());
    m_updates = state;
}

bool SystemServices::refreshUpdates()
{
    const QString aptGet = QStandardPaths::findExecutable(QStringLiteral("apt-get"));
    if (aptGet.isEmpty()) {
        fail(QStringLiteral("actualizaciones"),
             QStringLiteral("apt-get no esta instalado en este host"));
        return false;
    }

    QString program = aptGet;
    QStringList arguments{QStringLiteral("update")};
    if (::geteuid() != 0) {
        // Fuera de root el indice no se puede escribir: se pide por polkit y, si
        // no hay pkexec, se dice en vez de fallar en silencio.
        const QString pkexec = QStandardPaths::findExecutable(QStringLiteral("pkexec"));
        if (pkexec.isEmpty()) {
            fail(QStringLiteral("actualizaciones"),
                 QStringLiteral("se necesita root y no hay pkexec para pedirlo"));
            return false;
        }
        program = pkexec;
        arguments.prepend(aptGet);
    }

    QProcess process;
    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("LC_ALL"), QStringLiteral("C"));
    env.insert(QStringLiteral("LANG"), QStringLiteral("C"));
    process.setProcessEnvironment(env);
    process.start(program, arguments);

    if (!process.waitForFinished(120000)) {
        process.kill();
        fail(QStringLiteral("actualizaciones"),
             QStringLiteral("apt-get update no termino en 120 s"));
        return false;
    }
    if (process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0) {
        const QString err = QString::fromUtf8(process.readAllStandardError()).trimmed();
        fail(QStringLiteral("actualizaciones"),
             err.isEmpty() ? QStringLiteral("apt-get update fallo sin stderr")
                           : err.split(QLatin1Char('\n')).first());
        return false;
    }

    readUpdates();
    succeed(QStringLiteral("indice de paquetes actualizado: %1 pendientes")
                .arg(m_updates.value(QStringLiteral("count")).toInt()));
    emit changed();
    return true;
}

QStringList SystemServices::buildCapabilities() const
{
    QStringList caps;
    if (!programPath(QStringLiteral("nmcli")).isEmpty())
        caps << QStringLiteral("red: nmcli");
    else
        caps << QStringLiteral("red: sólo sysfs (nmcli ausente)");

    if (!programPath(QStringLiteral("wpctl")).isEmpty())
        caps << QStringLiteral("audio: wpctl");
    else if (!programPath(QStringLiteral("pactl")).isEmpty())
        caps << QStringLiteral("audio: pactl");
    else
        caps << QStringLiteral("audio: sin mezclador");

    if (!programPath(QStringLiteral("loginctl")).isEmpty())
        caps << QStringLiteral("sesión: logind");
    if (m_hardware.value(QStringLiteral("backlight")).toBool())
        caps << QStringLiteral("brillo: sysfs");
    else if (!programPath(QStringLiteral("brightnessctl")).isEmpty())
        caps << QStringLiteral("brillo: brightnessctl");
    else
        caps << QStringLiteral("brillo: no disponible");
    return caps;
}

// --- Escrituras reales -------------------------------------------------------

bool SystemServices::setNetworkEnabled(bool enabled)
{
    QString out;
    QString err;
    const QString arg = enabled ? QStringLiteral("on") : QStringLiteral("off");
    if (!run(QStringLiteral("nmcli"), {QStringLiteral("networking"), arg}, &out, &err)) {
        fail(QStringLiteral("red %1").arg(arg),
             err.isEmpty() ? QStringLiteral("nmcli networking %1 falló sin stderr").arg(arg) : err);
        return false;
    }
    succeed(enabled ? QStringLiteral("red activada") : QStringLiteral("red desactivada"));
    refresh();
    return true;
}

bool SystemServices::toggleAudioMute()
{
    QString out;
    QString err;
    bool ok = false;
    if (!programPath(QStringLiteral("wpctl")).isEmpty()) {
        ok = run(QStringLiteral("wpctl"),
                 {QStringLiteral("set-mute"), QStringLiteral("@DEFAULT_AUDIO_SINK@"), QStringLiteral("toggle")},
                 &out, &err);
    } else if (!programPath(QStringLiteral("pactl")).isEmpty()) {
        ok = run(QStringLiteral("pactl"),
                 {QStringLiteral("set-sink-mute"), QStringLiteral("@DEFAULT_SINK@"), QStringLiteral("toggle")},
                 &out, &err);
    } else {
        fail(QStringLiteral("audio mute"), QStringLiteral("sin wpctl ni pactl en este host"));
        return false;
    }
    if (!ok) {
        fail(QStringLiteral("audio mute"),
             err.isEmpty() ? QStringLiteral("el mezclador rechazó el cambio sin stderr") : err);
        return false;
    }
    succeed(QStringLiteral("audio: mute conmutado"));
    refresh();
    return true;
}

bool SystemServices::adjustAudioVolume(int deltaPercent)
{
    if (deltaPercent == 0) {
        fail(QStringLiteral("audio volumen"), QStringLiteral("delta 0 no cambia nada"));
        return false;
    }
    const QString step = QStringLiteral("%1%2").arg(deltaPercent > 0 ? QStringLiteral("+") : QString())
                             .arg(deltaPercent);

    QString out;
    QString err;
    bool ok = false;
    if (!programPath(QStringLiteral("wpctl")).isEmpty()) {
        ok = run(QStringLiteral("wpctl"),
                 {QStringLiteral("set-volume"), QStringLiteral("--limit"), QStringLiteral("1.0"),
                  QStringLiteral("@DEFAULT_AUDIO_SINK@"), step},
                 &out, &err);
    } else if (!programPath(QStringLiteral("pactl")).isEmpty()) {
        ok = run(QStringLiteral("pactl"),
                 {QStringLiteral("set-sink-volume"), QStringLiteral("@DEFAULT_SINK@"), step}, &out, &err);
    } else {
        fail(QStringLiteral("audio volumen"), QStringLiteral("sin wpctl ni pactl en este host"));
        return false;
    }
    if (!ok) {
        fail(QStringLiteral("audio volumen"),
             err.isEmpty() ? QStringLiteral("el mezclador rechazó el cambio sin stderr") : err);
        return false;
    }
    succeed(QStringLiteral("audio: volumen %1%").arg(deltaPercent));
    refresh();
    return true;
}

bool SystemServices::setBrightness(int percent)
{
    if (percent < 0 || percent > 100) {
        fail(QStringLiteral("brillo"), QStringLiteral("valor %1 fuera de 0..100").arg(percent));
        return false;
    }

    const QDir backlightDir(QStringLiteral("/sys/class/backlight"));
    const QStringList devices = backlightDir.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    if (!devices.isEmpty()) {
        const QString device = devices.first();
        bool ok = false;
        const int maximum =
            readTextFile(backlightDir.filePath(device + QStringLiteral("/max_brightness")), &ok).toInt(&ok);
        if (!ok || maximum <= 0) {
            fail(QStringLiteral("brillo"), QStringLiteral("max_brightness ilegible en %1").arg(device));
            return false;
        }
        const int target = qBound(0, qRound(maximum * percent / 100.0), maximum);
        const QString path = backlightDir.filePath(device + QStringLiteral("/brightness"));

        QFile file(path);
        if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
            fail(QStringLiteral("brillo"), QStringLiteral("no se pudo escribir %1: %2").arg(path, file.errorString()));
            return false;
        }
        QTextStream stream(&file);
        stream << target;
        stream.flush();
        file.close();

        bool verifyOk = false;
        const int written = readTextFile(path, &verifyOk).toInt(&verifyOk);
        if (!verifyOk || written != target) {
            fail(QStringLiteral("brillo"),
                 QStringLiteral("%1 quedó en %2 (pedido %3)").arg(path).arg(written).arg(target));
            return false;
        }
        succeed(QStringLiteral("brillo %1%").arg(percent));
        refresh();
        return true;
    }

    QString out;
    QString err;
    if (!run(QStringLiteral("brightnessctl"),
             {QStringLiteral("set"), QStringLiteral("%1%").arg(percent)}, &out, &err)) {
        fail(QStringLiteral("brillo"), err.isEmpty() ? QStringLiteral("sin backlight y sin brightnessctl") : err);
        return false;
    }
    succeed(QStringLiteral("brillo %1% (brightnessctl)").arg(percent));
    refresh();
    return true;
}

bool SystemServices::setKeyboardLayout(const QString &layout)
{
    const QString wanted = layout.trimmed();
    if (wanted.isEmpty() || wanted.contains(QLatin1Char(' '))) {
        fail(QStringLiteral("teclado"),
             QStringLiteral("layout \"%1\" no es un identificador válido").arg(layout));
        return false;
    }
    if (programPath(QStringLiteral("localectl")).isEmpty()) {
        fail(QStringLiteral("teclado"), QStringLiteral("localectl no está instalado en este host"));
        return false;
    }

    // localectl escribe /etc/default/keyboard y /etc/X11/xorg.conf.d: fuera de
    // root el kernel lo rechaza, así que se pide por polkit y se informa el
    // stderr real del rechazo en vez de dar el cambio por hecho.
    const bool needsPolkit = ::getuid() != 0 && !programPath(QStringLiteral("pkexec")).isEmpty();
    const QString program = needsPolkit ? QStringLiteral("pkexec") : QStringLiteral("localectl");
    QStringList args;
    if (needsPolkit)
        args << QStringLiteral("localectl");
    args << QStringLiteral("set-x11-keymap") << wanted;

    QString out;
    QString err;
    if (!run(program, args, &out, &err)) {
        fail(QStringLiteral("teclado %1").arg(wanted),
             err.isEmpty()
                 ? QStringLiteral("%1 set-x11-keymap %2 falló sin stderr").arg(program, wanted)
                 : err);
        return false;
    }
    succeed(QStringLiteral("teclado: layout %1").arg(wanted));
    refresh();
    return true;
}

void SystemServices::fail(const QString &action, const QString &reason)
{
    m_lastAction = action;
    m_lastError = reason.isEmpty() ? QStringLiteral("operación rechazada sin detalle") : reason;
    emit changed();
}

void SystemServices::succeed(const QString &action)
{
    m_lastAction = action;
    m_lastError.clear();
    emit changed();
}
