// ORION OS — backend D-Bus de escritorios virtuales (KWin).
//
// La API NO se da por documentada: se consulta la que publica el KWin instalado
// (KWin 6.6.7 en la imagen de ORION) y se toleran las variantes de firma entre
// versiones (KWin 5 publicaba escritorios como object paths y `current` como
// uint; KWin 6 usa uuid string y una lista `desktops`).
//
// Objeto:  /VirtualDesktopManager   interfaz org.kde.KWin.VirtualDesktopManager
//   props: count (uint), current (string uuid), desktops (a(iss)), rows (uint),
//          navigationWrappingAround (bool)
//   NO existe setCurrent(): el cambio se hace escribiendo la propiedad `current`
//   con org.freedesktop.DBus.Properties.Set (verificado in-guest: dbus-send a
//   setCurrent devuelve UnknownMethod).
//   sen:   currentChanged(string), countChanged(uint), desktopCreated/Removed
// Objeto:  /VirtualDesktopManager   (no hay /VirtualDesktop/<n> en KWin 6.6:
//   Properties.Get sobre ese path devuelve UnknownObject)
//
// Evidencia in-guest: docs/evidence/desktop-mvp/p5-escritorios/guest-p5.txt

#pragma once

#include "virtualdesktops.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QObject>
#include <QString>
#include <QVariant>

class KWinDesktopBackend : public QObject, public VirtualDesktopBackend
{
    Q_OBJECT

public:
    // `connection` permite inyectar otro bus (las pruebas usan uno propio).
    explicit KWinDesktopBackend(const QDBusConnection &connection = QDBusConnection::sessionBus(),
                                QObject *parent = nullptr);

    QString name() const override { return QStringLiteral("kwin-dbus"); }
    bool read(Snapshot &out) override;
    bool setCurrent(const QString &id, QString *error) override;
    bool subscribe(const Sink &sink) override;

    // Milisegundos maximos por llamada: el shell nunca queda colgado si KWin no
    // responde. Configurable para las pruebas.
    void setTimeout(int ms) { m_timeout = ms; }
    int timeout() const { return m_timeout; }

    // Nombre del servicio. Existe para que las pruebas puedan publicar un KWin
    // simulado en un bus privado sin tocar el default medido en ORION.
    void setServiceName(const QString &service) { m_service = service; }
    QString serviceName() const { return m_service; }

    // Cambios de duenio del nombre org.kde.KWin (desconexion del compositor).
    void watchServiceOwner(bool enabled);

private slots:
    void onDesktopSignal(const QDBusMessage &message);
    void onBusSignal(const QDBusMessage &message);

private:
    QDBusMessage call(const QString &path, const QString &interface, const QString &method,
                      const QVariantList &arguments = {}) const;
    void emitAvailability(bool available, const QString &reason);

    QDBusConnection m_bus;
    QString m_service = QStringLiteral("org.kde.KWin");
    int m_timeout = 800;
    Sink m_sink;
};
