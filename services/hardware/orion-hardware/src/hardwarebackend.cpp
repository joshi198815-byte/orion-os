// ORION OS — implementacion de HardwareBackend (sysfs real, sin daemons).
//
// Todo error deja motivo textual en la propiedad `*Reason` correspondiente: la UI
// y busctl muestran exactamente eso, no un "100 %" de relleno.

#include "hardwarebackend.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>

namespace {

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

// Estado normalizado a lo que publica la interfaz. Cualquier otro valor de sysfs
// (Unknown, Not charging...) queda "unknown": no se adivina la direccion.
QString normalizeState(const QString &raw)
{
    if (raw.compare(QLatin1String("Charging"), Qt::CaseInsensitive) == 0)
        return QStringLiteral("charging");
    if (raw.compare(QLatin1String("Discharging"), Qt::CaseInsensitive) == 0)
        return QStringLiteral("discharging");
    if (raw.compare(QLatin1String("Full"), Qt::CaseInsensitive) == 0)
        return QStringLiteral("full");
    return QStringLiteral("unknown");
}

} // namespace

HardwareBackend::HardwareBackend(const QString &sysfsRoot, QObject *parent)
    : QObject(parent)
    , m_root(sysfsRoot)
{
    refresh();
}

QString HardwareBackend::m_sysfsPath(const QString &relative) const
{
    if (m_root.isEmpty() || m_root == QLatin1String("/"))
        return QLatin1Char('/') + relative;
    QString base = m_root;
    while (base.endsWith(QLatin1Char('/')))
        base.chop(1);
    return base + QLatin1Char('/') + relative;
}

void HardwareBackend::setSysfsRoot(const QString &root)
{
    if (m_root == root)
        return;
    m_root = root;
    refresh();
}

void HardwareBackend::setLastError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit changed();
}

void HardwareBackend::refresh()
{
    probeBattery();
    probeBrightness();
    probeSensors();
    emit changed();
}

void HardwareBackend::probeBattery()
{
    m_batteryAvailable = false;
    m_batteryPercentage = 0;
    m_batteryState = QStringLiteral("unknown");
    m_batteryReason.clear();

    const QString base = m_sysfsPath(QStringLiteral("sys/class/power_supply"));
    const QDir powerSupply(base);
    const QStringList entries =
        powerSupply.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    if (entries.isEmpty()) {
        m_batteryReason = QStringLiteral("sin /sys/class/power_supply (equipo sin bateria)");
        return;
    }

    for (const QString &entry : entries) {
        const QString device = powerSupply.filePath(entry);
        // Solo se aceptan nodos que se declaren bateria: en un portatil conviven
        // AC, hidpp_battery_* y otros suministros con `capacity` propio.
        const QString type = readFirstLine(device + QStringLiteral("/type"));
        if (type.compare(QLatin1String("Battery"), Qt::CaseInsensitive) != 0)
            continue;
        const int percent = readInt(device + QStringLiteral("/capacity"));
        if (percent < 0) {
            m_batteryReason =
                QStringLiteral("%1 sin nodo capacity legible").arg(entry);
            return;
        }
        m_batteryAvailable = true;
        m_batteryPercentage = qBound(0, percent, 100);
        m_batteryState =
            normalizeState(readFirstLine(device + QStringLiteral("/status")));
        m_batteryReason.clear();
        return;
    }

    m_batteryReason = QStringLiteral("ningun nodo de /sys/class/power_supply es type=Battery");
}

