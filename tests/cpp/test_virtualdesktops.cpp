// ORION OS — contrato de los escritorios virtuales (logica, sin D-Bus).
//
// Instancia el VirtualDesktops real contra un backend falso controlable y
// comprueba el comportamiento observable: lectura del activo y de la cantidad,
// cambio de escritorio, respeto de navigationWrappingAround, errores reales del
// backend, desconexion, y que no haya sondeo (el contador de lecturas solo sube
// cuando corresponde).
//
// Uso: ./test-virtualdesktops   (exit 0 = todo el contrato se cumple)

#include "virtualdesktops.h"

#include <QCoreApplication>
#include <QStringList>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-64s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

// Backend controlable: simula lo que hace KWin (o lo que devuelve un compositor
// roto) sin abrir una conexion D-Bus.
class FakeBackend : public VirtualDesktopBackend
{
public:
    QString name() const override { return QStringLiteral("fake-kwin"); }

    bool read(Snapshot &out) override
    {
        ++reads;
        out = state;
        return out.available;
    }

    bool setCurrent(const QString &id, QString *error) override
    {
        ++setCalls;
        lastRequestedId = id;
        if (failNextSet) {
            failNextSet = false;
            if (error)
                *error = QStringLiteral("org.kde.KWin.Error: el compositor rechazo el cambio");
            return false;
        }
        bool known = false;
        for (const VirtualDesktopInfo &info : state.desktops)
            known = known || info.id == id;
        if (!known) {
            if (error)
                *error = QStringLiteral("escritorio desconocido: ") + id;
            return false;
        }
        state.currentId = id;
        if (sink.currentChanged)
            sink.currentChanged(id);
        return true;
    }

    bool subscribe(const Sink &newSink) override
    {
        sink = newSink;
        ++subscribeCalls;
        return canNotify;
    }

    // --- utilidades de la prueba ---
    void publishTwoDesktops()
    {
        state.available = true;
        state.desktops = {{QStringLiteral("uuid-1"), QStringLiteral("Principal")},
                          {QStringLiteral("uuid-2"), QStringLiteral("Trabajo")}};
        state.currentId = QStringLiteral("uuid-1");
    }
    void disconnectFromCompositor(const QString &reason)
    {
        state.available = false;
        state.error = reason;
        state.desktops.clear();
        state.currentId.clear();
        if (sink.availabilityChanged)
            sink.availabilityChanged(false, reason);
    }
    void emitCurrentChanged(const QString &id)
    {
        state.currentId = id;
        if (sink.currentChanged)
            sink.currentChanged(id);
    }
    void emitCountChanged(int count)
    {
        if (sink.countChanged)
            sink.countChanged(count);
    }

