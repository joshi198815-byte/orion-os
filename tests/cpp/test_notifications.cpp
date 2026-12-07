// ORION OS — verificación funcional del servidor de notificaciones del shell.
//
// Instancia el NotificationServer REAL (src/notifications.cpp) dentro de un bus
// D-Bus privado y comprueba el comportamiento observable del §8 del Desktop MVP:
//   llegada -> toast visible con los datos de la notificación
//   expiración por timeout -> NotificationClosed(id, 1)
//   descarte manual        -> NotificationClosed(id, 2)
//   CloseNotification()    -> NotificationClosed(id, 3)
//   acción invocada        -> ActionInvoked(id, clave real); sólo claves propias
//   contador del centro    -> siempre igual al número de notificaciones vivas
//
// Se ejecuta con `dbus-run-session` (como los tests de escritorios virtuales),
// sin GUI, sin compositor y sin GPU. No usa QtTest: mismo estilo que
// test_applauncher.cpp / test_virtualdesktops_dbus.cpp.
//
// Uso: ./test-notifications   (exit 0 = todo el contrato se cumple)

#include "notifications.h"

#include <QCoreApplication>
#include <QDBusConnection>
#include <QEventLoop>
#include <QTimer>
#include <QVariantMap>

#include <cstdio>

namespace {

int g_failures = 0;

void check(bool condition, const char *what)
{
    std::printf("%-72s %s\n", what, condition ? "PASS" : "FAIL");
    if (!condition)
        ++g_failures;
}

// Espera de eventos real: los timeouts del servidor son QTimer de verdad.
void waitMs(int milliseconds)
{
    QEventLoop loop;
    QTimer::singleShot(milliseconds, &loop, &QEventLoop::quit);
    loop.exec();
}

QVariantMap hint(const char *key, const QVariant &value)
{
    QVariantMap hints;
    hints.insert(QString::fromLatin1(key), value);
    return hints;
}

// Captura de las señales que interesan, sin QtTest.
struct Recorder {
    QList<QPair<uint, uint>> closed;
    QList<QPair<uint, QString>> invoked;

    void attach(NotificationServer *server)
    {
        QObject::connect(server, &NotificationServer::NotificationClosed,
                         [this](uint id, uint reason) { closed.append({id, reason}); });
        QObject::connect(server, &NotificationServer::ActionInvoked,
                         [this](uint id, const QString &key) { invoked.append({id, key}); });
    }

