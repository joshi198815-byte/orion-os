// ORION OS — cierre de sesión y apagado desde el shell.
//
// El shell no es privilegiado: delega en systemd/logind. Las únicas acciones
// posibles están en una allowlist fija de verbos de systemctl; el shell nunca
// construye comandos con texto del usuario.

#pragma once

#include <QObject>
#include <QString>

class SessionManager : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString sessionId READ sessionId CONSTANT)
    Q_PROPERTY(bool privilegedSession READ privilegedSession CONSTANT)
    Q_PROPERTY(QString lastError READ lastError NOTIFY lastErrorChanged)

public:
    explicit SessionManager(QObject *parent = nullptr);

    QString sessionId() const { return m_sessionId; }
    bool privilegedSession() const;
    QString lastError() const { return m_lastError; }

    Q_INVOKABLE bool logout();
    Q_INVOKABLE bool restartShell();
    Q_INVOKABLE bool reboot();
    Q_INVOKABLE bool powerOff();
    Q_INVOKABLE bool suspend();

signals:
    void sessionEnding(const QString &reason);
    void lastErrorChanged();

private:
    bool runSystemctl(const QString &verb);
    void setLastError(const QString &message);

    QString m_sessionId;
    QString m_lastError;
};
