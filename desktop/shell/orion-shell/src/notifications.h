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
// datos ni un temporizador propio, solo muestra las notificaciones que ya estan
// en el modelo.

#pragma once

#include <QAbstractListModel>
#include <QDBusContext>
#include <QList>
#include <QString>
#include <QStringList>
#include <QVariantList>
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

    // Pila de popups transitorios (toasts). Se muestran hasta
    // `kMaxVisibleToasts` a la vez, ordenados del mas nuevo al mas viejo (el
    // primero de la lista es el que se dibuja arriba). El toast NO es una cola
    // aparte: cada entrada apunta a una notificacion que esta en el modelo, asi
    // el contador del centro y el popup no pueden discrepar.
    Q_PROPERTY(QVariantList toasts READ toasts NOTIFY toastsChanged)
    Q_PROPERTY(int toastCount READ toastCount NOTIFY toastsChanged)

    // Compatibilidad con el toast unico anterior: estas propiedades describen
    // al toast de arriba (el ultimo que llego).
    Q_PROPERTY(bool toastVisible READ toastVisible NOTIFY toastsChanged)
    Q_PROPERTY(int toastId READ toastId NOTIFY toastsChanged)
    Q_PROPERTY(QString toastAppName READ toastAppName NOTIFY toastsChanged)
    Q_PROPERTY(QString toastSummary READ toastSummary NOTIFY toastsChanged)
    Q_PROPERTY(QString toastBody READ toastBody NOTIFY toastsChanged)
    Q_PROPERTY(QVariantList toastActions READ toastActions NOTIFY toastsChanged)
    Q_PROPERTY(int toastTimeout READ toastTimeout NOTIFY toastsChanged)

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

    // Cuantos avisos caben en pantalla. Tres es lo que el sistema de diseno
    // admite sin tapar el dock ni el borde inferior del escritorio (medido:
    // cada aviso ronda los 90 px a escala 1.0). El cuarto y siguientes NO
    // esperan turno: se omite solo el aviso, la notificacion ya esta en el
    // centro y conserva su propia vida, asi que un aviso en espera podria
    // aparecer cuando la notificacion ya expiro.
    static constexpr int kMaxVisibleToasts = 3;

    explicit NotificationServer(QObject *parent = nullptr);
    ~NotificationServer() override;

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    bool available() const { return m_available; }
    int count() const { return static_cast<int>(m_items.size()); }
    QString status() const { return m_status; }
    QString lastError() const { return m_lastError; }

    // Pila de toasts, del mas nuevo al mas viejo. Cada elemento:
    // {id, appName, summary, body, actions, hasActions, timeoutMs}.
    QVariantList toasts() const;
    int toastCount() const { return m_toasts.size(); }

    bool toastVisible() const { return !m_toasts.isEmpty(); }
    int toastId() const { return m_toasts.isEmpty() ? 0 : static_cast<int>(m_toasts.last().id); }
    QString toastAppName() const { return m_toasts.isEmpty() ? QString() : m_toasts.last().appName; }
    QString toastSummary() const { return m_toasts.isEmpty() ? QString() : m_toasts.last().summary; }
    QString toastBody() const { return m_toasts.isEmpty() ? QString() : m_toasts.last().body; }
    QVariantList toastActions() const
    {
        return m_toasts.isEmpty() ? QVariantList() : m_toasts.last().actions;
    }
    int toastTimeout() const { return m_toasts.isEmpty() ? 0 : m_toasts.last().timeoutMs; }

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

    // Cierra el aviso `id` sin tocar su notificacion: solo deja de mostrarlo.
    // Sin argumento (id = 0) retira el toast de arriba. El resto de la pila se
    // reacomoda solo: no hay temporizadores que reprogramar.
    Q_INVOKABLE bool hideToast(int id = 0);

    // Invoca una accion de la notificacion `row`. La clave se valida contra las
    // acciones REALES de esa notificacion: una clave inventada no se emite y
    // devuelve false. Modo de cierre (spec 1.2, Actions):
    //   accion "default" y hint resident=false -> se cierra con razon 2
    //   accion "default" y resident=true       -> la notificacion sigue viva
    //   cualquier otra accion                  -> la notificacion sigue viva
    Q_INVOKABLE bool invokeAction(int row, const QString &actionKey);
    Q_INVOKABLE bool invokeDefaultAction(int row);

    // Inserta una notificacion de prueba en el modelo (sin pasar por D-Bus).
    // Devuelve el id asignado, o 0 si el servicio no esta disponible.
    uint post(const QString &appName, const QString &summary, const QString &body, int urgency,
              int expireTimeout);

public slots:
    // --- org.freedesktop.Notifications -------------------------------------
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
    void toastsChanged();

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

    // Entrada de la pila de toasts. Es una vista sobre la fila del modelo: sin
    // copia de la vida ni temporizador propio, asi el aviso y la razon que viaja
    // por D-Bus no pueden discrepar.
    struct Toast {
        uint id = 0;
        QString appName;
        QString summary;
        QString body;
        QVariantList actions;
        int timeoutMs = 0;
    };

    int rowForId(uint id) const;
    void removeRow(int row, uint reason);
    void setError(const QString &message);
    // Agrega (o refresca) el aviso de `item` como el mas nuevo de la pila y
    // recorta los que sobran. No arma ningun timer: la vida la lleva el modelo.
    void pushToast(const Item &item);
    // Saca el aviso `id` de la pila. La notificacion sigue viva en el centro y
    // los demas avisos no se tocan.
    bool dropToast(uint id);
    // Vacia la pila entera (solo para teardown).
    void clearToasts();
    void armExpiry(Item &item);
    void expireNotification(uint id);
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

    // Del mas viejo (first) al mas nuevo (last).
    QList<Toast> m_toasts;
};
