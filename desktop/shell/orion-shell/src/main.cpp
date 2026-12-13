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
//   orion-shell --toggle-desktops

#include <QGuiApplication>
#include <QCoreApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QSurfaceFormat>
#include <QtQml/qqml.h>

#include <QDir>
#include <QByteArray>
#include <QImage>
#include <QPixmap>
#include <QProcess>
#include <QQuickWindow>
#include <QScreen>
#include <QStandardPaths>
#include <QTimer>
#include <QWindow>

#include <cstdarg>
#include <cstdio>
#include <cstring>

#ifdef Q_OS_UNIX
#include <unistd.h>
#endif

#include "applauncher.h"
#include "assetpaths.h"
#include "layershell.h"
#include "layershell_qml.h"
#include "lockmanager.h"
#include "notifications.h"
#include "sessionmanager.h"
#include "settingsservice.h"
#include "systemservices.h"
#include "shellbridge.h"
#include "systemstatus.h"
#include "kwindesktops.h"
#include "kwinwindows.h"
#include "virtualdesktops.h"
#include "windowtracker.h"

namespace {

constexpr const char *kShellUri = "Orion.Shell";

// El diagnostico se escribe ademas en un archivo propio del shell. En la
// corrida 2026-12-01T16:17 el stderr del shell no llego a ningun log del guest
// (orion-session lo descartaba) y el fallo quedo sin rastro. Un archivo propio
// garantiza evidencia aunque el lanzador redirija o cierre stderr.
FILE *diagFile()
{
    static FILE *file = []() -> FILE * {
        const QByteArray stateHome = qgetenv("XDG_STATE_HOME");
        const QByteArray home = qgetenv("HOME");
        QByteArray dir = stateHome.isEmpty()
            ? (home.isEmpty() ? QByteArray("/tmp") : home + "/.local/state")
            : stateHome;
        dir += "/orion";
        QDir().mkpath(QString::fromLocal8Bit(dir));
        const QByteArray path = dir + "/shell-diag.log";
        FILE *opened = std::fopen(path.constData(), "a");
        return opened;
    }();
    return file;
}

void diag(const char *format, ...)
{
    std::fputs("orion-shell: ", stderr);
    va_list args;
    va_start(args, format);
    std::vfprintf(stderr, format, args);
    va_end(args);
    std::fflush(stderr);

    if (FILE *file = diagFile()) {
        std::fputs("orion-shell: ", file);
        va_start(args, format);
        std::vfprintf(file, format, args);
        va_end(args);
        std::fflush(file);
    }
}

// Vuelca el estado real de las superficies de nivel superior. Se usa desde main
// para distinguir "QML no cargo" de "QML cargo pero la ventana no se mapea"
// (geometria 0x0, no visible, o sin pantalla asignada).
void dumpWindows(const char *when)
{
    const QList<QWindow *> windows = QGuiApplication::topLevelWindows();
    diag("%s: %d ventana(s) de nivel superior\n", when,
         static_cast<int>(windows.size()));
    for (QWindow *w : windows) {
        // Los QByteArray DEBEN sobrevivir al fprintf: `b.constData()` como
        // argumento de una funcion variadica deja el puntero sin dueno.
        const QByteArray screenName =
            w->screen() ? w->screen()->name().toLocal8Bit() : QByteArray("<sin pantalla>");
        const QByteArray title = w->title().toLocal8Bit();
        diag("  win=%p tipo=%d visible=%d expuesta=%d geo=%dx%d+%d+%d pantalla=%s titulo=%s\n",
             static_cast<void *>(w), static_cast<int>(w->type()),
             w->isVisible() ? 1 : 0, w->isExposed() ? 1 : 0, w->width(), w->height(), w->x(),
             w->y(), screenName.constData(), title.constData());
    }
    const QScreen *primary = QGuiApplication::primaryScreen();
    if (primary) {
        const QRect g = primary->geometry();
        const qreal dpr = primary->devicePixelRatio();
        const QByteArray primaryName = primary->name().toLocal8Bit();
        diag("  pantalla primaria=%s geo=%dx%d dpr=%.2f\n",
             primaryName.constData(), g.width(), g.height(),
             static_cast<double>(dpr));
    } else {
        diag("  sin pantalla primaria\n");
    }
}


bool isWaylandSession()
{
    const QByteArray type = qgetenv("XDG_SESSION_TYPE");
    return type.isEmpty() || type == "wayland";
}

// --- Modo captura (--screenshot <dir>) --------------------------------------
//
// Dibuja el escritorio con el backend de Qt (software si no hay GPU) y guarda un
// PNG por superficie visible. Sirve para tener evidencia visual del shell sin
// arrancar QEMU ni el compositor, y por tanto para verificar la interfaz en CI.
// No sustituye a la captura del framebuffer del guest: es el mismo QML, el mismo
// árbol de escena y el mismo layout, sin scanout.
void grabSurfaces(const QString &directory, const QString &tag)
{
    const QList<QWindow *> windows = QGuiApplication::topLevelWindows();
    for (QWindow *window : windows) {
        auto *quick = qobject_cast<QQuickWindow *>(window);
        if (!quick || !quick->isVisible())
            continue;
        const QImage frame = quick->grabWindow();
        if (frame.isNull())
            continue;
        QString name = window->title().toLower();
        name.replace(QLatin1Char(' '), QLatin1Char('-'));
        const QString path = directory + QLatin1Char('/') + tag + QLatin1Char('-') + name
                             + QStringLiteral(".png");
        diag("captura %s %dx%d guardada=%d\n", path.toLocal8Bit().constData(),
             frame.width(), frame.height(), frame.save(path) ? 1 : 0);
    }
}

// Lanza una app REAL del host y devuelve su nombre, o vacio si no hay ninguna.
// Sin una ventana ajena el Dock solo se prueba a si mismo; con esto la captura
// de pantalla completa muestra dock + ventana de otra aplicacion en el mismo
// frame. ORION_PROBE_APP fuerza el binario cuando el host tiene varios.
QString launchRealApp()
{
    const QByteArray forced = qgetenv("ORION_PROBE_APP");
    QStringList candidates;
    if (!forced.isEmpty()) {
        candidates << QString::fromLocal8Bit(forced);
    } else {
        candidates << QStringLiteral("xterm") << QStringLiteral("xeyes")
                   << QStringLiteral("xclock") << QStringLiteral("dolphin")
                   << QStringLiteral("konsole") << QStringLiteral("kwrite")
                   << QStringLiteral("gnome-text-editor");
    }
    for (const QString &app : candidates) {
        const QString found = QStandardPaths::findExecutable(app);
        if (found.isEmpty())
            continue;
        if (QProcess::startDetached(found, QStringList()))
            return app;
    }
    return QString();
}

// Captura el root window: la pantalla ENTERA, incluidas las ventanas de otras
// aplicaciones. grabSurfaces() solo ve las ventanas de este proceso, asi que no
// puede probar que el Dock convive con una app real. Bajo X11/XWayland
// (WSLg) grabWindow(0) toma el root; en Wayland puro devuelve nulo y se anota
// el motivo en vez de guardar un PNG vacio.
bool grabScreen(const QString &directory, const QString &tag)
{
    QScreen *screen = QGuiApplication::primaryScreen();
    if (!screen) {
        diag("captura-pantalla: sin pantalla primaria\n");
        return false;
    }
    const QPixmap shot = screen->grabWindow(0);
    if (shot.isNull()) {
        diag("captura-pantalla: grabWindow(0) nulo (plataforma=%s)\n",
             QGuiApplication::platformName().toLocal8Bit().constData());
        return false;
    }
    const QString path = directory + QLatin1Char('/') + tag
                         + QStringLiteral("-pantalla.png");
    const bool saved = shot.save(path);
    diag("captura-pantalla %s %dx%d guardada=%d\n", path.toLocal8Bit().constData(),
         shot.width(), shot.height(), saved ? 1 : 0);
    return saved;
}

void setRootFlag(QQmlApplicationEngine *engine, const char *name, bool value)
{
    if (engine->rootObjects().isEmpty())
        return;
    engine->rootObjects().first()->setProperty(name, value);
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
        else if (std::strcmp(arg, "--toggle-desktops") == 0)
            word = QStringLiteral("desktops");
        else if (std::strcmp(arg, "--toggle-settings") == 0)
            word = QStringLiteral("settings");
        // Idempotentes: el toggle se cierra solo si el mismo comando se entrega
        // dos veces (ack perdido + reintento). La evidencia in-guest y los
        // atajos usan `--open-settings` para no depender del estado previo.
        else if (std::strcmp(arg, "--open-settings") == 0)
            word = QStringLiteral("settings-open");
        else if (std::strcmp(arg, "--close-settings") == 0)
            word = QStringLiteral("settings-close");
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

namespace {

// Backend de diagnostico: reproduce los eventos del compositor sin KWin.
// Solo se instala con `--simulate-windows N` (pensado para --screenshot).
// La firma es la misma interfaz que usa el backend real de D-Bus, asi que lo
// que se prueba aca es el camino de datos real del modelo, no un atajo.
class SimulatedBackend : public WindowBackend
{
public:
    explicit SimulatedBackend(int count) : m_count(count) {}

    QString name() const override { return QStringLiteral("simulado"); }

    bool subscribe(const Sink &sink) override
    {
        m_sink = sink;
        return true;
    }

    bool activate(const QString &id, QString *error) override
    {
        Q_UNUSED(id)
        if (error)
            *error = QStringLiteral("backend simulado: sin compositor");
        return false;
    }

    void emitWindows()
    {
        if (!m_sink.availabilityChanged || !m_sink.windowOpened)
            return;
        m_sink.availabilityChanged(true, QString());
        static const char *const kApps[3][2] = {
            {"org.kde.kate", "kate"},
            {"org.kde.konsole", "konsole"},
            {"org.kde.dolphin", "dolphin"},
        };
        for (int i = 0; i < m_count; ++i) {
            WindowInfo info;
            info.id = QStringLiteral("sim-%1").arg(i + 1);
            const int slot = i % 3;
            info.appId = QString::fromLatin1(kApps[slot][0]);
            info.title = QStringLiteral("%1 — ventana %2")
                             .arg(QString::fromLatin1(kApps[slot][1]))
                             .arg(i + 1);
            info.active = (i == m_count - 1);
            info.pid = 4000 + i;
            m_sink.windowOpened(info);
        }
    }

private:
    int m_count = 0;
    Sink m_sink;
};

} // namespace

int main(int argc, char *argv[])
{
    if (const int controlExit = runControlCommand(argc, argv); controlExit >= 0)
        return controlExit;

    // Estilo de QtQuick.Controls: fijado ANTES de crear la aplicación porque el
    // estilo se resuelve en el primer `import QtQuick.Controls`. El shell sólo
    // instancia 4 controles (Slider en OrionSliderRow, TextField en
    // OrionTextField, 2 Button en LockScreen) y los cuatro redefinen
    // `background`/`contentItem`/`handle` con tokens de Theme.qml, así que el
    // estilo no aporta aspecto: aporta algo más importante, que el aspecto NO
    // dependa del entorno. Sin esto, un host con plasma-integration instalado
    // resuelve "Fusion" o "org.kde.desktop" y cambia métricas (grosor de borde,
    // alto mínimo de control, indicador de foco) respecto de la imagen.
    // Basic es el estilo sin adornos de Qt: el resultado es el mismo en la
    // imagen y en el laboratorio, y no exige empaquetar un estilo propio.
    // No se pisa una elección explícita del entorno (permite probar Fusion).
    if (qEnvironmentVariableIsEmpty("QT_QUICK_CONTROLS_STYLE"))
        qputenv("QT_QUICK_CONTROLS_STYLE", QByteArrayLiteral("Basic"));

    // Modo captura: se lee antes de crear la aplicación y se usa al final.
    QString screenshotDir;
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], "--screenshot") == 0) {
            screenshotDir = QString::fromLocal8Bit(argv[i + 1]);
            break;
        }
    }

    // `--simulate-windows N`: alimenta el tracker con N ventanas sinteticas.
    // Existe para poder probar la taskbar en un host sin compositor (modo
    // --screenshot + xvfb-run). No es un sondeo: el backend simulado emite
    // exactamente los mismos eventos que el de D-Bus en el guest
    // (availabilityChanged + windowOpened).
    int simulatedWindows = 0;
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], "--simulate-windows") == 0) {
            simulatedWindows = QByteArray(argv[i + 1]).toInt();
            break;
        }
    }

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
    SystemStatus status;
    NotificationServer notifications;
    LockManager lockManager;
    ShellBridge bridge;
    // Componente #10 del Desktop MVP: nombre del equipo, zona horaria y NTP
    // reales (timedatectl/hostnamectl) + preferencias del propio shell.
    SettingsService settings;
    SystemServices services;
    OrionLayerShell layerShell;
    // Escritorios virtuales: KWin es el duenio. El backend D-Bus se suscribe y
    // hace UNA lectura inicial; despues solo reacciona a eventos del compositor.
    KWinDesktopBackend desktopBackend;
    VirtualDesktops desktops;
    desktops.setBackend(&desktopBackend);
    desktops.refresh();
    // Ventanas reales para el Dock. Mismo esquema: el backend registra
    // org.orion.WindowTracker en el bus de sesion y carga el script de KWin; a
    // partir de ahi todo llega por eventos del compositor, sin sondeo.
    KWinWindowsBackend windowBackend;
    WindowTracker windows;
    // Un solo dueño del tracker: con `--simulate-windows` el backend simulado
    // sustituye al de D-Bus en vez de reemplazarlo despues. Llamar setBackend()
    // dos veces con un backend en el stack haria que el tracker libere memoria
    // que no le pertenece.
    SimulatedBackend *simulatedBackend = nullptr;
    if (simulatedWindows > 0) {
        simulatedBackend = new SimulatedBackend(simulatedWindows);
        windows.setBackend(simulatedBackend);
        diag("ventanas: backend simulado (%d ventanas)\n", simulatedWindows);
    } else {
        windows.setBackend(&windowBackend);
    }
    if (!simulatedBackend) {
        QString windowError;
        if (!windowBackend.startPublisher(&windowError)) {
            diag("ventanas: %s\n", windowError.toUtf8().constData());
        } else {
            diag("ventanas: publicador de KWin cargado (script id=%d)\n",
                 windowBackend.scriptId());
        }
    }
    // Rastro de ventanas en el log del shell: la sonda in-guest lee de aqui lo
    // que el Dock esta mostrando de verdad (no hay otro canal de evidencia).
    QObject::connect(&windows, &WindowTracker::changed, &app, [&windows]() {
        diag("ventanas: %s\n", windows.summary().toUtf8().constData());
    });
    QObject::connect(&windows, &WindowTracker::windowActivated, &app,
                     [&windowBackend](const QString &id) {
                         diag("ventanas: activada %s (via %s)\n", id.toUtf8().constData(),
                              windowBackend.activationStrategy().toUtf8().constData());
                     });
    QObject::connect(&windows, &WindowTracker::activationFailed, &app,
                     [](const QString &id, const QString &reason) {
                         diag("ventanas: fallo al activar %s: %s\n", id.toUtf8().constData(),
                              reason.toUtf8().constData());
                     });
    bridge.listen();
    // Servicio org.freedesktop.Notifications: si el bus de sesion no esta, queda
    // `available=false` y el QML lo declara; el shell no se cae por eso.
    notifications.listen();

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

    // Raiz de assets resuelta (env / imagen / monorepo). Se registra como
    // singleton C++ y NO como context property: Theme.qml es `pragma Singleton`
    // y los singletons QML no ven el contexto raiz de forma confiable.
    AssetPaths assets;
    qmlRegisterSingletonInstance("Orion.Assets", 1, 0, "AssetPaths", &assets);

    QQmlApplicationEngine engine;
    QQmlContext *context = engine.rootContext();
    context->setContextProperty(QStringLiteral("AppLauncherModel"), &launcher);
    context->setContextProperty(QStringLiteral("SessionManager"), &session);
    context->setContextProperty(QStringLiteral("SystemStatus"), &status);
    context->setContextProperty(QStringLiteral("Notifications"), &notifications);
    context->setContextProperty(QStringLiteral("LockManager"), &lockManager);
    context->setContextProperty(QStringLiteral("ShellBridge"), &bridge);
    context->setContextProperty(QStringLiteral("LayerShell"), &layerShell);
    context->setContextProperty(QStringLiteral("VirtualDesktops"), &desktops);
    context->setContextProperty(QStringLiteral("WindowTracker"), &windows);
    context->setContextProperty(QStringLiteral("Settings"), &settings);
    context->setContextProperty(QStringLiteral("SystemServices"), &services);
    context->setContextProperty(QStringLiteral("OrionVersion"), app.applicationVersion());
    // `AssetPaths` se registra ademas como singleton de `Orion.Assets`, pero los
    // QML del shell (Main, LockScreen, SettingsPanel) lo usan sin ese import y
    // Qt lo reportaba como `ReferenceError: AssetPaths is not defined`: el
    // `Image` del fondo quedaba sin `source` y el escritorio salia NEGRO
    // (medido 2026-12-13, shell-stderr.log del guest). Se publica tambien como
    // context property para que el nombre resuelva en cualquier QML sin import.
    context->setContextProperty(QStringLiteral("AssetPaths"), &assets);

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

    // Diagnostico de superficie: en la corrida 2026-12-01T16:17 el proceso del
    // shell sobrevivio los 5 minutos de la sesion y la captura del guest salio
    // uniforme (#081828), sin una sola linea de error en kwin.log ni en
    // session.log. Un shell vivo pero invisible no deja rastro si no se vuelca
    // el estado de las ventanas: tipo, visibilidad, geometria y pantalla.
    dumpWindows("tras cargar QML");
    QTimer::singleShot(3000, &app, []() { dumpWindows("a los 3s"); });

    // Degradado sin layer-shell (WSLg/weston, X11, compositores sin
    // zwlr_layer_shell_v1): las superficies son toplevels comunes y la ventana
    // del escritorio, al ser de pantalla completa, termina tapando barra y dock
    // cada vez que toma el foco. En ese entorno re-mapeamos los paneles para
    // devolverlos al frente; con layer-shell real el compositor manda y el
    // remapeo es inocuo.
    auto raisePanels = []() {
        if (orion::layershell::available())
            return;
        const QList<QWindow *> windows = QGuiApplication::topLevelWindows();
        for (QWindow *window : windows) {
            const QString title = window->title();
            const bool isPanel = title.contains(QStringLiteral("Top Bar"))
                || title.contains(QStringLiteral("Dock"));
            if (!isPanel || !window->isVisible())
                continue;
            window->setVisible(false);
            window->setVisible(true);
        }
    };

    QTimer::singleShot(1200, &app, raisePanels);
    QTimer *panelGuard = new QTimer(&app);
    panelGuard->setInterval(800);
    QObject::connect(panelGuard, &QTimer::timeout, &app, [raisePanels]() {
        // Solo cuando el escritorio quedo por encima (ventana activa = Desktop).
        QWindow *active = QGuiApplication::focusWindow();
        if (active && active->title().contains(QStringLiteral("Desktop")))
            raisePanels();
    });
    panelGuard->start();

    // Notificacion real del propio shell: pasa por el mismo camino D-Bus que
    // una externa y deja evidencia en la captura de que el servicio funciona.
    QTimer::singleShot(4000, &notifications, [&notifications, &status, &lockManager]() {
        notifications.post(QStringLiteral("ORION OS"),
                           QStringLiteral("Sesion ORION iniciada"),
                           QStringLiteral("Servidor de notificaciones activo · red: %1 · bloqueo: %2")
                               .arg(status.networkSummary(),
                                    lockManager.available() ? QStringLiteral("disponible")
                                                            : QStringLiteral("sin helper PAM")),
                           1, 15000);
    });

    if (simulatedBackend) {
        // 1.2 s: el QML ya esta cargado (la primera captura del modo
        // --screenshot se toma a los 1.5 s) y aun no se disparo.
        QTimer::singleShot(1200, &app, [simulatedBackend]() { simulatedBackend->emitWindows(); });
    }

    if (!screenshotDir.isEmpty()) {
        QDir().mkpath(screenshotDir);
        diag("modo captura en %s\n", screenshotDir.toLocal8Bit().constData());

        QTimer::singleShot(1500, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("01-escritorio"));
        });
        QTimer::singleShot(1800, &app, [&engine]() {
            setRootFlag(&engine, "launcherOpen", true);
        });
        QTimer::singleShot(2800, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("02-menu-orion"));
        });
        QTimer::singleShot(3100, &app, [&engine]() {
            setRootFlag(&engine, "launcherOpen", false);
            setRootFlag(&engine, "quickSettingsOpen", true);
        });
        QTimer::singleShot(3800, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("03-controles-rapidos"));
        });
        QTimer::singleShot(4100, &app, [&engine]() {
            setRootFlag(&engine, "quickSettingsOpen", false);
            setRootFlag(&engine, "sessionMenuOpen", true);
        });
        QTimer::singleShot(4700, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("04-menu-sesion"));
        });
        // Escritorios virtuales: la misma superficie que abre la Top Bar. Si el
        // guest no tiene KWin, el selector declara "sin KWin" en vez de inventar
        // una lista; con KWin muestra los puntos y nombres reales.
        QTimer::singleShot(5100, &app, [&engine]() {
            setRootFlag(&engine, "sessionMenuOpen", false);
            setRootFlag(&engine, "desktopSwitcherOpen", true);
        });
        QTimer::singleShot(5800, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("05-escritorios"));
        });
        // Ejercita la ESCRITURA real: pide el escritorio siguiente por el mismo
        // camino que usa la interfaz. Con un compositor presente termina en
        // Properties.Set sobre `current`; sin compositor deja el error real.
        QTimer::singleShot(6200, &app, [&desktops]() {
            const bool ok = desktops.next();
            diag("captura: escritorio siguiente ok=%d estado=%s\n", ok ? 1 : 0,
                 desktops.summary().toUtf8().constData());
        });
        QTimer::singleShot(6800, &app, [&engine]() {
            setRootFlag(&engine, "desktopSwitcherOpen", false);
            setRootFlag(&engine, "settingsOpen", true);
        });
        // Componente #10: el panel real, con el hostname, la zona y el NTP que
        // publica SettingsService en este host (sin datos inventados).
        QTimer::singleShot(7200, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("07-configuracion"));
        });
        // P4: el Dock solo prueba algo si comparte pantalla con una ventana que
        // no es suya. Se cierra el panel, se abre una app real del host y recien
        // despues se fotografia el root window completo.
        QTimer::singleShot(7600, &app, [&engine]() {
            setRootFlag(&engine, "settingsOpen", false);
            const QString launched = launchRealApp();
            diag("captura: app real=%s\n", launched.isEmpty()
                     ? "NINGUNA" : launched.toLocal8Bit().constData());
        });
        QTimer::singleShot(11600, &app, [screenshotDir]() {
            grabSurfaces(screenshotDir, QStringLiteral("08-dock-ventana-real"));
            grabScreen(screenshotDir, QStringLiteral("08-dock-ventana-real"));
            grabSurfaces(screenshotDir, QStringLiteral("06-escritorio-siguiente"));
            QCoreApplication::quit();
        });
    }

    return app.exec();
}
