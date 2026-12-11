// ORION OS — Configuración del sistema (implementación).
//
// Fuentes reales, en este orden:
//   nombre   : QSysInfo::machineHostName() (kernel) + /etc/hostname (estático)
//   zona     : timedatectl show -p Timezone --value → enlace de /etc/localtime
//              → /etc/timezone
//   NTP      : timedatectl show -p NTP --value → salida de timedatectl
//   catálogo : /usr/share/zoneinfo/zone.tab
//
// Escrituras: `hostnamectl set-hostname` y `timedatectl set-timezone|set-ntp`.
// En la sesión de usuario esas operaciones pueden requerir polkit; si el
// sistema las rechaza, `lastError` lleva el stderr REAL del comando y la UI lo
// muestra. Nunca se reporta éxito que el sistema no confirmó.

#include "settingsservice.h"

#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>
#include <QSaveFile>
#include <QStandardPaths>
#include <QStringList>
#include <QSysInfo>
#include <QTextStream>

namespace {
// 5.3 del maestro: el dock es configurable, pero dentro de limites. Un factor
// fuera de estos rangos deja el dock mas alto que el area util o lo vuelve
// ilegible; la superficie layer-shell se cerraria y con ella la sesion.
constexpr qreal kDockScaleMin = 0.70;
constexpr qreal kDockScaleMax = 1.60;
constexpr qreal kDockSpacingMin = 0.50;
constexpr qreal kDockSpacingMax = 2.00;

// 5.3 del maestro: el dock es una superficie horizontal (`Dock.qml` arma un
// Row). Aceptar "left"/"right" produciria un dock mas ancho que la pantalla y
// KWin cerraria la conexion; la allowlist es cerrada y se rechaza con motivo.
const QStringList kDockPositions{QStringLiteral("bottom"), QStringLiteral("top")};
} // namespace

namespace {

constexpr int kCommandTimeoutMs = 4000;

// Ejecuta un comando del sistema. Sin shell de por medio: los argumentos van
// como lista, así un nombre de host con caracteres raros no puede inyectar.
bool runCommand(const QString &program, const QStringList &args, QString *out,
                QString *errorOut)
{
    if (QStandardPaths::findExecutable(program).isEmpty()) {
        if (errorOut)
            *errorOut = QStringLiteral("%1 no está instalado").arg(program);
        return false;
    }

    QProcess process;
    process.setProgram(program);
    process.setArguments(args);
    process.start();
    if (!process.waitForStarted(kCommandTimeoutMs)) {
        if (errorOut)
            *errorOut = QStringLiteral("%1 no arrancó").arg(program);
        return false;
    }
    if (!process.waitForFinished(kCommandTimeoutMs)) {
        process.kill();
        process.waitForFinished(500);
        if (errorOut)
            *errorOut = QStringLiteral("%1 no respondió en %2 ms")
                            .arg(program)
                            .arg(kCommandTimeoutMs);
        return false;
    }

    const QString stdoutText = QString::fromUtf8(process.readAllStandardOutput()).trimmed();
    const QString stderrText = QString::fromUtf8(process.readAllStandardError()).trimmed();
    if (out)
        *out = stdoutText;
    if (process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0) {
        if (errorOut) {
            *errorOut = stderrText.isEmpty()
                ? QStringLiteral("%1 terminó con código %2").arg(program).arg(process.exitCode())
                : stderrText;
        }
        return false;
    }
    return true;
}

QString readTextFile(const QString &path)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly | QIODevice::Text))
        return QString();
    QTextStream stream(&file);
    return stream.readAll().trimmed();
}

} // namespace

SettingsService::SettingsService(QObject *parent)
    : QObject(parent)
{
    loadPreferences();
    reloadSystem();
}

// --- Lectura del sistema -----------------------------------------------------

