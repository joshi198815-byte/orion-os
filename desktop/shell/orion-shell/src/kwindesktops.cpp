// ORION OS — backend D-Bus de escritorios virtuales (KWin 6.6.7, medido in-guest).
//
// Lo que publica el KWin de la imagen (docs/evidence/desktop-mvp/p5-escritorios/guest-p5.txt):
//
//   /VirtualDesktopManager  org.kde.KWin.VirtualDesktopManager
//     count     u   (read)
//     current   s   (READWRITE: el uuid del escritorio activo)
//     rows      u   (readwrite)
//     navigationWrappingAround b (readwrite)
//     desktops  a(iss) (read) -> (numero 0-based, uuid, nombre)
//     senales: currentChanged(s), countChanged(u), desktopCreated(s,(iss)),
//              desktopRemoved(s), desktopDataChanged(s,(iss)), rowsChanged(u)
//     metodos: createDesktop(u,s), setDesktopName(s,s), removeDesktop(s)
//
// NO existe setCurrent(): el cambio de escritorio se hace escribiendo la
// propiedad `current` con org.freedesktop.DBus.Properties.Set. Y NO existen
// objetos /VirtualDesktop/<n>: el descriptor de cada escritorio viaja en
// `desktops`. Ambas cosas se comprobaron con dbus-send dentro de la sesion.
//
// KWin sigue siendo el unico administrador: este backend no crea ni destruye
// escritorios, solo lee y escribe `current`.

#include "kwindesktops.h"

#include <QDBusArgument>
#include <QDBusMetaType>
#include <QDBusConnectionInterface>
#include <QDBusError>
#include <QDBusObjectPath>
#include <QDBusVariant>
#include <QMetaType>
#include <QStringList>

namespace {

const char *kPath = "/VirtualDesktopManager";
const char *kInterface = "org.kde.KWin.VirtualDesktopManager";
const char *kProperties = "org.freedesktop.DBus.Properties";

bool looksLikeUuid(const QString &value)
{
    if (value.size() != 36)
        return false;
    for (int i = 0; i < value.size(); ++i) {
        const QChar c = value.at(i);
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (c != QLatin1Char('-'))
                return false;
        } else if (!c.isDigit() && !(c >= QLatin1Char('a') && c <= QLatin1Char('f'))
                   && !(c >= QLatin1Char('A') && c <= QLatin1Char('F'))) {
            return false;
        }
    }
    return true;
}

int toInt(const QVariant &value, int fallback = -1)
{
    bool ok = false;
    const int number = value.toInt(&ok);
    if (!ok)
        return fallback;
    return number;
}

QString toText(const QVariant &value)
{
    // Solo los tipos escalares de texto interesan aqui: un QDBusArgument no es
    // un id.
    if (value.metaType().id() == QMetaType::QString)
        return value.toString();
    return QString();
}

// Descriptor de escritorio tal como lo publica el KWin instalado: la firma
// medida in-guest es a(iss) — (numero, uuid, nombre). Con el tipo registrado en
// QtDBus, qdbus_cast puede leer el array aunque venga anidado en un a{sv}
// (ahí Qt lo marca read-only y la lectura manual con beginArray falla).
struct KWinDesktopData
{
    uint number = 0;
    QString id;
    QString name;
};
using KWinDesktopDataList = QList<KWinDesktopData>;

QDBusArgument &operator<<(QDBusArgument &argument, const KWinDesktopData &data)
{
    argument.beginStructure();
    argument << data.number << data.id << data.name;
    argument.endStructure();
    return argument;
}

const QDBusArgument &operator>>(const QDBusArgument &argument, KWinDesktopData &data)
{
    argument.beginStructure();
    argument >> data.number >> data.id >> data.name;
    argument.endStructure();
    return argument;
}

// Registro unico antes de cualquier lectura de D-Bus.
const bool kKWinDesktopTypesRegistered = [] {
    qDBusRegisterMetaType<KWinDesktopData>();
    qDBusRegisterMetaType<KWinDesktopDataList>();
    return true;
}();

