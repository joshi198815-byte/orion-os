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

// Ancla la superficie a mano cuando no hay zwlr_layer_shell_v1 (WSLg/weston,
// X11). Sin esto la ventana queda donde el compositor la ponga y el shell se
// dibuja encima de las apps reales en vez de en el borde de la pantalla.
void applyFallbackGeometry(QWindow *window, int anchors, int exclusiveZone = 0);

// true solo si la integracion esta compilada Y el compositor habla
// zwlr_layer_shell_v1. Cuando es false las superficies quedan como toplevels
// comunes (WSLg/weston, X11): la barra y el dock necesitan el re-mapeo de
// respaldo de main.cpp o la ventana del escritorio los tapa.
bool available();

} // namespace layershell
} // namespace orion
