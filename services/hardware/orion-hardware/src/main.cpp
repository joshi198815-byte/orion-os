// ORION OS — daemon orion-hardware: publica el estado real del hardware en el
// bus de SISTEMA (org.orion.Hardware1). Es el unico proceso que lee sysfs de
// bateria/brillo para el escritorio.
//
// Uso:
//   orion-hardware                 # servicio (systemd, bus de sistema)
//   orion-hardware --sysfs-root D  # misma logica contra otra raiz (tests/lab)
//   orion-hardware --print         # una lectura por stdout y sale (evidencia)

#include "hardwarebackend.h"
#include "hardwareservice.h"

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusError>
#include <QTextStream>
#include <QTimer>

namespace {

const char *kService = "org.orion.Hardware1";
const char *kPath = "/org/orion/Hardware1";

void printSummary(const HardwareBackend &backend)
{
    QTextStream out(stdout);
    out << "BatteryAvailable=" << (backend.batteryAvailable() ? "true" : "false") << '\n';
    out << "BatteryPercentage=" << backend.batteryPercentage() << '\n';
    out << "BatteryState=" << backend.batteryState() << '\n';
    out << "BatteryReason=" << backend.batteryReason() << '\n';
    out << "BrightnessAvailable=" << (backend.brightnessAvailable() ? "true" : "false")
        << '\n';
    out << "BrightnessPercent=" << backend.brightnessPercent() << '\n';
    out << "BrightnessReason=" << backend.brightnessReason() << '\n';
    out << "BacklightDevice=" << backend.backlightDevice() << '\n';
    const QList<SensorReading> readings = backend.sensors();
    out << "SensorsCount=" << readings.size() << '\n';
    for (const SensorReading &reading : readings)
        out << "Sensor=" << reading.name << ' ' << reading.kind << ' '
            << QString::number(reading.value, 'f', 2) << '\n';
    out.flush();
}

} // namespace

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);
    QCoreApplication::setApplicationName(QStringLiteral("orion-hardware"));
    QCoreApplication::setApplicationVersion(QStringLiteral("1.0"));

    QString sysfsRoot;
    bool printOnly = false;
    const QStringList args = app.arguments();
    for (int i = 1; i < args.size(); ++i) {
        const QString arg = args.at(i);
        if (arg == QLatin1String("--sysfs-root") && i + 1 < args.size())
            sysfsRoot = args.at(++i);
        else if (arg == QLatin1String("--print"))
            printOnly = true;
    }

    HardwareBackend backend(sysfsRoot);
    if (printOnly) {
        printSummary(backend);
        return 0;
    }

    HardwareService service(&backend);

    QDBusConnection bus = QDBusConnection::systemBus();
    if (!bus.isConnected()) {
        QTextStream(stderr) << "orion-hardware: sin bus de sistema ("
                            << bus.lastError().message() << ")\n";
        return 2;
    }
    if (!bus.registerService(QString::fromLatin1(kService))) {
        QTextStream(stderr) << "orion-hardware: no se pudo tomar "
                            << kService << " (" << bus.lastError().message() << ")\n";
        return 3;
    }
    if (!bus.registerObject(QString::fromLatin1(kPath), &service,
                            QDBusConnection::ExportAllSlots
                                | QDBusConnection::ExportAllProperties
                                | QDBusConnection::ExportAllSignals)) {
        QTextStream(stderr) << "orion-hardware: no se pudo exportar " << kPath << '\n';
        bus.unregisterService(QString::fromLatin1(kService));
        return 4;
    }

    // Relee cada 10 s: sysfs no emite eventos de bateria/brillo por udev de
    // forma fiable dentro de este alcance, y 10 s es mas barato que un inotify
    // por nodo. El cliente tambien puede forzar Refresh().
    QTimer timer;
    timer.setInterval(10000);
    QObject::connect(&timer, &QTimer::timeout, &backend, &HardwareBackend::refresh);
    timer.start();

    QTextStream(stdout) << "orion-hardware: " << kService << " en " << kPath
                        << " (sysfsRoot="
                        << (sysfsRoot.isEmpty() ? QStringLiteral("/") : sysfsRoot)
                        << ")\n";
    return app.exec();
}
