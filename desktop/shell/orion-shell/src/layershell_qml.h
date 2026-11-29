// ORION OS — puente para que QML configure superficies layer-shell.

#pragma once

#include <QObject>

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
