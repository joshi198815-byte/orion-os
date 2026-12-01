// ORION OS — punto de entrada del shell gráfico.
//
// El shell corre como usuario de sesión (nunca root), dentro de una sesión
// Wayland iniciada por KWin. No habla con el kernel ni ejecuta operaciones
// privilegiadas: para apagar/reiniciar/cambiar de sesión delega en
// SessionManager (systemd/logind).
//
// Modo control (sin GUI), usado por los atajos globales de KWin:
//   orion-shell --toggle-launcher
//   orion-shell --toggle-session
//   orion-shell --toggle-orion

#include <QGuiApplication>
#include <QCoreApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QSurfaceFormat>
#include <QtQml/qqml.h>

#include <cstdio>
#include <cstring>

#ifdef Q_OS_UNIX
#include <unistd.h>
#endif

#include "applauncher.h"
#include "layershell_qml.h"
#include "sessionmanager.h"
#include "shellbridge.h"

namespace {

constexpr const char *kShellUri = "Orion.Shell";

bool isWaylandSession()
{
    const QByteArray type = qgetenv("XDG_SESSION_TYPE");
    return type.isEmpty() || type == "wayland";
}

// Devuelve -1 si no hay comando de control, o el exit code del envio.
int runControlCommand(int argc, char *argv[])
{
    for (int i = 1; i < argc; ++i) {
        const char *arg = argv[i];
        QString word;
        if (std::strcmp(arg, "--toggle-launcher") == 0)
            word = QStringLiteral("launcher");
        else if (std::strcmp(arg, "--toggle-session") == 0)
            word = QStringLiteral("session");
        else if (std::strcmp(arg, "--toggle-orion") == 0)
            word = QStringLiteral("orion");
        else
            continue;

        QCoreApplication app(argc, argv);
        const bool sent = ShellBridge::sendCommand(word);
        if (!sent)
            std::fprintf(stderr, "orion-shell: el shell no esta en ejecucion\n");
        return sent ? 0 : 1;
    }
    return -1;
}

} // namespace

int main(int argc, char *argv[])
{
    if (const int controlExit = runControlCommand(argc, argv); controlExit >= 0)
        return controlExit;

    // El shell nunca corre como root: la sesion grafica es de usuario.
#ifdef Q_OS_UNIX
    if (::getuid() == 0 || ::geteuid() == 0) {
        std::fprintf(stderr, "orion-shell: no se ejecuta como root\n");
        return 4;
    }
#endif

    QSurfaceFormat format = QSurfaceFormat::defaultFormat();
    format.setAlphaBufferSize(8);
    QSurfaceFormat::setDefaultFormat(format);

    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("orion-shell"));
    app.setApplicationVersion(QStringLiteral("0.1.0"));
    app.setOrganizationName(QStringLiteral("ORION OS"));
    app.setDesktopFileName(QStringLiteral("org.orion.Shell"));

    if (!isWaylandSession()) {
        std::fprintf(stderr, "orion-shell: se esperaba una sesion Wayland (XDG_SESSION_TYPE=%s)\n",
                     qgetenv("XDG_SESSION_TYPE").constData());
        return 2;
    }

    AppLauncher launcher;
    SessionManager session;
    ShellBridge bridge;
    OrionLayerShell layerShell;
    bridge.listen();

    // Registro del enum de roles layer-shell antes de crear el engine. El tipo
    // NO es instanciable desde QML: la instancia real se inyecta por contexto
    // como `LayerShell`. Sin este registro, Main.qml abortaba con
    //   ReferenceError: OrionLayerShell is not defined
    // (docs/evidence/phase4-virgl/VIRGL-20261201T045845Z/guest-kwin.log) y el
    // escritorio nunca se dibujaba. Se registra desde C++ y no con QML_ELEMENT
    // porque el registro generado por qt_add_qml_module no compilaba para un
    // tipo que vive en el mismo target que la ejecutable.
    qmlRegisterUncreatableType<OrionLayerShell>(
        kShellUri, 1, 0, "OrionLayerShell",
        QStringLiteral("OrionLayerShell se inyecta como `LayerShell`; no se instancia en QML"));

    QQmlApplicationEngine engine;
    QQmlContext *context = engine.rootContext();
    context->setContextProperty(QStringLiteral("AppLauncherModel"), &launcher);
    context->setContextProperty(QStringLiteral("SessionManager"), &session);
    context->setContextProperty(QStringLiteral("ShellBridge"), &bridge);
    context->setContextProperty(QStringLiteral("LayerShell"), &layerShell);
    context->setContextProperty(QStringLiteral("OrionVersion"), app.applicationVersion());

    QObject::connect(
        &engine, &QQmlApplicationEngine::objectCreationFailed, &app,
        []() {
            std::fprintf(stderr, "orion-shell: no se pudo cargar la interfaz QML\n");
            QCoreApplication::exit(3);
        },
        Qt::QueuedConnection);

    engine.loadFromModule(kShellUri, QStringLiteral("Main"));
    if (engine.rootObjects().isEmpty())
        return 3;

    return app.exec();
}
