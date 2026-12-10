#include "windowtracker.h"

#include <QDebug>

namespace {
// Rechazo explicito para backends sin soporte de acciones: el shell muestra el
// motivo en vez de dar por hecha una operacion que nadie ejecuto.
bool unsupportedAction(const QString &action, const QString &id, QString *error)
{
    Q_UNUSED(id)
    if (error)
        *error = QStringLiteral("el backend no soporta %1").arg(action);
    return false;
}
} // namespace

// Implementaciones por defecto del backend: existen para que un backend que no
// implementa la accion (el simulado, o uno futuro) falle de forma explicita y
// el shell muestre el motivo, en vez de devolver exito sin hacer nada.
bool WindowBackend::minimize(const QString &id, QString *error)
{
    return unsupportedAction(QStringLiteral("minimizar"), id, error);
}

bool WindowBackend::close(const QString &id, QString *error)
{
    return unsupportedAction(QStringLiteral("cerrar"), id, error);
}

#include <QJsonValue>

namespace {

constexpr int kMaxTitleChars = 512;

QString cleanTitle(const QString &raw)
{
    QString title = raw.simplified();
    if (title.size() > kMaxTitleChars)
        title.truncate(kMaxTitleChars);
    return title;
}

QString lastSegment(const QString &value)
{
    const int dot = value.lastIndexOf(QLatin1Char('.'));
    return dot >= 0 ? value.mid(dot + 1) : value;
}

} // namespace

QString normalizeAppId(const QString &raw)
{
    QString value = raw.trimmed().toLower();
    if (value.endsWith(QLatin1String(".desktop")))
        value.chop(8);
    return value;
}

bool appIdMatches(const QString &windowAppId, const QStringList &candidates)
{
    const QString window = normalizeAppId(windowAppId);
    if (window.isEmpty())
        return false;
    const QString windowSegment = lastSegment(window);
    for (const QString &candidate : candidates) {
        const QString other = normalizeAppId(candidate);
        if (other.isEmpty())
            continue;
        if (other == window)
            return true;
        if (lastSegment(other) == windowSegment)
            return true;
    }
    return false;
}

WindowInfo WindowInfo::fromJson(const QJsonObject &object, QString *error)
{
    WindowInfo info;
    info.id = object.value(QStringLiteral("id")).toString().trimmed();
    if (info.id.isEmpty()) {
        if (error)
            *error = QStringLiteral("el evento no trae id de ventana");
        return info;
    }
    // El app_id puede venir de desktopFileName (Wayland) o de resourceClass
    // (X11); el script ya elige, pero se acepta cualquiera de los dos nombres.
    info.appId = normalizeAppId(object.value(QStringLiteral("appId")).toString());
    if (info.appId.isEmpty())
        info.appId = normalizeAppId(object.value(QStringLiteral("resourceClass")).toString());
    info.title = cleanTitle(object.value(QStringLiteral("title")).toString());
    info.active = object.value(QStringLiteral("active")).toBool();
    info.minimized = object.value(QStringLiteral("minimized")).toBool();
    info.desktopId = object.value(QStringLiteral("desktopId")).toString();
    info.desktopName = object.value(QStringLiteral("desktopName")).toString();
    info.pid = object.value(QStringLiteral("pid")).toInt();
    if (error)
        error->clear();
    return info;
}

QJsonObject WindowInfo::toJson() const
{
    QJsonObject object;
    object.insert(QStringLiteral("id"), id);
    object.insert(QStringLiteral("appId"), appId);
    object.insert(QStringLiteral("title"), title);
    object.insert(QStringLiteral("active"), active);
    object.insert(QStringLiteral("minimized"), minimized);
    object.insert(QStringLiteral("desktopId"), desktopId);
    object.insert(QStringLiteral("desktopName"), desktopName);
    object.insert(QStringLiteral("pid"), pid);
    return object;
}

WindowBackend::~WindowBackend() = default;

WindowTracker::WindowTracker(QObject *parent)
    : QAbstractListModel(parent)
{
}

WindowTracker::~WindowTracker() = default;

