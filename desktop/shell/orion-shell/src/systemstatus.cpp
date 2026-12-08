// ORION OS — implementacion de SystemStatus (fuentes reales del sistema).

#include "systemstatus.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusVariant>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QProcess>
#include <QStandardPaths>
#include <QTextStream>

namespace {

const char *kHardwareService = "org.orion.Hardware1";
const char *kHardwarePath = "/org/orion/Hardware1";
const char *kHardwareInterface = "org.orion.Hardware1";

// Propiedad del servicio orion-hardware. Devuelve QVariant invalido si el
// servicio no esta o no contesta en el plazo: ese es el disparador del fallback.
QVariant hardwareProperty(QDBusConnection &bus, const QString &property)
{
    QDBusMessage call = QDBusMessage::createMethodCall(
        QString::fromLatin1(kHardwareService), QString::fromLatin1(kHardwarePath),
        QStringLiteral("org.freedesktop.DBus.Properties"), QStringLiteral("Get"));
    call << QString::fromLatin1(kHardwareInterface) << property;
    const QDBusMessage reply = bus.call(call, QDBus::Block, 1200);
    if (reply.type() != QDBusMessage::ReplyMessage || reply.arguments().isEmpty())
        return QVariant();
    return qvariant_cast<QDBusVariant>(reply.arguments().first()).variant();
}

QString readFirstLine(const QString &path)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text))
        return QString();
    return QString::fromLocal8Bit(file.readLine()).trimmed();
}

int readInt(const QString &path, int fallback = -1)
{
    bool ok = false;
    const int value = readFirstLine(path).toInt(&ok);
    return ok ? value : fallback;
}

} // namespace

SystemStatus::SystemStatus(QObject *parent)
    : QObject(parent)
{
    refresh();
}

QString SystemStatus::runCommand(const QString &program, const QStringList &args, int *exitCode)
{
    QProcess process;
    process.setProgram(program);
    process.setArguments(args);
    process.setProcessChannelMode(QProcess::SeparateChannels);
    process.start();
    if (!process.waitForStarted(3000)) {
        if (exitCode)
            *exitCode = -1;
        return QString();
    }
    if (!process.waitForFinished(5000)) {
        process.kill();
        process.waitForFinished(1000);
        if (exitCode)
            *exitCode = -1;
        return QString();
    }
    if (exitCode)
        *exitCode = process.exitCode();
    return QString::fromLocal8Bit(process.readAllStandardOutput()).trimmed();
}

void SystemStatus::setLastError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit changed();
}

void SystemStatus::refresh()
{
    probeNetwork();
    probeAudio();
    // T7: primero el servicio; sysfs solo si el servicio no esta.
    if (!probeHardwareService()) {
        probeBattery();
        probeBrightness();
        m_hardwareSource = QStringLiteral("sysfs");
    }
    emit changed();
}

// Publica un unico origen de verdad para el hardware. Si el servicio responde,
// su veredicto manda aunque diga Available=false (ahi NO se cae a sysfs: seria
// divergir del proceso que gestiona el permiso del nodo).
bool SystemStatus::probeHardwareService()
{
    QDBusConnection bus = QDBusConnection::systemBus();
    if (!bus.isConnected())
        return false;

    const QVariant available = hardwareProperty(bus, QStringLiteral("BrightnessAvailable"));
    if (!available.isValid())
        return false;  // servicio ausente o sin respuesta

    m_hardwareSource = QStringLiteral("orion-hardware");

    const QVariant batteryAvailable =
        hardwareProperty(bus, QStringLiteral("BatteryAvailable"));
    m_batteryPresent = batteryAvailable.toBool();
    m_batteryPercent = m_batteryPresent
        ? qBound(0, hardwareProperty(bus, QStringLiteral("BatteryPercentage")).toInt(), 100)
        : 0;
    m_batteryReason = hardwareProperty(bus, QStringLiteral("BatteryReason")).toString();
    const QString state = hardwareProperty(bus, QStringLiteral("BatteryState")).toString();
    m_batteryCharging =
        (state == QLatin1String("charging") || state == QLatin1String("full"));

    m_brightnessAvailable = available.toBool();
    m_brightness = m_brightnessAvailable
        ? qBound(0, hardwareProperty(bus, QStringLiteral("BrightnessPercent")).toInt(), 100)
        : 0;
    m_brightnessReason =
        hardwareProperty(bus, QStringLiteral("BrightnessReason")).toString();
    m_brightnessDevice =
        hardwareProperty(bus, QStringLiteral("BacklightDevice")).toString();
    return true;
}