// Un descriptor de escritorio llega como struct (numero, uuid, nombre) — se
// clasifica cada campo por su contenido para tolerar el orden de otra version.
bool parseDesktopStruct(const QDBusArgument &argument, VirtualDesktopInfo *info,
                        int *number)
{
    if (info == nullptr)
        return false;
    info->id.clear();
    info->name.clear();
    if (number != nullptr)
        *number = -1;

    if (argument.currentType() != QDBusArgument::StructureType)
        return false;

    // `structure` tiene que ser const: solo la sobrecarga const de QDBusArgument
    // es la de lectura; la no-const es de escritura y avisa "write from a
    // read-only object" cuando el argumento viene demarshalled.
    const QDBusArgument &structure = argument;
    structure.beginStructure();
    // Un descriptor de escritorio es (numero, uuid, nombre): tres escalares. Se
    // leen como maximo cuatro por si otra version agrega un campo, y
    // endStructure resincroniza el iterador al final del struct.
    for (int i = 0; i < 4 && !structure.atEnd(); ++i) {
        QVariant field;
        structure >> field;
        const QString text = toText(field);
        if (!text.isEmpty()) {
            if (looksLikeUuid(text)) {
                if (info->id.isEmpty())
                    info->id = text;
            } else if (info->name.isEmpty()) {
                info->name = text;
            }
            continue;
        }
        if (number != nullptr && *number < 0 && field.canConvert<int>())
            *number = toInt(field, -1);
    }
    structure.endStructure();
    return !info->id.isEmpty();
}

QList<VirtualDesktopInfo> parseDesktopList(const QVariant &value, QList<int> *numbers)
{
    QList<VirtualDesktopInfo> out;
    if (numbers != nullptr)
        numbers->clear();
    if (!value.isValid())
        return out;

    // Forma 1: array de structs (a(iss)), que es la del KWin instalado. Se
    // demarshalla con un tipo registrado en QtDBus: Qt marca los contenedores
    // anidados dentro de un a{sv} como "read-only" y la API de lectura manual
    // (beginArray/beginStructure) no sirve ahí, pero qdbus_cast sí.
    if (value.metaType().id() == qMetaTypeId<QDBusArgument>()) {
        const KWinDesktopDataList typed =
            qdbus_cast<KWinDesktopDataList>(value.value<QDBusArgument>());
        QList<VirtualDesktopInfo> fromArray;
        QList<int> arrayNumbers;
        for (const KWinDesktopData &data : typed) {
            VirtualDesktopInfo info;
            info.id = data.id.trimmed();
            info.name = data.name;
            if (info.id.isEmpty())
                continue;
            fromArray << info;
            arrayNumbers << int(data.number);
        }
        if (!fromArray.isEmpty()) {
            if (numbers != nullptr)
                *numbers = arrayNumbers;
            return fromArray;
        }
    }

    // Forma 2: lista ya demarshalled (QVariantList / QStringList), que es como
    // llega cuando el emisor publica `as` o cuando otra version usa object paths.
    const QVariantList list = value.toList();
    if (!list.isEmpty()) {
        for (const QVariant &item : list) {
            VirtualDesktopInfo info;
            int number = -1;
            if (item.metaType().id() == qMetaTypeId<QDBusArgument>()) {
                if (!parseDesktopStruct(item.value<QDBusArgument>(), &info, &number))
                    continue;
            } else if (item.metaType().id() == qMetaTypeId<QDBusObjectPath>()) {
                info.id = item.value<QDBusObjectPath>().path();
            } else {
                info.id = toText(item);
            }
            if (info.id.isEmpty())
                continue;
            out << info;
            if (numbers != nullptr)
                numbers->append(number);
        }
        return out;
    }

    const QString single = toText(value);
    if (!single.isEmpty()) {
        out << VirtualDesktopInfo{single, QString()};
        if (numbers != nullptr)
            numbers->append(-1);
    }
    return out;
}

// Numero de escritorio con respaldo: si el struct no traia el numero, el indice
// del array es el orden que publica el compositor.
QList<VirtualDesktopInfo> normalize(const QList<VirtualDesktopInfo> &desktops,
                                    const QList<int> &numbers)
{
    QList<VirtualDesktopInfo> out = desktops;
    for (int i = 0; i < out.size(); ++i) {
        const int number = i < numbers.size() ? numbers.at(i) : -1;
        if (out[i].name.isEmpty())
            out[i].name = QString::number(number >= 0 ? number + 1 : i + 1);
    }
    return out;
}

} // namespace

