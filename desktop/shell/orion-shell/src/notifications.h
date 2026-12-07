// ORION OS — servidor de notificaciones del shell.
//
// El shell implementa el servicio D-Bus org.freedesktop.Notifications. No es un
// mockup: si el bus de sesion esta disponible, cualquier aplicacion que llame a
// Notify() obtiene un id real, la notificacion entra al modelo y se dibuja en la
// campana de la barra superior. Si el bus no esta, `available` queda en false y
// el QML lo declara en el tooltip en vez de fingir notificaciones.
//
// Tres caminos de salida, con la razon de la spec en cada uno:
//   expiracion por timeout  -> NotificationClosed(id, 1)  (Expired)
//   descarte del usuario    -> NotificationClosed(id, 2)  (DismissedByUser)
//   CloseNotification()     -> NotificationClosed(id, 3)  (ClosedByCall)
// El toast transitorio usa el mismo camino que el centro: no tiene copia de los
// datos ni un temporizador propio, solo muestra la notificacion que ya esta en
// el modelo.

#pragma once

#include <QAbstractListModel>
#include <QDBusContext>
#include <QList>
#include <QString>
#include <QStringList>
#include <QVariantMap>

class QTimer;

class NotificationServer : public QAbstractListModel, protected QDBusContext
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.freedesktop.Notifications")
    Q_PROPERTY(bool available READ available NOTIFY availableChanged)
    Q_PROPERTY(int count READ count NOTIFY countChanged)
    Q_PROPERTY(QString status READ status NOTIFY availableChanged)
    Q_PROPERTY(QString lastError READ lastError NOTIFY availableChanged)

    // Estado del popup transitorio (toast). Hay un solo toast a la vez: si llega
    // otra notificacion reemplaza el contenido. El toast NO es una cola aparte:
    // muestra la notificacion que esta en el modelo, asi el contador del centro
    // y el popup no pueden discrepar.
    Q_PROPERTY(bool toastVisible READ toastVisible NOTIFY toastChanged)
    Q_PROPERTY(int toastId READ toastId NOTIFY toastChanged)
    Q_PROPERTY(QString toastAppName READ toastAppName NOTIFY toastChanged)
    Q_PROPERTY(QString toastSummary READ toastSummary NOTIFY toastChanged)
    Q_PROPERTY(QString toastBody READ toastBody NOTIFY toastChanged)
    Q_PROPERTY(QVariantList toastActions READ toastActions NOTIFY toastChanged)
    Q_PROPERTY(int toastTimeout READ toastTimeout NOTIFY toastChanged)