void WindowTracker::setBackend(WindowBackend *backend)
{
    if (m_backend == backend)
        return;
    // El backend NO es propiedad del modelo: main.cpp lo construye en la pila
    // (igual que el de escritorios) y las pruebas inyectan el suyo.
    m_backend = backend;
    m_backendName = backend ? backend->name() : QStringLiteral("none");
    if (!m_backend) {
        markUnavailable(QStringLiteral("sin backend de ventanas"));
        return;
    }

    WindowBackend::Sink sink;
    sink.windowOpened = [this](const WindowInfo &info) { handleOpened(info); };
    sink.windowChanged = [this](const WindowInfo &info) { handleChanged(info); };
    sink.windowClosed = [this](const QString &id) { handleClosed(id); };
    sink.activeChanged = [this](const QString &id) { handleActive(id); };
    sink.availabilityChanged = [this](bool available, const QString &reason) {
        handleAvailability(available, reason);
    };
    if (!m_backend->subscribe(sink)) {
        markUnavailable(QStringLiteral("el transporte D-Bus no pudo suscribirse"));
        return;
    }
    // Suscribirse no prueba que el compositor este vivo: eso lo dice el primer
    // evento o el aviso de disponibilidad del backend.
    emit changed();
}

QString WindowTracker::backendName() const
{
    return m_backend ? m_backend->name() : m_backendName;
}

int WindowTracker::rowCount(const QModelIndex &parent) const
{
    if (parent.isValid())
        return 0;
    return int(m_windows.size());
}

QVariant WindowTracker::data(const QModelIndex &index, int role) const
{
    if (!index.isValid() || index.row() < 0 || index.row() >= m_windows.size())
        return {};
    const WindowInfo &info = m_windows.at(index.row());
    switch (role) {
    case WindowIdRole:
        return info.id;
    case AppIdRole:
        return info.appId;
    case TitleRole:
        return info.title;
    case ActiveRole:
        return info.active;
    case MinimizedRole:
        return info.minimized;
    case DesktopIdRole:
        return info.desktopId;
    case DesktopNameRole:
        return info.desktopName;
    case PidRole:
        return info.pid;
    default:
        return {};
    }
}

QHash<int, QByteArray> WindowTracker::roleNames() const
{
    return {
        {WindowIdRole, QByteArrayLiteral("windowId")},
        {AppIdRole, QByteArrayLiteral("appId")},
        {TitleRole, QByteArrayLiteral("title")},
        {ActiveRole, QByteArrayLiteral("active")},
        {MinimizedRole, QByteArrayLiteral("minimized")},
        {DesktopIdRole, QByteArrayLiteral("desktopId")},
        {DesktopNameRole, QByteArrayLiteral("desktopName")},
        {PidRole, QByteArrayLiteral("pid")},
    };
}

int WindowTracker::rowForId(const QString &id) const
{
    for (int i = 0; i < m_windows.size(); ++i) {
        if (m_windows.at(i).id == id)
            return i;
    }
    return -1;
}

void WindowTracker::applyWindow(const WindowInfo &info)
{
    if (!info.isValid())
        return;

    const int row = rowForId(info.id);
    if (row >= 0) {
        // Actualizacion en sitio: el dock no se reordena cada vez que cambia un
        // titulo. Se descarta el duplicado en vez de crear una fila nueva.
        WindowInfo &stored = m_windows[row];
        const bool wasActive = stored.active;
        stored = info;
        if (info.active && !wasActive)
            dropActive(row);
        emit dataChanged(index(row), index(row));
        if (wasActive != info.active || info.active)
            emit activeChanged();
        emit changed();
        return;
    }

    // Un cambio de una ventana que el shell no conocia (arranco despues que
    // ella) la incorpora al modelo en vez de perderla.
    const int newRow = int(m_windows.size());
    beginInsertRows(QModelIndex(), newRow, newRow);
    m_windows.append(info);
    endInsertRows();
    if (info.active) {
        dropActive(newRow);
        emit activeChanged();
    }
    emit changed();
}

void WindowTracker::dropActive(int keepRow)
{
    for (int i = 0; i < m_windows.size(); ++i) {
        if (i == keepRow || !m_windows.at(i).active)
            continue;
        m_windows[i].active = false;
        emit dataChanged(index(i), index(i));
    }
}

void WindowTracker::handleOpened(const WindowInfo &info)
{
    ++m_events;
    applyWindow(info);
    // Diagnostico in-guest: el serial es la unica salida del guest en el lab, asi
    // que cada evento se anuncia ahi. Es por eventos (no sondeo) y lo consume
    // tools/lab/p7-taskbar-prove.sh para probar que la taskbar pinta ventanas
    // reales y no pixeles accidentales.
    qInfo().noquote() << "ORION_TRACKER event=opened id=" + info.id
                             + " appId=" + info.appId + " title=" + info.title
                             + " count=" + QString::number(int(m_windows.size()));
}

void WindowTracker::handleChanged(const WindowInfo &info)
{
    ++m_events;
    applyWindow(info);
}

