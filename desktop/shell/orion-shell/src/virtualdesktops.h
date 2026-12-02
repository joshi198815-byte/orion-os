// ORION OS — escritorios virtuales del compositor.
//
// KWin es el UNICO duenio de los escritorios virtuales: este modulo nunca crea
// ni destruye escritorios por su cuenta, solo lee el estado real y pide cambios
// al compositor. Si el compositor no responde, la propiedad `available` queda en
// false y `lastError` lleva el mensaje exacto del backend: la barra no dibuja un
// escritorio que no existe.
//
// La clase esta partida en dos capas para poder probarla sin D-Bus:
//   VirtualDesktopBackend  acceso al compositor (interfaz)
//   VirtualDesktops        estado y politica para QML (sin dependencias de QtDBus)
// La implementacion real esta en kwindesktops.{h,cpp}.

#pragma once

#include <QList>
#include <QObject>
#include <QString>
#include <QStringList>

#include <functional>

struct VirtualDesktopInfo
{
    QString id;    // identificador que usa el compositor (uuid en KWin 6)
    QString name;  // nombre visible; vacio si el compositor no lo publica
};

class VirtualDesktopBackend
{
public:
    // Foto completa del estado del compositor.
    struct Snapshot
    {
        bool available = false;
        QString backendName = QStringLiteral("none");
        QString error;  // motivo real cuando available == false
        QString currentId;
        QList<VirtualDesktopInfo> desktops;
        // Politica de navegacion que publica el compositor: con false, pasar del
        // ultimo al primero no es un cambio que KWin vaya a aceptar.
        bool wrapping = false;
    };

    // Avisos del compositor. Son eventos, no sondeos: el shell no consulta por
    // temporizador.
    struct Sink
    {
        std::function<void(const QString &id)> currentChanged;
        std::function<void(int count)> countChanged;
        std::function<void(bool available, const QString &reason)> availabilityChanged;
    };

    virtual ~VirtualDesktopBackend();

    virtual QString name() const = 0;
    // Lee el estado. Devuelve true solo si la lectura se completo; `out.error`
    // lleva el motivo cuando no.
    virtual bool read(Snapshot &out) = 0;
    // Cambia el escritorio activo. Devuelve true solo si el compositor acepto
    // la peticion; `error` lleva el error real en caso contrario.
    virtual bool setCurrent(const QString &id, QString *error) = 0;
    // Registra los avisos del compositor. Devuelve false si el backend no puede
    // avisar (entonces la politica es solo bajo demanda).
    virtual bool subscribe(const Sink &sink);
};

class VirtualDesktops : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool available READ available NOTIFY changed)
    Q_PROPERTY(QString backend READ backendName NOTIFY changed)
    Q_PROPERTY(int count READ count NOTIFY changed)
    Q_PROPERTY(int current READ current NOTIFY currentChanged)
    Q_PROPERTY(QString currentId READ currentId NOTIFY currentChanged)
    Q_PROPERTY(QString currentName READ currentName NOTIFY currentChanged)
    Q_PROPERTY(QStringList names READ names NOTIFY changed)
    Q_PROPERTY(QStringList ids READ ids NOTIFY changed)
    Q_PROPERTY(bool wrapping READ wrapping NOTIFY changed)
    Q_PROPERTY(QString lastError READ lastError NOTIFY changed)
    // Numero de lecturas hechas al compositor. Sirve para auditar que el shell
    // no este sondeando: solo sube al arrancar y ante eventos.
    Q_PROPERTY(int reads READ reads NOTIFY changed)

public:
    explicit VirtualDesktops(QObject *parent = nullptr);
    ~VirtualDesktops() override;

    // Se toma la propiedad del backend y se conectan sus avisos.
    void setBackend(VirtualDesktopBackend *backend);
    VirtualDesktopBackend *backend() const { return m_backend; }

    bool available() const { return m_available; }
    QString backendName() const;
    int count() const { return m_desktops.size(); }
    int current() const;  // 1-based; 0 = desconocido
    QString currentId() const { return m_currentId; }
    QString currentName() const;
    QStringList names() const;
    QStringList ids() const;
    bool wrapping() const { return m_wrapping; }
    QString lastError() const { return m_lastError; }
    int reads() const { return m_reads; }

    // Relee el estado del compositor. Es la UNICA funcion que consulta por
    // demanda; la llama el arranque y el QML cuando el usuario lo pide.
    Q_INVOKABLE bool refresh();

    // Cambia al escritorio indicado (1-based). Fuera de rango no toca D-Bus.
    Q_INVOKABLE bool activate(int desktop);
    Q_INVOKABLE bool activateId(const QString &id);
    Q_INVOKABLE bool next();
    Q_INVOKABLE bool previous();

    // Texto para la barra: "2 / 4" o el motivo por el que no hay dato.
    Q_INVOKABLE QString summary() const;

signals:
    void changed();
    void currentChanged();
    void lastErrorChanged();
    // Avisos del compositor reenviados a QML por si un panel quiere reaccionar.
    void desktopSwitched(int desktop);

private:
    void applySnapshot(const VirtualDesktopBackend::Snapshot &snapshot);
    void markUnavailable(const QString &reason);
    void setLastError(const QString &message);
    int indexOfId(const QString &id) const;
    bool switchTo(const QString &id, int desktopForSignal);

    VirtualDesktopBackend *m_backend = nullptr;
    bool m_available = false;
    QString m_backendName = QStringLiteral("none");
    QList<VirtualDesktopInfo> m_desktops;
    QString m_currentId;
    QString m_lastError;
    int m_reads = 0;
    bool m_wrapping = false;
};
