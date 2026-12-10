// ORION OS — backend de ventanas reales (KWin scripting + D-Bus).
//
// Flujo medido en la imagen (KWin 6.6.7):
//   shell -> KWin : org.kde.KWin.Scripting.loadScript(<dir>, "orion-windows")
//                   org.kde.KWin.Scripting.start()
//   KWin  -> shell: callDBus a org.orion.WindowTracker (metodos de este objeto)
//   shell -> KWin : activacion por D-Bus (ver activate(): se miden las
//                   variantes y se informa el error real de cada una)
//
// El shell REGISTRA el servicio org.orion.WindowTracker en el bus de sesion y no
// acepta ordenes de nadie: el payload llega como JSON y se parsea como dato. El
// unico verbo que acepta es el id de una ventana que el propio KWin publico.
//
// No hay temporizadores: todo lo que entra al modelo es un evento del
// compositor. `events` del modelo lo audita.

#pragma once

#include "windowtracker.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QObject>
#include <QString>

class KWinWindowsBackend : public QObject, public WindowBackend
{
    Q_OBJECT
    // Nombre de la interfaz que implementan los slots de abajo. El script de
    // KWin los llama por nombre; el objeto se exporta con ExportAllSlots.
    Q_CLASSINFO("D-Bus Interface", "org.orion.WindowTracker")

public:
    explicit KWinWindowsBackend(const QDBusConnection &connection
                                    = QDBusConnection::sessionBus(),
                                QObject *parent = nullptr);
    ~KWinWindowsBackend() override;

    QString name() const override { return QStringLiteral("kwin-scripting"); }
    bool subscribe(const Sink &sink) override;
    bool activate(const QString &id, QString *error) override;
    bool minimize(const QString &id, QString *error) override;
    bool close(const QString &id, QString *error) override;

    // Milisegundos maximos por llamada al compositor.
    void setTimeout(int ms) { m_timeout = ms; }
    int timeout() const { return m_timeout; }

    // Nombre del compositor (las pruebas publican un KWin simulado).
    void setServiceName(const QString &service) { m_service = service; }
    QString serviceName() const { return m_service; }

    // Nombre que registra el shell para recibir los eventos.
    void setTrackerService(const QString &service) { m_trackerService = service; }
    QString trackerService() const { return m_trackerService; }
    QString trackerPath() const { return QStringLiteral("/org/orion/WindowTracker"); }

    // Directorio del script de KWin (metadata.json + contents/code/main.js).
    void setScriptPath(const QString &path) { m_scriptPath = path; }
    QString scriptPath() const;

    // Carga el publicador en KWin. Devuelve true solo si KWin acepto el script.
    bool startPublisher(QString *error = nullptr);
    void stopPublisher();

    bool ready() const { return m_ready; }
    QString lastError() const { return m_lastError; }
    int scriptId() const { return m_scriptId; }
    // Estrategia de activacion que funciono por ultima vez (se autodetecta).
    QString activationStrategy() const { return m_strategy; }

public slots:
    // Entradas D-Bus llamadas por el script de KWin. Todas reciben texto: un
    // JSON por ventana o un id. Nunca codigo.
    void TrackerHello(const QString &version);
    void TrackerError(const QString &message);
    void Snapshot(const QString &payload);
    void WindowOpened(const QString &payload);
    void WindowUpdated(const QString &payload);
    void WindowClosed(const QString &id);
    void WindowActivated(const QString &id);
    void TrackerActivated(const QString &payload);

private:
    QDBusMessage call(const QString &path, const QString &interface, const QString &method,
                      const QVariantList &arguments = {}) const;
    bool ensureRegistration(QString *error);
    void publishAvailability(bool available, const QString &reason);
    void setLastError(const QString &message);
    bool parseWindow(const QString &payload, WindowInfo *info, QString *error) const;
    // Estrategias de activacion, en orden. Devuelven false sin tocar el
    // compositor si la anterior ya fallo de forma definitiva.
    bool activateDirect(const QString &id, QString *error);
    bool activateViaProperty(const QString &id, QString *error);
    bool activateViaScript(const QString &id, QString *error);
    // Canal unico shell -> KWin por configuracion del script. `action` es
    // "activate", "minimize" o "close"; el script la lee al reejecutarse.
    bool actionViaScript(const QString &action, const QString &id, QString *error);
    QString configFilePath() const;

    QDBusConnection m_bus;
    QString m_service = QStringLiteral("org.kde.KWin");
    QString m_trackerService = QStringLiteral("org.orion.WindowTracker");
    QString m_scriptPath;
    QString m_scriptPlugin = QStringLiteral("orion-windows");
    QString m_lastError;
    QString m_strategy;
    QString m_version;
    int m_timeout = 800;
    int m_scriptId = -1;
    int m_activationRequests = 0;
    bool m_ready = false;
    bool m_registered = false;
    bool m_directBlocked = false;
    bool m_propertyBlocked = false;
    Sink m_sink;

private slots:
    // Cambio de duenio del nombre org.kde.KWin (desconexion del compositor).
    void onNameOwnerChanged(const QString &name, const QString &oldOwner,
                            const QString &newOwner);
};