void WindowTracker::handleClosed(const QString &id)
{
    ++m_events;
    const int row = rowForId(id);
    if (row < 0) {
        emit changed();
        return;
    }
    const bool wasActive = m_windows.at(row).active;
    beginRemoveRows(QModelIndex(), row, row);
    m_windows.removeAt(row);
    endRemoveRows();
    qInfo().noquote() << "ORION_TRACKER event=closed id=" + id
                             + " count=" + QString::number(int(m_windows.size()));
    if (wasActive)
        emit activeChanged();
    emit changed();
}

void WindowTracker::handleActive(const QString &id)
{
    ++m_events;
    if (id.isEmpty()) {
        dropActive();
        emit activeChanged();
        emit changed();
        return;
    }
    const int row = rowForId(id);
    if (row < 0) {
        // Aviso de activacion de una ventana desconocida: se registra el aviso y
        // se espera el evento de apertura, sin inventar la fila.
        emit changed();
        return;
    }
    dropActive();
    m_windows[row].active = true;
    emit dataChanged(index(row), index(row));
    emit activeChanged();
    emit changed();
}

void WindowTracker::handleAvailability(bool available, const QString &reason)
{
    if (available) {
        if (!m_available) {
            m_available = true;
            m_lastError.clear();
            emit lastErrorChanged();
        }
        qInfo().noquote() << "ORION_TRACKER event=available backend=" + backendName();
        emit changed();
        return;
    }
    qInfo().noquote() << "ORION_TRACKER event=unavailable reason=" + reason;
    markUnavailable(reason);
}

void WindowTracker::markUnavailable(const QString &reason)
{
    m_available = false;
    if (!m_windows.isEmpty()) {
        beginResetModel();
        m_windows.clear();
        endResetModel();
        emit activeChanged();
    }
    setLastError(reason);
    emit changed();
}

void WindowTracker::setLastError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit lastErrorChanged();
}

void WindowTracker::clear()
{
    if (m_windows.isEmpty())
        return;
    beginResetModel();
    m_windows.clear();
    endResetModel();
    emit activeChanged();
    emit changed();
}

QString WindowTracker::activeAppId() const
{
    for (const WindowInfo &info : m_windows) {
        if (info.active)
            return info.appId;
    }
    return {};
}

QString WindowTracker::activeTitle() const
{
    for (const WindowInfo &info : m_windows) {
        if (info.active)
            return info.title;
    }
    return {};
}

int WindowTracker::countForApp(const QStringList &appIds) const
{
    int total = 0;
    for (const WindowInfo &info : m_windows) {
        if (appIdMatches(info.appId, appIds))
            ++total;
    }
    return total;
}

bool WindowTracker::isAppActive(const QStringList &appIds) const
{
    for (const WindowInfo &info : m_windows) {
        if (info.active && appIdMatches(info.appId, appIds))
            return true;
    }
    return false;
}

bool WindowTracker::isAppMinimized(const QStringList &appIds) const
{
    bool found = false;
    for (const WindowInfo &info : m_windows) {
        if (!appIdMatches(info.appId, appIds))
            continue;
        found = true;
        if (!info.minimized)
            return false;
    }
    return found;
}

bool WindowTracker::minimizeWindow(const QString &id)
{
    QString error;
    const bool ok = m_backend && !id.isEmpty() && m_backend->minimize(id, &error);
    if (ok)
        return true;
    m_lastError = id.isEmpty() ? QStringLiteral("id de ventana vacio")
                               : (error.isEmpty() ? QStringLiteral("no se pudo minimizar")
                                                  : error);
    emit lastErrorChanged();
    qWarning().noquote() << "ORION_TRACKER event=minimize_failed id=" + id
                                + " error=" + m_lastError;
    return false;
}

bool WindowTracker::closeWindow(const QString &id)
{
    QString error;
    const bool ok = m_backend && !id.isEmpty() && m_backend->close(id, &error);
    if (ok)
        return true;
    m_lastError = id.isEmpty() ? QStringLiteral("id de ventana vacio")
                               : (error.isEmpty() ? QStringLiteral("no se pudo cerrar")
                                                  : error);
    emit lastErrorChanged();
    qWarning().noquote() << "ORION_TRACKER event=close_failed id=" + id
                                + " error=" + m_lastError;
    return false;
}

QStringList WindowTracker::windowsForApp(const QStringList &appIds) const
{
    QStringList ids;
    for (const WindowInfo &info : m_windows) {
        if (appIdMatches(info.appId, appIds))
            ids.append(info.id);
    }
    return ids;
}

