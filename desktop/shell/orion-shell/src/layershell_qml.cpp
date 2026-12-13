#include "layershell_qml.h"

#include "layershell.h"

#include <QQuickWindow>
#include <QGuiApplication>
#include <QScreen>

OrionLayerShell::OrionLayerShell(QObject *parent)
    : QObject(parent)
{
}

namespace {

// Alto de reserva de cada banda cuando el QWindow todavia no fue dimensionado
// por QML. Reservar 0 con los cuatro bordes anclados hacia que la superficie
// cubriera la pantalla entera y tapara el escritorio.
constexpr int kDefaultTopBarHeight = 34;
constexpr int kDefaultDockHeight = 64;

// Un panel con los cuatro bordes anclados ocupa toda la pantalla. La barra usa
// top+left+right y el dock bottom+left+right: los lados opuestos anclados son
// lo que le da ancho completo sin altura completa.
constexpr int kAnchorsTop = static_cast<int>(orion::layershell::AnchorTop)
    | static_cast<int>(orion::layershell::AnchorLeft)
    | static_cast<int>(orion::layershell::AnchorRight);
constexpr int kAnchorsDock = static_cast<int>(orion::layershell::AnchorBottom)
    | static_cast<int>(orion::layershell::AnchorLeft)
    | static_cast<int>(orion::layershell::AnchorRight);
// Toast: esquina inferior derecha. Dos bordes contiguos (no opuestos) fijan una
// posicion y dejan que el tamano lo mande el QWindow; si se anclaran los dos
// lados del mismo eje el rectangulo se estiraria de borde a borde.
constexpr int kAnchorsToast = static_cast<int>(orion::layershell::AnchorBottom)
    | static_cast<int>(orion::layershell::AnchorRight);
// Overlay: los cuatro bordes. Declararlos explicitos es lo que diferencia a las
// superficies que el compositor compone de las que no.
constexpr int kAnchorsFull = static_cast<int>(orion::layershell::AnchorTop)
    | static_cast<int>(orion::layershell::AnchorBottom)
    | static_cast<int>(orion::layershell::AnchorLeft)
    | static_cast<int>(orion::layershell::AnchorRight);

// Tamano del output que aloja la ventana. Ultimo recurso 1920x1080 para no
// anunciar nunca un eje en 0 al compositor.
QSize outputSize(const QQuickWindow *window)
{
    const QScreen *screen = window ? window->screen() : nullptr;
    if (!screen)
        screen = QGuiApplication::primaryScreen();
    if (screen && !screen->geometry().isEmpty())
        return screen->geometry().size();
    return QSize(1920, 1080);
}

} // namespace

void OrionLayerShell::configure(QObject *window, int role) const
{
    auto *quickWindow = qobject_cast<QQuickWindow *>(window);
    if (!quickWindow)
        return;

    // REGLA DURA del protocolo wlr-layer-shell: nunca se anuncia un tamano 0.
    // KWin responde a una superficie de ancho 0 con
    //   `error 1: the layer surface has a width of 0 but its anchor doesn't
    //    include the left and the right screen edge`
    // y cierra la conexion Wayland COMPLETA del cliente: el shell sale con 255
    // y la sesion entera cae a consola (evidencia: ctx del 14:56 en
    // docs/evidence/phase4-virgl/guest-session-report.txt). Antes se dejaba el
    // ancho en 0 a proposito "para que lo fije el compositor"; eso es
    // precisamente lo que mataba la sesion.
    const QSize out = outputSize(quickWindow);
    const int fallbackHeight = (role == DockPanel) ? kDefaultDockHeight : kDefaultTopBarHeight;
    // El ancho lo manda el output SIEMPRE, no solo cuando la ventana nace sin
    // tamano. KWin crea la salida en el modo del firmware (640x480) y despues
    // aplica el EDID (1280x800): si el ancho se queda en el valor del primer
    // configure, la barra y el dock ocupan media pantalla. Medido en
    // docs/evidence/desktop-mvp/dock-favs-1280/guest-probe.txt (geo=640x28 y
    // 640x56 sobre una pantalla de 1280x800).
    const bool fullSurface = (role == Background || role == Overlay);
    // El toast manda su propio tamano (es un rectangulo chico en una esquina):
    // forzarlo al ancho del output lo convertiria en una banda que cruza la
    // pantalla y bloquea clics.
    const bool ownSize = (role == ToastPanel);

    // El escritorio (rol Background) se configura con keyboard=false y sin
    // reserva. Evidencia: la medicion in-guest registrada en layershell_qml.h:37-43
    // muestra que las superficies con keyboard=1 NUNCA llegan a pantalla,
    // mientras barra, dock y toast (keyboard=0) se pintan siempre. El sintoma
    // medido el 2026-12-13 fue exactamente ese: el Image del fondo en
    // status=Ready 1920x1080, la ventana con visible=true y geo=1280x800, y el
    // frame NEGRO (lum 0.0006) salvo barra y dock. Se fija antes del switch para
    // que valga sin depender de la rama.
    if (role == Background) {
        orion::layershell::configure(quickWindow, kAnchorsFull, -1, false);
        return;
    }
    const int targetWidth = ownSize
        ? (quickWindow->width() > 0 ? quickWindow->width() : out.width())
        : out.width();
    int targetHeight = quickWindow->height() > 0 ? quickWindow->height() : fallbackHeight;
    if (fullSurface)
        targetHeight = out.height();
    if (quickWindow->width() != targetWidth)
        quickWindow->setWidth(targetWidth);
    if (quickWindow->height() != targetHeight)
        quickWindow->setHeight(targetHeight > 0 ? targetHeight : fallbackHeight);

    switch (role) {
    case Background:
        // Cubre todo el escritorio y no reserva espacio (exclusiveZone < 0).
        orion::layershell::configure(quickWindow, 0, -1, false);
        break;
    case Overlay:
        // Capa superior a pantalla completa y sin reserva. Anclajes explicitos
        // (los cuatro bordes): es lo mismo que hacen la barra y el dock, las
        // unicas superficies que se ven de forma fiable. Anunciar el rol sin
        // anclajes dejaba la superficie sin componer.
        orion::layershell::configure(quickWindow, kAnchorsFull, -1, false);
        break;
    case OverlayKeyboard:
        // Igual que Overlay pero reclamando el teclado: solo la pantalla de
        // bloqueo lo necesita.
        orion::layershell::configure(quickWindow, kAnchorsFull, -1, true);
        break;
    case TopPanel:
    default: {
        // Banda superior: anclada a top+left+right y reservando su propio alto.
        // Nunca los cuatro bordes: eso convierte el panel en pantalla completa.
        const int height = quickWindow->height() > 0 ? quickWindow->height()
                                                     : kDefaultTopBarHeight;
        orion::layershell::configure(quickWindow, kAnchorsTop, height, false);
        break;
    }
    case DockPanel: {
        // Dock inferior: anclado a bottom+left+right, reserva su alto y queda
        // fuera del area util como una banda mas del escritorio.
        const int height = quickWindow->height() > 0 ? quickWindow->height()
                                                     : kDefaultDockHeight;
        orion::layershell::configure(quickWindow, kAnchorsDock, height, false);
        break;
    }
    case ToastPanel: {
        // Toast: ancho y alto del propio toast (no del output), sin reserva de
        // espacio y sin teclado. Una superficie del tamano del aviso es lo que
        // evita que el popup bloquee clics sobre el escritorio.
        orion::layershell::configure(quickWindow, kAnchorsToast, 0, false);
        break;
    }
    }
}