bool SystemStatus::serviceSetBrightness(int percent, QString *error)
{
    QDBusConnection bus = QDBusConnection::systemBus();
    if (!bus.isConnected()) {
        if (error)
            *error = QStringLiteral("sin bus de sistema para hablar con orion-hardware");
        return false;
    }

    // El servicio valida el rango y devuelve un error D-Bus tipado; aca solo se
    // transporta el motivo real a lastError.
    QDBusMessage call = QDBusMessage::createMethodCall(
        QString::fromLatin1(kHardwareService), QString::fromLatin1(kHardwarePath),
        QString::fromLatin1(kHardwareInterface), QStringLiteral("SetBrightness"));
    call << percent;
    const QDBusMessage reply = bus.call(call, QDBus::Block, 2000);
    if (reply.type() == QDBusMessage::ErrorMessage) {
        if (error)
            *error = QStringLiteral("%1: %2").arg(reply.errorName(), reply.errorMessage());
        return false;
    }
    if (error)
        error->clear();
    return true;
}

void SystemStatus::probeNetwork()
{
    m_networkInterface.clear();
    m_networkAddress.clear();
    m_networkOnline = false;

    // Ruta por defecto: destino 00000000 con flag RTF_UP. Es la unica prueba de
    // conectividad que no depende de un daemon de red.
    QFile route(QStringLiteral("/proc/net/route"));
    if (route.open(QIODevice::ReadOnly | QIODevice::Text)) {
        QTextStream stream(&route);
        stream.readLine(); // cabecera
        while (!stream.atEnd()) {
            const QStringList fields = stream.readLine().split(QLatin1Char('\t'), Qt::SkipEmptyParts);
            if (fields.size() < 8)
                continue;
            if (fields.at(1) == QLatin1String("00000000")
                && (fields.at(3).toUInt(nullptr, 16) & 0x1u)) {
                m_networkInterface = fields.at(0);
                m_networkOnline = true;
                break;
            }
        }
    }

    if (m_networkInterface.isEmpty())
        return;

    const QString operstate =
        readFirstLine(QStringLiteral("/sys/class/net/%1/operstate").arg(m_networkInterface));
    if (operstate == QLatin1String("down") || operstate == QLatin1String("lowerlayerdown"))
        m_networkOnline = false;

    int code = -1;
    const QString ip = runCommand(QStringLiteral("ip"),
                                  {QStringLiteral("-4"), QStringLiteral("-o"),
                                   QStringLiteral("addr"), QStringLiteral("show"),
                                   QStringLiteral("dev"), m_networkInterface},
                                  &code);
    if (code == 0 && !ip.isEmpty()) {
        const QStringList parts = ip.split(QLatin1Char(' '), Qt::SkipEmptyParts);
        for (const QString &part : parts) {
            if (part.contains(QLatin1Char('/')) && part.contains(QLatin1Char('.'))) {
                m_networkAddress = part.section(QLatin1Char('/'), 0, 0);
                break;
            }
        }
    }

    // Wi-Fi solo si NetworkManager esta instalado: el toggle debe hacer algo real.
    m_wifiAvailable = !QStandardPaths::findExecutable(QStringLiteral("nmcli")).isEmpty();
    m_wifiEnabled = false;
    if (m_wifiAvailable) {
        code = -1;
        const QString radio = runCommand(QStringLiteral("nmcli"),
                                         {QStringLiteral("radio"), QStringLiteral("wifi")}, &code);
        m_wifiEnabled = (code == 0 && radio.trimmed() == QLatin1String("enabled"));
    }
}

