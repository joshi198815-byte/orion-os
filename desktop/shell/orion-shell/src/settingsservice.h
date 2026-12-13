// ORION OS — Configuración del sistema (componente #10 del Desktop MVP).
//
// Regla del brief que este archivo sostiene: una función no es IMPLEMENTADO
// porque exista un botón. Cada valor que la interfaz muestra sale de una fuente
// real del sistema (/etc/hostname, /etc/localtime, timedatectl, QSysInfo) y cada
// escritura vuelve por el camino real (`hostnamectl`, `timedatectl`) o falla con
// el stderr del comando, sin fingir éxito.
//
// Las preferencias puramente del shell (reloj 24 h, animaciones, autoocultado
// del dock) no son estado del sistema: se persisten con QSaveFile en
// AppConfigLocation/orion/settings.json y sobreviven al reinicio de la sesión.
#pragma once

#include <QObject>
#include <QString>
#include <QVariantMap>

class SettingsService : public QObject
{
    Q_OBJECT

    // --- Estado real del sistema (sólo lectura) ------------------------------
    Q_PROPERTY(QString machineName READ machineName NOTIFY changed)
    Q_PROPERTY(QString staticHostname READ staticHostname NOTIFY changed)
    Q_PROPERTY(QString timezone READ timezone NOTIFY changed)
    Q_PROPERTY(bool ntpEnabled READ ntpEnabled NOTIFY changed)
    Q_PROPERTY(QString systemSummary READ systemSummary NOTIFY changed)
    Q_PROPERTY(QStringList availableTimezones READ availableTimezones NOTIFY changed)

    // --- Preferencias del shell (persistidas por el propio shell) ------------
    Q_PROPERTY(bool time24h READ time24h NOTIFY changed)
    Q_PROPERTY(bool animationsEnabled READ animationsEnabled NOTIFY changed)
    // T2.3 (5.1): variante de fondo elegida. Se guarda el nombre del archivo sin
    // extension; el shell lo resuelve contra los fondos que existen en disco.
    Q_PROPERTY(QString wallpaper READ wallpaper NOTIFY changed)
    Q_PROPERTY(bool dockAutohide READ dockAutohide NOTIFY changed)
    // 5.3 del maestro: tamano y espaciado del dock son preferencia del usuario,
    // no constante de diseno. Los tokens de Theme.qml siguen siendo la base y
    // estos factores la modulan (1.0 = diseno oficial).
    Q_PROPERTY(qreal dockScale READ dockScale NOTIFY changed)
    Q_PROPERTY(qreal dockSpacing READ dockSpacing NOTIFY changed)
    // 5.3 del maestro: posicion del dock. El dock es HORIZONTAL por diseno
    // (Dock.qml:5), asi que la allowlist cerrada es bottom/top. Un valor fuera
    // de ella se rechaza con motivo en lastError en vez de fingir el cambio.
    Q_PROPERTY(QString dockPosition READ dockPosition NOTIFY changed)

    // --- Diagnóstico honesto -------------------------------------------------
    // Motivo exacto de la última operación fallida. La UI lo muestra en rojo;
    // nunca se muestra "guardado" cuando el comando del sistema falló.
    Q_PROPERTY(QString lastError READ lastError NOTIFY changed)
    Q_PROPERTY(QString lastAction READ lastAction NOTIFY changed)
    // Qué puede hacer este host: si falta timedatectl o /usr/share/zoneinfo se
    // dice, en vez de pintar un control inerte.
    Q_PROPERTY(QStringList capabilities READ capabilities NOTIFY changed)

public:
    explicit SettingsService(QObject *parent = nullptr);

    QString machineName() const;
    QString staticHostname() const;
    QString timezone() const;
    bool ntpEnabled() const;
    QString systemSummary() const;
    QStringList availableTimezones() const;

    bool time24h() const { return m_time24h; }
    bool animationsEnabled() const { return m_animations; }
    QString wallpaper() const { return m_wallpaper; }
    bool dockAutohide() const { return m_dockAutohide; }
    qreal dockScale() const { return m_dockScale; }
    qreal dockSpacing() const { return m_dockSpacing; }
    QString dockPosition() const { return m_dockPosition; }

