#include "assetpaths.h"

#include <QDir>
#include <QFileInfo>
#include <QStringList>

#ifndef ORION_REPO_ROOT
// Sin la definicion de CMake (build manual del .cpp suelto) se asume el layout
// del monorepo relativo al cwd; el peor caso es "no resuelto", que se reporta.
#define ORION_REPO_ROOT "."
#endif

namespace {

constexpr const char *kInstalledRoot = "/usr/share/orion/assets";
constexpr const char *kRepoWallpaper =
    "desktop/ORION_OS_Desktop_Visual_Final/assets/ORION_OS_Wallpaper_Base.svg";
constexpr const char *kRepoSymbol = "desktop/ORION_OS_Brand_Kit/01_Logos/ORION_Simbolo.svg";
constexpr const char *kRepoAppIcon = "desktop/ORION_OS_Brand_Kit/01_Logos/ORION_Simbolo_800px.png";
constexpr const char *kInstalledAppIcon = "/usr/share/icons/hicolor/64x64/apps/orion.png";

bool isFile(const QString &path)
{
    return !path.isEmpty() && QFileInfo(path).isFile();
}

QUrl fileUrl(const QString &path)
{
    return QUrl::fromLocalFile(path);
}

} // namespace

AssetPaths::AssetPaths(QObject *parent)
    : QObject(parent)
{
    QString source;
    const QString root = resolveRoot(&source);
    m_root = fileUrl(root);
    m_source = source;
    // `root` puede ser la ruta instalada mientras wallpaper/symbol salen del
    // brand kit del monorepo (layout distinto: logos/ y assets/ separados), asi
    // que el estado real se mide sobre los assets resueltos, no sobre `root`.
    m_resolved = QFileInfo(wallpaper().toLocalFile()).isFile()
        && QFileInfo(symbol().toLocalFile()).isFile();
    if (m_resolved && m_source == QStringLiteral("sin resolver"))
        m_source = QStringLiteral("fallback-brand-kit");

    // Una linea al arranque: sin esto, un escritorio sin fondo obliga a adivinar
    // si el problema es del shell o de la ruta de los assets.
    qInfo("orion-shell: assets source=%s root=%s wallpaper=%s resolved=%d",
          qUtf8Printable(m_source), qUtf8Printable(root),
          qUtf8Printable(wallpaper().toLocalFile()), m_resolved ? 1 : 0);
}

QString AssetPaths::resolveRoot(QString *source)
{
    // 1. Override explicito: CI, evidencia y hosts donde los assets se montan
    //    en otra ruta. Se respeta aun si no existe, para que el error nombre la
    //    ruta que el operador pidio y no otra.
    const QByteArray env = qgetenv("ORION_ASSET_ROOT");
    if (!env.isEmpty()) {
        if (source)
            *source = QStringLiteral("ORION_ASSET_ROOT");
        return QString::fromLocal8Bit(env);
    }

    // 2. Imagen instalada (install-graphical.sh + assets.map).
    if (QFileInfo::exists(QString::fromLatin1(kInstalledRoot))) {
        if (source)
            *source = QStringLiteral("instalado");
        return QString::fromLatin1(kInstalledRoot);
    }

    // 3. Monorepo: se compila a cualquier build dir, asi que la raiz del repo
    //    se hornea en el binario. Sin esto, correr el shell desde un build local
    //    deja el escritorio sin fondo y sin logo.
    const QDir repo(QString::fromLatin1(ORION_REPO_ROOT));
    const QString repoRoot = repo.absolutePath() + QStringLiteral("/share/orion/assets");
    if (QFileInfo::exists(repoRoot)) {
        if (source)
            *source = QStringLiteral("repo");
        return repoRoot;
    }

    if (source)
        *source = QStringLiteral("sin resolver");
    return QString::fromLatin1(kInstalledRoot);
}

QString AssetPaths::findInRoots(const QString &relative)
{
    const QStringList candidates = {
        qEnvironmentVariable("ORION_ASSET_ROOT"),
        QString::fromLatin1(kInstalledRoot),
        QDir(QString::fromLatin1(ORION_REPO_ROOT)).absolutePath()
            + QStringLiteral("/share/orion/assets"),
    };
    for (const QString &candidate : candidates) {
        if (candidate.isEmpty())
            continue;
        const QString path = candidate + QLatin1Char('/') + relative;
        if (isFile(path))
            return path;
    }
    return QString();
}