KWinDesktopBackend::KWinDesktopBackend(const QDBusConnection &connection, QObject *parent)
    : QObject(parent)
    , m_bus(connection)
{
}

QDBusMessage KWinDesktopBackend::call(const QString &path, const QString &interface,
                                      const QString &method,
                                      const QVariantList &arguments) const
{
    QDBusMessage message = QDBusMessage::createMethodCall(m_service, path, interface, method);
    for (const QVariant &argument : arguments)
        message << argument;
    return m_bus.call(message, QDBus::Block, m_timeout);
}

bool KWinDesktopBackend::read(Snapshot &out)
{
    out = Snapshot();
    out.backendName = name();

    if (!m_bus.isConnected()) {
        out.available = false;
        out.error = tr("sin bus de sesión D-Bus (%1)")
                        .arg(m_bus.lastError().message());
        return false;
    }

    const QDBusMessage reply =
        call(QLatin1String(kPath), QLatin1String(kProperties), QStringLiteral("GetAll"),
             {QString::fromLatin1(kInterface)});
    if (reply.type() == QDBusMessage::ErrorMessage) {
        out.available = false;
        out.error = QStringLiteral("%1: %2").arg(reply.errorName(), reply.errorMessage());
        return false;
    }
    if (reply.arguments().isEmpty()) {
        out.available = false;
        out.error = tr("Properties.GetAll devolvió una respuesta vacía");
        return false;
    }

    // a{sv} llega como QDBusArgument en Qt 6: hay que desmarshallarlo. Se
    // intenta primero la conversion directa y, si no produce datos, se hace
    // qdbus_cast (mismo resultado en KWin real y en un bus de prueba).
    const QVariant payload = reply.arguments().at(0);
    QVariantMap properties = payload.value<QVariantMap>();
    if (properties.isEmpty() && payload.userType() == qMetaTypeId<QDBusArgument>())
        properties = qdbus_cast<QVariantMap>(payload.value<QDBusArgument>());
    if (properties.isEmpty()) {
        out.available = false;
        out.error = tr("Properties.GetAll devolvió un a{sv} vacío");
        return false;
    }
    QList<int> numbers;
    const QVariant desktopsValue = properties.value(QStringLiteral("desktops"));
    out.desktops = parseDesktopList(desktopsValue, &numbers);
    if (qEnvironmentVariableIsSet("ORION_DESKTOP_DEBUG")) {
        qWarning("VirtualDesktopManager: claves=%lld desktopsType=%s parseados=%lld",
                 static_cast<long long>(properties.size()), desktopsValue.typeName(),
                 static_cast<long long>(out.desktops.size()));
    }
    out.desktops = normalize(out.desktops, numbers);

    int count = -1;
    if (properties.contains(QStringLiteral("count")))
        count = toInt(properties.value(QStringLiteral("count")), -1);
    if (count >= 0 && count != out.desktops.size() && out.desktops.isEmpty()) {
        // El compositor publica count sin la lista: se acepta el numero pero sin
        // ids no se puede cambiar de escritorio, y se declara el motivo.
        out.available = false;
        out.error = tr("el compositor publica count=%1 pero no la lista de escritorios")
                        .arg(count);
        return false;
    }

    if (properties.contains(QStringLiteral("current")))
        out.currentId = toText(properties.value(QStringLiteral("current")));
    if (properties.contains(QStringLiteral("navigationWrappingAround")))
        out.wrapping = properties.value(QStringLiteral("navigationWrappingAround")).toBool();

    out.available = !out.desktops.isEmpty();
    if (!out.available) {
        out.error = tr("el compositor no publica ningún escritorio virtual");
        return false;
    }
    if (out.currentId.isEmpty()) {
        // Sin `current` no se puede afirmar cual esta activo: se devuelve la
        // lista igual, con el indice activo desconocido.
        out.error = tr("el compositor no publica el escritorio activo");
    }
    return true;
}

