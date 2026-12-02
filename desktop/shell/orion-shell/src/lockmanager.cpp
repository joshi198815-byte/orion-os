// ORION OS — implementacion del bloqueo de pantalla.

#include "lockmanager.h"

#include <QFileInfo>
#include <QProcess>

#include <sys/stat.h>
#include <unistd.h>

namespace {
constexpr const char *kHelper = "/usr/bin/orion-lock";
}

LockManager::LockManager(QObject *parent)
    : QObject(parent)
    , m_helperPath(QString::fromLatin1(kHelper))
{
    struct stat info;
    const QByteArray path = m_helperPath.toLocal8Bit();
    const bool exists = ::stat(path.constData(), &info) == 0;
    m_available = exists && S_ISREG(info.st_mode) && (info.st_mode & S_ISUID)
        && ::access(path.constData(), X_OK) == 0;
    if (m_available)
        m_status = QStringLiteral("helper PAM instalado (%1)").arg(m_helperPath);
    else
        m_status = exists
            ? QStringLiteral("%1 existe pero no es ejecutable setuid root: el bloqueo "
                             "requiere autenticacion real").arg(m_helperPath)
            : QStringLiteral("%1 no esta instalado: el bloqueo requiere el helper PAM")
                  .arg(m_helperPath);
}

void LockManager::setStatus(const QString &message)
{
    if (m_status == message)
        return;
    m_status = message;
    emit changed();
}

bool LockManager::lock()
{
    if (!m_available) {
        setStatus(QStringLiteral("Bloqueo no disponible: falta %1 (setuid root) y "
                                 "/etc/pam.d/orion-lock").arg(m_helperPath));
        return false;
    }
    m_locked = true;
    m_failedAttempts = 0;
    setStatus(QStringLiteral("pantalla bloqueada"));
    emit lockedChanged();
    emit changed();
    return true;
}

bool LockManager::unlock(const QString &password)
{
    if (!m_available) {
        emit unlockFailed(m_status);
        return false;
    }
    if (!m_locked) {
        emit unlockFailed(QStringLiteral("la pantalla no estaba bloqueada"));
        return false;
    }
    if (password.isEmpty()) {
        ++m_failedAttempts;
        emit changed();
        emit unlockFailed(QStringLiteral("contraseña vacia"));
        return false;
    }

    QProcess process;
    process.setProgram(m_helperPath);
    process.setProcessChannelMode(QProcess::SeparateChannels);
    process.start();
    if (!process.waitForStarted(3000)) {
        emit unlockFailed(QStringLiteral("no se pudo ejecutar %1").arg(m_helperPath));
        return false;
    }
    process.write(password.toUtf8());
    process.write("\n");
    process.closeWriteChannel();
    if (!process.waitForFinished(20000)) {
        process.kill();
        process.waitForFinished(1000);
        emit unlockFailed(QStringLiteral("%1 no respondio en 20 s").arg(m_helperPath));
        return false;
    }

    if (process.exitCode() != 0) {
        ++m_failedAttempts;
        const QString detail = QString::fromLocal8Bit(process.readAllStandardError()).trimmed();
        setStatus(detail.isEmpty()
                      ? QStringLiteral("contraseña rechazada por PAM")
                      : QStringLiteral("contraseña rechazada: %1").arg(detail));
        emit changed();
        emit unlockFailed(m_status);
        return false;
    }

    m_locked = false;
    m_failedAttempts = 0;
    setStatus(QStringLiteral("sesion desbloqueada con PAM"));
    emit lockedChanged();
    emit changed();
    return true;
}
