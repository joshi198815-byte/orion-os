// ORION OS — canal de control del shell.
//
// Permite que un atajo global del compositor (KWin) abra el launcher:
//   orion-shell --toggle-launcher   -> escribe en $XDG_RUNTIME_DIR/orion-shell.sock
// El shell escucha ese socket y emite toggleLauncher() hacia QML.
// No ejecuta comandos: solo acepta las palabras "launcher", "session",
// "orion", "desktops", "settings" (toggle) y "settings-open" /
// "settings-close" (idempotentes).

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

    // Palabras aceptadas por el canal de control (settings-open/close aparte).

signals:
    void toggleLauncher();
    void toggleSession();
    void toggleOrion();
    void toggleDesktops();
    void toggleSettings();
    // Apertura/cierre idempotentes: `settings` es un toggle, asi que dos envios
    // (el reintento de la sonda tras un ack perdido) abrian y cerraban el panel
    // y la captura salia sin panel (medido in-guest 2026-12-11T00:04Z).
    void setSettingsOpen(bool open);
    void sessionStateChanged(const QString &state);

private:
    void handleConnection();
    bool handleWord(const QString &word);

    QLocalServer *m_server = nullptr;
};
