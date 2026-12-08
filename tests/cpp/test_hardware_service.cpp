// ORION OS — test del servicio orion-hardware (T7).
//
// Sin hardware real: se construye un sysfs falso en un QTemporaryDir y se ejerce
// el MISMO codigo que corre en la imagen (hardwarebackend.cpp +
// hardwareservice.cpp). Cubre:
//   - bateria presente / ausente (Available + motivo, sin porcentaje inventado)
//   - brillo disponible / no disponible (caso QEMU sin /sys/class/backlight)
//   - valores fuera de rango rechazados (0..100) y nodo intacto
//   - escritura real del nodo de backlight
//   - sensores detectados y lista vacia cuando no hay hwmon
//   - la interfaz D-Bus real en un bus privado (propiedades + error tipado)
//
// Se ejecuta con dbus-run-session (tools/testing/orion-desktop-cpp-tests.sh).

#include "hardwarebackend.h"
#include "hardwareservice.h"

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusInterface>
#include <QDBusReply>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QTemporaryDir>
#include <QVariant>

#include <cstdio>

static int g_failed = 0;
static int g_checks = 0;

static void check(bool condition, const char *what)
{
    ++g_checks;
    if (condition) {
        std::printf("ok   %s\n", what);
    } else {
        ++g_failed;
        std::printf("FALLO %s\n", what);
    }
}

static void writeFile(const QString &path, const QByteArray &content)
{
    QDir().mkpath(QFileInfo(path).absolutePath());
    QFile file(path);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate))
        std::printf("aviso: no se pudo crear %s\n", qPrintable(path));
    file.write(content);
    file.close();
}

// Arbol sysfs minimo: solo lo que el backend consulta.
static QString makeRoot(QTemporaryDir &dir)
{
    QDir(dir.path()).mkpath(QStringLiteral("sys/class/power_supply"));
    QDir(dir.path()).mkpath(QStringLiteral("sys/class/backlight"));
    QDir(dir.path()).mkpath(QStringLiteral("sys/class/hwmon"));
    return dir.path();
}

static void addBattery(const QString &root, int percent, const QString &status)
{
    const QString base = root + QStringLiteral("/sys/class/power_supply/BAT0");
    writeFile(base + QStringLiteral("/type"), "Battery\n");
    writeFile(base + QStringLiteral("/capacity"), QByteArray::number(percent) + "\n");
    writeFile(base + QStringLiteral("/status"), status.toUtf8() + "\n");
}

static void addBacklight(const QString &root, int current, int maximum)
{
    const QString base = root + QStringLiteral("/sys/class/backlight/intel_backlight");
    writeFile(base + QStringLiteral("/brightness"), QByteArray::number(current) + "\n");
    writeFile(base + QStringLiteral("/max_brightness"), QByteArray::number(maximum) + "\n");
}

static void testBattery()
{
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        HardwareBackend backend(root);
        check(!backend.batteryAvailable(), "sin BAT* -> BatteryAvailable=false");
        check(backend.batteryPercentage() == 0,
              "sin BAT* -> BatteryPercentage=0 (no se inventa 100)");
        check(!backend.batteryReason().isEmpty(),
              "sin BAT* -> BatteryReason explica el motivo");
        check(backend.batteryState() == QLatin1String("unknown"),
              "sin BAT* -> BatteryState=unknown");
    }
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        addBattery(root, 87, QStringLiteral("Charging"));
        HardwareBackend backend(root);
        check(backend.batteryAvailable(), "BAT0 type=Battery -> BatteryAvailable=true");
        check(backend.batteryPercentage() == 87, "BatteryPercentage=87");
        check(backend.batteryState() == QLatin1String("charging"), "BatteryState=charging");
        check(backend.batteryReason().isEmpty(), "con bateria el motivo queda vacio");
    }
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        addBattery(root, 40, QStringLiteral("Discharging"));
        HardwareBackend backend(root);
        check(backend.batteryState() == QLatin1String("discharging"),
              "BatteryState=discharging");
        check(backend.batteryPercentage() == 40, "BatteryPercentage=40");
    }
    {
        // Un nodo con capacity pero type=Mains no debe contarse como bateria.
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        const QString base = root + QStringLiteral("/sys/class/power_supply/AC");
        writeFile(base + QStringLiteral("/type"), "Mains\n");
        writeFile(base + QStringLiteral("/capacity"), "100\n");
        HardwareBackend backend(root);
        check(!backend.batteryAvailable(), "type=Mains no se reporta como bateria");
    }
}