public:
    enum Roles {
        IdRole = Qt::UserRole + 1,
        AppNameRole,
        SummaryRole,
        BodyRole,
        UrgencyRole,
        TimestampRole,
        ActionsRole,       // QVariantList de {key,label,isDefault}
        HasActionsRole,    // bool: la notificacion trae acciones
        DefaultActionRole, // bool: trae una accion con clave "default"
    };
    Q_ENUM(Roles)

    // Razon que viaja en la senal NotificationClosed (spec 1.2).
    enum CloseReason {
        Expired = 1,
        DismissedByUser = 2,
        ClosedByCall = 3,
        Undefined = 4,
    };
    Q_ENUM(CloseReason)

    explicit NotificationServer(QObject *parent = nullptr);
    ~NotificationServer() override;

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    bool available() const { return m_available; }
    int count() const { return static_cast<int>(m_items.size()); }
    QString status() const { return m_status; }
    QString lastError() const { return m_lastError; }

    bool toastVisible() const { return m_toastVisible; }
    int toastId() const { return m_toastId; }
    QString toastAppName() const { return m_toastAppName; }
    QString toastSummary() const { return m_toastSummary; }
    QString toastBody() const { return m_toastBody; }
    QVariantList toastActions() const { return m_toastActions; }
    int toastTimeout() const { return m_toastTimeout; }

    // --- Reglas puras (publicas para poder verificarlas sin bus ni GUI) ------
    //
    // La lista de acciones de Notify es plana: clave, etiqueta, clave, etiqueta…
    // La clave "default" es especial (la accion que corresponde al clic sobre la
    // notificacion); el resto son botones etiquetados. Un par impar se descarta:
    // sin etiqueta no hay boton que dibujar y no se inventa una.
    static QVariantList parseActions(const QStringList &actions);
    // Vida del aviso en pantalla. expireTimeout -1 = "decide el servidor" (que
    // es justo lo que hace este); 0 = la app pide que no expire sola (queda
    // hasta que el usuario la cierre); >0 se respeta, acotado para no tapar la
    // pantalla una eternidad. Las notificaciones criticas duran mas.
    static int resolveTimeout(int expireTimeout, int urgency);

    int indexForId(uint id) const;

    // Registra org.freedesktop.Notifications en el bus de sesion.
    Q_INVOKABLE void listen();

    // Descarta la fila `row`. Devuelve false si la fila no existe.
    Q_INVOKABLE bool dismiss(int row);
    Q_INVOKABLE void dismissAll();

    // Cierra el toast sin tocar su notificacion: solo deja de mostrarlo.
    Q_INVOKABLE void hideToast();

    // Invoca una accion de la notificacion `row`. La clave se valida contra las
    // acciones REALES de esa notificacion: una clave inventada no se emite y
    // devuelve false. Modo de cierre (spec 1.2, Actions):
    //   accion "default" y hint resident=false -> se cierra con razon 2
    //   accion "default" y resident=true       -> queda en el centro
    //   accion etiquetada                      -> queda en el centro
    Q_INVOKABLE bool invokeAction(int row, const QString &actionKey);

    // Invoca la accion implicita ("default") que trae la notificacion `row`.
    // El clic sobre el toast usa este camino: abre el centro y, si la
    // notificacion declaro una accion implicita, tambien la dispara.
    Q_INVOKABLE bool invokeDefaultAction(int row);

    // Notificacion emitida por el propio shell (uso interno, p. ej. al arrancar
    // la sesion). Pasa por el mismo camino que una externa.
    Q_INVOKABLE uint post(const QString &appName, const QString &summary, const QString &body,
                          int urgency = 1, int expireTimeout = 6000);

public slots:
    // --- interfaz org.freedesktop.Notifications -----------------------------
    uint Notify(const QString &appName, uint replacesId, const QString &appIcon,
                const QString &summary, const QString &body, const QStringList &actions,
                const QVariantMap &hints, int expireTimeout);
    void CloseNotification(uint id);
    QStringList GetCapabilities() const;
    QString GetServerInformation(QString &name, QString &vendor, QString &version,
                                 QString &specVersion) const;

signals:
    void NotificationClosed(uint id, uint reason);
    void ActionInvoked(uint id, const QString &actionKey);

    void availableChanged();
    void countChanged();
    void toastChanged();

private:
    struct Item {
        uint id = 0;
        QString appName;
        QString summary;
        QString body;
        int urgency = 1;
        qint64 timestamp = 0;
        QVariantList actions;
        bool hasDefaultAction = false;
        // Vida de la notificacion en el modelo. 0 = no expira sola.
        int timeoutMs = 0;
        bool resident = false;
        // Temporizador propio por notificacion. Uno compartido reprogramaba al
        // ultimo que llegaba y dejaba viva para siempre a la anterior.
        QTimer *expiry = nullptr;
    };

    int rowForId(uint id) const;
    void removeRow(int row, uint reason);
    void setError(const QString &message);
    void showToast(const Item &item);
    void armExpiry(Item &item);
    void expireNotification(uint id);
    void clearToast();
    // Publican NotificationClosed / ActionInvoked en el bus. Se emiten a mano
    // porque el objeto se registra sin ExportAllSignals: relaying las senales
    // de QAbstractItemModel hacia QtDBus falla en cada cambio de fila.
    void broadcastClosed(uint id, uint reason);
    void broadcastActionInvoked(uint id, const QString &actionKey);

    QList<Item> m_items;
    uint m_nextId = 1;
    bool m_available = false;
    QString m_status = QStringLiteral("sin registrar");
    QString m_lastError;

    bool m_toastVisible = false;
    int m_toastId = 0;
    QString m_toastAppName;
    QString m_toastSummary;
    QString m_toastBody;
    QVariantList m_toastActions;
    int m_toastTimeout = 0;
};