QString SettingsService::machineName() const { return m_machineName; }
QString SettingsService::staticHostname() const { return m_staticHostname; }
QString SettingsService::timezone() const { return m_timezone; }
bool SettingsService::ntpEnabled() const { return m_ntp; }
QString SettingsService::systemSummary() const { return m_systemSummary; }
QStringList SettingsService::availableTimezones() const { return m_timezones; }

QString SettingsService::readStaticHostname() const
{
    const QString fromFile = readTextFile(QStringLiteral("/etc/hostname"));
    if (!fromFile.isEmpty() && fromFile.compare(QStringLiteral("localhost"), Qt::CaseInsensitive) != 0)
        return fromFile;
    return QSysInfo::machineHostName();
}

QString SettingsService::readTimezone() const
{
    QString zone;
    if (runCommand(QStringLiteral("timedatectl"),
                   {QStringLiteral("show"), QStringLiteral("-p"), QStringLiteral("Timezone"),
                    QStringLiteral("--value")},
                   &zone, nullptr)
        && !zone.isEmpty()) {
        return zone;
    }

    const QFileInfo link(QStringLiteral("/etc/localtime"));
    if (link.isSymLink()) {
        const QString target = link.symLinkTarget();
        const int index = target.indexOf(QStringLiteral("zoneinfo/"));
        if (index >= 0)
            return target.mid(index + 9);
    }

    const QString fromFile = readTextFile(QStringLiteral("/etc/timezone"));
    return fromFile.isEmpty() ? QStringLiteral("desconocida") : fromFile;
}

bool SettingsService::readNtp() const
{
    QString value;
    if (runCommand(QStringLiteral("timedatectl"),
                   {QStringLiteral("show"), QStringLiteral("-p"), QStringLiteral("NTP"),
                    QStringLiteral("--value")},
                   &value, nullptr)) {
        return value.compare(QStringLiteral("yes"), Qt::CaseInsensitive) == 0;
    }

    QString full;
    if (runCommand(QStringLiteral("timedatectl"), {}, &full, nullptr)) {
        const QRegularExpression re(QStringLiteral("NTP service:\\s*(\\w+)"));
        const auto match = re.match(full);
        if (match.hasMatch())
            return match.captured(1).compare(QStringLiteral("active"), Qt::CaseInsensitive) == 0;
    }
    return false;
}

QStringList SettingsService::readCapabilities() const
{
    QStringList list;
    if (!QStandardPaths::findExecutable(QStringLiteral("timedatectl")).isEmpty())
        list << QStringLiteral("hora y zona horaria");
    if (!QStandardPaths::findExecutable(QStringLiteral("hostnamectl")).isEmpty())
        list << QStringLiteral("nombre del equipo");
    if (QFileInfo::exists(QStringLiteral("/usr/share/zoneinfo/zone.tab")))
        list << QStringLiteral("catálogo de zonas");
    if (list.isEmpty())
        list << QStringLiteral("sin timedatectl ni hostnamectl: sólo lectura");
    return list;
}

QStringList SettingsService::readTimezones() const
{
    QStringList zones;
    QFile file(QStringLiteral("/usr/share/zoneinfo/zone.tab"));
    if (file.open(QIODevice::ReadOnly | QIODevice::Text)) {
        QTextStream stream(&file);
        while (!stream.atEnd()) {
            const QString line = stream.readLine();
            if (line.isEmpty() || line.startsWith(QLatin1Char('#')))
                continue;
            const QStringList fields = line.split(QLatin1Char('\t'));
            if (fields.size() >= 3)
                zones << fields.at(2);
        }
    }
    if (zones.isEmpty()) {
        const QDir dir(QStringLiteral("/usr/share/zoneinfo"));
        const QStringList continents = dir.entryList(QDir::Dirs | QDir::NoDotAndDotDot);
        for (const QString &continent : continents) {
            if (continent == QStringLiteral("posix") || continent == QStringLiteral("right")
                || continent == QStringLiteral("SystemV"))
                continue;
            const QDir sub(dir.filePath(continent));
            for (const QString &city : sub.entryList(QDir::Files | QDir::Dirs | QDir::NoDotAndDotDot))
                zones << continent + QLatin1Char('/') + city;
        }
    }
    zones.removeDuplicates();
    zones.sort();
    return zones;
}

