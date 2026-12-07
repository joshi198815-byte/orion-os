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
    // Cantidad de entradas .desktop cargadas. El QML la usa para distinguir
    // "no hay aplicaciones instaladas" de "la busqueda no encontro nada".
    Q_PROPERTY(int count READ count NOTIFY countChanged)
    // Favoritos fijados al dock. Lista ordenada de mapas
    // {index, id, name, icon, exec}; vacia si nada de lo fijado esta instalado.
    Q_PROPERTY(QVariantList dockEntries READ dockEntries NOTIFY dockEntriesChanged)
    // Candidatos de app_id de TODO lo fijado, en una sola lista plana. El dock
    // la usa como `WindowTracker.excludedApps`: una app fijada no se repite en
    // la zona de "abiertas".
    Q_PROPERTY(QStringList pinnedAppIds READ pinnedAppIds NOTIFY dockEntriesChanged)

public:
    enum Roles {
        NameRole = Qt::UserRole + 1,
        CommentRole,
        IconRole,
        ExecRole,
        IdRole,
        CategoryRole,
    };
    Q_ENUM(Roles)

    explicit AppLauncher(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;

    QStringList searchPath() const { return m_searchPath; }
    bool scanning() const { return m_scanning; }
    int count() const { return int(m_entries.size()); }

    Q_INVOKABLE void refresh();
    Q_INVOKABLE QStringList filter(const QString &query) const;
    // Busqueda del menu ORION. Los resultados van ordenados por relevancia
    // (coincidencia exacta > prefijo > contiene > palabra clave > id >
    // comentario y, como ultimo recurso, difuso) y llevan
    // {index, id, name, comment, icon, kind, action, requiresLock, category,
    // categoryLabel, pinned, score}.
    // `kind` es "app" (se lanza por `launch(index)`) o "action" (accion del
    // sistema: `action` trae el verbo lock/logout/reboot/restart-shell/poweroff
    // e `index` vale -1: el shell la ejecuta por SessionManager/LockManager,
    // nunca por un Exec).
    // `category` vacia o "todos" no filtra; el resto filtra por categoria XDG
    // (las acciones del sistema viven en "sistema").
    Q_INVOKABLE QVariantList searchEntries(const QString &query, const QString &category,
                                           int limit = 60) const;
    // Categorias derivadas de la clave Categories= de los .desktop instalados,
    // en el formato {id, label, count}. La primera entrada es siempre "todos".
    Q_INVOKABLE QVariantList categories() const;
    // Favoritos del menu: el mismo almacen persistido que el dock (pinned). No
    // se duplica el concepto: un favorito es una entrada fijada.
    Q_INVOKABLE QVariantList favorites() const;
    Q_INVOKABLE bool togglePin(const QString &id);
    Q_INVOKABLE bool launch(int row);
    Q_INVOKABLE bool launchExec(const QString &exec);

    // Dock: favoritos fijados. Solo se pueden fijar entradas ya cargadas del
    // sistema (allowlist por construccion, igual que launchExec).
    QVariantList dockEntries() const;
    QStringList pinnedAppIds() const;
    Q_INVOKABLE bool pinToDock(const QString &id);
    Q_INVOKABLE bool unpinFromDock(const QString &id);
    Q_INVOKABLE bool isPinned(const QString &id) const;

signals:
    void scanningChanged();
    void countChanged();
    void dockEntriesChanged();
    void launchFailed(const QString &exec, const QString &reason);

private:
    struct Entry {
        QString id;
        QString name;
        QString comment;
        QString icon;
        QString exec;
        QString categories; // valor crudo de Categories=
        QString keywords;   // valor crudo de Keywords=
        QString wmClass;    // valor crudo de StartupWMClass=
    };

    void setScanning(bool value);
    void scanDirectory(const QString &path);
    void loadPinned();
    bool savePinned() const;
    static QString dockConfigPath();
    int rowForId(const QString &id) const;
    static Entry parseDesktopFile(const QString &path);
    static QString sanitizeExec(const QString &exec);
    // Categoria canonica de una entrada segun sus categorias XDG. Devuelve el
    // id estable ("desarrollo", "internet", ...) o "otras".
    static QString canonicalCategory(const Entry &entry);
    static QString categoryLabel(const QString &id);

    QStringList m_searchPath;
    QStringList m_pinned; // ids de .desktop fijados, en orden
    QList<Entry> m_entries;
    QHash<QString, QString> m_allowedExecs;
    bool m_scanning = false;
};
