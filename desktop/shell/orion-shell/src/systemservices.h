// ORION OS — Servicios del sistema (PARTE 2 de Configuración).
//
// Misma regla que SettingsService: cada valor que la UI muestra sale de una
// fuente real del host, y cada acción devuelve false con el stderr REAL del
// comando cuando el sistema la rechaza. Nada de estado optimista.
//
// Fuentes:
//   red      : `nmcli` (NetworkManager) + /sys/class/net/*/operstate
//   audio    : `wpctl` (PipeWire) → `pactl` (PulseAudio) → socket en /run/user
//   energía  : /sys/class/power_supply/* + `loginctl` (logind)
//   hardware : /sys/class/backlight/*, /sys/class/thermal/thermal_zone*
//   entrada  : /proc/bus/input/devices + `localectl` (layout de teclado)
//
// Lo que el host no expone se publica como "no disponible" con el motivo, no
// con un cero que parezca una medición.
#pragma once

#include <QObject>
#include <QString>
#include <QStringList>
#include <QVariantMap>

class QProcess;

class SystemServices : public QObject
{
    Q_OBJECT

    // Estado real, en mapas con claves estables (las usa el QML y los tests).
    Q_PROPERTY(QVariantMap networkState READ networkState NOTIFY changed)
    Q_PROPERTY(QVariantMap audioState READ audioState NOTIFY changed)
    Q_PROPERTY(QVariantMap powerState READ powerState NOTIFY changed)
    Q_PROPERTY(QVariantMap hardwareState READ hardwareState NOTIFY changed)
    Q_PROPERTY(QVariantMap inputState READ inputState NOTIFY changed)
    // M12 del maestro: actualizaciones. `count` sale de la simulacion real de
    // apt (`apt-get -s upgrade`), no de un contador fijo; `updatedAt` es el
    // mtime del ultimo `apt-get update` en disco.
    Q_PROPERTY(QVariantMap updatesState READ updatesState NOTIFY changed)
    // true mientras `apt-get update` corre. El panel deshabilita el boton con
    // esto: la operacion es asincrona (puede tardar minutos y pedir credenciales
    // por polkit) y NO se espera en el hilo del GUI.
    Q_PROPERTY(bool updatesRefreshing READ updatesRefreshing NOTIFY changed)
    // M5/M9/M10/M11 del maestro: las cuatro secciones que faltaban. Igual que el
    // resto: cada clave sale de una fuente real del host (sysfs, /etc/passwd,
    // kernel, *.desktop) y lo que no existe se publica como no disponible.
    Q_PROPERTY(QVariantMap bluetoothState READ bluetoothState NOTIFY changed)
    Q_PROPERTY(QVariantMap accountsState READ accountsState NOTIFY changed)
    Q_PROPERTY(QVariantMap securityState READ securityState NOTIFY changed)
    Q_PROPERTY(QVariantMap applicationsState READ applicationsState NOTIFY changed)

    // Qué puede hacer este host (herramienta ausente / sin hardware).
    Q_PROPERTY(QStringList capabilities READ capabilities NOTIFY changed)

    Q_PROPERTY(QString lastError READ lastError NOTIFY changed)
    Q_PROPERTY(QString lastAction READ lastAction NOTIFY changed)

public:
    explicit SystemServices(QObject *parent = nullptr);
    // Si el shell se cierra con `apt-get update` en vuelo, se mata: dejarlo
    // huerfano bloquearia el lock de dpkg para el proximo arranque.
    ~SystemServices() override;

    QVariantMap networkState() const { return m_network; }
    QVariantMap audioState() const { return m_audio; }
    QVariantMap powerState() const { return m_power; }
    QVariantMap hardwareState() const { return m_hardware; }
    QVariantMap inputState() const { return m_input; }
    QVariantMap updatesState() const { return m_updates; }
    bool updatesRefreshing() const { return m_updatesProcess != nullptr; }
    QVariantMap bluetoothState() const { return m_bluetooth; }
    QVariantMap accountsState() const { return m_accounts; }
    QVariantMap securityState() const { return m_security; }
    QVariantMap applicationsState() const { return m_applications; }
    QStringList capabilities() const { return m_capabilities; }
    QString lastError() const { return m_lastError; }
    QString lastAction() const { return m_lastAction; }

