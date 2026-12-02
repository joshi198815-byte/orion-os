// ORION OS — integracion D-Bus de los escritorios virtuales.
//
// No usa mocks de la capa D-Bus: publica un KWin SIMULADO en el bus de sesion
// (o en el bus privado de dbus-run-session) con la misma interfaz medida en la
// imagen de ORION — /VirtualDesktopManager, org.kde.KWin.VirtualDesktopManager,
// `count` (u), `current` (s, readwrite), `desktops` a(iss), senales
// currentChanged(s) y countChanged(u) — y comprueba que KWinDesktopBackend la
// usa de verdad: lectura, escritura de `current`, recepcion de senales,
// desconexion del servicio y errores D-Bus textuales.
//
// Uso: dbus-run-session -- ./test-virtualdesktops-dbus
//      (o directamente ./test-virtualdesktops-dbus contra el bus de la sesion)

#include "kwindesktops.h"
#include "virtualdesktops.h"

#include <QCoreApplication>
#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QDBusVirtualObject>
#include <QEventLoop>
#include <QTimer>
#include <QVariantMap>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-64s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

// Procesa eventos del bus durante `ms` sin bloquear el bucle principal.
void pump(int ms)
{
    QEventLoop loop;
    QTimer::singleShot(ms, &loop, &QEventLoop::quit);
    loop.exec();
}

const char *kService = "org.kde.KWin";
const char *kPath = "/VirtualDesktopManager";
const char *kInterface = "org.kde.KWin.VirtualDesktopManager";

// Estructura (numero, uuid, nombre) que publica el KWin real: a(iss).
struct DesktopData
{
    int number = 0;
    QString id;
    QString name;
};
using DesktopDataVector = QList<DesktopData>;

QDBusArgument &operator<<(QDBusArgument &argument, const DesktopData &data){
    argument.beginStructure();
    argument << data.number << data.id << data.name;
    argument.endStructure();
    return argument;
}

const QDBusArgument &operator>>(const QDBusArgument &argument, DesktopData &data)
{
    argument.beginStructure();
    argument >> data.number >> data.id >> data.name;
    argument.endStructure();
    return argument;
}

// KWin simulado: responde a mano las propiedades y acepta la escritura de
// `current`, igual que el compositor real.
class FakeKWin : public QDBusVirtualObject
{
public:
    explicit FakeKWin(const QDBusConnection &bus)
        : m_bus(bus)
    {
        m_desktops = {{0, QStringLiteral("11111111-1111-1111-1111-111111111111"),
                       QStringLiteral("Principal")},
                      {1, QStringLiteral("22222222-2222-2222-2222-222222222222"),
                       QStringLiteral("Trabajo")}};
        m_current = m_desktops.first().id;
    }

    QString introspect(const QString &) const override
    {
        return QStringLiteral(
            "<node><interface name=\"org.kde.KWin.VirtualDesktopManager\">"
            "<property name=\"count\" type=\"u\" access=\"read\"/>"
            "<property name=\"current\" type=\"s\" access=\"readwrite\"/>"
            "<property name=\"desktops\" type=\"a(iss)\" access=\"read\"/>"
            "<signal name=\"currentChanged\"><arg type=\"s\"/></signal>"
            "<signal name=\"countChanged\"><arg type=\"u\"/></signal>"
            "</interface></node>");
    }

