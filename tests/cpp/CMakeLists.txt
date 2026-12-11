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

# Seguimiento de ventanas del Dock: logica del modelo (QtCore) e integracion con
# el KWin simulado por D-Bus (kwinwindows.cpp solo entra en el binario del bus).
add_executable(test-windowtracker
    test_windowtracker.cpp
    ${ORION_SHELL_DIR}/src/windowtracker.cpp
    ${ORION_SHELL_DIR}/src/windowtracker.h
)
target_include_directories(test-windowtracker PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-windowtracker PRIVATE Qt6::Core)

add_executable(test-kwinwindows-dbus
    test_kwinwindows_dbus.cpp
    ${ORION_SHELL_DIR}/src/windowtracker.cpp
    ${ORION_SHELL_DIR}/src/windowtracker.h
    ${ORION_SHELL_DIR}/src/kwinwindows.cpp
    ${ORION_SHELL_DIR}/src/kwinwindows.h
)
target_include_directories(test-kwinwindows-dbus PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-kwinwindows-dbus PRIVATE Qt6::Core Qt6::DBus)

# Servidor de notificaciones: el mismo .cpp que corre el shell, ejercitado
# dentro de un bus D-Bus privado (llegada->toast, timeout, razones de cierre,
# acciones y contador). QTimer reales: no se simula el paso del tiempo.
add_executable(test-notifications
    test_notifications.cpp
    ${ORION_SHELL_DIR}/src/notifications.cpp
    ${ORION_SHELL_DIR}/src/notifications.h
)
target_include_directories(test-notifications PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-notifications PRIVATE Qt6::Core Qt6::DBus)

# Publicador de ventanas: se evalua el main.js REAL del script de KWin en un
# QJSEngine con los globals del compositor instrumentados (workspace, callDBus,
# readConfig, print). Verifica el payload y que no haya sondeo.
find_package(Qt6 6.4 REQUIRED COMPONENTS Qml)

add_executable(test-kwin-script-provider test_kwin_script_provider.cpp)
target_link_libraries(test-kwin-script-provider PRIVATE Qt6::Core Qt6::Qml)
target_compile_definitions(test-kwin-script-provider PRIVATE
    ORION_KWIN_SCRIPT="${ORION_SHELL_DIR}/kwin/orion-windows/contents/code/main.js")

# Preferencias del shell (T1.6): el MISMO SettingsService del shell, ejercitado
# sin UI. Verifica que lo escrito sobreviva a un arranque nuevo (segunda
# instancia leyendo el JSON), que la allowlist de posicion sea cerrada y que los
# valores fuera de rango se recorten antes de llegar a disco. XDG_CONFIG_HOME se
# aisla a un QTemporaryDir dentro del propio test.
add_executable(test-settings-service
    test_settings_service.cpp
    ${ORION_SHELL_DIR}/src/settingsservice.cpp
    ${ORION_SHELL_DIR}/src/settingsservice.h
)
target_include_directories(test-settings-service PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(test-settings-service PRIVATE Qt6::Core)

# M12 (actualizaciones): el `.cpp` que corre el shell se COMPILA aca para que un
# error de sintaxis o un include faltante no llegue a la imagen. No se ejecuta:
# el conteo depende del apt del host y seria un test no determinista.
add_library(orion-systemservices-objects OBJECT
    ${ORION_SHELL_DIR}/src/systemservices.cpp
    ${ORION_SHELL_DIR}/src/systemservices.h
)
target_include_directories(orion-systemservices-objects PRIVATE ${ORION_SHELL_DIR}/src)
target_link_libraries(orion-systemservices-objects PRIVATE Qt6::Core)

# Servicio orion-hardware (T7): MISMO backend y adaptador que corren en la
# imagen, ejercitados contra un sysfs falso en un QTemporaryDir y contra la
# interfaz D-Bus real dentro de un bus privado. La ruta se deriva de
# ORION_SHELL_DIR para no agregar otro parametro obligatorio al runner.
get_filename_component(ORION_REPO_DIR "${ORION_SHELL_DIR}/../../.." REALPATH)
set(ORION_HARDWARE_DIR "${ORION_REPO_DIR}/services/hardware/orion-hardware"
    CACHE PATH "ruta a services/hardware/orion-hardware")
if(NOT EXISTS "${ORION_HARDWARE_DIR}/src/hardwarebackend.cpp")
    message(FATAL_ERROR "no encuentro ${ORION_HARDWARE_DIR}/src/hardwarebackend.cpp")
endif()

add_executable(test-hardware-service
    test_hardware_service.cpp
    ${ORION_HARDWARE_DIR}/src/hardwarebackend.cpp
    ${ORION_HARDWARE_DIR}/src/hardwarebackend.h
    ${ORION_HARDWARE_DIR}/src/hardwareservice.cpp
    ${ORION_HARDWARE_DIR}/src/hardwareservice.h
)
target_include_directories(test-hardware-service PRIVATE ${ORION_HARDWARE_DIR}/src)
target_link_libraries(test-hardware-service PRIVATE Qt6::Core Qt6::DBus)