static void testBrightness()
{
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        HardwareBackend backend(root);
        check(!backend.brightnessAvailable(), "sin backlight -> BrightnessAvailable=false");
        check(backend.brightnessReason().contains(QLatin1String("backlight")),
              "BrightnessReason nombra /sys/class/backlight");
        check(backend.brightnessPercent() == 0, "sin backlight -> BrightnessPercent=0");
    }
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        addBacklight(root, 500, 1000);
        HardwareBackend backend(root);
        check(backend.brightnessAvailable(), "intel_backlight -> BrightnessAvailable=true");
        check(backend.brightnessPercent() == 50, "500/1000 -> BrightnessPercent=50");
        check(backend.backlightDevice() == QLatin1String("intel_backlight"),
              "BacklightDevice=intel_backlight");
    }
    {
        // Rangos: se rechaza sin tocar el nodo.
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        addBacklight(root, 500, 1000);
        HardwareBackend backend(root);

        QString name;
        QString message;
        check(!backend.setBrightness(-1, &name, &message),
              "SetBrightness(-1) se rechaza");
        check(name == QLatin1String("org.orion.Hardware1.Error.InvalidValue"),
              "SetBrightness(-1) -> Error.InvalidValue");
        name.clear();
        check(!backend.setBrightness(101, &name, &message),
              "SetBrightness(101) se rechaza");
        check(name == QLatin1String("org.orion.Hardware1.Error.InvalidValue"),
              "SetBrightness(101) -> Error.InvalidValue");

        QFile node(root + QStringLiteral("/sys/class/backlight/intel_backlight/brightness"));
        node.open(QIODevice::ReadOnly);
        check(QString::fromLocal8Bit(node.readAll()).trimmed() == QLatin1String("500"),
              "un valor invalido no modifica el nodo del kernel");

        check(backend.setBrightness(40, &name, &message),
              "SetBrightness(40) se acepta con backlight real");
        check(backend.brightnessPercent() == 40, "tras escribir, BrightnessPercent=40");
        QFile written(root + QStringLiteral("/sys/class/backlight/intel_backlight/brightness"));
        written.open(QIODevice::ReadOnly);
        check(QString::fromLocal8Bit(written.readAll()).trimmed() == QLatin1String("400"),
              "40% sobre max=1000 escribe 400 en el nodo");
    }
    {
        // Sin backlight, escribir debe fallar con Unavailable (caso QEMU).
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        HardwareBackend backend(root);
        QString name;
        QString message;
        check(!backend.setBrightness(50, &name, &message),
              "sin backlight SetBrightness(50) se rechaza");
        check(name == QLatin1String("org.orion.Hardware1.Error.Unavailable"),
              "sin backlight -> Error.Unavailable");
    }
}

static void testSensors()
{
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        HardwareBackend backend(root);
        check(backend.sensors().isEmpty(), "sin hwmon -> lista de sensores vacia");
    }
    {
        QTemporaryDir dir;
        const QString root = makeRoot(dir);
        const QString base = root + QStringLiteral("/sys/class/hwmon/hwmon0");
        writeFile(base + QStringLiteral("/name"), "coretemp\n");
        writeFile(base + QStringLiteral("/temp1_input"), "45000\n");
        writeFile(base + QStringLiteral("/temp2_input"), "39000\n");
        HardwareBackend backend(root);
        const QList<SensorReading> readings = backend.sensors();
        check(readings.size() == 2, "hwmon con 2 temps -> 2 sensores");
        check(!readings.isEmpty() && readings.first().name == QLatin1String("coretemp"),
              "el sensor lleva el nombre de hwmon");
        check(!readings.isEmpty() && qAbs(readings.first().value - 45.0) < 0.001,
              "45000 miliC -> 45.00 C (sin adivinar unidad)");
    }
}