void SystemStatus::probeAudio()
{
    m_volume = 0;
    m_muted = false;

    const QString wpctl = QStandardPaths::findExecutable(QStringLiteral("wpctl"));
    const QString pactl = QStandardPaths::findExecutable(QStringLiteral("pactl"));

    if (!wpctl.isEmpty()) {
        m_audioBackend = QStringLiteral("pipewire");
        int code = -1;
        const QString out = runCommand(wpctl,
                                       {QStringLiteral("get-volume"),
                                        QStringLiteral("@DEFAULT_AUDIO_SINK@")},
                                       &code);
        if (code == 0) {
            const QStringList parts = out.split(QLatin1Char(' '), Qt::SkipEmptyParts);
            if (parts.size() >= 2) {
                bool ok = false;
                const double value = parts.at(1).toDouble(&ok);
                if (ok)
                    m_volume = qBound(0, static_cast<int>(value * 100.0 + 0.5), 100);
            }
            m_muted = out.contains(QLatin1String("MUTED"));
        }
    } else if (!pactl.isEmpty()) {
        m_audioBackend = QStringLiteral("pulseaudio");
        int code = -1;
        const QString vol = runCommand(pactl,
                                       {QStringLiteral("get-sink-volume"),
                                        QStringLiteral("@DEFAULT_SINK@")},
                                       &code);
        if (code == 0) {
            const int percent = vol.indexOf(QLatin1Char('%'));
            if (percent > 0) {
                int start = percent - 1;
                while (start >= 0 && vol.at(start).isDigit())
                    --start;
                bool ok = false;
                const int value = vol.mid(start + 1, percent - start - 1).toInt(&ok);
                if (ok)
                    m_volume = qBound(0, value, 100);
            }
        }
        code = -1;
        const QString mute = runCommand(pactl,
                                        {QStringLiteral("get-sink-mute"),
                                         QStringLiteral("@DEFAULT_SINK@")},
                                        &code);
        m_muted = (code == 0 && mute.contains(QLatin1String("yes")));
    } else {
        m_audioBackend = QStringLiteral("none");
    }
}

void SystemStatus::probeBattery()
{
    m_batteryPresent = false;
    m_batteryPercent = 0;
    m_batteryCharging = false;
    m_batteryReason.clear();

    QDir powerSupply(QStringLiteral("/sys/class/power_supply"));
    const QStringList entries =
        powerSupply.entryList({QStringLiteral("BAT*")}, QDir::Dirs | QDir::NoDotAndDotDot);
    if (entries.isEmpty()) {
        m_batteryReason = QStringLiteral("sin /sys/class/power_supply/BAT* (equipo sin bateria)");
        return;
    }

    const QString base = powerSupply.filePath(entries.first());
    const int percent = readInt(base + QStringLiteral("/capacity"));
    if (percent < 0) {
        m_batteryReason =
            QStringLiteral("%1 sin nodo capacity legible").arg(entries.first());
        return;
    }

    m_batteryPresent = true;
    m_batteryPercent = qBound(0, percent, 100);
    const QString status = readFirstLine(base + QStringLiteral("/status"));
    m_batteryCharging = (status == QLatin1String("Charging") || status == QLatin1String("Full"));
}

