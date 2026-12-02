#include "layershell.h"

#include <QDebug>
#include <QGuiApplication>
#include <QScreen>
#include <QSize>
#include <QWindow>

#ifdef ORION_HAVE_LAYERSHELLQT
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
    layer->setLayer(isBackground ? LayerShellQt::Window::LayerBackground
                                 : LayerShellQt::Window::LayerTop);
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

} // namespace layershell
} // namespace orion