bool KWinDesktopBackend::setCurrent(const QString &id, QString *error)
{
    if (error != nullptr)
        error->clear();
    if (!m_bus.isConnected()) {
        if (error != nullptr)
            *error = tr("sin bus de sesión D-Bus (%1)").arg(m_bus.lastError().message());
        return false;
    }
    if (id.isEmpty()) {
        if (error != nullptr)
            *error = tr("no se indicó el escritorio de destino");
        return false;
    }
    // No hay setCurrent() en KWin 6: la propiedad `current` es readwrite.
    const QDBusMessage reply =
        call(QLatin1String(kPath), QLatin1String(kProperties), QStringLiteral("Set"),
             {QString::fromLatin1(kInterface), QStringLiteral("current"),
              QVariant::fromValue(QDBusVariant(id))});
    if (reply.type() == QDBusMessage::ErrorMessage) {
        if (error != nullptr)
            *error = QStringLiteral("%1: %2").arg(reply.errorName(), reply.errorMessage());
        return false;
    }
    return true;
}

bool KWinDesktopBackend::subscribe(const Sink &sink)
{
    m_sink = sink;
    if (!m_bus.isConnected())
        return false;

    bool connected = false;

    // Cualquier senal de la interfaz de escritorios. La firma vacia hace que Qt
    // entregue el mensaje completo, asi que un cambio de firma entre versiones
    // no rompe la suscripcion (se lee el argumento real en el handler).
    connected |= m_bus.connect(m_service, QLatin1String(kPath), QLatin1String(kInterface),
                               QString(), this, SLOT(onDesktopSignal(QDBusMessage)));

    // Desconexion del compositor: el duenio de org.kde.KWin desaparece del bus.
    watchServiceOwner(true);
    return connected;
}

void KWinDesktopBackend::watchServiceOwner(bool enabled)
{
    const QString ownerPath = QStringLiteral("/org/freedesktop/DBus");
    const QString ownerInterface = QStringLiteral("org.freedesktop.DBus");
    if (!enabled) {
        m_bus.disconnect(QStringLiteral("org.freedesktop.DBus"), ownerPath, ownerInterface,
                         QStringLiteral("NameOwnerChanged"), this,
                         SLOT(onBusSignal(QDBusMessage)));
        return;
    }
    m_bus.connect(QStringLiteral("org.freedesktop.DBus"), ownerPath, ownerInterface,
                  QStringLiteral("NameOwnerChanged"), this, SLOT(onBusSignal(QDBusMessage)));
}

void KWinDesktopBackend::emitAvailability(bool available, const QString &reason)
{
    if (m_sink.availabilityChanged)
        m_sink.availabilityChanged(available, reason);
}

void KWinDesktopBackend::onDesktopSignal(const QDBusMessage &message)
{
    const QString member = message.member();
    const QVariantList arguments = message.arguments();

    if (member == QLatin1String("currentChanged")) {
        const QString id = arguments.isEmpty() ? QString() : toText(arguments.at(0));
        if (!id.isEmpty() && m_sink.currentChanged)
            m_sink.currentChanged(id);
        return;
    }
    if (member == QLatin1String("countChanged")) {
        const int count = arguments.isEmpty() ? -1 : toInt(arguments.at(0), -1);
        if (count >= 0 && m_sink.countChanged)
            m_sink.countChanged(count);
        return;
    }
    if (member == QLatin1String("desktopCreated") || member == QLatin1String("desktopRemoved")
        || member == QLatin1String("desktopDataChanged")) {
        // La lista cambio: se pide una relectura (la politica decide si hace
        // falta), nunca un sondeo periodico.
        Snapshot snapshot;
        if (read(snapshot) && m_sink.countChanged)
            m_sink.countChanged(snapshot.desktops.size());
        return;
    }
}

void KWinDesktopBackend::onBusSignal(const QDBusMessage &message)
{
    // NameOwnerChanged(nombre, antiguo, nuevo): nuevo vacio = el servicio se fue.
    const QVariantList arguments = message.arguments();
    if (arguments.size() < 3)
        return;
    if (toText(arguments.at(0)) != m_service)
        return;
    const QString newOwner = toText(arguments.at(2));
    if (newOwner.isEmpty()) {
        emitAvailability(false,
                         tr("%1 desapareció del bus de sesión (compositor cerrado)")
                             .arg(m_service));
    } else {
        emitAvailability(true, QString());
    }
}
