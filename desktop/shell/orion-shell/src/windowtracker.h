// ORION OS — seguimiento real de ventanas para el Dock.
//
// En Wayland ninguna aplicacion puede enumerar las ventanas de otras: el unico
// que las conoce es el compositor. Por eso el estado del Dock sale de KWin y de
// ningun otro sitio, y llega por EVENTOS (el script de KWin avisa al shell por
// D-Bus cada vez que una ventana aparece, cambia, se activa o se cierra). El
// shell no sondea: `events` cuenta lo recibido y no hay ningun QTimer asociado.
//
// El modulo esta partido en dos capas, igual que los escritorios virtuales:
//   WindowBackend   transporte con el compositor (interfaz, sin QtDBus)
//   WindowTracker   modelo y politica para QML (testeable sin D-Bus)
// La implementacion real vive en kwinwindows.{h,cpp}.
//
// Seguridad: el payload que llega por D-Bus es DATO, nunca codigo. Se parsea con
// QJsonDocument y solo se aceptan los campos conocidos; un id o un appId
// jamas se usan como comando.

#pragma once

#include <QAbstractListModel>
#include <QJsonObject>
#include <QList>
#include <QObject>
#include <QString>
#include <QStringList>
#include <QVariantList>

#include <functional>

// Estado de una ventana tal como lo publica el compositor.
struct WindowInfo
{
    QString id;           // identificador estable (uuid interno en KWin 6)
    QString appId;        // app_id / resourceClass normalizado a minusculas
    QString title;        // caption visible
    bool active = false;
    bool minimized = false;
    QString desktopId;    // uuid del escritorio; vacio = en todos
    QString desktopName;
    int pid = 0;

    bool isValid() const { return !id.isEmpty(); }

    // Parsea el objeto JSON del script de KWin. `error` lleva el motivo real si
    // falta el id (el resto de los campos son opcionales).
    static WindowInfo fromJson(const QJsonObject &object, QString *error = nullptr);
    QJsonObject toJson() const;
};

// Normaliza un app_id: minusculas, sin espacios al borde y sin el sufijo
// ".desktop". Se usa igual con los ids de KWin y con los de AppLauncher.
QString normalizeAppId(const QString &raw);

// Compara el app_id de una ventana contra los candidatos de una entrada
// .desktop. Tolera la diferencia entre el nombre de archivo ("org.kde.dolphin"),
// el StartupWMClass ("dolphin") y el app_id de Wayland ("org.kde.dolphin").
bool appIdMatches(const QString &windowAppId, const QStringList &candidates);

class WindowBackend
{
public:
    // Avisos del compositor. Son eventos, no sondeos.
    struct Sink
    {
        std::function<void(const WindowInfo &)> windowOpened;
        std::function<void(const WindowInfo &)> windowChanged;
        std::function<void(const QString &id)> windowClosed;
        std::function<void(const QString &id)> activeChanged;
        std::function<void(bool available, const QString &reason)> availabilityChanged;
    };

    virtual ~WindowBackend();

    virtual QString name() const = 0;
    // Registra los avisos. Devuelve false si el transporte no puede avisar.
    virtual bool subscribe(const Sink &sink) = 0;
    // Pide al compositor activar una ventana concreta. Devuelve true solo si el
    // compositor acepto la peticion; `error` lleva el motivo real si no.
    virtual bool activate(const QString &id, QString *error) = 0;
    // Acciones sobre una ventana concreta. NO son puras a proposito: un backend
    // que no las soporte las rechaza con error y el shell lo informa, en vez de
    // fingir que la ventana se minimizo o se cerro.
    virtual bool minimize(const QString &id, QString *error);
    virtual bool close(const QString &id, QString *error);
};