void SettingsService::reloadSystem()
{
    m_machineName = QSysInfo::machineHostName();
    m_staticHostname = readStaticHostname();
    m_timezone = readTimezone();
    m_ntp = readNtp();
    m_timezones = readTimezones();
    m_capabilities = readCapabilities();

    const QString kernel = QSysInfo::kernelType() + QLatin1Char(' ') + QSysInfo::kernelVersion();
    m_systemSummary = QStringLiteral("%1 · %2 · NTP %3")
                          .arg(m_machineName,
                               kernel,
                               m_ntp ? QStringLiteral("activo") : QStringLiteral("inactivo"));
    emit changed();
}

void SettingsService::refresh()
{
    reloadSystem();
}

// --- Escrituras reales -------------------------------------------------------

bool SettingsService::isValidHostname(const QString &name)
{
    // RFC 1123: 1..63 caracteres [A-Za-z0-9-], sin guion al inicio ni al final.
    static const QRegularExpression re(
        QStringLiteral("^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$"));
    return re.match(name).hasMatch();
}

bool SettingsService::setHostname(const QString &name)
{
    const QString trimmed = name.trimmed();
    if (!isValidHostname(trimmed)) {
        fail(QStringLiteral("nombre del equipo"),
             QStringLiteral("«%1» no es un nombre válido (RFC 1123: letras, dígitos y guiones)")
                 .arg(trimmed));
        return false;
    }

    QString error;
    if (!runCommand(QStringLiteral("hostnamectl"),
                    {QStringLiteral("set-hostname"), trimmed}, nullptr, &error)) {
        fail(QStringLiteral("nombre del equipo"), error);
        return false;
    }

    succeed(QStringLiteral("nombre del equipo → %1").arg(trimmed));
    reloadSystem();
    return true;
}

bool SettingsService::setTimezone(const QString &zone)
{
    const QString trimmed = zone.trimmed();
    if (trimmed.isEmpty()) {
        fail(QStringLiteral("zona horaria"), QStringLiteral("zona vacía"));
        return false;
    }
    if (!QFileInfo::exists(QStringLiteral("/usr/share/zoneinfo/") + trimmed)) {
        fail(QStringLiteral("zona horaria"),
             QStringLiteral("«%1» no existe en /usr/share/zoneinfo").arg(trimmed));
        return false;
    }

    QString error;
    if (!runCommand(QStringLiteral("timedatectl"),
                    {QStringLiteral("set-timezone"), trimmed}, nullptr, &error)) {
        fail(QStringLiteral("zona horaria"), error);
        return false;
    }

    succeed(QStringLiteral("zona horaria → %1").arg(trimmed));
    reloadSystem();
    return true;
}

bool SettingsService::setNtp(bool enabled)
{
    QString error;
    if (!runCommand(QStringLiteral("timedatectl"),
                    {QStringLiteral("set-ntp"), enabled ? QStringLiteral("true")
                                                        : QStringLiteral("false")},
                    nullptr, &error)) {
        fail(QStringLiteral("sincronización NTP"), error);
        return false;
    }

    succeed(enabled ? QStringLiteral("NTP activado") : QStringLiteral("NTP desactivado"));
    reloadSystem();
    return true;
}

// --- Preferencias del shell --------------------------------------------------

QString SettingsService::preferencesPath() const
{
    const QString base = QStandardPaths::writableLocation(QStandardPaths::AppConfigLocation);
    return base + QStringLiteral("/settings.json");
}

namespace {

// T2.3: una variante de fondo es un NOMBRE, no una ruta. Barras, `..` o vacio
// permitirian salir de la carpeta de fondos o pedir un archivo arbitrario.
bool isSafeWallpaperName(const QString &name)
{
    return !name.isEmpty() && !name.contains(QLatin1Char('/'))
           && !name.contains(QLatin1Char('\\')) && !name.contains(QStringLiteral(".."));
}

} // namespace

