// ORION OS — resolucion de la raiz de assets de marca.
//
// Theme.qml tenia la ruta /usr/share/orion/assets escrita a mano. Eso es
// correcto en la imagen instalada (tools/graphical/install-graphical.sh copia
// ahi el Brand Kit) pero deja el shell sin wallpaper ni logo en cualquier otro
// contexto: build local, host de desarrollo o corrida de evidencia bajo Xvfb,
// donde el resultado son tres `QML QQuickImage: Cannot open: file:///usr/share/
// orion/assets/...` y un escritorio plano, sin saber si el fallo es del shell o
// del entorno.
//
// Este objeto resuelve la raiz una sola vez, en este orden:
//   1. ORION_ASSET_ROOT (override explicito, util en CI y evidencia)
//   2. /usr/share/orion/assets (imagen instalada)
//   3. <repo>/desktop/ORION_OS_Brand_Kit + desktop/ORION_OS_Desktop_Visual_Final
//      (layout del monorepo, para correr sin instalar)
// Si ninguna existe, expone la ruta instalada igual: el shell queda sin marca
// pero informa por que, en vez de fallar en silencio.
#pragma once

#include <QObject>
#include <QString>
#include <QStringList>
#include <QUrl>

class AssetPaths : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QUrl root READ root CONSTANT)
    Q_PROPERTY(QUrl wallpaper READ wallpaper CONSTANT)
    Q_PROPERTY(QUrl symbol READ symbol CONSTANT)
    Q_PROPERTY(QUrl appIcon READ appIcon CONSTANT)
    // T2.3 (5.1): variantes de fondo. Se enumeran los archivos que existen de
    // verdad en la carpeta del fondo base; no hay lista inventada, y agregar una
    // variante es copiar un archivo, no tocar código.
    Q_PROPERTY(QStringList wallpapers READ wallpapers CONSTANT)
    Q_PROPERTY(QString source READ source CONSTANT)
    Q_PROPERTY(bool resolved READ resolved CONSTANT)

public:
    explicit AssetPaths(QObject *parent = nullptr);

    QUrl root() const { return m_root; }
    QUrl wallpaper() const;
    QUrl symbol() const;
    QUrl appIcon() const;
    QStringList wallpapers() const;
    // URL del fondo pedido. Si la variante no existe devuelve el base: el
    // escritorio nunca queda con una imagen rota por un nombre invalido.
    Q_INVOKABLE QUrl wallpaperFor(const QString &variant) const;
    QString source() const { return m_source; }
    bool resolved() const { return m_resolved; }

    // Ruta de archivo (sin esquema file://) del asset buscado en las raices
    // candidatas; devuelve la ruta instalada aunque no exista, para que el
    // mensaje de error siga siendo comparable con el de la imagen.
    static QString resolveRoot(QString *source);
    static QString findInRoots(const QString &relative);

private:
    QUrl m_root;
    QString m_source;
    bool m_resolved = false;
};