    // Relee todo desde el sistema. Solo lo barato (sysfs/nmcli/wpctl): las
    // secciones que corren procesos con espera van por `refreshSections()`.
    Q_INVOKABLE void refresh();
    // M5/M9/M10/M11/M12: relee las secciones que lanzan procesos externos. El
    // panel la llama al abrirse; el constructor la encola tras el primer ciclo.
    Q_INVOKABLE void refreshSections();

    // Escrituras reales. true sólo si el sistema confirmó el cambio.
    Q_INVOKABLE bool setNetworkEnabled(bool enabled);
    Q_INVOKABLE bool toggleAudioMute();
    Q_INVOKABLE bool adjustAudioVolume(int deltaPercent);
    Q_INVOKABLE bool setBrightness(int percent);
    Q_INVOKABLE bool setKeyboardLayout(const QString &layout);
    // M12: refresca el indice de paquetes (`apt-get update` por pkexec fuera de
    // root) y vuelve a contarlos. ASINCRONO: devuelve true si el proceso ARRANCO,
    // no si termino; el resultado llega por `changed()` con `lastError` (stderr
    // real) y `updatesRefreshing` vuelve a false. false = no se pudo ni lanzar
    // (apt ausente, sin pkexec, o ya hay un refresco en curso).
    Q_INVOKABLE bool refreshUpdates();
    // M5: enciende/apaga el adaptador con `rfkill block|unblock bluetooth`
    // (por pkexec fuera de root). Sin adaptador o sin rfkill devuelve false con
    // el motivo en lastError.
    Q_INVOKABLE bool setBluetoothEnabled(bool enabled);

    // Diagnóstico: qué comandos/archivos usó la última lectura.
    Q_INVOKABLE QString diagnostic() const { return m_diagnostic; }

signals:
    void changed();

private:
    void readNetwork();
    void readAudio();
    void readPower();
    void readHardware();
    void readInput();
    void readUpdates();
    void readBluetooth();
    void readAccounts();
    void readSecurity();
    void readApplications();
    QStringList buildCapabilities() const;

    // Cierre del `apt-get update` asincrono: un solo camino para exito, fallo y
    // timeout, para que `updatesRefreshing` nunca quede en true.
    void finishUpdates(QProcess *process, bool ok, const QString &stderrText);
    // mtime del ultimo `apt-get update`, con fallback al directorio de listas.
    QString updatesStamp() const;
    // Publica un estado honesto cuando el conteo no se pudo hacer. Sin esto el
    // panel seguiria diciendo "el sistema esta al dia" tras un fallo o timeout.
    void updatesUnavailable(const QString &detail, const QString &reason);

    void fail(const QString &action, const QString &reason);
    void succeed(const QString &action);

    QVariantMap m_network;
    QVariantMap m_audio;
    QVariantMap m_power;
    QVariantMap m_hardware;
    QVariantMap m_input;
    QVariantMap m_updates;
    QVariantMap m_bluetooth;
    QVariantMap m_accounts;
    QVariantMap m_security;
    QVariantMap m_applications;
    QStringList m_capabilities;

    // `apt-get update` en vuelo (nullptr = ninguno). Es hijo de este objeto: si
    // el shell se cierra con el refresco a medias, se destruye con el.
    QProcess *m_updatesProcess = nullptr;
    bool m_updatesTimedOut = false;
    // `apt-get -s upgrade` en vuelo: el CONTEO tambien es asincrono.
    QProcess *m_scanProcess = nullptr;
    bool m_scanTimedOut = false;
    // El refresco termino bien y falta publicar el exito con el conteo nuevo:
    // reportarlo antes daria el numero viejo.
    bool m_updatesReportPending = false;

    QString m_lastError;
    QString m_lastAction;
    QString m_diagnostic;
};