// Devuelve la variante realmente aplicada (la anterior si se rechaza).
QString SettingsService::setWallpaper(const QString &variant)
{
    const QString wanted = variant.trimmed();
    if (!isSafeWallpaperName(wanted)) {
        fail(QStringLiteral("fondo"),
             QStringLiteral("nombre de fondo invalido: %1").arg(variant));
        return m_wallpaper;
    }
    if (m_wallpaper == wanted)
        return m_wallpaper;
    m_wallpaper = wanted;
    savePreferences();
    succeed(QStringLiteral("fondo: %1").arg(wanted));
    emit changed();
    return m_wallpaper;
}

void SettingsService::loadPreferences()
{
    QFile file(preferencesPath());
    if (!file.open(QIODevice::ReadOnly))
        return;

    const QJsonDocument document = QJsonDocument::fromJson(file.readAll());
    if (!document.isObject())
        return;

    const QJsonObject object = document.object();
    if (object.contains(QStringLiteral("time24h")))
        m_time24h = object.value(QStringLiteral("time24h")).toBool(true);
    if (object.contains(QStringLiteral("animations")))
        m_animations = object.value(QStringLiteral("animations")).toBool(true);
    if (object.contains(QStringLiteral("dockAutohide")))
        m_dockAutohide = object.value(QStringLiteral("dockAutohide")).toBool(true);
    if (object.contains(QStringLiteral("dockScale")))
        m_dockScale = qBound(kDockScaleMin,
                             object.value(QStringLiteral("dockScale")).toDouble(1.0),
                             kDockScaleMax);
    if (object.contains(QStringLiteral("dockSpacing")))
        m_dockSpacing = qBound(kDockSpacingMin,
                               object.value(QStringLiteral("dockSpacing")).toDouble(1.0),
                               kDockSpacingMax);
    if (object.contains(QStringLiteral("dockPosition"))) {
        // Un settings.json editado a mano no puede meter un valor imposible.
        const QString stored =
            object.value(QStringLiteral("dockPosition")).toString().trimmed().toLower();
        if (kDockPositions.contains(stored))
            m_dockPosition = stored;
    }
    if (object.contains(QStringLiteral("wallpaper"))) {
        const QString stored = object.value(QStringLiteral("wallpaper")).toString().trimmed();
        if (isSafeWallpaperName(stored))
            m_wallpaper = stored;
    }
}

bool SettingsService::savePreferences()
{
    const QString path = preferencesPath();
    QDir().mkpath(QFileInfo(path).absolutePath());

    QJsonObject object;
    object.insert(QStringLiteral("schema"), 1);
    object.insert(QStringLiteral("time24h"), m_time24h);
    object.insert(QStringLiteral("animations"), m_animations);
    object.insert(QStringLiteral("dockAutohide"), m_dockAutohide);
    object.insert(QStringLiteral("dockScale"), m_dockScale);
    object.insert(QStringLiteral("dockSpacing"), m_dockSpacing);
    object.insert(QStringLiteral("dockPosition"), m_dockPosition);
    object.insert(QStringLiteral("wallpaper"), m_wallpaper);

    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly)) {
        fail(QStringLiteral("preferencias"),
             QStringLiteral("no se pudo escribir %1").arg(path));
        return false;
    }
    file.write(QJsonDocument(object).toJson(QJsonDocument::Indented));
    if (!file.commit()) {
        fail(QStringLiteral("preferencias"),
             QStringLiteral("no se pudo confirmar %1").arg(path));
        return false;
    }
    return true;
}

void SettingsService::setTime24h(bool enabled)
{
    if (m_time24h == enabled)
        return;
    m_time24h = enabled;
    savePreferences();
    succeed(enabled ? QStringLiteral("reloj en 24 h") : QStringLiteral("reloj en 12 h"));
    emit changed();
}

