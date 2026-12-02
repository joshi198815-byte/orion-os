#include "shellbridge.h"

#include <QDir>
#include <QLocalServer>
#include <QLocalSocket>
#include <QStandardPaths>

namespace {
constexpr const char *kSocketName = "orion-shell";
const QStringList &allowedWords()
{
    static const QStringList words{QStringLiteral("launcher"), QStringLiteral("session"),
                                   QStringLiteral("orion"), QStringLiteral("desktops")};
    return words;
}
} // namespace

ShellBridge::ShellBridge(QObject *parent)
    : QObject(parent)
{
}

ShellBridge::~ShellBridge()
{
    if (m_server) {
        m_server->close();
        m_server->deleteLater();
    }
}

bool ShellBridge::listen()
{
    // QLocalServer usa XDG_RUNTIME_DIR en Linux; si no existe, el shell no
    // expone canal de control (no es un fallo de sesión).
    QLocalServer::removeServer(QString::fromLatin1(kSocketName));
    m_server = new QLocalServer(this);
    if (!m_server->listen(QString::fromLatin1(kSocketName))) {
        qWarning("orion-shell: no se pudo abrir el socket de control");
        return false;
    }
    connect(m_server, &QLocalServer::newConnection, this, &ShellBridge::handleConnection);
    return true;
}

void ShellBridge::handleConnection()
{
    while (m_server->hasPendingConnections()) {
        QLocalSocket *client = m_server->nextPendingConnection();
        connect(client, &QLocalSocket::readyRead, this, [this, client]() {
            const QString word = QString::fromUtf8(client->readAll()).trimmed();
            handleWord(word);
            client->disconnectFromServer();
            client->deleteLater();
        });
        connect(client, &QLocalSocket::disconnected, client, &QLocalSocket::deleteLater);
    }
}

void ShellBridge::handleWord(const QString &word)
{
    if (!allowedWords().contains(word))
        return;
    if (word == QStringLiteral("launcher"))
        emit toggleLauncher();
    else if (word == QStringLiteral("session"))
        emit toggleSession();
    else if (word == QStringLiteral("orion"))
        emit toggleOrion();
    else if (word == QStringLiteral("desktops"))
        emit toggleDesktops();
}

void ShellBridge::publishSessionState(const QString &state)
{
    emit sessionStateChanged(state);
}

bool ShellBridge::sendCommand(const QString &command)
{
    if (!allowedWords().contains(command))
        return false;

    QLocalSocket socket;
    socket.connectToServer(QString::fromLatin1(kSocketName));
    if (!socket.waitForConnected(500))
        return false;
    socket.write(command.toUtf8() + '\n');
    socket.flush();
    socket.waitForBytesWritten(500);
    socket.disconnectFromServer();
    return true;
}