void SystemStatus::probeBrightness()
{
    m_brightnessAvailable = false;
    m_brightness = 100;
    m_brightnessReason.clear();
    m_brightnessDevice.clear();

    QDir backlight(QStringLiteral("/sys/class/backlight"));
    const QStringList entries =
        backlight.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    if (entries.isEmpty()) {
        m_brightnessReason =
            QStringLiteral("sin /sys/class/backlight (sin dispositivo de brillo)");
        return;
    }

    const QString base = backlight.filePath(entries.first());
    const int current = readInt(base + QStringLiteral("/brightness"));
    const int maximum = readInt(base + QStringLiteral("/max_brightness"));
    if (current < 0 || maximum <= 0) {
        m_brightnessReason =
            QStringLiteral("%1 sin nodo brightness legible").arg(entries.first());
        return;
    }

    m_brightnessAvailable = true;
    m_brightnessDevice = entries.first();
    m_brightness = qBound(0, static_cast<int>((current * 100.0) / maximum + 0.5), 100);
}

bool SystemStatus::setWifi(bool enabled)
{
    if (!m_wifiAvailable) {
        setLastError(QStringLiteral("NetworkManager (nmcli) no esta instalado en este sistema"));
        return false;
    }
    int code = -1;
    runCommand(QStringLiteral("nmcli"),
               {QStringLiteral("radio"), QStringLiteral("wifi"),
                enabled ? QStringLiteral("on") : QStringLiteral("off")},
               &code);
    if (code != 0) {
        setLastError(QStringLiteral("nmcli radio wifi devolvio un error (codigo %1)").arg(code));
        refresh();
        return false;
    }
    setLastError(QString());
    refresh();
    return m_wifiEnabled == enabled;
}

bool SystemStatus::setVolume(int percent)
{
    if (m_audioBackend == QLatin1String("none")) {
        setLastError(QStringLiteral("sin backend de audio (ni wpctl ni pactl instalados)"));
        return false;
    }
    const int clamped = qBound(0, percent, 100);
    int code = -1;
    if (m_audioBackend == QLatin1String("pipewire")) {
        runCommand(QStringLiteral("wpctl"),
                   {QStringLiteral("set-volume"), QStringLiteral("@DEFAULT_AUDIO_SINK@"),
                    QStringLiteral("%1%").arg(clamped)},
                   &code);
    } else {
        runCommand(QStringLiteral("pactl"),
                   {QStringLiteral("set-sink-volume"), QStringLiteral("@DEFAULT_SINK@"),
                    QStringLiteral("%1%").arg(clamped)},
                   &code);
    }
    if (code != 0) {
        setLastError(QStringLiteral("el backend de audio rechazo el cambio (codigo %1)").arg(code));
        return false;
    }
    setLastError(QString());
    refresh();
    return true;
}

bool SystemStatus::toggleMute()
{
    if (m_audioBackend == QLatin1String("none")) {
        setLastError(QStringLiteral("sin backend de audio (ni wpctl ni pactl instalados)"));
        return false;
    }
    int code = -1;
    if (m_audioBackend == QLatin1String("pipewire")) {
        runCommand(QStringLiteral("wpctl"),
                   {QStringLiteral("set-mute"), QStringLiteral("@DEFAULT_AUDIO_SINK@"),
                    QStringLiteral("toggle")},
                   &code);
    } else {
        runCommand(QStringLiteral("pactl"),
                   {QStringLiteral("set-sink-mute"), QStringLiteral("@DEFAULT_SINK@"),
                    QStringLiteral("toggle")},
                   &code);
    }
    if (code != 0) {
        setLastError(QStringLiteral("el backend de audio rechazo el cambio (codigo %1)").arg(code));
        return false;
    }
    setLastError(QString());
    refresh();
    return true;
}

