// ORION OS — integracion opcional con wlr-layer-shell (LayerShellQt).
//
// La barra superior y el dock deben quedar por encima de las ventanas y
// reservar su espacio en el compositor. Si LayerShellQt no esta en el sistema
// de construccion, el shell sigue funcionando con ventanas ancladas (QML),
// que es lo que ocurre tambien en compositores sin layer-shell.

#pragma once

class QWindow;

namespace orion {
namespace layershell {

enum Anchor : int {
    AnchorTop = 1,
    AnchorBottom = 2,
    AnchorLeft = 4,
    AnchorRight = 8,
};

// anchors: combinacion OR de Anchor. exclusiveZone < 0 = sin reserva.
void configure(QWindow *window, int anchors, int exclusiveZone, bool keyboardInteractivity);

} // namespace layershell
} // namespace orion
