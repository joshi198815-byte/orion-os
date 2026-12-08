// ORION OS — implementacion del adaptador D-Bus de orion-hardware.

#include "hardwareservice.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QVariantMap>

HardwareService::HardwareService(HardwareBackend *backend, QObject *parent)
    : QObject(parent)
    , m_backend(backend)
{
    if (m_backend) {
        connect(m_backend, &HardwareBackend::changed, this,
                [this] { emit Changed(); });
    }
}

bool HardwareService::batteryAvailable() const
{
    return m_backend && m_backend->batteryAvailable();
}

int HardwareService::batteryPercentage() const
{
    return m_backend ? m_backend->batteryPercentage() : 0;
}

QString HardwareService::batteryState() const
{
    return m_backend ? m_backend->batteryState() : QStringLiteral("unknown");
}

QString HardwareService::batteryReason() const
{
    return m_backend ? m_backend->batteryReason() : QStringLiteral("backend ausente");
}

bool HardwareService::brightnessAvailable() const
{
    return m_backend && m_backend->brightnessAvailable();
}

int HardwareService::brightnessPercent() const
{
    return m_backend ? m_backend->brightnessPercent() : 0;
}

QString HardwareService::brightnessReason() const
{
    return m_backend ? m_backend->brightnessReason() : QStringLiteral("backend ausente");
}

QString HardwareService::backlightDevice() const
{
    return m_backend ? m_backend->backlightDevice() : QString();
}

QStringList HardwareService::sensors() const
{
    QStringList out;
    if (!m_backend)
        return out;
    const QList<SensorReading> readings = m_backend->sensors();
    for (const SensorReading &reading : readings) {
        out.append(QStringLiteral("%1 %2 %3")
                       .arg(reading.name, reading.kind)
                       .arg(reading.value, 0, 'f', 2));
    }
    return out;
}

QString HardwareService::lastError() const
{
    return m_backend ? m_backend->lastError() : QString();
}

void HardwareService::Refresh()
{
    if (!m_backend)
        return;
    m_backend->refresh();
    emit Changed();
}

// Devuelve "" cuando acepto el valor; si no, envia el error D-Bus real y la
// llamada del cliente falla (nunca un true silencioso).
QString HardwareService::SetBrightness(int percent)
{
    if (!m_backend) {
        if (calledFromDBus())
            sendErrorReply(QStringLiteral("org.orion.Hardware1.Error.Unavailable"),
                           QStringLiteral("servicio sin backend de hardware"));
        return QStringLiteral("sin backend");
    }

    QString errorName;
    QString errorMessage;
    if (!m_backend->setBrightness(percent, &errorName, &errorMessage)) {
        if (calledFromDBus())
            sendErrorReply(errorName, errorMessage);
        return errorMessage;
    }
    emit Changed();
    return QString();
}

QStringList HardwareService::SensorNames() const
{
    QStringList names;
    if (!m_backend)
        return names;
    const QList<SensorReading> readings = m_backend->sensors();
    for (const SensorReading &reading : readings) {
        if (!names.contains(reading.name))
            names.append(reading.name);
    }
    return names;
}

QVariantMap HardwareService::Summary() const
{
    QVariantMap map;
    map.insert(QStringLiteral("batteryAvailable"), batteryAvailable());
    map.insert(QStringLiteral("batteryPercentage"), batteryPercentage());
    map.insert(QStringLiteral("batteryState"), batteryState());
    map.insert(QStringLiteral("batteryReason"), batteryReason());
    map.insert(QStringLiteral("brightnessAvailable"), brightnessAvailable());
    map.insert(QStringLiteral("brightnessPercent"), brightnessPercent());
    map.insert(QStringLiteral("brightnessReason"), brightnessReason());
    map.insert(QStringLiteral("sensors"), sensors());
    return map;
}
