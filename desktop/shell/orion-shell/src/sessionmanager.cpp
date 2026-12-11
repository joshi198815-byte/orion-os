#include "sessionmanager.h"

#include <QCoreApplication>
#include <QProcess>
#include <QStringList>

#include <unistd.h>

namespace {
const QStringList &allowedVerbs()
{
    // Allowlist cerrada: cualquier otro verbo se rechaza.
    static const QStringList verbs{QStringLiteral("reboot"), QStringLiteral("poweroff"),
                                   QStringLiteral("suspend")};
    return verbs;
}
} // namespace

SessionManager::SessionManager(QObject *parent)
    : QObject(parent)
    , m_sessionId(QString::fromLocal8Bit(qgetenv("XDG_SESSION_ID")))
{
}

bool SessionManager::privilegedSession() const
{
    // EUID/UID no son variables de entorno en una sesión gráfica: son variables
    // de shell no exportadas, así que qgetenv() devolvía vacío y esto siempre
    // era false. El euid real se pide al kernel.
    return ::geteuid() == 0;
}

void SessionManager::setLastError(const QString &message)
{
    if (m_lastError == message)
        return;
    m_lastError = message;
    emit lastErrorChanged();
}

bool SessionManager::logout()
{
    // Cerrar el shell termina la sesión Wayland: el script de sesión sale con 0
    // y systemd vuelve a graphical.target (o a la consola si falla).
    emit sessionEnding(QStringLiteral("logout"));
    QCoreApplication::quit();
    return true;
}

bool SessionManager::restartShell()
{
    const QString self = QCoreApplication::applicationFilePath();
    if (self.isEmpty()) {
        setLastError(QStringLiteral("no se pudo resolver la ruta del shell"));
        return false;
    }
    if (!QProcess::startDetached(self, QStringList{})) {
        setLastError(QStringLiteral("no se pudo reiniciar el shell"));
        return false;
    }
    emit sessionEnding(QStringLiteral("restart"));
    QCoreApplication::quit();
    return true;
}

bool SessionManager::reboot()
{
    return runSystemctl(QStringLiteral("reboot"));
}

bool SessionManager::powerOff()
{
    return runSystemctl(QStringLiteral("poweroff"));
}

bool SessionManager::suspend()
{
    // Suspender es reversible; apagar no. Ambos pasan por la misma allowlist.
    return runSystemctl(QStringLiteral("suspend"));
}

bool SessionManager::runSystemctl(const QString &verb)
{
    if (!allowedVerbs().contains(verb)) {
        setLastError(QStringLiteral("verbo systemctl no permitido: %1").arg(verb));
        return false;
    }
    if (!QProcess::startDetached(QStringLiteral("systemctl"),
                                 QStringList{verb, QStringLiteral("--no-ask-password")})) {
        setLastError(QStringLiteral("no se pudo invocar systemctl %1").arg(verb));
        return false;
    }
    return true;
}
