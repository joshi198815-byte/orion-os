#include "shellbridge.h"

#include <QDir>
#include <QLocalServer>
#include <QLocalSocket>
#include <QStandardPaths>
#include <QThread>

namespace {
constexpr const char *kSocketName = "orion-shell";

// Ruta del canal de control, compartida por servidor y cliente.
//
// QLocalServer::listen(nombre) deja que Qt elija el directorio, y esa eleccion
// no es la misma en los dos lados: medido en host el 2026-12-09, con
// XDG_RUNTIME_DIR apuntando a un directorio que Qt no acepta como runtime,
// el socket acabo en /tmp/orion-shell mientras el cliente buscaba en
// $XDG_RUNTIME_DIR. En el guest el sintoma fue `--toggle-settings` dando
// "el shell no esta en ejecucion" con el shell vivo (pid 921) y ningun socket
// visible en /run/user/1000. Con una ruta explicita ambos procesos coinciden
// siempre, sin depender de la heuristica de QStandardPaths.
QString controlSocketPath()
{
    const QString runtime = qEnvironmentVariable("XDG_RUNTIME_DIR");
    if (!runtime.isEmpty()) {
        QDir dir(runtime);
        if (dir.exists() && dir.isReadable()) {
            return dir.filePath(QString::fromLatin1(kSocketName));
        }
    }
    return QDir::tempPath() + QLatin1Char('/') + QString::fromLatin1(kSocketName);
}

QStringList allowedWords()
{
    static const QStringList words{QStringLiteral("launcher"), QStringLiteral("session"),
                                   QStringLiteral("orion"), QStringLiteral("desktops"),
                                   QStringLiteral("settings"),
                                   QStringLiteral("settings-open"),
                                   QStringLiteral("settings-close")};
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
    // Ruta explicita: servidor y cliente deben coincidir sin ambiguedad (ver
    // controlSocketPath()). Antes se pasaba solo el nombre y Qt decidia.
    const QString path = controlSocketPath();
    QLocalServer::removeServer(path);
    m_server = new QLocalServer(this);
    if (!m_server->listen(path)) {
        qWarning("orion-shell: no se pudo abrir el socket de control (%s): %s",
                 qPrintable(path), qPrintable(m_server->errorString()));
        return false;
    }
    // Se publica donde quedo: sin esta linea, un desacuerdo de ruta se
    // diagnostica a ciegas desde fuera del shell.
    qInfo("orion-shell: canal de control en %s", qPrintable(m_server->fullServerName()));
    connect(m_server, &QLocalServer::newConnection, this, &ShellBridge::handleConnection);
    return true;
}

void ShellBridge::handleConnection()
{
    while (m_server->hasPendingConnections()) {
        QLocalSocket *client = m_server->nextPendingConnection();
        connect(client, &QLocalSocket::readyRead, this, [this, client]() {
            const QString word = QString::fromUtf8(client->readAll()).trimmed();
            // Ack explicito: antes el servidor se callaba y un comando
            // desconocido (p.ej. enviado a un shell de version anterior) se
            // veia desde fuera igual que un exito. El cliente decide con esto.
            const bool ok = handleWord(word);
            client->write(ok ? "ok\n" : "unknown\n");
            client->flush();
            client->waitForBytesWritten(200);
            client->disconnectFromServer();
            client->deleteLater();
        });
        connect(client, &QLocalSocket::disconnected, client, &QLocalSocket::deleteLater);
    }
}

bool ShellBridge::handleWord(const QString &word)
{
    if (!allowedWords().contains(word))
        return false;
    if (word == QStringLiteral("launcher"))
        emit toggleLauncher();
    else if (word == QStringLiteral("session"))
        emit toggleSession();
    else if (word == QStringLiteral("orion"))
        emit toggleOrion();
    else if (word == QStringLiteral("desktops"))
        emit toggleDesktops();
    else if (word == QStringLiteral("settings"))
        emit toggleSettings();
    else if (word == QStringLiteral("settings-open"))
        emit setSettingsOpen(true);
    else if (word == QStringLiteral("settings-close"))
        emit setSettingsOpen(false);
    return true;
}

void ShellBridge::publishSessionState(const QString &state)
{
    emit sessionStateChanged(state);
}

// Las palabras aceptadas viven en un solo lugar: el namespace anonimo de
// shellbridge.cpp. Cliente (sendCommand) y servidor (handleWord) usan la misma
// lista, asi no pueden divergir.

bool ShellBridge::sendCommand(const QString &command)
{
    if (!allowedWords().contains(command))
        return false;

    // El socket lo publica el shell al arrancar, y donde lo publique depende de
    // XDG_RUNTIME_DIR (Qt cae a /tmp si no esta). Una sola espera de 500 ms en
    // un unico path convertia una carrera o un desacuerdo de ruta en "el shell
    // no esta en ejecucion" (medido in-guest 2026-12-09: TOGGLE_RC=1 con el
    // shell vivo, pid 919). Se prueba la ruta canonica primero y despues las
    // que Qt podria haber elegido por su cuenta, con reintentos acotados (~3 s).
    QStringList candidatos{controlSocketPath()};
    candidatos << QString::fromLatin1(kSocketName);
    if (qEnvironmentVariableIsSet("XDG_RUNTIME_DIR")) {
        candidatos << (qEnvironmentVariable("XDG_RUNTIME_DIR")
                       + QLatin1Char('/') + QString::fromLatin1(kSocketName));
    }
    candidatos << (QDir::tempPath() + QLatin1Char('/') + QString::fromLatin1(kSocketName));
    candidatos.removeDuplicates();

    QLocalSocket socket;
    bool conectado = false;
    for (int intento = 0; intento < 6 && !conectado; ++intento) {
        for (const QString &via : candidatos) {
            socket.abort();
            socket.connectToServer(via);
            if (socket.waitForConnected(300)) {
                conectado = true;
                break;
            }
        }
        if (!conectado)
            QThread::msleep(300);
    }
    if (!conectado)
        return false;

    socket.write(command.toUtf8() + '\n');
    socket.flush();
    socket.waitForBytesWritten(500);

    // El ack distingue "entregado" de "el shell no conoce el comando" (shell de
    // una version anterior): antes ambos casos eran indistinguibles.
    bool aceptado = false;
    if (socket.waitForReadyRead(1000))
        aceptado = QString::fromUtf8(socket.readAll()).trimmed() == QStringLiteral("ok");
    socket.disconnectFromServer();
    return aceptado;
}