    uint lastReason() const { return closed.isEmpty() ? 0u : closed.last().second; }
    void clear()
    {
        closed.clear();
        invoked.clear();
    }
};

// Receptor de las señales que viajan por el bus. QDBusConnection::connect no
// acepta un lambda en esta version de Qt, asi que el destino es un slot real.
class WireListener : public QObject
{
    Q_OBJECT
public:
    int closed = 0;
    uint closedId = 0;
    uint closedReason = 0;
    int invoked = 0;
    QString invokedKey;

public slots:
    void onClosed(uint id, uint reason)
    {
        ++closed;
        closedId = id;
        closedReason = reason;
    }
    void onInvoked(uint id, const QString &actionKey)
    {
        Q_UNUSED(id)
        ++invoked;
        invokedKey = actionKey;
    }
};

} // namespace

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);

    if (!QDBusConnection::sessionBus().isConnected()) {
        std::printf("FALLO: no hay bus de sesion (correr con dbus-run-session)\n");
        return 2;
    }

    NotificationServer server;
    Recorder rec;
    rec.attach(&server);

    // --- 0. Registro real del servicio --------------------------------------
    server.listen();
    check(server.available(), "listen() registra org.freedesktop.Notifications");
    check(server.status().contains(QStringLiteral("registrado")),
          "el estado informa el registro real");
    const QStringList capabilities = server.GetCapabilities();
    check(capabilities.contains(QStringLiteral("actions")),
          "GetCapabilities anuncia acciones (la UI las implementa)");

    // --- 1. Llegada: el toast aparece con los datos de la notificacion ------
    check(!server.toastVisible(), "sin notificaciones no hay toast");
    QVariantMap hints;
    hints.insert(QStringLiteral("urgency"), 1);
    const uint idNormal = server.Notify(
        QStringLiteral("Correo"), 0, QString(), QStringLiteral("Nuevo mensaje"),
        QStringLiteral("Llegó un correo de ORION"),
        {QStringLiteral("default"), QString(), QStringLiteral("open"), QStringLiteral("Abrir")},
        hints, 400);
    check(idNormal != 0, "Notify() devuelve un id distinto de 0");
    check(server.count() == 1, "el modelo tiene exactamente 1 fila");
    check(server.toastVisible(), "llegada -> toastVisible");
    check(server.toastId() == static_cast<int>(idNormal), "el toast muestra el id recien llegado");
    check(server.toastSummary() == QStringLiteral("Nuevo mensaje"), "el toast trae el resumen real");
    check(server.toastAppName() == QStringLiteral("Correo"), "el toast trae la aplicacion real");
    check(server.toastActions().size() == 2,
          "el modelo conserva las 2 acciones (default + etiquetada)");
    const QVariantMap defaultAction = server.toastActions().at(0).toMap();
    const QVariantMap labelledAction = server.toastActions().at(1).toMap();
    check(defaultAction.value(QStringLiteral("key")).toString() == QStringLiteral("default")
              && defaultAction.value(QStringLiteral("isDefault")).toBool(),
          "la accion 'default' se distingue como implicita");
    check(!labelledAction.value(QStringLiteral("isDefault")).toBool()
              && labelledAction.value(QStringLiteral("label")).toString() == QStringLiteral("Abrir"),
          "la accion etiquetada conserva su etiqueta y no es implicita");
    const QModelIndex first = server.index(0);
    check(server.data(first, NotificationServer::HasActionsRole).toBool(),
          "la fila declara que tiene acciones");
    check(server.data(first, NotificationServer::DefaultActionRole).toBool(),
          "la fila declara que tiene accion implicita");

    // --- 2. Expiracion por timeout: razon 1 --------------------------------
    rec.clear();
    waitMs(700);
    check(rec.closed.size() == 1, "el timeout emite exactamente un cierre");
    check(rec.closed.isEmpty() || rec.closed.first().second == 1,
          "cierre por expiracion usa la razon 1 (Expired)");
    check(server.count() == 0, "al expirar, la fila sale del modelo (contador real)");
    check(!server.toastVisible(), "al expirar, el toast se apaga");

    // --- 3. Una notificacion sin acciones no expone botones ----------------
    const uint idPlain = server.Notify(QStringLiteral("Sistema"), 0, QString(), QStringLiteral("Listo"),
                                      QStringLiteral("Sin acciones"), QStringList(), hints, 300);
    check(idPlain != 0 && server.count() == 1, "una notificacion simple tambien entra al modelo");
    check(!server.data(server.index(0), NotificationServer::HasActionsRole).toBool(),
          "sin acciones, la fila no declara acciones (no se dibujan botones)");
    check(server.toastActions().isEmpty(), "sin acciones, el toast no trae botones");
    check(!server.invokeDefaultAction(server.indexForId(idPlain)),
          "invocar 'default' sin accion implicita no emite nada");

    // --- 4. Descarte manual: razon 2, y el contador sigue siendo el real ---
    rec.clear();
    check(server.dismiss(server.indexForId(idPlain)), "dismiss() acepta una fila existente");
    check(rec.lastReason() == 2, "descarte del usuario usa la razon 2 (DismissedByUser)");
    check(server.count() == 0, "tras descartar, el contador vuelve a 0");
    check(!server.dismiss(7), "dismiss() de una fila inexistente devuelve false");

    // --- 5. Accion etiquetada: clave correcta y la notificacion permanece --
    rec.clear();
    const uint idAction = server.Notify(
        QStringLiteral("Reproductor"), 0, QString(), QStringLiteral("Sonando"),
        QStringLiteral("Album nuevo"),
        {QStringLiteral("default"), QString(),
         QStringLiteral("next"), QStringLiteral("Siguiente")},
        hint("urgency", 2), 8000);
    const int actionRow = server.indexForId(idAction);
    check(actionRow == 0 && server.count() == 1, "la notificacion con acciones entra al modelo");
    check(server.invokeAction(actionRow, QStringLiteral("next")),
          "invokeAction() acepta una clave que la notificacion declaro");
    check(rec.invoked.size() == 1, "la accion emite exactamente un ActionInvoked");
    check(!rec.invoked.isEmpty() && rec.invoked.first().first == idAction
              && rec.invoked.first().second == QStringLiteral("next"),
          "ActionInvoked lleva el id y la clave 'next'");
    check(server.count() == 1, "una accion etiquetada no cierra la notificacion");
    check(!server.invokeAction(actionRow, QStringLiteral("inventada")),
          "una clave que la aplicacion no declaro no se emite");
    check(rec.invoked.size() == 1, "la clave invalida no agrega ActionInvoked");
    check(!server.toastVisible(), "invocar una accion retira el toast");

    // --- 6. Accion implicita: cierra con razon 2 (resident ausente) --------
    rec.clear();
    check(server.invokeDefaultAction(server.indexForId(idAction)),
          "invokeDefaultAction() encuentra la accion implicita");
    check(!rec.invoked.isEmpty() && rec.invoked.last().second == QStringLiteral("default"),
          "ActionInvoked emite la clave 'default'");
    check(rec.lastReason() == 2, "sin resident, la accion implicita cierra con razon 2");
    check(server.count() == 0, "la accion implicita saca la fila del modelo");

    // --- 7. resident=true: la accion implicita NO cierra -------------------
    rec.clear();
    const uint idResident = server.Notify(
        QStringLiteral("Chat"), 0, QString(), QStringLiteral("Llamada"),
        QStringLiteral("Entrante"),
        {QStringLiteral("default"), QString(), QStringLiteral("mute"), QStringLiteral("Silenciar")},
        hint("resident", true), 8000);
    const int residentRow = server.indexForId(idResident);
    check(server.invokeAction(residentRow, QStringLiteral("default")),
          "resident: la accion implicita se emite");
    check(rec.closed.isEmpty(), "resident: no se cierra la notificacion");
    check(server.count() == 1, "resident: la fila sigue en el centro (contador real)");
    check(server.invokeAction(residentRow, QStringLiteral("mute")),
          "resident: la accion etiquetada tambien se emite");
    check(server.count() == 1, "resident: sigue viva despues de la accion etiquetada");

    // --- 8. Cierre por llamada: razon 3 ------------------------------------
    rec.clear();
    server.CloseNotification(idResident);
    check(rec.lastReason() == 3, "CloseNotification usa la razon 3 (ClosedByCall)");
    check(server.count() == 0, "CloseNotification saca la fila del modelo");
    rec.clear();
    server.CloseNotification(9999);
    check(rec.closed.isEmpty(), "CloseNotification de un id inexistente no emite nada");

    // --- 9. Mas de una notificacion: contador y toast no discrepan --------
    rec.clear();
    const uint idA = server.Notify(QStringLiteral("Uno"), 0, QString(), QStringLiteral("Primera"),
                                  QString(), QStringList(), hints, 300);
    waitMs(150);
    const uint idB = server.Notify(QStringLiteral("Dos"), 0, QString(), QStringLiteral("Segunda"),
                                  QString(), QStringList(), hints, 5000);
    check(server.count() == 2, "dos notificaciones -> contador 2");
    check(server.toastVisible() && server.toastId() == static_cast<int>(idB),
          "el toast muestra la ultima que llego");
    waitMs(300);
    check(rec.closed.size() == 1 && rec.closed.first().first == idA,
          "la primera expira con su propio timer aunque haya llegado otra");
    check(rec.closed.isEmpty() || rec.closed.first().second == 1,
          "esa expiracion tambien usa la razon 1");
    check(server.count() == 1, "tras expirar la primera, el contador es 1");
    check(server.toastVisible() && server.toastId() == static_cast<int>(idB),
          "el toast de la segunda sigue visible");

    // --- 10. hideToast(): se apaga el aviso, no la notificacion -----------
    server.hideToast();
    check(!server.toastVisible(), "hideToast() apaga el popup");
    check(server.count() == 1, "hideToast() NO descarta la notificacion");
    check(rec.closed.size() == 1, "hideToast() no emite NotificationClosed");

    // --- 11. Reglas puras de acciones y timeout --------------------------
    check(NotificationServer::parseActions({}).isEmpty(), "lista vacia -> sin acciones");
    const QVariantList odd = NotificationServer::parseActions(
        {QStringLiteral("a"), QStringLiteral("A"), QStringLiteral("suelta")});
    check(odd.size() == 1, "un par impar se descarta: no se inventa un boton sin etiqueta");
    const QVariantList unlabelled = NotificationServer::parseActions(
        {QStringLiteral("b"), QString()});
    check(unlabelled.isEmpty(), "una accion etiquetada sin etiqueta no se dibuja");
    const QVariantList onlyDefault = NotificationServer::parseActions(
        {QStringLiteral("default"), QString()});
    check(onlyDefault.size() == 1
              && onlyDefault.first().toMap().value(QStringLiteral("isDefault")).toBool(),
          "'default' con etiqueta vacia se conserva como accion implicita");

    check(NotificationServer::resolveTimeout(-1, 1) == 6000,
          "timeout por defecto normal = 6 s");
    check(NotificationServer::resolveTimeout(-1, 2) == 12000,
          "timeout por defecto critico = 12 s");
    check(NotificationServer::resolveTimeout(0, 1) == 20000,
          "expireTimeout 0 (no expira sola) acota el toast a 20 s");
    check(NotificationServer::resolveTimeout(5000, 1) == 5000,
          "un expireTimeout explicito se respeta");
    check(NotificationServer::resolveTimeout(60000, 1) == 15000,
          "un expireTimeout absurdo se acota a 15 s");

    // --- 12. dismissAll deja el modelo y el toast coherentes --------------
    rec.clear();
    server.dismissAll();
    check(server.count() == 0, "dismissAll deja el contador en 0");
    check(!server.toastVisible(), "dismissAll apaga el toast");
    check(rec.closed.size() == 1 && rec.closed.first().second == 2,
          "dismissAll cierra con razon 2 cada notificacion viva");

    // --- 13. Las senales tambien salen por el bus (no solo como emit) ------
    // El objeto se registra SIN ExportAllSignals (QtDBus no puede relayar las
    // senales de QAbstractItemModel); NotificationClosed y ActionInvoked se
    // publican a mano. Esto verifica el camino por el cable, no el emit local.
    WireListener wire;
    QDBusConnection bus = QDBusConnection::sessionBus();
    const bool subscribed = bus.connect(
        QString(), QStringLiteral("/org/freedesktop/Notifications"),
        QStringLiteral("org.freedesktop.Notifications"), QStringLiteral("NotificationClosed"),
        &wire, SLOT(onClosed(uint, uint)));
    const bool subscribedAction = bus.connect(
        QString(), QStringLiteral("/org/freedesktop/Notifications"),
        QStringLiteral("org.freedesktop.Notifications"), QStringLiteral("ActionInvoked"),
        &wire, SLOT(onInvoked(uint, QString)));
    check(subscribed && subscribedAction, "el test se suscribe a las senales de la spec");

    const uint idWire = server.Notify(
        QStringLiteral("Bus"), 0, QString(), QStringLiteral("Por el cable"),
        QStringLiteral("cuerpo"),
        {QStringLiteral("open"), QStringLiteral("Abrir")}, hint("urgency", 1), 5000);
    check(server.invokeAction(server.indexForId(idWire), QStringLiteral("open")),
          "el test invoca una accion de la notificacion del cable");
    check(server.dismiss(server.indexForId(idWire)),
          "el test descarta la notificacion por el camino normal");
    waitMs(400);
    check(wire.invoked == 1 && wire.invokedKey == QStringLiteral("open"),
          "ActionInvoked llega por el bus con la clave real");
    check(wire.closed == 1 && wire.closedId == idWire && wire.closedReason == 2,
          "NotificationClosed llega por el bus con la razon 2");

    // --- 13. Pila de toasts: varias a la vez, cap y salidas independientes --
    // El servidor mantiene hasta kMaxVisibleToasts avisos visibles. Cada entrada
    // apunta a una notificacion del modelo: su vida la lleva la fila, no el toast.
    rec.clear();
    server.dismissAll();
    rec.clear();
    check(server.toastCount() == 0, "sin notificaciones vivas la pila de toasts esta vacia");
    check(NotificationServer::kMaxVisibleToasts == 3,
          "el maximo visible documentado es 3");

    const uint idPilaUno = server.Notify(QStringLiteral("Uno"), 0, QString(),
                                         QStringLiteral("Primera viva"),
                                         QStringLiteral("cuerpo uno"), QStringList(),
                                         hint("urgency", 1), 6000);
    const uint idPilaDos = server.Notify(
        QStringLiteral("Dos"), 0, QString(), QStringLiteral("Segunda viva"),
        QStringLiteral("cuerpo dos"),
        {QStringLiteral("open"), QStringLiteral("Abrir")}, hint("urgency", 1), 6000);
    check(server.count() == 2, "dos notificaciones vivas -> el contador del centro es 2");
    check(server.toastCount() == 2, "dos notificaciones vivas -> dos toasts a la vez");
    check(server.toasts().size() == 2, "toasts() expone la pila completa al QML");
    const QVariantMap topToast = server.toasts().first().toMap();
    const QVariantMap bottomToast = server.toasts().last().toMap();
    check(topToast.value(QStringLiteral("id")).toInt() == static_cast<int>(idPilaDos),
          "el toast mas nuevo se dibuja arriba");
    check(bottomToast.value(QStringLiteral("id")).toInt() == static_cast<int>(idPilaUno),
          "el toast mas viejo queda abajo, no se pierde");
    check(topToast.value(QStringLiteral("summary")).toString() == QStringLiteral("Segunda viva")
              && bottomToast.value(QStringLiteral("summary")).toString()
                     == QStringLiteral("Primera viva"),
          "cada toast conserva SU resumen");
    check(topToast.value(QStringLiteral("actions")).toList().size() == 1
              && bottomToast.value(QStringLiteral("actions")).toList().isEmpty(),
          "cada toast conserva SUS acciones");
    check(server.toastId() == static_cast<int>(idPilaDos) && server.toastVisible(),
          "toastId sigue siendo el de arriba (compatibilidad con el toast unico)");

    // Descartar el de arriba no toca al de abajo.
    check(server.dismiss(server.indexForId(idPilaDos)),
          "se descarta la notificacion del toast de arriba");
    check(server.toastCount() == 1, "descartar uno deja el otro en la pila");
    check(server.toastId() == static_cast<int>(idPilaUno),
          "el toast de abajo toma el lugar sin desaparecer");
    check(rec.closed.size() == 1 && rec.closed.first().second == 2,
          "ese descarte emite NotificationClosed con la razon 2");
    check(server.count() == 1, "el contador del centro baja a 1: total real de vivas");

    // La primera expira con su propio timer y no arrastra a la pila.
    server.dismissAll();
    rec.clear();
    const uint idExp1 = server.Notify(QStringLiteral("Corta"), 0, QString(),
                                      QStringLiteral("Vence pronto"), QString(), QStringList(),
                                      hint("urgency", 1), 200);
    const uint idExp2 = server.Notify(QStringLiteral("Larga"), 0, QString(),
                                      QStringLiteral("Sigue viva"), QString(), QStringList(),
                                      hint("urgency", 1), 6000);
    check(server.toastCount() == 2, "entran dos avisos a la pila a la vez");
    waitMs(400); // solo el primero tenia 200 ms de vida
    check(server.count() == 1 && server.indexForId(idExp1) < 0,
          "la primera expiro sin tocar a la segunda");
    check(rec.closed.size() == 1 && rec.closed.first().first == idExp1
              && rec.closed.first().second == 1,
          "la expiracion usa la razon 1 y solo afecta a su id");
    check(server.toastCount() == 1 && server.toastId() == static_cast<int>(idExp2),
          "la que sigue viva conserva su aviso con su propio timer");

    // Cap visible: la cuarta notificacion no agranda la pila, pero SI cuenta en
    // el centro (no se pierde: solo se omite el aviso).
    server.dismissAll();
    rec.clear();
    const uint idCap1 = server.Notify(QStringLiteral("C1"), 0, QString(), QStringLiteral("Cap 1"),
                                      QString(), QStringList(), hint("urgency", 1), 6000);
    const uint idCap2 = server.Notify(QStringLiteral("C2"), 0, QString(), QStringLiteral("Cap 2"),
                                      QString(), QStringList(), hint("urgency", 1), 6000);
    const uint idCap3 = server.Notify(QStringLiteral("C3"), 0, QString(), QStringLiteral("Cap 3"),
                                      QString(), QStringList(), hint("urgency", 1), 6000);
    const uint idCap4 = server.Notify(QStringLiteral("C4"), 0, QString(), QStringLiteral("Cap 4"),
                                      QString(), QStringList(), hint("urgency", 1), 6000);
    check(server.count() == 4, "cuatro vivas -> el contador del centro es 4");
    check(server.toastCount() == NotificationServer::kMaxVisibleToasts,
          "la pila se corta en el maximo visible (3), no crece con el contador");
    const QVariantMap capTop = server.toasts().first().toMap();
    const QVariantMap capBottom = server.toasts().last().toMap();
    check(capTop.value(QStringLiteral("id")).toInt() == static_cast<int>(idCap4)
              && capBottom.value(QStringLiteral("id")).toInt() == static_cast<int>(idCap2),
          "los 3 visibles son los mas nuevos; el que no entra no se encola");
    check(server.indexForId(idCap1) >= 0 && server.indexForId(idCap2) >= 0,
          "las que no entran en pantalla siguen vivas en el centro");

    // hideToast(id) retira solo ese aviso.
    check(server.hideToast(static_cast<int>(idCap4)) == true,
          "hideToast(id) retira el aviso indicado");
    check(server.toastCount() == 2 && server.indexForId(idCap4) >= 0,
          "retirar el aviso no descarta la notificacion");
    server.dismissAll();
    check(server.toastCount() == 0, "dismissAll vacia la pila entera");

    std::printf("\nRESULTADO: %s (%d fallo(s))\n", g_failures == 0 ? "OK" : "FAIL", g_failures);
    return g_failures == 0 ? 0 : 1;
}

// AUTOMOC: el Q_OBJECT de WireListener vive en este .cpp, no en un header.
#include "test_notifications.moc"
