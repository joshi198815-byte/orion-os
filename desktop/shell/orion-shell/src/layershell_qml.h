// ORION OS — puente para que QML configure superficies layer-shell.

#pragma once

#include <QObject>

// El tipo se registra en QML desde main.cpp con qmlRegisterUncreatableType
// (ver el comentario ahi). NO se usa QML_ELEMENT: al vivir en el mismo target
// que la ejecutable, el registro generado por qt_add_qml_module incluia el tipo
// en orion-shell_qmltyperegistrations.cpp sin el header, y la plantilla
//   qmlRegisterTypesAndRevisions<OrionLayerShell>(...)
// no compilaba ("template argument 1 is invalid"). QML necesita ver los valores
// del enum (OrionLayerShell.Background/Panel/Overlay) al pasar el rol a
// LayerShell.configure(); sin registro, Main.qml fallaba con
// "OrionLayerShell is not defined".
class OrionLayerShell : public QObject
{
    Q_OBJECT

public:
    explicit OrionLayerShell(QObject *parent = nullptr);

    enum LayerRole {
        Background = 0,
        // Panel es el rol historico: una sola superficie para barra + dock
        // cubria la pantalla entera y tapaba el escritorio, por eso ahora cada
        // banda tiene su propia superficie con reserva de su propio alto.
        Panel = 1,
        TopPanel = 1,
        Overlay = 2,
        DockPanel = 3,
        // Banda inferior derecha para el popup transitorio de notificaciones:
        // anclada a bottom+right y sin reserva, asi la superficie ocupa solo el
        // rectangulo del toast y no se come el clic del escritorio (con el rol
        // Overlay mediria 1280x800 y la zona de entrada taparia todo).
        ToastPanel = 4,
        // Overlay CON teclado, para la pantalla de bloqueo. Separado de Overlay
        // porque el grab de teclado es lo unico que diferencia las superficies
        // que se componen de las que no: con keyboard=1 el overlay de paneles
        // nunca llego a pantalla (medido in-guest 2026-12-09, syncOverlay
        // wanted=true y frame sin panel), mientras barra, dock y toast —las tres
        // con keyboard=0— se pintan siempre.
        OverlayKeyboard = 5,
    };
    Q_ENUM(LayerRole)

    // Debe llamarse antes de mostrar la ventana (Component.onCompleted con
    // visible: false). role: Background (escritorio), TopPanel (barra superior),
    // DockPanel (dock inferior) u Overlay (launcher/paneles modales).
    Q_INVOKABLE void configure(QObject *window, int role) const;
};
