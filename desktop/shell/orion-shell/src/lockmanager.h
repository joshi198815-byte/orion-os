// ORION OS — bloqueo de pantalla real.
//
// El shell NO valida contraseñas por si mismo (no puede: /etc/shadow no es
// legible por el usuario). La validacion la hace /usr/bin/orion-lock, un helper
// PAM que se instala setuid root y que solo autentica al usuario real que lo
// invoca (getuid(), nunca un nombre pasado por argumento).
//
// Si el helper no esta instalado, `available` es false y el QML deshabilita el
// bloqueo con el motivo exacto: no se simula un desbloqueo.

#pragma once

#include <QObject>
#include <QString>

class LockManager : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool locked READ locked NOTIFY lockedChanged)
    Q_PROPERTY(bool available READ available NOTIFY changed)
    Q_PROPERTY(QString helperPath READ helperPath CONSTANT)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(int failedAttempts READ failedAttempts NOTIFY changed)

public:
    explicit LockManager(QObject *parent = nullptr);

    bool locked() const { return m_locked; }
    bool available() const { return m_available; }
    QString helperPath() const { return m_helperPath; }
    QString status() const { return m_status; }
    int failedAttempts() const { return m_failedAttempts; }

    // Bloquea. Devuelve false (y deja status) si no hay helper PAM instalado.
    Q_INVOKABLE bool lock();
    // Valida la contraseña con PAM via orion-lock. Solo desbloquea con exito real.
    Q_INVOKABLE bool unlock(const QString &password);

signals:
    void lockedChanged();
    void changed();
    void unlockFailed(const QString &reason);

private:
    void setStatus(const QString &message);

    bool m_locked = false;
    bool m_available = false;
    int m_failedAttempts = 0;
    QString m_helperPath;
    QString m_status;
};
