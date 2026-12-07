// ORION OS — implementacion del servidor de notificaciones (D-Bus).

#include "notifications.h"

#include <QDBusConnection>
#include <QDBusError>
#include <QDBusMessage>
#include <QDateTime>
#include <QTimer>

namespace {
constexpr const char *kService = "org.freedesktop.Notifications";
constexpr const char *kPath = "/org/freedesktop/Notifications";

// Vida por defecto de una notificacion cuando la app pide expireTimeout = -1
// ("lo decide el servidor"). No es la vida del toast: el toast es el aviso en
// pantalla y se retira antes; la notificacion sigue en el centro hasta que el
// usuario la descarte o venza este plazo.
constexpr int kLifetimeNormalMs = 6000;
constexpr int kLifetimeCriticalMs = 12000;
// expireTimeout = 0 significa "no expira sola" (spec). El toast igual se retira:
// un aviso permanente tapa el escritorio de forma indefinida, y la notificacion
// ya esta guardada en el centro.
constexpr int kToastPersistentMs = 20000;
// Tope para el expireTimeout que pide la app: mas de 15 s de aviso en pantalla
// es ruido sobre el trabajo. La notificacion sigue en el centro hasta su vida.
constexpr int kToastMaxMs = 15000;
} // namespace

NotificationServer::NotificationServer(QObject *parent)
    : QAbstractListModel(parent)
{
}

NotificationServer::~NotificationServer() = default;

void NotificationServer::listen()
{
    QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) {
        m_available = false;
        m_status = QStringLiteral("sin bus de sesion");
        m_lastError = QStringLiteral("QDBusConnection::sessionBus no esta conectado");
        emit availableChanged();
        return;
    }

    // Sin registro del servicio no hay notificaciones de terceros: se informa.
    if (!bus.registerService(QString::fromLatin1(kService))) {
        m_lastError = bus.lastError().message().isEmpty()
            ? QStringLiteral("otro proceso ya es duenio de %1").arg(QString::fromLatin1(kService))
            : bus.lastError().message();
        m_available = false;
        m_status = QStringLiteral("servicio no registrado");
        emit availableChanged();
        return;
    }

    const bool exported = bus.registerObject(QString::fromLatin1(kPath), this,
                                             QDBusConnection::ExportAllSlots
                                                 | QDBusConnection::ExportAllProperties);
    if (!exported) {
        m_lastError = bus.lastError().message();
        m_available = false;
        m_status = QStringLiteral("objeto no exportado");
        emit availableChanged();
        return;
    }

    m_available = true;
    m_status = QStringLiteral("%1 registrado en el bus de sesion").arg(QString::fromLatin1(kService));
    m_lastError.clear();
    emit availableChanged();
    // NO se conecta ActionInvoked a si mismo: esa senal es del servidor hacia la
    // aplicacion que abrio la notificacion. Consumirla aca la cerraba justo
    // antes de entregarle el clic a quien la emitio.
}

int NotificationServer::rowCount(const QModelIndex &parent) const
{
    if (parent.isValid())
        return 0;
    return static_cast<int>(m_items.size());
}

