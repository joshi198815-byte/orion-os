// ORION OS — implementacion del servidor de notificaciones (D-Bus).

#include "notifications.h"

#include <QDBusConnection>
#include <QDBusError>
#include <QDateTime>
#include <QTimer>

namespace {
constexpr const char *kService = "org.freedesktop.Notifications";
constexpr const char *kPath = "/org/freedesktop/Notifications";
} // namespace

NotificationServer::NotificationServer(QObject *parent)
    : QAbstractListModel(parent)
{
}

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
                                                 | QDBusConnection::ExportAllSignals);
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
    QDBusConnection::sessionBus().connect(
        QString(), QString(), QStringLiteral("org.freedesktop.Notifications"),
        QStringLiteral("ActionInvoked"), this, SLOT(CloseNotification(uint)));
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
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> NotificationServer::roleNames() const
{
    return {
        {IdRole, "notificationId"}, {AppNameRole, "appName"}, {SummaryRole, "summary"},
        {BodyRole, "body"},         {UrgencyRole, "urgency"}, {TimestampRole, "timestamp"},
    };
}

void NotificationServer::setError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit availableChanged();
}

int NotificationServer::rowForId(uint id) const
{
    for (int row = 0; row < m_items.size(); ++row) {
        if (m_items.at(row).id == id)
            return row;
    }
    return -1;
}

uint NotificationServer::Notify(const QString &appName, uint replacesId, const QString &appIcon,
                                const QString &summary, const QString &body,
                                const QStringList &actions, const QVariantMap &hints,
                                int expireTimeout)
{
    Q_UNUSED(appIcon)
    Q_UNUSED(actions)
    if (!m_available) {
        setError(QStringLiteral("Notify() llamado sin servicio registrado"));
        return 0;
    }

    // Urgencia segun la spec: 0 baja, 1 normal, 2 critica (hint "urgency").
    int urgency = 1;
    if (hints.contains(QStringLiteral("urgency"))) {
        const QVariant value = hints.value(QStringLiteral("urgency"));
        urgency = qBound(0, value.toInt(), 2);
    }

    const int existing = replacesId != 0 ? rowForId(replacesId) : -1;
    uint id = replacesId;
    if (existing >= 0) {
        Item &item = m_items[existing];
        item.appName = appName.isEmpty() ? item.appName : appName;
        item.summary = summary;
        item.body = body;
        item.urgency = urgency;
        item.timestamp = QDateTime::currentMSecsSinceEpoch();
        emit dataChanged(index(existing), index(existing));
    } else {
        id = m_nextId++;
        Item item;
        item.id = id;
        item.appName = appName;
        item.summary = summary;
        item.body = body;
        item.urgency = urgency;
        item.timestamp = QDateTime::currentMSecsSinceEpoch();
        beginInsertRows(QModelIndex(), static_cast<int>(m_items.size()),
                        static_cast<int>(m_items.size()));
        m_items.append(item);
        endInsertRows();
        emit countChanged();
    }

    if (expireTimeout > 0) {
        const uint timerId = id;
        QTimer::singleShot(expireTimeout, this, [this, timerId]() {
            const int row = rowForId(timerId);
            if (row < 0)
                return;
            removeRow(row, 1); // 1 = expirada
            emit NotificationClosed(timerId, 1);
        });
    }
    return id;
}

void NotificationServer::CloseNotification(uint id)
{
    const int row = rowForId(id);
    if (row < 0)
        return;
    removeRow(row, 3); // 3 = cerrada por llamada CloseNotification
    emit NotificationClosed(id, 3);
}

QStringList NotificationServer::GetCapabilities() const
{
    // Solo lo que el shell implementa de verdad: cuerpo con formato simple y
    // persistencia; ni acciones ni imagenes todavia.
    return {QStringLiteral("body"), QStringLiteral("persistence"),
            QStringLiteral("body-markup")};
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
    beginRemoveRows(QModelIndex(), row, row);
    m_items.removeAt(row);
    endRemoveRows();
    emit countChanged();
}

void NotificationServer::dismiss(int row)
{
    if (row < 0 || row >= m_items.size())
        return;
    const uint id = m_items.at(row).id;
    removeRow(row, 2); // 2 = descartada por el usuario
    emit NotificationClosed(id, 2);
}

void NotificationServer::dismissAll()
{
    while (!m_items.isEmpty()) {
        const uint id = m_items.first().id;
        removeRow(0, 2);
        emit NotificationClosed(id, 2);
    }
}