    QString lastError() const { return m_lastError; }
    QString lastAction() const { return m_lastAction; }
    QStringList capabilities() const { return m_capabilities; }

    // Reléase el estado real del sistema (systemd, /etc, kernel).
    Q_INVOKABLE void refresh();

    // Escrituras reales. Devuelven true sólo si el sistema aceptó el cambio.
    Q_INVOKABLE bool setHostname(const QString &name);
    Q_INVOKABLE bool setTimezone(const QString &zone);
    Q_INVOKABLE bool setNtp(bool enabled);

    // Preferencias del shell (persisten en disco, no tocan el sistema).
    Q_INVOKABLE void setTime24h(bool enabled);
    Q_INVOKABLE void setAnimationsEnabled(bool enabled);
    Q_INVOKABLE void setDockAutohide(bool enabled);
    // Devuelve la variante realmente aplicada. Un nombre con barras, `..` o vacío
    // se rechaza con motivo en lastError: el fondo se resuelve contra una carpeta.
    Q_INVOKABLE QString setWallpaper(const QString &variant);
    // Devuelve la posicion REALMENTE aplicada ("bottom" o "top"). Un valor
    // fuera de la allowlist no cambia nada y deja el motivo en lastError.
    Q_INVOKABLE QString setDockPosition(const QString &position);
    // Devuelven el valor realmente aplicado. Fuera de rango se recorta y se
    // informa por lastError: aceptar 4.0 dejaria el dock mas alto que la
    // pantalla y la superficie layer-shell se cerraria.
    Q_INVOKABLE qreal setDockScale(qreal scale);
    Q_INVOKABLE qreal setDockSpacing(qreal spacing);

    // Ruta del archivo de preferencias; el test de contrato la verifica.
    Q_INVOKABLE QString preferencesPath() const;

    // Validación de nombre de host (RFC 1123), expuesta para que la UI la use
    // antes de llamar al sistema y para probarla sin privilegios.
    Q_INVOKABLE static bool isValidHostname(const QString &name);

signals:
    void changed();

private:
    void reloadSystem();
    void loadPreferences();
    bool savePreferences();
    void fail(const QString &action, const QString &reason);
    void succeed(const QString &action);

    QString readStaticHostname() const;
    QString readTimezone() const;
    bool readNtp() const;
    QStringList readCapabilities() const;
    QStringList readTimezones() const;

    QString m_machineName;
    QString m_staticHostname;
    QString m_timezone;
    bool m_ntp = false;
    QString m_systemSummary;
    QStringList m_timezones;
    QStringList m_capabilities;

    bool m_time24h = true;
    bool m_animations = true;
    // Default: la imagen oficial 1920x1080 del Brand Kit, no el SVG base.
    // El SVG `ORION_OS_Wallpaper_Base` es un degradado casi plano: con el, un
    // escritorio recien abierto se ve como fondo vacio (captura del usuario,
    // 2026-12-13). La imagen del kit es la que muestran las referencias. Si no
    // esta instalada, `AssetPaths::wallpaperFor` cae al base sin dejar el
    // escritorio en negro.
    QString m_wallpaper = QStringLiteral("ORION_OS_Wallpaper_1920x1080");
    // El Dock arranca VISIBLE. Con `true`, Dock.qml:58 lo deja en opacity 0
    // hasta que el puntero toca el borde inferior, y un escritorio recién
    // abierto se ve sin Dock (medido en la captura del 2026-12-13: barra
    // superior sola sobre fondo plano). El auto-ocultado sigue disponible desde
    // Configuración (P6); lo que cambia es el estado inicial.
    bool m_dockAutohide = false;
    qreal m_dockScale = 1.0;
    qreal m_dockSpacing = 1.0;
    QString m_dockPosition = QStringLiteral("bottom");

    QString m_lastError;
    QString m_lastAction;
};
