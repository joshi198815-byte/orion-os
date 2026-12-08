cmake_minimum_required(VERSION 3.16)

# ORION OS — servicio orion-hardware (T7).
# Publica bateria, brillo y sensores reales en el bus de SISTEMA como
# org.orion.Hardware1. Es una unidad de sistema independiente del shell: se
# compila y se instala en la imagen por tools/build/build-base-image.sh.

project(orion-hardware LANGUAGES CXX VERSION 1.0.0)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(Qt6 6.4 REQUIRED COMPONENTS Core DBus)

add_executable(orion-hardware
    src/main.cpp
    src/hardwarebackend.cpp
    src/hardwarebackend.h
    src/hardwareservice.cpp
    src/hardwareservice.h
)

target_link_libraries(orion-hardware PRIVATE Qt6::Core Qt6::DBus)

install(TARGETS orion-hardware RUNTIME DESTINATION bin)
install(FILES data/orion-hardware.service
        DESTINATION /usr/lib/systemd/system)
install(FILES data/org.orion.Hardware1.conf
        DESTINATION /usr/share/dbus-1/system.d)
