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
        Panel = 1,
        Overlay = 2,
    };
    Q_ENUM(LayerRole)

    // Debe llamarse antes de mostrar la ventana (Component.onCompleted con
    // visible: false). role: Background (escritorio) o Panel (barra, dock).
    Q_INVOKABLE void configure(QObject *window, int role) const;
};
