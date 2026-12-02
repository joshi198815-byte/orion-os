#include "applauncher.h"

#include <QDir>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QSaveFile>
#include <QStandardPaths>
#include <QTextStream>

namespace {
constexpr int kMaxEntries = 512;
constexpr int kMaxExecLength = 512;
constexpr int kMaxPinned = 12;
constexpr int kMaxIdLength = 128;
} // namespace

AppLauncher::AppLauncher(QObject *parent)
    : QAbstractListModel(parent)
{
    QStringList dirs = QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
    if (dirs.isEmpty())
        dirs << QStringLiteral("/usr/share/applications");

    for (const QString &dir : dirs) {
        const QString clean = QDir::cleanPath(dir);
        if (!m_searchPath.contains(clean))
            m_searchPath << clean;
    }
    refresh();
    loadPinned();
}

int AppLauncher::rowCount(const QModelIndex &parent) const
{
    if (parent.isValid())
        return 0;
    return int(m_entries.size());
}

QVariant AppLauncher::data(const QModelIndex &index, int role) const
{
    if (!index.isValid() || index.row() < 0 || index.row() >= m_entries.size())
        return {};

    const Entry &entry = m_entries.at(index.row());
    switch (role) {
    case NameRole:
        return entry.name;
    case CommentRole:
        return entry.comment;
    case IconRole:
        return entry.icon;
    case ExecRole:
        return entry.exec;
    case IdRole:
        return entry.id;
    default:
        return {};
    }
}

QHash<int, QByteArray> AppLauncher::roleNames() const
{
    return {
        {NameRole, "name"},
        {CommentRole, "comment"},
        {IconRole, "icon"},
        {ExecRole, "exec"},
        {IdRole, "id"},
    };
}

void AppLauncher::setScanning(bool value)
{
    if (m_scanning == value)
        return;
    m_scanning = value;
    emit scanningChanged();
}

void AppLauncher::refresh()
{
    setScanning(true);
    beginResetModel();
    m_entries.clear();
    m_allowedExecs.clear();

    for (const QString &dir : m_searchPath)
        scanDirectory(dir);

    endResetModel();
    setScanning(false);
    // Los favoritos se resuelven contra las entradas cargadas: si cambia el
    // conjunto de .desktop instalados, el dock tambien cambia.
    emit dockEntriesChanged();
}

void AppLauncher::scanDirectory(const QString &path)
{
    QDir dir(path);
    if (!dir.exists())
        return;

    const QStringList filters{QStringLiteral("*.desktop")};
    const QFileInfoList files = dir.entryInfoList(filters, QDir::Files | QDir::Readable);
    for (const QFileInfo &info : files) {
        if (m_entries.size() >= kMaxEntries)
            return;
        const Entry entry = parseDesktopFile(info.absoluteFilePath());
        if (entry.exec.isEmpty() || entry.name.isEmpty())
            continue;
        if (m_allowedExecs.contains(entry.exec)) // deduplicado por Exec
            continue;
        m_allowedExecs.insert(entry.exec, entry.name);
        m_entries.append(entry);
    }
}

// Parser minimo del formato Desktop Entry (grupo [Desktop Entry]).
AppLauncher::Entry AppLauncher::parseDesktopFile(const QString &path)
{
    Entry entry;
    entry.id = QFileInfo(path).completeBaseName();

    QFile file(path);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text))
        return {};

    QTextStream stream(&file);
    bool inDesktopEntry = false;
    bool hidden = false;
    QString type;

    while (!stream.atEnd()) {
        const QString line = stream.readLine().trimmed();
        if (line.isEmpty() || line.startsWith(QLatin1Char('#')))
            continue;
        if (line.startsWith(QLatin1Char('['))) {
            inDesktopEntry = (line == QStringLiteral("[Desktop Entry]"));
            continue;
        }
        if (!inDesktopEntry)
            continue;

        const int sep = line.indexOf(QLatin1Char('='));
        if (sep <= 0)
            continue;

        const QString key = line.left(sep).trimmed();
        const QString value = line.mid(sep + 1).trimmed();

        if (key == QStringLiteral("Name"))
            entry.name = value;
        else if (key == QStringLiteral("Comment"))
            entry.comment = value;
        else if (key == QStringLiteral("Icon"))
            entry.icon = value;
        else if (key == QStringLiteral("Exec"))
            entry.exec = sanitizeExec(value);
        else if (key == QStringLiteral("Type"))
            type = value;
        else if (key == QStringLiteral("NoDisplay") || key == QStringLiteral("Hidden"))
            hidden = hidden || value.compare(QLatin1String("true"), Qt::CaseInsensitive) == 0;
    }

    if (hidden || (type != QStringLiteral("Application") && !type.isEmpty()))
        entry.exec.clear();

    return entry;
}

