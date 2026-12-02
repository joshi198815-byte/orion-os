// ORION OS — servidor de notificaciones del shell.
//
// El shell implementa el servicio D-Bus org.freedesktop.Notifications. No es un
// mockup: si el bus de sesion esta disponible, cualquier aplicacion que llame a
// Notify() obtiene un id real, la notificacion entra al modelo y se dibuja en la
// campana de la barra superior. Si el bus no esta, `available` queda en false y
// el QML lo declara en el tooltip en vez de fingir notificaciones.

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

public:
    enum Roles {
        IdRole = Qt::UserRole + 1,
        AppNameRole,
        SummaryRole,
        BodyRole,
        UrgencyRole,
        TimestampRole,
    };
    Q_ENUM(Roles)

    explicit NotificationServer(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    bool available() const { return m_available; }
    int count() const { return static_cast<int>(m_items.size()); }
    QString status() const { return m_status; }
    QString lastError() const { return m_lastError; }

    // Registra org.freedesktop.Notifications en el bus de sesion.
    Q_INVOKABLE void listen();

    Q_INVOKABLE void dismiss(int row);
    Q_INVOKABLE void dismissAll();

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

private:
    struct Item {
        uint id = 0;
        QString appName;
        QString summary;
        QString body;
        int urgency = 1;
        qint64 timestamp = 0;
    };

    int rowForId(uint id) const;
    void removeRow(int row, uint reason);
    void setError(const QString &message);

    QList<Item> m_items;
    uint m_nextId = 1;
    bool m_available = false;
    QString m_status = QStringLiteral("sin registrar");
    QString m_lastError;
};