bool WindowTracker::activateWindow(const QString &id)
{
    if (id.isEmpty())
        return false;
    if (!m_backend) {
        setLastError(QStringLiteral("sin backend de ventanas"));
        emit activationFailed(id, m_lastError);
        return false;
    }
    QString error;
    if (!m_backend->activate(id, &error)) {
        setLastError(error.isEmpty() ? QStringLiteral("el compositor rechazo la activacion")
                                     : error);
        emit activationFailed(id, m_lastError);
        return false;
    }
    m_lastError.clear();
    emit lastErrorChanged();
    emit windowActivated(id);
    return true;
}

bool WindowTracker::activateApp(const QStringList &appIds)
{
    const QList<int> rows = [&]() {
        QList<int> found;
        for (int i = 0; i < m_windows.size(); ++i) {
            if (appIdMatches(m_windows.at(i).appId, appIds))
                found.append(i);
        }
        return found;
    }();

    if (rows.isEmpty()) {
        setLastError(QStringLiteral("la aplicacion no tiene ventanas abiertas"));
        emit activationFailed(normalizeAppId(appIds.isEmpty() ? QString() : appIds.first()),
                              m_lastError);
        return false;
    }

    // Varias ventanas de la misma app: si una ya esta activa, el clic pasa a la
    // siguiente (ciclo); si no, se activa la ultima abierta, que es la que el
    // usuario acaba de lanzar.
    int targetRow = rows.last();
    for (int i = 0; i < rows.size(); ++i) {
        if (!m_windows.at(rows.at(i)).active)
            continue;
        targetRow = rows.at((i + 1) % rows.size());
        break;
    }
    return activateWindow(m_windows.at(targetRow).id);
}

QVariantList WindowTracker::windows() const
{
    QVariantList list;
    list.reserve(m_windows.size());
    for (const WindowInfo &info : m_windows) {
        QVariantMap entry;
        entry.insert(QStringLiteral("id"), info.id);
        entry.insert(QStringLiteral("appId"), info.appId);
        entry.insert(QStringLiteral("title"), info.title);
        entry.insert(QStringLiteral("active"), info.active);
        entry.insert(QStringLiteral("minimized"), info.minimized);
        entry.insert(QStringLiteral("desktopId"), info.desktopId);
        entry.insert(QStringLiteral("desktopName"), info.desktopName);
        list.append(entry);
    }
    return list;
}

QVariantList WindowTracker::groupedApps(bool onlyUnpinned) const
{
    QVariantList list;
    QStringList seen;
    for (const WindowInfo &info : m_windows) {
        const QString key = info.appId;
        if (key.isEmpty())
            continue;
        if (onlyUnpinned && appIdMatches(key, m_excluded))
            continue;
        const int existing = int(seen.indexOf(key));
        if (existing < 0) {
            seen.append(key);
            QVariantMap app;
            app.insert(QStringLiteral("appId"), key);
            app.insert(QStringLiteral("title"), info.title);
            app.insert(QStringLiteral("count"), 1);
            app.insert(QStringLiteral("active"), info.active);
            app.insert(QStringLiteral("minimized"), info.minimized);
            app.insert(QStringLiteral("windowIds"), QStringList{info.id});
            list.append(app);
            continue;
        }
        QVariantMap app = list.at(existing).toMap();
        app.insert(QStringLiteral("count"), app.value(QStringLiteral("count")).toInt() + 1);
        app.insert(QStringLiteral("active"),
                   app.value(QStringLiteral("active")).toBool() || info.active);
        app.insert(QStringLiteral("minimized"),
                   app.value(QStringLiteral("minimized")).toBool() && info.minimized);
        if (info.active)
            app.insert(QStringLiteral("title"), info.title);
        QStringList ids = app.value(QStringLiteral("windowIds")).toStringList();
        ids.append(info.id);
        app.insert(QStringLiteral("windowIds"), ids);
        list[existing] = app;
    }
    return list;
}

QVariantList WindowTracker::unpinnedApps() const
{
    return groupedApps(true);
}

void WindowTracker::setExcludedApps(const QStringList &appIds)
{
    QStringList normalized;
    for (const QString &id : appIds) {
        const QString value = normalizeAppId(id);
        if (!value.isEmpty())
            normalized.append(value);
    }
    if (normalized == m_excluded)
        return;
    m_excluded = normalized;
    emit excludedAppsChanged();
    emit changed();
}

QString WindowTracker::summary() const
{
    if (!m_available)
        return m_lastError.isEmpty() ? QStringLiteral("sin compositor") : m_lastError;
    if (m_windows.isEmpty())
        return QStringLiteral("sin ventanas abiertas");
    return QStringLiteral("%1 ventana(s), activa: %2")
        .arg(m_windows.size())
        .arg(activeAppId().isEmpty() ? QStringLiteral("ninguna") : activeAppId());
}