// Quita los marcadores %f/%u/%F/%U/%i/%c/%k de la especificacion Desktop Entry.
QString AppLauncher::sanitizeExec(const QString &exec)
{
    QString cleaned;
    cleaned.reserve(exec.size());
    for (int i = 0; i < exec.size(); ++i) {
        const QChar ch = exec.at(i);
        if (ch == QLatin1Char('%') && i + 1 < exec.size()) {
            const QChar code = exec.at(i + 1);
            if (QStringLiteral("fFuUdDnNickvm").contains(code)) {
                ++i;
                continue;
            }
        }
        cleaned.append(ch);
    }
    cleaned = cleaned.simplified();
    if (cleaned.size() > kMaxExecLength)
        return {};
    return cleaned;
}

QStringList AppLauncher::filter(const QString &query) const
{
    const QString needle = query.trimmed();
    QStringList result;
    for (int row = 0; row < m_entries.size(); ++row) {
        const Entry &entry = m_entries.at(row);
        if (needle.isEmpty() || entry.name.contains(needle, Qt::CaseInsensitive)
            || entry.comment.contains(needle, Qt::CaseInsensitive)
            || entry.id.contains(needle, Qt::CaseInsensitive)) {
            result << entry.name;
        }
    }
    return result;
}

QVariantList AppLauncher::searchEntries(const QString &query, int limit) const
{
    const QString needle = query.trimmed();
    QVariantList result;
    for (int row = 0; row < m_entries.size() && result.size() < limit; ++row) {
        const Entry &entry = m_entries.at(row);
        const bool matches = needle.isEmpty() || entry.name.contains(needle, Qt::CaseInsensitive)
            || entry.comment.contains(needle, Qt::CaseInsensitive)
            || entry.id.contains(needle, Qt::CaseInsensitive);
        if (!matches)
            continue;
        result.append(QVariantMap{
            {QStringLiteral("index"), row},
            {QStringLiteral("id"), entry.id},
            {QStringLiteral("name"), entry.name},
            {QStringLiteral("comment"), entry.comment},
            {QStringLiteral("icon"), entry.icon},
        });
    }
    return result;
}

// --- Dock: favoritos fijados ------------------------------------------------

QString AppLauncher::dockConfigPath()
{
    const QString dir = QStandardPaths::writableLocation(QStandardPaths::AppConfigLocation);
    if (dir.isEmpty())
        return {};
    QDir().mkpath(dir);
    return dir + QStringLiteral("/dock.json");
}

int AppLauncher::rowForId(const QString &id) const
{
    if (id.isEmpty() || id.size() > kMaxIdLength)
        return -1;
    for (int row = 0; row < m_entries.size(); ++row) {
        if (m_entries.at(row).id.compare(id, Qt::CaseInsensitive) == 0)
            return row;
    }
    return -1;
}

