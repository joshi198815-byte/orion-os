// ORION OS — adaptador D-Bus del servicio orion-hardware (T7).
//
// Un unico lugar con permisos para leer/escribir sysfs. El shell deja de tocar
// /sys/class/power_supply y /sys/class/backlight directamente y consulta estas
// propiedades por el bus de SISTEMA:
//
//   nombre     org.orion.Hardware1
//   objeto     /org/orion/Hardware1
//   interfaz   org.orion.Hardware1
//
// Nada de valores de relleno: sin dispositivo `*Available=false` y `*Reason`
// explica cual nodo falta.

#pragma once

#include "hardwarebackend.h"

#include <QDBusContext>
#include <QObject>
#include <QStringList>

class HardwareService : public QObject, protected QDBusContext
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.orion.Hardware1")

    Q_PROPERTY(bool BatteryAvailable READ batteryAvailable NOTIFY Changed)
    Q_PROPERTY(int BatteryPercentage READ batteryPercentage NOTIFY Changed)
    Q_PROPERTY(QString BatteryState READ batteryState NOTIFY Changed)
    Q_PROPERTY(QString BatteryReason READ batteryReason NOTIFY Changed)

    Q_PROPERTY(bool BrightnessAvailable READ brightnessAvailable NOTIFY Changed)
    Q_PROPERTY(int BrightnessPercent READ brightnessPercent NOTIFY Changed)
    Q_PROPERTY(QString BrightnessReason READ brightnessReason NOTIFY Changed)
    Q_PROPERTY(QString BacklightDevice READ backlightDevice NOTIFY Changed)

    // Lista de "nombre tipo valor" — texto marshallable sin tipos propios, para
    // que busctl/gdbus muestren exactamente lo detectado y vacia si no hay nada.
    Q_PROPERTY(QStringList Sensors READ sensors NOTIFY Changed)
    Q_PROPERTY(QString LastError READ lastError NOTIFY Changed)

public:
    explicit HardwareService(HardwareBackend *backend, QObject *parent = nullptr);

    bool batteryAvailable() const;
    int batteryPercentage() const;
    QString batteryState() const;
    QString batteryReason() const;

    bool brightnessAvailable() const;
    int brightnessPercent() const;
    QString brightnessReason() const;
    QString backlightDevice() const;

    QStringList sensors() const;
    QString lastError() const;

    HardwareBackend *backend() const { return m_backend; }

public slots:
    Q_SCRIPTABLE void Refresh();
    Q_SCRIPTABLE QString SetBrightness(int percent);
    Q_SCRIPTABLE QStringList SensorNames() const;
    Q_SCRIPTABLE QVariantMap Summary() const;

signals:
    void Changed();

private:
    HardwareBackend *m_backend = nullptr;
};

void registerOrionHardwareMetaTypes();
