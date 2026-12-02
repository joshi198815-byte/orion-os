// ORION OS — lanzador de aplicaciones del shell.
//
// Modelo de solo lectura construido a partir de los archivos .desktop del
// sistema. El shell NO ejecuta comandos arbitrarios: solo puede lanzar el Exec
// de una entrada que el propio modelo haya cargado (allowlist por construccion).

#pragma once

#include <QAbstractListModel>
#include <QHash>
#include <QList>
#include <QString>
#include <QStringList>

class AppLauncher : public QAbstractListModel
{
    Q_OBJECT
    Q_PROPERTY(QStringList searchPath READ searchPath CONSTANT)
    Q_PROPERTY(bool scanning READ scanning NOTIFY scanningChanged)
    // Favoritos fijados al dock. Lista ordenada de mapas
    // {index, id, name, icon, exec}; vacia si nada de lo fijado esta instalado.
    Q_PROPERTY(QVariantList dockEntries READ dockEntries NOTIFY dockEntriesChanged)

public:
    enum Roles {
        NameRole = Qt::UserRole + 1,
        CommentRole,
        IconRole,
        ExecRole,
        IdRole,
    };
    Q_ENUM(Roles)

    explicit AppLauncher(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    QStringList searchPath() const { return m_searchPath; }
    bool scanning() const { return m_scanning; }

    Q_INVOKABLE void refresh();
    Q_INVOKABLE QStringList filter(const QString &query) const;
    // Lista de mapas {index, name, comment, icon, exec} para el launcher QML.
    Q_INVOKABLE QVariantList searchEntries(const QString &query, int limit = 40) const;
    Q_INVOKABLE bool launch(int row);
    Q_INVOKABLE bool launchExec(const QString &exec);

    // Dock: favoritos fijados. Solo se pueden fijar entradas ya cargadas del
    // sistema (allowlist por construccion, igual que launchExec).
    QVariantList dockEntries() const;
    Q_INVOKABLE bool pinToDock(const QString &id);
    Q_INVOKABLE bool unpinFromDock(const QString &id);
    Q_INVOKABLE bool isPinned(const QString &id) const;

signals:
    void scanningChanged();
    void dockEntriesChanged();
    void launchFailed(const QString &exec, const QString &reason);

private:
    struct Entry {
        QString id;
        QString name;
        QString comment;
        QString icon;
        QString exec;
    };

    void setScanning(bool value);
    void scanDirectory(const QString &path);
    void loadPinned();
    bool savePinned() const;
    static QString dockConfigPath();
    int rowForId(const QString &id) const;
    static Entry parseDesktopFile(const QString &path);
    static QString sanitizeExec(const QString &exec);

    QStringList m_searchPath;
    QStringList m_pinned; // ids de .desktop fijados, en orden
    QList<Entry> m_entries;
    QHash<QString, QString> m_allowedExecs;
    bool m_scanning = false;
};