static void testDbus()
{
    QDBusConnection bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) {
        check(false, "hay un bus D-Bus de sesion para el test");
        return;
    }

    QTemporaryDir dir;
    const QString root = makeRoot(dir);
    addBattery(root, 63, QStringLiteral("Discharging"));
    HardwareBackend backend(root);
    HardwareService service(&backend);

    const QString name = QStringLiteral("org.orion.Hardware1.Test");
    const QString path = QStringLiteral("/org/orion/Hardware1");
    if (!bus.registerService(name)) {
        check(false, "el nombre de prueba se registra en el bus");
        return;
    }
    check(bus.registerObject(path, &service,
                             QDBusConnection::ExportAllSlots
                                 | QDBusConnection::ExportAllProperties
                                 | QDBusConnection::ExportAllSignals),
          "el objeto /org/orion/Hardware1 se exporta");

    QDBusInterface iface(name, path, QStringLiteral("org.orion.Hardware1"), bus);
    check(iface.isValid(), "la interfaz org.orion.Hardware1 introspecciona");

    // Properties.Get se pide con QDBusMessage: QDBusInterface::call despacha
    // sobre SU interfaz (org.orion.Hardware1), no sobre Properties. La respuesta
    // viene envuelta en una variante ("v") que hay que desenvolver.
    const auto getProperty = [&name, &path, &bus](const QString &property) -> QVariant {
        QDBusMessage call = QDBusMessage::createMethodCall(
            name, path, QStringLiteral("org.freedesktop.DBus.Properties"),
            QStringLiteral("Get"));
        call << QStringLiteral("org.orion.Hardware1") << property;
        const QDBusMessage reply = bus.call(call, QDBus::Block, 3000);
        if (reply.type() != QDBusMessage::ReplyMessage || reply.arguments().isEmpty()) {
            std::printf("aviso: Properties.Get %s -> %s %s\n", qPrintable(property),
                        qPrintable(reply.errorName()), qPrintable(reply.errorMessage()));
            return QVariant();
        }
        return qvariant_cast<QDBusVariant>(reply.arguments().first()).variant();
    };

    const QVariant percent = getProperty(QStringLiteral("BatteryPercentage"));
    check(percent.isValid() && percent.toInt() == 63,
          "Properties.Get BatteryPercentage por bus devuelve 63");

    const QVariant available = getProperty(QStringLiteral("BrightnessAvailable"));
    check(available.isValid() && !available.toBool(),
          "Properties.Get BrightnessAvailable=false sin backlight");

    // Valor fuera de rango por D-Bus: debe volver un error tipado, no un bool.
    const QDBusReply<QString> bad =
        iface.call(QStringLiteral("SetBrightness"), 200);
    check(!bad.isValid(), "SetBrightness(200) por bus falla");
    check(bad.error().name() == QLatin1String("org.orion.Hardware1.Error.InvalidValue"),
          "SetBrightness(200) -> org.orion.Hardware1.Error.InvalidValue");

    const QVariant sensors = getProperty(QStringLiteral("Sensors"));
    check(sensors.isValid() && sensors.toStringList().isEmpty(),
          "Properties.Get Sensors es una lista vacia, no datos inventados");

    const QVariant reason = getProperty(QStringLiteral("BrightnessReason"));
    check(reason.toString().contains(QLatin1String("backlight")),
          "Properties.Get BrightnessReason nombra el nodo ausente");

    bus.unregisterObject(path);
    bus.unregisterService(name);
}

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);

    testBattery();
    testBrightness();
    testSensors();
    testDbus();

    std::printf("CHECKS=%d FALLOS=%d\n", g_checks, g_failed);
    if (g_failed != 0) {
        std::printf("RESULTADO=FALLO\n");
        return 1;
    }
    std::printf("RESULTADO=PASS\n");
    return 0;
}