    bool handleMessage(const QDBusMessage &message, const QDBusConnection &) override
    {
        const QString member = message.member();
        if (message.interface() == QLatin1String("org.freedesktop.DBus.Properties")) {
            if (member == QLatin1String("GetAll")) {
                QDBusMessage reply = message.createReply();
                reply << properties();
                m_bus.send(reply);
                return true;
            }
            if (member == QLatin1String("Get")) {
                const QString name = message.arguments().value(1).toString();
                QDBusMessage reply = message.createReply();
                reply << QVariant::fromValue(QDBusVariant(property(name)));
                m_bus.send(reply);
                return true;
            }
            if (member == QLatin1String("Set")) {
                const QString name = message.arguments().value(1).toString();
                const QVariant value = message.arguments().value(2).value<QDBusVariant>().variant();
                ++setCalls;
                lastSetProperty = name;
                if (rejectSet) {
                    m_bus.send(message.createErrorReply(
                        QStringLiteral("org.kde.KWin.Error"),
                        QStringLiteral("el compositor rechazo el cambio")));
                    return true;
                }
                if (name == QLatin1String("current")) {
                    m_current = value.toString();
                    lastSetValue = m_current;
                    emitCurrentChanged(m_current);
                }
                m_bus.send(message.createReply());
                return true;
            }
        }
        return false;
    }

    QVariantMap properties() const
    {
        QVariantMap map;
        map.insert(QStringLiteral("count"), QVariant::fromValue<uint>(m_desktops.size()));
        map.insert(QStringLiteral("current"), m_current);
        map.insert(QStringLiteral("navigationWrappingAround"), false);
        // El array de structs se serializa como lo hace KWin: a(iss).
        // beginArray recibe el tipo del ELEMENTO (struct), no el del contenedor.
        QDBusArgument array;
        array.beginArray(qMetaTypeId<DesktopData>());
        for (const DesktopData &data : m_desktops)
            array << data;
        array.endArray();
        map.insert(QStringLiteral("desktops"), QVariant::fromValue(array));
        return map;
    }

    QVariant property(const QString &name) const
    {
        if (name == QLatin1String("desktops")) {
            QVariantMap map = properties();
            return map.value(name);
        }
        return properties().value(name);
    }

    void emitCurrentChanged(const QString &id)
    {
        // KWin cambia su propio estado y ademas emite la senal: el doble tiene
        // que hacer lo mismo o la relectura posterior devolveria otro valor.
        m_current = id;
        QDBusMessage signal = QDBusMessage::createSignal(QLatin1String(kPath),
                                                         QLatin1String(kInterface),
                                                         QStringLiteral("currentChanged"));
        signal << id;
        m_bus.send(signal);
    }

    void emitCountChanged(uint count)
    {
        QDBusMessage signal = QDBusMessage::createSignal(QLatin1String(kPath),
                                                         QLatin1String(kInterface),
                                                         QStringLiteral("countChanged"));
        signal << count;
        m_bus.send(signal);
    }

    DesktopDataVector m_desktops;
    QString m_current;
    int setCalls = 0;
    QString lastSetProperty;
    QString lastSetValue;
    bool rejectSet = false;

private:
    QDBusConnection m_bus;
};

} // namespace

