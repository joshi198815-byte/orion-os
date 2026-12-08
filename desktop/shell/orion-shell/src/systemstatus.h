// ORION OS — estado real del sistema para la barra superior y los controles rapidos.
//
// Regla de la fase: NO se inventa estado. Cada propiedad sale de una fuente
// verificable del propio sistema (sysfs, /proc o un backend instalado) y toda
// accion devuelve el error real del backend. Cuando no hay backend la propiedad
// `*Available` queda en false y el QML lo declara en el tooltip.
//
// Fuentes:
//   red       /proc/net/route (ruta por defecto) + /sys/class/net/<if>/operstate
//   audio     wpctl (PipeWire) o pactl (PulseAudio), si estan instalados
//   bateria   servicio org.orion.Hardware1 en el bus de sistema; si el servicio
//             no esta, /sys/class/power_supply/BAT*/{capacity,status}
//   brillo    servicio org.orion.Hardware1; si no esta, /sys/class/backlight/*
//             (lectura) y brightnessctl (escritura)
//
// T7: el hardware ya no se lee "de paso" desde la UI. El camino normal es el
// servicio orion-hardware (un unico proceso con permisos sobre sysfs). El
// fallback directo queda SOLO para cuando el servicio no responde, y no inventa
// nada: si tampoco hay nodos, `*Reason` lo dice y la UI muestra estado
// desconocido.

#pragma once

#include <QObject>
#include <QString>
#include <QStringList>

class SystemStatus : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool networkOnline READ networkOnline NOTIFY changed)
    Q_PROPERTY(QString networkInterface READ networkInterface NOTIFY changed)
    Q_PROPERTY(QString networkAddress READ networkAddress NOTIFY changed)
    Q_PROPERTY(bool wifiAvailable READ wifiAvailable NOTIFY changed)
    Q_PROPERTY(bool wifiEnabled READ wifiEnabled NOTIFY changed)

    Q_PROPERTY(QString audioBackend READ audioBackend NOTIFY changed)
    Q_PROPERTY(bool audioAvailable READ audioAvailable NOTIFY changed)
    Q_PROPERTY(int volume READ volume NOTIFY changed)
    Q_PROPERTY(bool muted READ muted NOTIFY changed)

    Q_PROPERTY(bool batteryPresent READ batteryPresent NOTIFY changed)
    Q_PROPERTY(int batteryPercent READ batteryPercent NOTIFY changed)
    Q_PROPERTY(bool batteryCharging READ batteryCharging NOTIFY changed)
    Q_PROPERTY(QString batteryReason READ batteryReason NOTIFY changed)

    Q_PROPERTY(bool brightnessAvailable READ brightnessAvailable NOTIFY changed)
    Q_PROPERTY(int brightness READ brightness NOTIFY changed)
    Q_PROPERTY(QString brightnessReason READ brightnessReason NOTIFY changed)

    // "orion-hardware" si contesto el servicio D-Bus, "sysfs" si se uso el
    // fallback directo. Se publica para que la UI/tooltip pueda decirlo.
    Q_PROPERTY(QString hardwareSource READ hardwareSource NOTIFY changed)

    Q_PROPERTY(QString lastError READ lastError NOTIFY changed)

public:
    explicit SystemStatus(QObject *parent = nullptr);

    bool networkOnline() const { return m_networkOnline; }
    QString networkInterface() const { return m_networkInterface; }
    QString networkAddress() const { return m_networkAddress; }
    bool wifiAvailable() const { return m_wifiAvailable; }
    bool wifiEnabled() const { return m_wifiEnabled; }

    QString audioBackend() const { return m_audioBackend; }
    bool audioAvailable() const { return m_audioBackend != QStringLiteral("none"); }
    int volume() const { return m_volume; }
    bool muted() const { return m_muted; }

    bool batteryPresent() const { return m_batteryPresent; }
    int batteryPercent() const { return m_batteryPercent; }
    bool batteryCharging() const { return m_batteryCharging; }
    QString batteryReason() const { return m_batteryReason; }

    bool brightnessAvailable() const { return m_brightnessAvailable; }
    int brightness() const { return m_brightness; }
    QString brightnessReason() const { return m_brightnessReason; }

    QString hardwareSource() const { return m_hardwareSource; }

    QString lastError() const { return m_lastError; }

    // Relee todas las fuentes. La llama un Timer del QML (5 s) y el arranque.
    Q_INVOKABLE void refresh();

    // Acciones: devuelven true solo si el backend confirmo el cambio. Si fallan
    // dejan el motivo real en lastError (nunca un estado fingido).
    Q_INVOKABLE bool setWifi(bool enabled);
    Q_INVOKABLE bool setVolume(int percent);
    Q_INVOKABLE bool toggleMute();
    Q_INVOKABLE bool setBrightness(int percent);

    // Texto listo para el tooltip de cada indicador.
    Q_INVOKABLE QString networkSummary() const;
    Q_INVOKABLE QString audioSummary() const;
    Q_INVOKABLE QString batterySummary() const;
    Q_INVOKABLE QString brightnessSummary() const;
    Q_INVOKABLE QString hardwareSummary() const;

signals:
    void changed();

private:
    void probeNetwork();
    void probeAudio();
    void probeBattery();
    void probeBrightness();
    // Consulta org.orion.Hardware1 en el bus de SISTEMA. Devuelve false si el
    // servicio no esta: ahi recien se usa el fallback directo a sysfs.
    bool probeHardwareService();
    bool serviceSetBrightness(int percent, QString *error);
    void setLastError(const QString &message);
    static QString runCommand(const QString &program, const QStringList &args, int *exitCode);

    bool m_networkOnline = false;
    QString m_networkInterface;
    QString m_networkAddress;
    bool m_wifiAvailable = false;
    bool m_wifiEnabled = false;

    QString m_audioBackend = QStringLiteral("none");
    int m_volume = 0;
    bool m_muted = false;

    bool m_batteryPresent = false;
    int m_batteryPercent = 0;
    bool m_batteryCharging = false;
    QString m_batteryReason;

    bool m_brightnessAvailable = false;
    int m_brightness = 100;
    QString m_brightnessReason;

    QString m_hardwareSource;  // "orion-hardware" | "sysfs"
    QString m_brightnessDevice;  // solo en el camino sysfs (para escribir el nodo)

    QString m_lastError;
};