// Extensiones que el shell puede mostrar como fondo. El Brand Kit entrega SVG;
// los PNG/JPG estan aceptados porque una foto de usuario tambien es un fondo.
QStringList wallpaperExtensions()
{
    return {QStringLiteral("*.svg"), QStringLiteral("*.png"), QStringLiteral("*.jpg")};
}

// Carpeta real donde vive el fondo base: `assets/wallpapers` en la imagen
// instalada, `desktop/ORION_OS_Desktop_Visual_Final/assets` en el monorepo.
// Se deduce del propio fondo base para no duplicar la lista de raices.
QString wallpapersDir(const QUrl &base)
{
    const QString local = base.toLocalFile();
    if (local.isEmpty())
        return QString();
    return QFileInfo(local).absolutePath();
}

QUrl AssetPaths::wallpaper() const
{
    const QString installed = findInRoots(QStringLiteral("wallpapers/ORION_OS_Wallpaper_Base.svg"));
    if (!installed.isEmpty())
        return fileUrl(installed);
    const QString repo = QDir(QString::fromLatin1(ORION_REPO_ROOT)).absoluteFilePath(
        QString::fromLatin1(kRepoWallpaper));
    return fileUrl(isFile(repo) ? repo : m_root.toLocalFile()
                                            + QStringLiteral("/wallpapers/ORION_OS_Wallpaper_Base.svg"));
}

QStringList AssetPaths::wallpapers() const
{
    const QDir dir(wallpapersDir(wallpaper()));
    QStringList names;
    if (!dir.exists())
        return names;
    const QFileInfoList files =
        dir.entryInfoList(wallpaperExtensions(), QDir::Files, QDir::Name);
    for (const QFileInfo &info : files) {
        const QString stem = info.completeBaseName();
        if (!stem.isEmpty() && !names.contains(stem))
            names << stem;
    }
    return names;
}

QUrl AssetPaths::wallpaperFor(const QString &variant) const
{
    const QString stem = variant.trimmed();
    // El nombre viene de un archivo, no de una ruta: se rechaza cualquier cosa
    // que intente salir de la carpeta de fondos.
    const bool safe = !stem.isEmpty() && !stem.contains(QLatin1Char('/'))
                      && !stem.contains(QLatin1Char('\\'))
                      && !stem.contains(QStringLiteral(".."));
    if (safe) {
        const QDir dir(wallpapersDir(wallpaper()));
        for (const QString &pattern : wallpaperExtensions()) {
            const QString ext = QString(pattern).mid(1); // "*.svg" -> ".svg"
            const QString candidate = dir.filePath(stem + ext);
            if (QFileInfo(candidate).isFile())
                return QUrl::fromLocalFile(candidate);
        }
    }
    return wallpaper();
}

QUrl AssetPaths::symbol() const
{
    const QString installed = findInRoots(QStringLiteral("logos/ORION_Simbolo.svg"));
    if (!installed.isEmpty())
        return fileUrl(installed);
    const QString repo = QDir(QString::fromLatin1(ORION_REPO_ROOT)).absoluteFilePath(
        QString::fromLatin1(kRepoSymbol));
    return fileUrl(isFile(repo) ? repo : m_root.toLocalFile()
                                            + QStringLiteral("/logos/ORION_Simbolo.svg"));
}

QUrl AssetPaths::appIcon() const
{
    // Icono de aplicacion: en la imagen lo instala assets.map en hicolor; fuera
    // de ella se usa el logo del brand kit en PNG para no quedar sin icono.
    if (isFile(QString::fromLatin1(kInstalledAppIcon)))
        return fileUrl(QString::fromLatin1(kInstalledAppIcon));
    const QString installed = findInRoots(QStringLiteral("logos/ORION_Simbolo_800px.png"));
    if (!installed.isEmpty())
        return fileUrl(installed);
    const QString repo = QDir(QString::fromLatin1(ORION_REPO_ROOT)).absoluteFilePath(
        QString::fromLatin1(kRepoAppIcon));
    if (isFile(repo))
        return fileUrl(repo);
    return symbol();
}