bool SystemStatus::setBrightness(int percent)
{
    // El rango se valida aca y tambien en el servicio: el shell no debe enviar
    // un valor que sabe invalido, y el servicio no debe confiar en el cliente.
    if (percent < 0 || percent > 100) {
        setLastError(
            QStringLiteral("brillo fuera de rango: %1 (se acepta 0..100)").arg(percent));
        return false;
    }
    const int clamped = qBound(5, percent, 100);

    // Camino normal (T7): el servicio es el unico que escribe el nodo.
    if (m_hardwareSource == QLatin1String("orion-hardware")) {
        QString error;
        if (!serviceSetBrightness(clamped, &error)) {
            setLastError(error);
            return false;
        }
        setLastError(QString());
        refresh();
        return m_brightnessAvailable;
    }

    // Fallback documentado: el servicio no esta. Se escribe el nodo del kernel
    // directamente (lectura ya hecha en probeBrightness); brightnessctl queda
    // como ultimo recurso si el nodo no existe.
    if (m_brightnessAvailable && !m_brightnessDevice.isEmpty()) {
        const QString base = QStringLiteral("/sys/class/backlight/") + m_brightnessDevice;
        const int maximum = readInt(base + QStringLiteral("/max_brightness"));
        QFile node(base + QStringLiteral("/brightness"));
        if (maximum > 0 && node.open(QIODevice::WriteOnly | QIODevice::Text)) {
            const int raw =
                qBound(0, static_cast<int>((clamped / 100.0) * maximum + 0.5), maximum);
            node.write(QByteArray::number(raw) + '\n');
            node.close();
            setLastError(QString());
            refresh();
            return true;
        }
        setLastError(QStringLiteral("no se pudo escribir %1: %2")
                         .arg(node.fileName(), node.errorString()));
        return false;
    }

    const QString brightnessctl =
        QStandardPaths::findExecutable(QStringLiteral("brightnessctl"));
    if (brightnessctl.isEmpty()) {
        setLastError(QStringLiteral("brightnessctl no esta instalado"));
        return false;
    }
    int code = -1;
    runCommand(brightnessctl,
               {QStringLiteral("set"), QStringLiteral("%1%").arg(clamped)}, &code);
    if (code != 0) {
        setLastError(QStringLiteral("brightnessctl devolvio un error (codigo %1)").arg(code));
        return false;
    }
    setLastError(QString());
    refresh();
    return true;
}

QString SystemStatus::networkSummary() const
{
    if (!m_networkOnline)
        return QStringLiteral("Sin ruta por defecto (sin red)");
    if (m_networkAddress.isEmpty())
        return QStringLiteral("%1 conectada").arg(m_networkInterface);
    return QStringLiteral("%1 · %2").arg(m_networkInterface, m_networkAddress);
}

QString SystemStatus::audioSummary() const
{
    if (m_audioBackend == QLatin1String("none"))
        return QStringLiteral("Audio no disponible: ni wpctl ni pactl instalados");
    return QStringLiteral("%1 · volumen %2%%3")
        .arg(m_audioBackend)
        .arg(m_volume)
        .arg(m_muted ? QStringLiteral(" (silenciado)") : QString());
}

QString SystemStatus::batterySummary() const
{
    if (!m_batteryPresent) {
        if (!m_batteryReason.isEmpty())
            return QStringLiteral("Sin bateria: %1").arg(m_batteryReason);
        return QStringLiteral("Sin bateria en este equipo");
    }
    return QStringLiteral("%1%% %2")
        .arg(m_batteryPercent)
        .arg(m_batteryCharging ? QStringLiteral("cargando") : QStringLiteral("descargando"));
}

QString SystemStatus::brightnessSummary() const
{
    if (!m_brightnessAvailable) {
        if (!m_brightnessReason.isEmpty())
            return QStringLiteral("Sin control de brillo: %1").arg(m_brightnessReason);
        return QStringLiteral("Sin control de brillo (/sys/class/backlight vacio)");
    }
    return QStringLiteral("Brillo %1%").arg(m_brightness);
}

QString SystemStatus::hardwareSummary() const
{
    const QString source = m_hardwareSource.isEmpty()
        ? QStringLiteral("desconocido")
        : m_hardwareSource;
    return QStringLiteral("origen %1 · %2 · %3")
        .arg(source, batterySummary(), brightnessSummary());
}
