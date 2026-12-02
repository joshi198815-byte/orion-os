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
//   bateria   /sys/class/power_supply/BAT*/{capacity,status}
//   brillo    /sys/class/backlight/*/brightness (lectura) y brightnessctl (escritura)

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

    Q_PROPERTY(bool brightnessAvailable READ brightnessAvailable NOTIFY changed)
    Q_PROPERTY(int brightness READ brightness NOTIFY changed)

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

    bool brightnessAvailable() const { return m_brightnessAvailable; }
    int brightness() const { return m_brightness; }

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

signals:
    void changed();

private:
    void probeNetwork();
    void probeAudio();
    void probeBattery();
    void probeBrightness();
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

    bool m_brightnessAvailable = false;
    int m_brightness = 100;

    QString m_lastError;
};