void HardwareBackend::probeBrightness()
{
    m_brightnessAvailable = false;
    m_brightnessPercent = 0;
    m_backlightDevice.clear();
    m_brightnessReason.clear();

    const QDir backlight(m_sysfsPath(QStringLiteral("sys/class/backlight")));
    const QStringList entries = backlight.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    if (entries.isEmpty()) {
        // Caso del laboratorio QEMU: no hay clase backlight en absoluto.
        m_brightnessReason =
            QStringLiteral("sin /sys/class/backlight (QEMU no expone backlight)");
        return;
    }

    const QString device = entries.first();
    const QString base = backlight.filePath(device);
    const int current = readInt(base + QStringLiteral("/brightness"));
    const int maximum = readInt(base + QStringLiteral("/max_brightness"));
    if (current < 0 || maximum <= 0) {
        m_brightnessReason = QStringLiteral("%1 sin nodo brightness/max_brightness legible")
                                 .arg(device);
        return;
    }

    m_brightnessAvailable = true;
    m_backlightDevice = device;
    m_brightnessPercent =
        qBound(0, static_cast<int>((current * 100.0) / maximum + 0.5), 100);
}

void HardwareBackend::probeSensors()
{
    m_sensors.clear();

    const QDir hwmon(m_sysfsPath(QStringLiteral("sys/class/hwmon")));
    const QStringList entries = hwmon.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
    for (const QString &entry : entries) {
        const QString dir = hwmon.filePath(entry);
        const QString name = readFirstLine(dir + QStringLiteral("/name"));
        const QFileInfoList temps =
            QDir(dir).entryInfoList({QStringLiteral("temp*_input")}, QDir::Files);
        for (const QFileInfo &temp : temps) {
            const int milli = readInt(temp.absoluteFilePath());
            if (milli < 0)
                continue;  // nodo presente pero ilegible: se omite, no se rellena
            SensorReading reading;
            reading.name = name.isEmpty() ? entry : name;
            reading.kind = QStringLiteral("temperature");
            reading.value = milli / 1000.0;
            m_sensors.append(reading);
        }
    }
}

bool HardwareBackend::setBrightness(int percent, QString *errorName, QString *errorMessage)
{
    const auto fail = [errorName, errorMessage](const QString &name, const QString &message) {
        if (errorName)
            *errorName = name;
        if (errorMessage)
            *errorMessage = message;
        return false;
    };

    if (percent < 0 || percent > 100) {
        return fail(QStringLiteral("org.orion.Hardware1.Error.InvalidValue"),
                    QStringLiteral("porcentaje fuera de rango: %1 (se acepta 0..100)")
                        .arg(percent));
    }
    if (!m_brightnessAvailable) {
        return fail(QStringLiteral("org.orion.Hardware1.Error.Unavailable"),
                    m_brightnessReason.isEmpty()
                        ? QStringLiteral("sin dispositivo de backlight")
                        : m_brightnessReason);
    }

    const QString base =
        m_sysfsPath(QStringLiteral("sys/class/backlight")) + QLatin1Char('/')
        + m_backlightDevice;
    const int maximum = readInt(base + QStringLiteral("/max_brightness"));
    if (maximum <= 0) {
        return fail(QStringLiteral("org.orion.Hardware1.Error.Unavailable"),
                    QStringLiteral("%1 sin max_brightness legible").arg(m_backlightDevice));
    }

    // Se escribe el nodo del kernel, no brightnessctl: el unico backend que
    // existe en la imagen (el paquete se instala para el usuario, pero el nodo
    // es la fuente de verdad) y el que la regla udev de T4 abre al grupo video.
    QFile node(base + QStringLiteral("/brightness"));
    if (!node.open(QIODevice::WriteOnly | QIODevice::Text)) {
        const QString why = node.errorString();
        setLastError(QStringLiteral("no se pudo escribir %1: %2").arg(node.fileName(), why));
        return fail(QStringLiteral("org.orion.Hardware1.Error.PermissionDenied"), why);
    }
    const int raw = qBound(0, static_cast<int>((percent / 100.0) * maximum + 0.5), maximum);
    node.write(QByteArray::number(raw) + '\n');
    node.close();

    setLastError(QString());
    refresh();
    if (!m_brightnessAvailable)
        return fail(QStringLiteral("org.orion.Hardware1.Error.Unavailable"),
                    QStringLiteral("tras la escritura el nodo de backlight desaparecio"));
    return m_brightnessPercent == percent
        || qAbs(m_brightnessPercent - percent) <= 1;
}
