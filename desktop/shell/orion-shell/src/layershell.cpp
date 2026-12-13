#include "layershell.h"

#include <QDebug>
#include <QGuiApplication>
#include <QPointer>
#include <QScreen>
#include <QSize>
#include <QTimer>
#include <QWindow>

#include <cstdio>

#ifdef ORION_HAVE_LAYERSHELLQT
#include <LayerShellQt/Shell>
#include <LayerShellQt/Window>
#endif

namespace orion {
namespace layershell {
namespace {

static constexpr int kTop = static_cast<int>(AnchorTop);
static constexpr int kBottom = static_cast<int>(AnchorBottom);
static constexpr int kLeft = static_cast<int>(AnchorLeft);
static constexpr int kRight = static_cast<int>(AnchorRight);
static constexpr int AnchorAll = kTop | kBottom | kLeft | kRight;
static constexpr int FallbackWidth = 1920;
static constexpr int FallbackHeight = 1080;

QSize outputSize(const QWindow *window)
{
    const QScreen *screen =
        (window && window->screen()) ? window->screen() : QGuiApplication::primaryScreen();
    if (screen && !screen->geometry().isEmpty())
        return screen->geometry().size();
    return QSize(FallbackWidth, FallbackHeight);
}

// Anchors legales para el tamano actual. Un eje en 0 solo es valido si ambos
// bordes opuestos estan anclados; si no, el compositor cierra la conexion con
// `error 1: the layer surface has a width of 0 but its anchor doesn't include
// the left and the right screen edge` y se lleva toda la sesion por delante.
int completeAnchors(int anchors, const QSize &size)
{
    if (anchors == 0)
        anchors = AnchorAll;
    if (size.width() <= 0 && !((anchors & kLeft) && (anchors & kRight)))
        anchors |= kLeft | kRight;
    if (size.height() <= 0 && !((anchors & kTop) && (anchors & kBottom)))
        anchors |= kTop | kBottom;
    return anchors;
}

// El tamano de la superficie sale del QWindow. Si todavia no fue dimensionado
// se toma el del output: nunca se anuncia 0 al compositor.
void ensureSized(QWindow *window)
{
    const QSize screenSize = outputSize(window);
    if (window->width() <= 0)
        window->setWidth(screenSize.width());
    if (window->height() <= 0)
        window->setHeight(screenSize.height());
}

} // namespace

void configure(QWindow *window, int anchors, int exclusiveZone, bool keyboardInteractivity)
{
    if (!window)
        return;

    // Sin protocolo de layer-shell no hay compositor que ancle nada: el
    // anclaje es geometria explicita (WSLg/weston, X11).
    if (!available()) {
        applyFallbackGeometry(window, anchors, exclusiveZone);
        return;
    }

#ifdef ORION_HAVE_LAYERSHELLQT
    LayerShellQt::Window *layer = LayerShellQt::Window::get(window);
    if (!layer)
        return;

    ensureSized(window);
    // Doble seguro: ensureSized() puede no haber cambiado nada si el QWindow
    // informa un tamano valido pero el output aun no esta listo. Un eje en 0
    // con el anclaje incompleto hace que KWin cierre la conexion del cliente y
    // con ella la sesion (ver el comentario de completeAnchors).
    if (window->width() <= 0 || window->height() <= 0)
        window->resize(outputSize(window));

    const int resolvedAnchors = completeAnchors(anchors, window->size());
    // Traza obligatoria: el unico error que mata la sesion entera es
    // `the layer surface has a width of 0 but its anchor doesn't include the
    // left and the right screen edge`. Sin este log no se sabe que superficie
    // lo provoca (barra, dock, overlay o fondo), porque KWin solo informa el
    // id del objeto protocolo. Con role+anchors+tamano en el log, el primer
    // fallo es identificable sin adivinar.
    qInfo("orion layerv1: anchors=%d size=%dx%d resolved=%d exclusive=%d keyboard=%d",
          anchors, window->width(), window->height(), resolvedAnchors, exclusiveZone,
          keyboardInteractivity ? 1 : 0);

    const bool isBackground = (exclusiveZone < 0);

    // Capa del escritorio, configurable por entorno para poder medir las tres
    // sin reconstruir la imagen tres veces:
    //   ORION_DESKTOP_LAYER=bottom (default) | top | background
    // Contexto medido (2026-12-13): con `Background` el frame in-guest salia
    // negro Y la barra superior no aparecia; con `Bottom` la barra aparece pero
    // el escritorio sigue sin componerse:
    //   win=... visible=1 expuesta=0 geo=1280x800+0+0 pantalla=Virtual-1
    //            titulo=ORION Desktop
    //   qml: wallpaper source=...1920x1080.jpg status=1 size=1920x1080
    // El archivo carga y la ventana esta en el output correcto; lo que falta es
    // que el compositor la EXPONGA. Un QQuickWindow no expuesta no renderiza, y
    // eso explica un frame negro puro (lum=0.0006, ni el color de Theme).
    // En sway/pixman el mismo binario si queda expuesto (COMPUESTO=SI), asi que
    // la variable sirve para separar "capa equivocada" de "compositor no expone".
    LayerShellQt::Window::Layer desktopLayer = LayerShellQt::Window::LayerBottom;
    const QByteArray layerEnv = qgetenv("ORION_DESKTOP_LAYER").toLower();
    if (layerEnv == "top")
        desktopLayer = LayerShellQt::Window::LayerTop;
    else if (layerEnv == "background")
        desktopLayer = LayerShellQt::Window::LayerBackground;

    layer->setLayer(isBackground ? desktopLayer : LayerShellQt::Window::LayerTop);
    // El tamano y el anclaje se aplican antes de exponer la superficie: el
    // orden inverso deja una ventana en la que el compositor ve anchors sin
    // tamano (o al reves) durante el primer commit.
    layer->setExclusiveZone(exclusiveZone);
    layer->setKeyboardInteractivity(keyboardInteractivity
                                        ? LayerShellQt::Window::KeyboardInteractivityOnDemand
                                        : LayerShellQt::Window::KeyboardInteractivityNone);
    layer->setCloseOnDismissed(false);
    layer->setAnchors(static_cast<LayerShellQt::Window::Anchors>(resolvedAnchors));
#else
    (void)anchors;
    (void)exclusiveZone;
    (void)keyboardInteractivity;
#endif
}

namespace {

// Posicion de respaldo para compositores sin zwlr_layer_shell_v1 (WSLg/weston,
// X11). Sin esto la superficie queda donde el compositor la ponga: medido en
// WSLg con QT_QPA_PLATFORM=xcb, la barra de 1680x96 aparecio en y=241, encima de
// la ventana de xterm. El sintoma es "el shell flota sobre las apps" (§bug de
// convivencia con ventanas reales).
QRect anchoredRect(const QWindow *window, int anchors, int exclusiveZone)
{
    const QScreen *screen = (window && window->screen()) ? window->screen()
                                                        : QGuiApplication::primaryScreen();
    if (!screen)
        return {};

    const QRect avail = screen->geometry();
    QSize size = window->size();
    if (size.width() <= 0 || size.height() <= 0)
        size = window->size().isEmpty() ? outputSize(window) : size;

    const bool hasLeft = anchors & AnchorLeft;
    const bool hasRight = anchors & AnchorRight;
    const bool hasTop = anchors & AnchorTop;
    const bool hasBottom = anchors & AnchorBottom;
    const bool completeX = hasLeft && hasRight;
    const bool completeY = hasTop && hasBottom;

    // Anchors horizontales incompletos = superficie no estirable en X: el
    // ancho lo decide el contenido, igual que en layer-shell.
    int width = completeX ? avail.width() : size.width();
    int height = completeY ? avail.height() : size.height();
    if (width <= 0)
        width = avail.width();
    if (height <= 0)
        height = avail.height();

    int x = hasLeft ? avail.left() : (hasRight ? avail.right() - width + 1 : avail.center().x() - width / 2);
    int y;
    if (hasTop)
        y = avail.top();
    else if (hasBottom)
        y = avail.bottom() - height + 1;
    else
        y = avail.center().y() - height / 2;

    // exclusiveZone > 0 = la superficie reserva su franja: en layer-shell el
    // compositor encoge el area de las demas; sin protocolo no hay a quien
    // pedirselo, asi que al menos no se solapa con la pantalla util.
    const int zone = exclusiveZone > 0 ? exclusiveZone : 0;
    if (zone > 0 && hasTop && hasBottom)
        height = qMax(0, height - 2 * zone);

    return QRect(QPoint(x, y), QSize(width, height));
}

} // namespace

void applyFallbackGeometry(QWindow *window, int anchors, int exclusiveZone)
{
    if (!window)
        return;
    const QRect target = anchoredRect(window, anchors, exclusiveZone);
    if (!target.isValid() || target.isEmpty())
        return;

    // WSLg/xcb: la superficie es un toplevel X11 y el XWM la recoloca (medido
    // y=241 con la barra de 96 px). Pedirle al WM que no la gestione es lo
    // unico que hace respetar la geometria: sin WM el cliente manda y el
    // panel queda pegado al borde en vez de flotando sobre las apps.
    const bool onXcb = QGuiApplication::platformName().contains(QStringLiteral("xcb"),
                                                              Qt::CaseInsensitive);
    if (onXcb && !window->property("orionBypassWm").toBool()) {
        // El escritorio (exclusiveZone < 0) se deja gestionado: es la ventana
        // que pinta el fondo bajo las apps ajenas, y con override-redirect el
        // servidor X deja el root sin contenido (medido: grabWindow(0) devolvio
        // un PNG negro de 5 KB). Barras y dock si necesitan bypass: sin el, el
        // WM las recoloca (medido y=241 para una barra de 96 px).
        const bool isBackground = exclusiveZone < 0;
        if (!isBackground) {
            window->setFlag(Qt::X11BypassWindowManagerHint, true);
            window->setFlag(Qt::WindowStaysOnTopHint, true);
        }
        window->setProperty("orionBypassWm", true);
        std::fprintf(stderr, "orion fallback-geom: bypass WM %s (%s)\n",
                     isBackground ? "no" : "si",
                     isBackground ? "fondo, gestionado" : "panel, stays-on-top");
        std::fflush(stderr);
    }

    // El setGeometry previo al show se pierde si el WM recoloca: se aplica
    // ahora y se re-aplica cuando la ventana ya esta expuesta.
    const bool isBackground = exclusiveZone < 0;
    auto apply = [isBackground](QPointer<QWindow> guard, QRect rect) {
        if (!guard)
            return;
        if (guard->geometry() != rect)
            guard->setGeometry(rect);
        // El escritorio queda debajo de las ventanas ajenas; los paneles,
        // encima. Sin layer-shell nadie hace ese apilado por nosotros.
        if (isBackground)
            guard->lower();
        else
            guard->raise();
        const QRect real = guard->geometry();
        std::fprintf(stderr, "orion fallback-geom: pide=%dx%d+%d+%d real=%dx%d+%d+%d\n",
                     rect.width(), rect.height(), rect.x(), rect.y(),
                     real.width(), real.height(), real.x(), real.y());
        std::fflush(stderr);
    };

    apply(window, target);
    QTimer::singleShot(0, window, [apply, window, target]() { apply(window, target); });
    QTimer::singleShot(120, window, [apply, window, target]() { apply(window, target); });
    QTimer::singleShot(800, window, [apply, window, target]() { apply(window, target); });
}

bool available()
{
#ifdef ORION_HAVE_LAYERSHELLQT
    // Ojo: LayerShellQt no expone una consulta del protocolo; `useLayerShell()`
    // es un setter (void), no un predicado. Lo unico comprobable desde el
    // cliente es la plataforma. Por eso queda un override explicito para el
    // caso conocido de WSLg/weston, que es Wayland sin zwlr_layer_shell_v1.
    const QByteArray forced = qgetenv("ORION_LAYER_SHELL");
    if (!forced.isEmpty())
        return forced != QByteArrayLiteral("0");
    return QGuiApplication::platformName().contains(QStringLiteral("wayland"),
                                                   Qt::CaseInsensitive);
#else
    return false;
#endif
}

} // namespace layershell
} // namespace orion
