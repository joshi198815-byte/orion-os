#include "layershell.h"

#include <QWindow>

#ifdef ORION_HAVE_LAYERSHELLQT
#include <LayerShellQt/Window>
#endif

namespace orion {
namespace layershell {

void configure(QWindow *window, int anchors, int exclusiveZone, bool keyboardInteractivity)
{
    if (!window)
        return;

#ifdef ORION_HAVE_LAYERSHELLQT
    LayerShellQt::Window *layer = LayerShellQt::Window::get(window);
    if (!layer)
        return;

    layer->setLayer(LayerShellQt::Window::LayerTop);
    layer->setAnchors(static_cast<LayerShellQt::Window::Anchors>(anchors));
    layer->setExclusiveZone(exclusiveZone);
    layer->setKeyboardInteractivity(keyboardInteractivity
                                        ? LayerShellQt::Window::KeyboardInteractivityOnDemand
                                        : LayerShellQt::Window::KeyboardInteractivityNone);
    layer->setCloseOnDismissed(false);
#else
    (void)anchors;
    (void)exclusiveZone;
    (void)keyboardInteractivity;
#endif
}

} // namespace layershell
} // namespace orion