    Snapshot state;
    Sink sink;
    bool canNotify = true;
    bool failNextSet = false;
    int reads = 0;
    int setCalls = 0;
    int subscribeCalls = 0;
    QString lastRequestedId;
};

} // namespace

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);

    // --- lectura del estado real -------------------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        VirtualDesktops desktops;
        int currentSignals = 0;
        QObject::connect(&desktops, &VirtualDesktops::currentChanged,
                         [&currentSignals]() { ++currentSignals; });
        desktops.setBackend(&backend);

        check(backend.subscribeCalls == 1, "el backend recibe la suscripcion de eventos");
        check(desktops.refresh(), "refresh() lee el compositor");
        check(desktops.available(), "available = true con compositor publicado");
        check(desktops.count() == 2, "count = 2 escritorios");
        check(desktops.current() == 1, "current = 1 (el que publica KWin)");
        check(desktops.currentId() == QStringLiteral("uuid-1"), "currentId es el uuid activo");
        check(desktops.currentName() == QStringLiteral("Principal"), "currentName sale del compositor");
        check(desktops.names() == QStringList({QStringLiteral("Principal"), QStringLiteral("Trabajo")}),
              "names() refleja los nombres publicados");
        check(desktops.ids().size() == 2, "ids() publica los dos identificadores");
        check(desktops.backend() == &backend, "el backend inyectado es el que se consulta");
        check(desktops.backendName() == QStringLiteral("fake-kwin"), "backendName identifica el backend");
        check(currentSignals >= 1, "cambiar el activo emite currentChanged");
        check(desktops.reads() == 1, "una sola lectura para todo el estado");
        check(desktops.lastError().isEmpty(), "sin error cuando el compositor responde");
    }

    // --- cambio de escritorio ---------------------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        desktops.refresh();

        int switchedSignals = 0;
        QObject::connect(&desktops, &VirtualDesktops::desktopSwitched,
                         [&switchedSignals](int) { ++switchedSignals; });
        check(desktops.activate(2), "activate(2) lo acepta el compositor");
        check(backend.lastRequestedId == QStringLiteral("uuid-2"), "se pide el uuid correcto");
        check(desktops.current() == 2, "current pasa a 2 tras el cambio");
        check(switchedSignals == 1, "el cambio emite desktopSwitched");

        // Pedir el que ya esta activo no genera trafico D-Bus.
        const int before = backend.setCalls;
        check(desktops.activate(2), "activate al escritorio activo devuelve true");
        check(backend.setCalls == before, "no se llama al compositor si ya esta activo");

        // Fuera de rango: error explicito, sin tocar D-Bus.
        check(!desktops.activate(0), "activate(0) se rechaza");
        check(backend.setCalls == before, "fuera de rango no genera trafico D-Bus");
        check(desktops.lastError().contains(QStringLiteral("fuera de rango")),
              "lastError explica el rango valido");

        check(desktops.activateId(QStringLiteral("uuid-1")), "activateId cambia por uuid");
        check(desktops.current() == 1, "vuelve al escritorio 1");
    }

    // --- prev/next y navigationWrappingAround ------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        backend.state.wrapping = false;
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        desktops.refresh();

        check(desktops.next(), "next() desde el primero avanza");
        check(desktops.current() == 2, "next() deja current = 2");
        check(!desktops.next(), "next() en el ultimo se rechaza sin wrapping");
        check(desktops.current() == 2, "el estado no se mueve si el cambio no se hace");
        check(desktops.lastError().contains(QStringLiteral("no envuelve")),
              "el motivo cita la politica de KWin");

        check(desktops.previous(), "previous() vuelve al primero");
        check(desktops.current() == 1, "previous() deja current = 1");
        check(!desktops.previous(), "previous() en el primero se rechaza sin wrapping");

        // Con wrapping publicado por KWin, si envuelve.
        backend.state.wrapping = true;
        desktops.refresh();
        check(desktops.wrapping(), "wrapping refleja lo que publica el compositor");
        check(desktops.next(), "next() envuelve cuando KWin lo permite");
        check(desktops.current() == 2, "la envoltura cae en el ultimo");
        check(desktops.next(), "next() desde el ultimo envuelve al primero");
        check(desktops.current() == 1, "la vuelta completa deja current = 1");
    }

    // --- senales del compositor -------------------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        desktops.refresh();

        const int readsBefore = desktops.reads();
        int currentSignals = 0;
        QObject::connect(&desktops, &VirtualDesktops::currentChanged,
                         [&currentSignals]() { ++currentSignals; });
        backend.emitCurrentChanged(QStringLiteral("uuid-2"));
        check(desktops.current() == 2, "la senal currentChanged mueve el estado");
        check(currentSignals == 1, "la senal se reemite a QML una sola vez");
        check(desktops.reads() == readsBefore,
              "un id conocido no provoca ninguna consulta extra");

        // Un id desconocido (escritorio creado en KWin) obliga a releer.
        backend.emitCurrentChanged(QStringLiteral("uuid-3"));
        check(desktops.reads() == readsBefore + 1,
              "un id desconocido dispara UNA relectura");
        check(desktops.current() == 0, "sin poder situar el id, current queda desconocido");

        // countChanged redundante no consulta; con otra cuenta si.
        const int readsAfterMismatch = desktops.reads();
        backend.emitCountChanged(2);
        check(desktops.reads() == readsAfterMismatch,
              "countChanged igual al local no consulta el compositor");
        backend.emitCountChanged(3);
        check(desktops.reads() == readsAfterMismatch + 1,
              "countChanged distinto provoca una unica relectura");
    }

    // --- errores del compositor -------------------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        desktops.refresh();

        backend.failNextSet = true;
        int switchedSignals = 0;
        QObject::connect(&desktops, &VirtualDesktops::desktopSwitched,
                         [&switchedSignals](int) { ++switchedSignals; });
        check(!desktops.activate(2), "un rechazo del compositor devuelve false");
        check(desktops.current() == 1, "el estado local no se mueve si KWin rechaza");
        check(desktops.lastError().contains(QStringLiteral("org.kde.KWin.Error")),
              "lastError lleva el nombre de error D-Bus real");
        check(switchedSignals == 0, "no se emite un cambio que no ocurrio");
        check(!desktops.activateId(QStringLiteral("uuid-inexistente")),
              "un uuid que no existe se rechaza");
        check(desktops.lastError().contains(QStringLiteral("no existe")),
              "el error dice que el escritorio no existe");

        backend.publishTwoDesktops();
        check(desktops.refresh(), "tras un rechazo la lectura sigue funcionando");
        check(desktops.lastError().isEmpty(), "un refresh correcto limpia el error");
    }

    // --- desconexion del compositor ---------------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        desktops.refresh();

        backend.disconnectFromCompositor(QStringLiteral("org.kde.KWin desapareció del bus"));
        check(!desktops.available(), "la desconexion deja available = false");
        check(desktops.count() == 0, "sin compositor no se dibujan escritorios");
        check(desktops.current() == 0, "sin compositor no hay escritorio activo");
        check(desktops.lastError().contains(QStringLiteral("desapareció")),
              "lastError explica la desconexion");
        check(!desktops.next(), "next() falla sin compositor");
        check(desktops.summary() == QStringLiteral("sin compositor"),
              "summary declara la ausencia de compositor");
        check(desktops.refresh() == false, "refresh() informa el fallo del backend");
    }

    // --- backend sin eventos ni estado ------------------------------------
    {
        FakeBackend backend;
        backend.canNotify = false;
        backend.state.available = false;
        backend.state.error = QStringLiteral("org.freedesktop.DBus.Error.ServiceUnknown: "
                                             "The name org.kde.KWin was not provided");
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        check(desktops.lastError().contains(QStringLiteral("no publica avisos")),
              "se avisa que el backend no notifica (no se finge tiempo real)");

        check(!desktops.refresh(), "sin KWin en el bus, refresh() devuelve false");
        check(!desktops.available(), "sin KWin, available = false");
        check(desktops.lastError().contains(QStringLiteral("ServiceUnknown")),
              "lastError conserva el error D-Bus textual");

        backend.state.available = true;
        backend.publishTwoDesktops();
        check(desktops.refresh(), "cuando KWin vuelve, la lectura se recupera");
        check(desktops.available() && desktops.count() == 2, "el estado se recompone");
        check(desktops.lastError().isEmpty(), "y el error anterior se limpia");
    }

    // --- sin backend -------------------------------------------------------
    {
        VirtualDesktops desktops;
        check(!desktops.available(), "sin backend, available = false");
        check(desktops.backendName() == QStringLiteral("none"), "sin backend, backend = none");
        check(!desktops.refresh(), "sin backend, refresh() falla");
        check(desktops.summary() == QStringLiteral("sin compositor"), "sin backend, summary lo dice");
    }

    // --- resumen ----------------------------------------------------------
    {
        FakeBackend backend;
        backend.publishTwoDesktops();
        VirtualDesktops desktops;
        desktops.setBackend(&backend);
        desktops.refresh();
        check(desktops.summary() == QStringLiteral("1 / 2"), "summary devuelve \"activo / total\"");
    }

    std::printf("\n%s: %d fallo(s)\n", g_failures == 0 ? "PASS" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}
