// ORION OS — escritorios virtuales: estado y politica (sin QtDBus).
//
// Reglas de la fase:
//   - no se inventa ningun escritorio: si el backend no responde, count = 0 y
//     available = false con el motivo real en lastError;
//   - no hay sondeo: refresh() es on-demand y los cambios llegan por eventos del
//     backend (currentChanged / countChanged / availabilityChanged);
//   - el cambio de escritorio lo ejecuta el compositor; el estado local solo se
//     actualiza cuando el compositor confirma o avisa.

#include "virtualdesktops.h"

VirtualDesktopBackend::~VirtualDesktopBackend() = default;

bool VirtualDesktopBackend::subscribe(const Sink &sink)
{
    Q_UNUSED(sink);
    return false;
}

VirtualDesktops::VirtualDesktops(QObject *parent)
    : QObject(parent)
{
}

VirtualDesktops::~VirtualDesktops() = default;

void VirtualDesktops::setBackend(VirtualDesktopBackend *backend)
{
    m_backend = backend;
    m_backendName = backend ? backend->name() : QStringLiteral("none");
    emit changed();

    if (!m_backend) {
        markUnavailable(tr("sin backend de escritorios virtuales"));
        return;
    }

    VirtualDesktopBackend::Sink sink;
    sink.currentChanged = [this](const QString &id) {
        // Evento de cambio: no se consulta el compositor si el id ya es
        // conocido. Solo se relee cuando aparece un escritorio desconocido
        // (alguien creo escritorios), para no duplicar lecturas.
        if (indexOfId(id) < 0) {
            refresh();
            return;
        }
        if (m_currentId == id)
            return;
        m_currentId = id;
        emit currentChanged();
        emit desktopSwitched(current());
        emit changed();
    };
    sink.countChanged = [this](int count) {
        // La cantidad solo obliga a releer si difiere de lo que ya tenemos: un
        // countChanged redundante no genera trafico D-Bus.
        if (count == m_desktops.size())
            return;
        refresh();
    };
    sink.availabilityChanged = [this](bool available, const QString &reason) {
        if (!available) {
            markUnavailable(reason);
            return;
        }
        refresh();
    };
    if (!m_backend->subscribe(sink)) {
        setLastError(tr("el backend %1 no publica avisos; el estado se lee solo bajo demanda")
                         .arg(m_backendName));
    }
}

QString VirtualDesktops::backendName() const
{
    return m_backend ? m_backend->name() : m_backendName;
}

int VirtualDesktops::indexOfId(const QString &id) const
{
    if (id.isEmpty())
        return -1;
    for (int i = 0; i < m_desktops.size(); ++i) {
        if (m_desktops.at(i).id == id)
            return i;
    }
    return -1;
}

int VirtualDesktops::current() const
{
    const int index = indexOfId(m_currentId);
    return index < 0 ? 0 : index + 1;
}

QString VirtualDesktops::currentName() const
{
    const int index = indexOfId(m_currentId);
    if (index < 0)
        return QString();
    const VirtualDesktopInfo &info = m_desktops.at(index);
    return info.name.isEmpty() ? QString::number(index + 1) : info.name;
}

QStringList VirtualDesktops::names() const
{
    QStringList out;
    out.reserve(m_desktops.size());
    for (int i = 0; i < m_desktops.size(); ++i) {
        const VirtualDesktopInfo &info = m_desktops.at(i);
        out << (info.name.isEmpty() ? QString::number(i + 1) : info.name);
    }
    return out;
}

QStringList VirtualDesktops::ids() const
{
    QStringList out;
    out.reserve(m_desktops.size());
    for (const VirtualDesktopInfo &info : m_desktops)
        out << info.id;
    return out;
}

void VirtualDesktops::setLastError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit lastErrorChanged();
}

void VirtualDesktops::markUnavailable(const QString &reason)
{
    const bool hadState = m_available || !m_desktops.isEmpty() || !m_currentId.isEmpty();
    m_available = false;
    m_desktops.clear();
    m_currentId.clear();
    setLastError(reason);
    if (hadState) {
        emit currentChanged();
        emit changed();
    }
}

bool VirtualDesktops::refresh()
{
    if (!m_backend) {
        markUnavailable(tr("sin backend de escritorios virtuales"));
        return false;
    }
    VirtualDesktopBackend::Snapshot snapshot;
    ++m_reads;
    const bool ok = m_backend->read(snapshot);
    if (!ok || !snapshot.available) {
        markUnavailable(snapshot.error.isEmpty() ? tr("el compositor no devolvio el estado")
                                                 : snapshot.error);
        return false;
    }
    applySnapshot(snapshot);
    return true;
}

