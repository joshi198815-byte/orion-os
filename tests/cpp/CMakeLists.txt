cmake_minimum_required(VERSION 3.16)

# ORION OS — build aislado de los tests C++ del escritorio.
# No forma parte del target de produccion del shell: compila la misma unidad
# (src/applauncher.cpp) contra un main() de prueba, para poder verificar el
# comportamiento real sin GTK, sin Wayland y sin GPU.
project(orion-desktop-tests LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

# ORION_SHELL_DIR debe apuntar a desktop/shell/orion-shell.
if(NOT DEFINED ORION_SHELL_DIR)
    message(FATAL_ERROR "definí ORION_SHELL_DIR (ruta a desktop/shell/orion-shell)")
endif()

find_package(Qt6 6.4 REQUIRED COMPONENTS Core)

add_executable(test-applauncher
    test_applauncher.cpp
    ${ORION_SHELL_DIR}/src/applauncher.cpp
    ${ORION_SHELL_DIR}/src/applauncher.h
)

target_include_directories(test-applauncher PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-applauncher PRIVATE Qt6::Core)

# Escritorios virtuales: la logica (QtCore) y la integracion real por D-Bus.
# La unidad comun es src/virtualdesktops.cpp; src/kwindesktops.cpp solo entra en
# el binario que se ejecuta contra un bus.
add_executable(test-virtualdesktops
    test_virtualdesktops.cpp
    ${ORION_SHELL_DIR}/src/virtualdesktops.cpp
    ${ORION_SHELL_DIR}/src/virtualdesktops.h
)
target_include_directories(test-virtualdesktops PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-virtualdesktops PRIVATE Qt6::Core)

find_package(Qt6 6.4 REQUIRED COMPONENTS DBus)

add_executable(test-virtualdesktops-dbus
    test_virtualdesktops_dbus.cpp
    ${ORION_SHELL_DIR}/src/virtualdesktops.cpp
    ${ORION_SHELL_DIR}/src/virtualdesktops.h
    ${ORION_SHELL_DIR}/src/kwindesktops.cpp
    ${ORION_SHELL_DIR}/src/kwindesktops.h
)
target_include_directories(test-virtualdesktops-dbus PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-virtualdesktops-dbus PRIVATE Qt6::Core Qt6::DBus)
