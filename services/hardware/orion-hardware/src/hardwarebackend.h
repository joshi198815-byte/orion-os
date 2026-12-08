// ORION OS — lectura real del hardware para el servicio orion-hardware (T7).
//
// Regla de la fase: NO se inventa estado. Cada dato sale de un nodo de sysfs que
// existe; si el nodo no existe la capacidad queda `Available=false` y se publica
// el motivo exacto. Nunca hay valores por defecto silenciosos (antes el shell
// arrancaba en 100 % de brillo sin tener backlight).
//
// Fuentes:
//   bateria   <root>/sys/class/power_supply/*  (type=Battery -> capacity,status)
//   brillo    <root>/sys/class/backlight/*     (brightness, max_brightness)
//   sensores  <root>/sys/class/hwmon/hwmon*    (name, temp*_input en miliC)
//
// `root` es inyectable para poder ejercitar presente/ausente sin hardware real:
// en produccion es "/" (o vacio) y en los tests un QTemporaryDir.

#pragma once

#include <QList>
#include <QObject>
#include <QString>

struct SensorReading {
    QString name;   // p.ej. "coretemp" — nombre que declara hwmon
    QString kind;   // "temperature" (unico tipo implementado, honesto)
    double value = 0.0;  // en la unidad de `kind` (C para temperature)
};

class HardwareBackend : public QObject
{
    Q_OBJECT

public:
    explicit HardwareBackend(const QString &sysfsRoot = QString(), QObject *parent = nullptr);

    // Raiz alternativa de sysfs ("" o "/" = la del sistema). Cambiarla refresca.
    QString sysfsRoot() const { return m_root; }
    void setSysfsRoot(const QString &root);

    bool batteryAvailable() const { return m_batteryAvailable; }
    int batteryPercentage() const { return m_batteryPercentage; }
    QString batteryState() const { return m_batteryState; }
    QString batteryReason() const { return m_batteryReason; }

    bool brightnessAvailable() const { return m_brightnessAvailable; }
    int brightnessPercent() const { return m_brightnessPercent; }
    QString brightnessReason() const { return m_brightnessReason; }
    QString backlightDevice() const { return m_backlightDevice; }

    QList<SensorReading> sensors() const { return m_sensors; }
    QString lastError() const { return m_lastError; }

    // Relee las tres fuentes. Es la unica entrada de datos: no hay cache externa.
    void refresh();

    // Escribe el nodo de backlight. Devuelve false con `errorName` de D-Bus si
    // el valor esta fuera de 0..100, si no hay dispositivo o si el nodo rechaza
    // la escritura (permisos del nodo: regla udev 90-orion-backlight.rules).
    bool setBrightness(int percent, QString *errorName, QString *errorMessage);

signals:
    void changed();

private:
    void probeBattery();
    void probeBrightness();
    void probeSensors();
    void setLastError(const QString &message);

    QString m_root;
    QString m_sysfsPath(const QString &relative) const;

    bool m_batteryAvailable = false;
    int m_batteryPercentage = 0;
    QString m_batteryState = QStringLiteral("unknown");
    QString m_batteryReason;

    bool m_brightnessAvailable = false;
    int m_brightnessPercent = 0;
    QString m_brightnessReason;
    QString m_backlightDevice;

    QList<SensorReading> m_sensors;
    QString m_lastError;
};

Q_DECLARE_METATYPE(SensorReading)