class WindowTracker : public QAbstractListModel
{
    Q_OBJECT
    Q_PROPERTY(bool available READ available NOTIFY changed)
    Q_PROPERTY(QString backend READ backendName NOTIFY changed)
    Q_PROPERTY(int count READ count NOTIFY changed)
    Q_PROPERTY(QString lastError READ lastError NOTIFY changed)
    // app_id de la ventana activa; vacio si no hay ninguna.
    Q_PROPERTY(QString activeAppId READ activeAppId NOTIFY activeChanged)
    Q_PROPERTY(QString activeTitle READ activeTitle NOTIFY activeChanged)
    // Todas las ventanas del compositor, una entrada por ventana. Es la fuente
    // de la taskbar: el Dock agrupa por app, esto no.
    Q_PROPERTY(QVariantList windows READ windows NOTIFY changed)
    // Avisos recibidos del compositor. Sirve para auditar que no se sondea.
    Q_PROPERTY(int events READ events NOTIFY changed)
    // Apps en ejecucion que NO estan fijadas al dock: {appId, title, count,
    // active, minimized, windowIds}. `excludedApps` lo fija el dock con las
    // candidatas de las entradas fijadas (un favorito no se duplica abajo).
    Q_PROPERTY(QVariantList unpinnedApps READ unpinnedApps NOTIFY changed)
    Q_PROPERTY(QStringList excludedApps READ excludedApps WRITE setExcludedApps
                   NOTIFY excludedAppsChanged)

public:
    enum Roles {
        WindowIdRole = Qt::UserRole + 1,
        AppIdRole,
        TitleRole,
        ActiveRole,
        MinimizedRole,
        DesktopIdRole,
        DesktopNameRole,
        PidRole,
    };
    Q_ENUM(Roles)

    explicit WindowTracker(QObject *parent = nullptr);
    ~WindowTracker() override;

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    // Se toma la propiedad del backend y se conectan sus avisos.
    void setBackend(WindowBackend *backend);
    WindowBackend *backend() const { return m_backend; }

    bool available() const { return m_available; }
    QString backendName() const;
    int count() const { return int(m_windows.size()); }
    QString lastError() const { return m_lastError; }
    QString activeAppId() const;
    QString activeTitle() const;
    int events() const { return m_events; }
    QVariantList unpinnedApps() const;
    // Lista plana de ventanas (id, appId, title, active, minimized, desktop).
    // A diferencia de unpinnedApps, no agrupa por app ni filtra las fijadas.
    QVariantList windows() const;
    QStringList excludedApps() const { return m_excluded; }
    void setExcludedApps(const QStringList &appIds);

    Q_INVOKABLE void clear();

    // Cantidad de ventanas de una app (por candidatas .desktop).
    Q_INVOKABLE int countForApp(const QStringList &appIds) const;
    Q_INVOKABLE bool isAppActive(const QStringList &appIds) const;
    Q_INVOKABLE bool isAppMinimized(const QStringList &appIds) const;
    // Activa la app: si ya esta activa, pasa a la ventana siguiente de esa misma
    // app (comportamiento con varias ventanas); si no, activa la mas reciente.
    Q_INVOKABLE bool activateApp(const QStringList &appIds);
    // Activa una ventana concreta por id.
    Q_INVOKABLE bool activateWindow(const QString &id);
    // Acciones de la taskbar (clic derecho sobre el chip). Devuelven false y
    // dejan el motivo en lastError si el backend no las pudo cumplir.
    Q_INVOKABLE bool minimizeWindow(const QString &id);
    Q_INVOKABLE bool closeWindow(const QString &id);
    // Ids de las ventanas de una app, en el orden del modelo.
    Q_INVOKABLE QStringList windowsForApp(const QStringList &appIds) const;
    Q_INVOKABLE QString summary() const;

    // Entradas de la capa de eventos (las llama el backend).
    void handleOpened(const WindowInfo &info);
    void handleChanged(const WindowInfo &info);
    void handleClosed(const QString &id);
    void handleActive(const QString &id);
    void handleAvailability(bool available, const QString &reason);

signals:
    void changed();
    void activeChanged();
    void lastErrorChanged();
    void excludedAppsChanged();
    void activationFailed(const QString &id, const QString &reason);
    void windowActivated(const QString &id);

private:
    void applyWindow(const WindowInfo &info);
    void setLastError(const QString &message);
    void markUnavailable(const QString &reason);
    int rowForId(const QString &id) const;
    // Quita el estado activo de todas las ventanas menos de `keepRow` (-1 =
    // ninguna). Sin `keepRow` apagaria la ventana que acaba de activarse.
    void dropActive(int keepRow = -1);
    QVariantList groupedApps(bool onlyUnpinned) const;

    WindowBackend *m_backend = nullptr;
    QList<WindowInfo> m_windows;
    QStringList m_excluded;
    QString m_lastError;
    QString m_backendName = QStringLiteral("none");
    bool m_available = false;
    int m_events = 0;
};