void VirtualDesktops::applySnapshot(const VirtualDesktopBackend::Snapshot &snapshot)
{
    const QString previousCurrent = m_currentId;
    const int previousCount = m_desktops.size();

    m_available = true;
    m_desktops = snapshot.desktops;
    m_currentId = snapshot.currentId;
    m_wrapping = snapshot.wrapping;
    // Si el compositor publica escritorios pero no el activo, el indice queda en
    // 0 (desconocido) en vez de asumir el primero.
    if (indexOfId(m_currentId) < 0)
        m_currentId.clear();
    setLastError(QString());

    if (previousCount != m_desktops.size())
        emit changed();
    if (previousCurrent != m_currentId) {
        emit currentChanged();
        emit desktopSwitched(current());
    }
    emit changed();
}

bool VirtualDesktops::switchTo(const QString &id, int desktopForSignal)
{
    Q_UNUSED(desktopForSignal);
    if (!m_available) {
        setLastError(tr("no hay compositor del que cambiar de escritorio"));
        return false;
    }
    const int index = indexOfId(id);
    if (index < 0) {
        setLastError(tr("el escritorio %1 no existe en el compositor").arg(id));
        return false;
    }
    if (!m_backend) {
        setLastError(tr("sin backend de escritorios virtuales"));
        return false;
    }
    if (id == m_currentId)
        return true;  // ya activo: no se genera trafico D-Bus

    QString error;
    if (!m_backend->setCurrent(id, &error)) {
        // Al fallar NO se mueve el estado local: la barra sigue mostrando el
        // escritorio real que KWin tiene activo.
        setLastError(error.isEmpty() ? tr("el compositor rechazo el cambio no informo el motivo")
                                     : error);
        return false;
    }
    // Se aplica de inmediato con lo que confirmo el compositor; si KWin ademas
    // emite currentChanged, el handler ya dejo m_currentId en ese id y aqui no
    // se duplica la senal.
    if (m_currentId != id) {
        m_currentId = id;
        setLastError(QString());
        emit currentChanged();
        emit desktopSwitched(index + 1);
        emit changed();
    }
    return true;
}

bool VirtualDesktops::activate(int desktop)
{
    if (desktop < 1 || desktop > m_desktops.size()) {
        setLastError(tr("escritorio %1 fuera de rango (1..%2)")
                         .arg(desktop)
                         .arg(m_desktops.size()));
        return false;
    }
    return switchTo(m_desktops.at(desktop - 1).id, desktop);
}

bool VirtualDesktops::activateId(const QString &id)
{
    return switchTo(id, indexOfId(id) + 1);
}

bool VirtualDesktops::next()
{
    if (m_desktops.size() < 2) {
        setLastError(m_available ? tr("el compositor solo tiene %1 escritorio(s)")
                                       .arg(m_desktops.size())
                                 : tr("no hay compositor del que cambiar de escritorio"));
        return false;
    }
    const int currentIndex = indexOfId(m_currentId);
    const int last = m_desktops.size() - 1;
    if (currentIndex >= last && !m_wrapping) {
        // KWin publica navigationWrappingAround=false: el shell no inventa el
        // salto al primero.
        setLastError(tr("ya está en el último escritorio y KWin no envuelve la navegación"));
        return false;
    }
    const int target = currentIndex < 0 ? 0 : (currentIndex + 1) % m_desktops.size();
    return switchTo(m_desktops.at(target).id, target + 1);
}

bool VirtualDesktops::previous()
{
    if (m_desktops.size() < 2) {
        setLastError(m_available ? tr("el compositor solo tiene %1 escritorio(s)")
                                       .arg(m_desktops.size())
                                 : tr("no hay compositor del que cambiar de escritorio"));
        return false;
    }
    const int currentIndex = indexOfId(m_currentId);
    const int size = m_desktops.size();
    if (currentIndex == 0 && !m_wrapping) {
        setLastError(tr("ya está en el primer escritorio y KWin no envuelve la navegación"));
        return false;
    }
    const int target = currentIndex < 0 ? size - 1 : (currentIndex - 1 + size) % size;
    return switchTo(m_desktops.at(target).id, target + 1);
}

QString VirtualDesktops::summary() const
{
    if (!m_available)
        return tr("sin compositor");
    if (m_desktops.isEmpty())
        return tr("sin escritorios");
    return tr("%1 / %2").arg(current()).arg(m_desktops.size());
}