QVariant NotificationServer::data(const QModelIndex &index, int role) const
{
    if (!index.isValid() || index.row() < 0 || index.row() >= m_items.size())
        return QVariant();
    const Item &item = m_items.at(index.row());
    switch (role) {
    case IdRole:
        return item.id;
    case AppNameRole:
        return item.appName;
    case SummaryRole:
        return item.summary;
    case BodyRole:
        return item.body;
    case UrgencyRole:
        return item.urgency;
    case TimestampRole:
        return item.timestamp;
    case ActionsRole:
        return item.actions;
    case HasActionsRole:
        return !item.actions.isEmpty();
    case DefaultActionRole:
        return item.hasDefaultAction;
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> NotificationServer::roleNames() const
{
    return {
        {IdRole, "notificationId"}, {AppNameRole, "appName"}, {SummaryRole, "summary"},
        {BodyRole, "body"},         {UrgencyRole, "urgency"}, {TimestampRole, "timestamp"},
        {ActionsRole, "actions"},   {HasActionsRole, "hasActions"},
        {DefaultActionRole, "hasDefaultAction"},
    };
}

void NotificationServer::setError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit availableChanged();
}

QVariantList NotificationServer::parseActions(const QStringList &actions)
{
    // La spec entrega la lista plana: clave, etiqueta, clave, etiqueta…
    // "default" es la accion implicita del clic en el cuerpo (suele venir con
    // etiqueta vacia y NO debe dibujarse como boton); el resto son botones.
    QVariantList parsed;
    for (int i = 0; i + 1 < actions.size(); i += 2) {
        const QString key = actions.at(i);
        const QString label = actions.at(i + 1);
        if (key.isEmpty())
            continue;
        const bool isDefault = key == QStringLiteral("default");
        if (!isDefault && label.trimmed().isEmpty())
            continue; // sin etiqueta no hay boton posible
        QVariantMap action;
        action.insert(QStringLiteral("key"), key);
        action.insert(QStringLiteral("label"), label);
        action.insert(QStringLiteral("isDefault"), isDefault);
        parsed.append(action);
    }
    return parsed;
}

int NotificationServer::resolveTimeout(int expireTimeout, int urgency)
{
    if (expireTimeout > 0)
        return qMin(expireTimeout, kToastMaxMs);
    if (expireTimeout == 0)
        return kToastPersistentMs;
    return urgency >= 2 ? kLifetimeCriticalMs : kLifetimeNormalMs;
}

int NotificationServer::rowForId(uint id) const
{
    for (int row = 0; row < m_items.size(); ++row) {
        if (m_items.at(row).id == id)
            return row;
    }
    return -1;
}

int NotificationServer::indexForId(uint id) const
{
    return rowForId(id);
}

uint NotificationServer::Notify(const QString &appName, uint replacesId, const QString &appIcon,
                                const QString &summary, const QString &body,
                                const QStringList &actions, const QVariantMap &hints,
                                int expireTimeout)
{
    Q_UNUSED(appIcon)
    if (!m_available) {
        setError(QStringLiteral("Notify() llamado sin servicio registrado"));
        return 0;
    }

    // Urgencia segun la spec: 0 baja, 1 normal, 2 critica (hint "urgency").
    int urgency = 1;
    if (hints.contains(QStringLiteral("urgency")))
        urgency = qBound(0, hints.value(QStringLiteral("urgency")).toInt(), 2);

    // "resident" cambia el cierre al invocar la accion "default": la
    // notificacion NO se cierra (spec 1.2, Actions).
    bool resident = false;
    if (hints.contains(QStringLiteral("resident"))) {
        const QVariant value = hints.value(QStringLiteral("resident"));
        resident = value.canConvert<bool>() && value.toBool();
    }

    const QVariantList parsed = parseActions(actions);
    bool hasDefault = false;
    for (const QVariant &raw : parsed) {
        if (raw.toMap().value(QStringLiteral("isDefault")).toBool()) {
            hasDefault = true;
            break;
        }
    }
    // expireTimeout -1 = lo decide el servidor; 0 = no expira sola.
    const int lifetime = expireTimeout == 0
        ? 0
        : (expireTimeout > 0 ? expireTimeout : resolveTimeout(-1, urgency));

    const int existing = replacesId != 0 ? rowForId(replacesId) : -1;
    uint id = replacesId;
    if (existing >= 0) {
        // replacesId: la misma notificacion se actualiza en el lugar. El timer
        // viejo se destruye y se arma uno nuevo con la vida nueva.
        Item &item = m_items[existing];
        item.appName = appName.isEmpty() ? item.appName : appName;
        item.summary = summary;
        item.body = body;
        item.urgency = urgency;
        item.timestamp = QDateTime::currentMSecsSinceEpoch();
        item.actions = parsed;
        item.hasDefaultAction = hasDefault;
        item.timeoutMs = lifetime;
        item.resident = resident;
        emit dataChanged(index(existing), index(existing));
        pushToast(item);
        armExpiry(item);
        return id;
    }

    id = m_nextId++;
    Item item;
    item.id = id;
    item.appName = appName;
    item.summary = summary;
    item.body = body;
    item.urgency = urgency;
    item.timestamp = QDateTime::currentMSecsSinceEpoch();
    item.actions = parsed;
    item.hasDefaultAction = hasDefault;
    item.timeoutMs = lifetime;
    item.resident = resident;
    beginInsertRows(QModelIndex(), static_cast<int>(m_items.size()),
                    static_cast<int>(m_items.size()));
    m_items.append(item);
    endInsertRows();
    emit countChanged();
    pushToast(m_items.last());
    armExpiry(m_items.last());
    return id;
}

void NotificationServer::armExpiry(Item &item)
{
    if (item.expiry) {
        item.expiry->stop();
        item.expiry->deleteLater();
        item.expiry = nullptr;
    }
    if (item.timeoutMs <= 0)
        return; // la app pidio que no expire sola
    const uint id = item.id;
    item.expiry = new QTimer(this);
    item.expiry->setSingleShot(true);
    connect(item.expiry, &QTimer::timeout, this, [this, id]() { expireNotification(id); });
    item.expiry->start(item.timeoutMs);
}

// Publicacion manual de las senales de la spec (ver notifications.h).
void NotificationServer::broadcastClosed(uint id, uint reason)
{
    emit NotificationClosed(id, reason);
    QDBusMessage message = QDBusMessage::createSignal(QString::fromLatin1(kPath),
                                                      QString::fromLatin1(kService),
                                                      QStringLiteral("NotificationClosed"));
    message << id << reason;
    QDBusConnection::sessionBus().send(message);
}

void NotificationServer::broadcastActionInvoked(uint id, const QString &actionKey)
{
    emit ActionInvoked(id, actionKey);
    QDBusMessage message = QDBusMessage::createSignal(QString::fromLatin1(kPath),
                                                      QString::fromLatin1(kService),
                                                      QStringLiteral("ActionInvoked"));
    message << id << actionKey;
    QDBusConnection::sessionBus().send(message);
}

void NotificationServer::expireNotification(uint id)
{
    const int row = rowForId(id);
    if (row < 0)
        return; // ya no existe: descartada antes de vencer
    removeRow(row, Expired); // 1 = expirada
    broadcastClosed(id, Expired);
}

QVariantList NotificationServer::toasts() const
{
    // Del mas nuevo al mas viejo: es el orden en que se lee un popup apilado y el
    // que espera NotificationToast.qml (indice 0 = el de arriba).
    QVariantList list;
    for (int i = m_toasts.size() - 1; i >= 0; --i) {
        const Toast &toast = m_toasts.at(i);
        QVariantMap entry;
        entry.insert(QStringLiteral("id"), static_cast<int>(toast.id));
        entry.insert(QStringLiteral("appName"), toast.appName);
        entry.insert(QStringLiteral("summary"), toast.summary);
        entry.insert(QStringLiteral("body"), toast.body);
        entry.insert(QStringLiteral("actions"), toast.actions);
        entry.insert(QStringLiteral("hasActions"), !toast.actions.isEmpty());
        entry.insert(QStringLiteral("timeoutMs"), toast.timeoutMs);
        list.append(entry);
    }
    return list;
}

void NotificationServer::pushToast(const Item &item)
{
    // Aviso sin texto no se dibuja. Importante: NO se agrega una entrada vacia a
    // la pila (antes se ponia toastVisible=false, que es lo mismo pero con un
    // solo toast; con pila, una entrada vacia taparia el turno de otro aviso).
    if (item.summary.isEmpty() && item.body.isEmpty())
        return;

    Toast toast;
    toast.id = item.id;
    toast.appName = item.appName;
    toast.summary = item.summary;
    toast.body = item.body;
    toast.actions = item.actions;
    toast.timeoutMs = resolveTimeout(item.timeoutMs == 0 ? 0 : item.timeoutMs, item.urgency);

    // Un replacesId (o un refresco) no duplica: reemplaza el aviso de ese id.
    for (int i = 0; i < m_toasts.size(); ++i) {
        if (m_toasts.at(i).id == toast.id) {
            m_toasts[i] = toast;
            emit toastsChanged();
            return;
        }
    }

    m_toasts.append(toast);
    // Cap visible: se descartan los avisos mas viejos, NO la notificacion. Los
    // que no entran en pantalla no se encolan: cuando su fila venza, moririan
    // sin haberse mostrado nunca.
    while (m_toasts.size() > kMaxVisibleToasts)
        m_toasts.removeFirst();
    emit toastsChanged();
}

bool NotificationServer::dropToast(uint id)
{
    for (int i = 0; i < m_toasts.size(); ++i) {
        if (m_toasts.at(i).id == id) {
            m_toasts.removeAt(i);
            emit toastsChanged();
            return true;
        }
    }
    return false;
}

void NotificationServer::clearToasts()
{
    if (m_toasts.isEmpty())
        return;
    m_toasts.clear();
    emit toastsChanged();
}

bool NotificationServer::hideToast(int id)
{
    // id 0 (sin argumento) = el aviso de arriba, el ultimo que llego.
    if (id == 0) {
        if (m_toasts.isEmpty())
            return false;
        m_toasts.removeLast();
        emit toastsChanged();
        return true;
    }
    return dropToast(static_cast<uint>(id));
}

bool NotificationServer::invokeDefaultAction(int row)
{
    if (row < 0 || row >= m_items.size())
        return false;
    if (m_items.at(row).hasDefaultAction)
        return invokeAction(row, QStringLiteral("default"));
    // Sin accion implicita el clic en el toast solo abre el centro: no se emite
    // ActionInvoked con una clave que la aplicacion no declaro.
    dropToast(m_items.at(row).id);
    return false;
}

bool NotificationServer::invokeAction(int row, const QString &actionKey)
{
    if (row < 0 || row >= m_items.size())
        return false;
    const Item &item = m_items.at(row);
    bool found = false;
    for (const QVariant &raw : item.actions) {
        if (raw.toMap().value(QStringLiteral("key")).toString() == actionKey) {
            found = true;
            break;
        }
    }
    if (!found)
        return false;

    const uint id = item.id;
    const bool isDefault = actionKey == QStringLiteral("default");
    const bool resident = item.resident;

    dropToast(id);

    broadcastActionInvoked(id, actionKey);

    if (isDefault && !resident) {
        // La accion implicita consume la notificacion salvo "resident".
        const int current = rowForId(id);
        if (current >= 0) {
            removeRow(current, DismissedByUser);
            broadcastClosed(id, DismissedByUser);
        }
    }
    return true;
}

void NotificationServer::CloseNotification(uint id)
{
    const int row = rowForId(id);
    if (row < 0)
        return;
    removeRow(row, ClosedByCall); // 3 = cerrada por llamada CloseNotification
    broadcastClosed(id, ClosedByCall);
}

QStringList NotificationServer::GetCapabilities() const
{
    // Solo lo que el shell implementa de verdad: cuerpo con formato simple,
    // persistencia y acciones (con botones en el centro y accion implicita en el
    // cuerpo). Ni imagenes ni sonido todavia.
    return {QStringLiteral("body"), QStringLiteral("persistence"),
            QStringLiteral("body-markup"), QStringLiteral("actions")};
}

QString NotificationServer::GetServerInformation(QString &name, QString &vendor,
                                                 QString &version, QString &specVersion) const
{
    name = QStringLiteral("ORION Shell");
    vendor = QStringLiteral("ORION OS");
    version = QStringLiteral("0.1.0");
    specVersion = QStringLiteral("1.2");
    return name;
}

uint NotificationServer::post(const QString &appName, const QString &summary, const QString &body,
                              int urgency, int expireTimeout)
{
    return Notify(appName, 0, QString(), summary, body, QStringList(),
                  {{QStringLiteral("urgency"), urgency}}, expireTimeout);
}

void NotificationServer::removeRow(int row, uint reason)
{
    Q_UNUSED(reason)
    if (row < 0 || row >= m_items.size())
        return;
    const uint id = m_items.at(row).id;
    // El timer por notificacion muere con la fila: sin esto, el singleShot de
    // una notificacion descartada podria expirar un id ya reutilizado.
    Item &item = m_items[row];
    if (item.expiry) {
        item.expiry->stop();
        item.expiry->deleteLater();
        item.expiry = nullptr;
    }
    beginRemoveRows(QModelIndex(), row, row);
    m_items.removeAt(row);
    endRemoveRows();
    emit countChanged();
    // La fila murio: su aviso tambien. Los demas toasts de la pila no se tocan
    // (cada uno tiene su propio id y su propia vida en el modelo).
    dropToast(id);
}

bool NotificationServer::dismiss(int row)
{
    if (row < 0 || row >= m_items.size())
        return false;
    const uint id = m_items.at(row).id;
    const int current = rowForId(id);
    if (current >= 0) {
        removeRow(current, DismissedByUser);
        broadcastClosed(id, DismissedByUser);
    }
    return true;
}

void NotificationServer::dismissAll()
{
    while (!m_items.isEmpty()) {
        const uint id = m_items.first().id;
        removeRow(0, DismissedByUser);
        broadcastClosed(id, DismissedByUser);
    }
}
