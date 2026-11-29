#include "layershell_qml.h"

#include "layershell.h"

#include <QQuickWindow>

OrionLayerShell::OrionLayerShell(QObject *parent)
    : QObject(parent)
{
}

void OrionLayerShell::configure(QObject *window, int role) const
{
    auto *quickWindow = qobject_cast<QQuickWindow *>(window);
    if (!quickWindow)
        return;

    switch (role) {
    case Background:
        // Cubre todo el escritorio y no reserva espacio.
        orion::layershell::configure(quickWindow, 0, -1, false);
        break;
    case Overlay:
        orion::layershell::configure(quickWindow, 0, 0, true);
        break;
    case Panel:
    default:
        orion::layershell::configure(quickWindow, 0, 0, false);
        break;
    }
}