int main(int argc, char *argv[])
{
    qDBusRegisterMetaType<DesktopData>();
    qDBusRegisterMetaType<DesktopDataVector>();

    QCoreApplication app(argc, argv);
    QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) {
        std::printf("FAIL: sin bus de sesion; usar dbus-run-session\n");
        return 2;
    }

    // Sin KWin en el bus: el backend debe informar el error real.
    {
        KWinDesktopBackend backend(bus);
        backend.setTimeout(2000);
        VirtualDesktopBackend::Snapshot snapshot;
        const bool ok = backend.read(snapshot);
        check(!ok, "sin org.kde.KWin la lectura falla");
        check(!snapshot.available, "sin org.kde.KWin available = false");
        check(snapshot.error.contains(QStringLiteral("ServiceUnknown")),
              "el error D-Bus es textual (ServiceUnknown)");
        QString error;
        check(!backend.setCurrent(QStringLiteral("x"), &error),
              "sin compositor, setCurrent falla");
        check(!error.isEmpty(), "setCurrent devuelve un motivo");
    }

    // KWin simulado publicado en el bus.
    FakeKWin fake(bus);
    if (!bus.registerVirtualObject(QLatin1String(kPath), &fake, QDBusConnection::SingleNode)) {
        std::printf("FAIL: no se pudo publicar el KWin simulado: %s\n",
                    qPrintable(bus.lastError().message()));
        return 2;
    }
    if (!bus.registerService(QLatin1String(kService))) {
        std::printf("FAIL: no se pudo tomar el nombre %s: %s\n", kService,
                    qPrintable(bus.lastError().message()));
        return 2;
    }
    pump(150);

    KWinDesktopBackend backend(bus);
    backend.setTimeout(2000);
    VirtualDesktops desktops;
    desktops.setBackend(&backend);

    // --- lectura -----------------------------------------------------------
    const bool refreshed = desktops.refresh();
    if (!refreshed)
        std::printf("  [diag] refresh fallo: backend=%s motivo=%s\n",
                    qPrintable(desktops.backendName()), qPrintable(desktops.lastError()));
    check(refreshed, "refresh() lee el KWin publicado");
    check(desktops.available(), "available = true con KWin en el bus");
    check(desktops.count() == 2, "count leido de la propiedad count");
    check(desktops.current() == 1, "current apunta al escritorio activo");
    check(desktops.currentName() == QStringLiteral("Principal"),
          "el nombre sale del struct a(iss)");
    check(desktops.names().size() == 2 && desktops.names().at(1) == QStringLiteral("Trabajo"),
          "la lista desktops se parsea completa");
    check(desktops.lastError().isEmpty(), "sin error tras una lectura valida");

    // --- cambio de escritorio (Properties.Set sobre `current`) -------------
    check(desktops.activate(2), "activate(2) escribe la propiedad current");
    check(fake.setCalls == 1, "se hace exactamente una escritura D-Bus");
    check(fake.lastSetProperty == QStringLiteral("current"), "se escribe la propiedad current");
    check(fake.lastSetValue == QStringLiteral("22222222-2222-2222-2222-222222222222"),
          "se escribe el uuid del escritorio pedido");
    check(desktops.current() == 2, "el shell refleja el escritorio nuevo");

    // --- senal del compositor ---------------------------------------------
    pump(200);
    fake.emitCurrentChanged(QStringLiteral("11111111-1111-1111-1111-111111111111"));
    pump(300);
    check(desktops.current() == 1, "la senal currentChanged de KWin mueve el estado");
    check(desktops.reads() == 1,
          "un id conocido no provoca consultas adicionales (1 lectura total)");

    fake.m_desktops << DesktopData{2, QStringLiteral("33333333-3333-3333-3333-333333333333"),
                                   QStringLiteral("Extra")};
    fake.emitCountChanged(3);
    pump(300);
    check(desktops.count() == 3, "countChanged provoca la relectura de la lista");
    check(desktops.reads() == 2, "y solo una relectura");

    // --- error del compositor ---------------------------------------------
    fake.rejectSet = true;
    check(!desktops.activate(3), "un error de KWin al escribir current se propaga");
    check(desktops.current() == 1, "el estado no se mueve ante un rechazo");
    check(desktops.lastError().contains(QStringLiteral("org.kde.KWin.Error")),
          "lastError lleva el nombre de error del compositor");
    fake.rejectSet = false;

    // --- desconexion del compositor ---------------------------------------
    int availabilityEvents = 0;
    bool lastAvailability = true;
    {
        VirtualDesktopBackend::Sink sink;
        sink.availabilityChanged = [&](bool available, const QString &) {
            ++availabilityEvents;
            lastAvailability = available;
        };
        backend.subscribe(sink);
    }
    bus.unregisterService(QLatin1String(kService));
    pump(400);
    check(availabilityEvents >= 1, "la desaparicion de org.kde.KWin llega como evento");
    check(lastAvailability == false, "el evento informa available = false");
    VirtualDesktopBackend::Snapshot afterExit;
    check(!backend.read(afterExit), "tras la desconexion la lectura falla");
    check(afterExit.error.contains(QStringLiteral("ServiceUnknown")),
          "el error tras la desconexion sigue siendo explicito");

    std::printf("\n%s: %d fallo(s)\n", g_failures == 0 ? "PASS" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}