void SettingsService::setAnimationsEnabled(bool enabled)
{
    if (m_animations == enabled)
        return;
    m_animations = enabled;
    savePreferences();
    succeed(enabled ? QStringLiteral("animaciones activadas")
                    : QStringLiteral("animaciones desactivadas"));
    emit changed();
}

void SettingsService::setDockAutohide(bool enabled)
{
    if (m_dockAutohide == enabled)
        return;
    m_dockAutohide = enabled;
    savePreferences();
    succeed(enabled ? QStringLiteral("dock con autoocultar") : QStringLiteral("dock siempre visible"));
    emit changed();
}

qreal SettingsService::setDockScale(qreal scale)
{
    // Un solo camino de salida: el valor se aplica (recortado) ANTES de reportar,
    // asi la UI que reacciona a `changed()` nunca lee el estado viejo y no hay
    // dos emisiones para una misma operacion.
    const qreal applied = qBound(kDockScaleMin, scale, kDockScaleMax);
    const bool clamped = applied != scale;
    const bool modified = m_dockScale != applied;

    if (modified) {
        m_dockScale = applied;
        savePreferences();
    }

    if (clamped) {
        fail(QStringLiteral("tamaño del dock"),
             QStringLiteral("fuera de rango: se aplicó %1 % (permitido %2..%3 %)")
                 .arg(qRound(applied * 100))
                 .arg(qRound(kDockScaleMin * 100))
                 .arg(qRound(kDockScaleMax * 100)));
    } else if (modified) {
        succeed(QStringLiteral("tamaño del dock al %1 %").arg(qRound(applied * 100)));
    } else {
        emit changed();
    }
    return applied;
}

qreal SettingsService::setDockSpacing(qreal spacing)
{
    const qreal applied = qBound(kDockSpacingMin, spacing, kDockSpacingMax);
    const bool clamped = applied != spacing;
    const bool modified = m_dockSpacing != applied;

    if (modified) {
        m_dockSpacing = applied;
        savePreferences();
    }

    if (clamped) {
        fail(QStringLiteral("espaciado del dock"),
             QStringLiteral("fuera de rango: se aplicó %1 % (permitido %2..%3 %)")
                 .arg(qRound(applied * 100))
                 .arg(qRound(kDockSpacingMin * 100))
                 .arg(qRound(kDockSpacingMax * 100)));
    } else if (modified) {
        succeed(QStringLiteral("espaciado del dock al %1 %").arg(qRound(applied * 100)));
    } else {
        emit changed();
    }
    return applied;
}

// --- Posicion del dock (5.3) -------------------------------------------------

QString SettingsService::setDockPosition(const QString &position)
{
    const QString requested = position.trimmed().toLower();
    if (!kDockPositions.contains(requested)) {
        // Rechazo explicito: el dock es horizontal, no hay dock lateral real.
        fail(QStringLiteral("posicion del dock"),
             QStringLiteral("\"%1\" no es una posicion valida: el dock es horizontal "
                            "(permitido: %2)")
                 .arg(position, kDockPositions.join(QStringLiteral(", "))));
        return m_dockPosition;
    }
    if (m_dockPosition == requested) {
        emit changed();
        return m_dockPosition;
    }

    m_dockPosition = requested;
    if (!savePreferences()) {
        // El valor en memoria ya cambio; el error de guardado queda en lastError.
        emit changed();
        return m_dockPosition;
    }
    succeed(requested == QStringLiteral("top") ? QStringLiteral("dock arriba")
                                               : QStringLiteral("dock abajo"));
    emit changed();
    return m_dockPosition;
}

// --- Diagnóstico -------------------------------------------------------------

void SettingsService::fail(const QString &action, const QString &reason)
{
    m_lastAction = action;
    m_lastError = reason.isEmpty() ? QStringLiteral("operación rechazada sin detalle") : reason;
    emit changed();
}

void SettingsService::succeed(const QString &action)
{
    m_lastAction = action;
    m_lastError.clear();
    emit changed();
}