void AppLauncher::loadPinned()
{
    m_pinned.clear();

    const QString path = dockConfigPath();
    QFile file(path);
    if (path.isEmpty() || !file.open(QIODevice::ReadOnly)) {
        // Sin configuracion: se fija un conjunto de referencia que exista en el
        // sistema. Nunca se vuelca el catalogo entero al dock.
        const QStringList candidates{
            QStringLiteral("org.kde.konsole"), QStringLiteral("konsole"),
            QStringLiteral("org.gnome.Terminal"), QStringLiteral("xterm"),
            QStringLiteral("org.kde.dolphin"), QStringLiteral("dolphin"),
            QStringLiteral("org.gnome.Nautilus"), QStringLiteral("systemsettings"),
            QStringLiteral("org.kde.systemsettings"), QStringLiteral("kate"),
            QStringLiteral("org.gnome.TextEditor"), QStringLiteral("firefox"),
        };
        for (const QString &candidate : candidates) {
            if (m_pinned.size() >= kMaxPinned)
                break;
            if (rowForId(candidate) >= 0)
                m_pinned << candidate;
        }
        return;
    }

    const QJsonObject root = QJsonDocument::fromJson(file.readAll()).object();
    const QJsonArray pinned = root.value(QStringLiteral("pinned")).toArray();
    for (const QJsonValue &value : pinned) {
        const QString id = value.toString().trimmed();
        if (id.isEmpty() || id.size() > kMaxIdLength || m_pinned.size() >= kMaxPinned)
            continue;
        if (!m_pinned.contains(id, Qt::CaseInsensitive))
            m_pinned << id;
    }
}

bool AppLauncher::savePinned() const
{
    const QString path = dockConfigPath();
    if (path.isEmpty())
        return false;

    QJsonArray pinned;
    for (const QString &id : m_pinned)
        pinned.append(id);
    const QJsonObject root{{QStringLiteral("version"), 1},
                           {QStringLiteral("pinned"), pinned}};

    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly))
        return false;
    file.write(QJsonDocument(root).toJson(QJsonDocument::Indented));
    return file.commit();
}

QVariantList AppLauncher::dockEntries() const
{
    QVariantList result;
    for (const QString &id : m_pinned) {
        const int row = rowForId(id);
        if (row < 0)
            continue; // fijado pero ya no instalado: no se inventa el item
        const Entry &entry = m_entries.at(row);
        result.append(QVariantMap{
            {QStringLiteral("index"), row},
            {QStringLiteral("id"), entry.id},
            {QStringLiteral("name"), entry.name},
            {QStringLiteral("icon"), entry.icon},
            {QStringLiteral("exec"), entry.exec},
        });
    }
    return result;
}

bool AppLauncher::pinToDock(const QString &id)
{
    if (rowForId(id) < 0)
        return false; // solo entradas reales del sistema
    if (m_pinned.contains(id, Qt::CaseInsensitive) || m_pinned.size() >= kMaxPinned)
        return false;
    m_pinned << m_entries.at(rowForId(id)).id;
    savePinned();
    emit dockEntriesChanged();
    return true;
}

bool AppLauncher::unpinFromDock(const QString &id)
{
    for (int i = 0; i < m_pinned.size(); ++i) {
        if (m_pinned.at(i).compare(id, Qt::CaseInsensitive) == 0) {
            m_pinned.removeAt(i);
            savePinned();
            emit dockEntriesChanged();
            return true;
        }
    }
    return false;
}

bool AppLauncher::isPinned(const QString &id) const
{
    return m_pinned.contains(id, Qt::CaseInsensitive);
}

bool AppLauncher::launch(int row)
{
    if (row < 0 || row >= m_entries.size()) {
        emit launchFailed(QString(), QStringLiteral("entrada inexistente"));
        return false;
    }
    return launchExec(m_entries.at(row).exec);
}

bool AppLauncher::launchExec(const QString &exec)
{
    if (exec.isEmpty()) {
        emit launchFailed(exec, QStringLiteral("Exec vacio"));
        return false;
    }
    // Solo se permiten Execs que el modelo haya cargado de un .desktop real.
    if (!m_allowedExecs.contains(exec)) {
        emit launchFailed(exec, QStringLiteral("Exec no autorizado por el modelo"));
        return false;
    }

    QStringList args = QProcess::splitCommand(exec);
    if (args.isEmpty()) {
        emit launchFailed(exec, QStringLiteral("Exec no parseable"));
        return false;
    }

    const QString program = args.takeFirst();
    QProcess process;
    process.setProgram(program);
    process.setArguments(args);
    process.setWorkingDirectory(QDir::homePath());
    if (!process.startDetached()) {
        emit launchFailed(exec, QStringLiteral("no se pudo iniciar el proceso"));
        return false;
    }
    return true;
}
