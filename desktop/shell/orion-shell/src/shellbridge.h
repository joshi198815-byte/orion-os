// ORION OS — canal de control del shell.
//
// Permite que un atajo global del compositor (KWin) abra el launcher:
//   orion-shell --toggle-launcher   -> escribe en $XDG_RUNTIME_DIR/orion-shell.sock
// El shell escucha ese socket y emite toggleLauncher() hacia QML.
// No ejecuta comandos: solo acepta las palabras "launcher", "session",
// "orion", "desktops" y "settings".

#pragma once

#include <QObject>

class QLocalServer;

class ShellBridge : public QObject
{
    Q_OBJECT

public:
    explicit ShellBridge(QObject *parent = nullptr);
    ~ShellBridge() override;

    Q_INVOKABLE bool listen();
    Q_INVOKABLE void publishSessionState(const QString &state);

    // Envia un comando al shell en ejecucion. Devuelve true si se entrego.
    static bool sendCommand(const QString &command);

signals:
    void toggleLauncher();
    void toggleSession();
    void toggleOrion();
    void toggleDesktops();
    void toggleSettings();
    void sessionStateChanged(const QString &state);

private:
    void handleConnection();
    bool handleWord(const QString &word);

    QLocalServer *m_server = nullptr;
};
