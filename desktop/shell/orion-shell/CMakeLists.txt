cmake_minimum_required(VERSION 3.16)

project(orion-shell
    VERSION 0.1.0
    DESCRIPTION "ORION OS graphical shell (Qt 6 / QML over Wayland)"
    LANGUAGES CXX C
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

# QuickControls2 NO se enlaza: el shell usa los modulos QML de Controls solo a
# traves de los paquetes de runtime (qml6-module-qtquick-controls). Enlazar la
# libreria C++ obligaria a las cabeceras de QuickControls2 en el rootfs sin
# aportar nada al shell.
# Qt6::DBus lo usa el servidor de notificaciones (org.freedesktop.Notifications).
find_package(Qt6 6.4 REQUIRED COMPONENTS Core Gui Qml Quick WaylandClient DBus)

# LayerShellQt es opcional: si esta presente, la barra superior y el dock toman
# el rol wlr-layer-shell y el compositor los mantiene sobre las ventanas. Sin el,
# el shell funciona igual con ventanas ancladas (ver src/layershell.cpp).
find_package(LayerShellQt QUIET)

qt_standard_project_setup(REQUIRES 6.4)

set_source_files_properties(Theme.qml PROPERTIES QT_QML_SINGLETON_TYPE TRUE)

qt_add_executable(orion-shell
    src/main.cpp
    src/applauncher.h
    src/applauncher.cpp
    src/assetpaths.h
    src/assetpaths.cpp
    src/sessionmanager.h
    src/sessionmanager.cpp
    src/settingsservice.h
    src/settingsservice.cpp
    src/systemservices.h
    src/systemservices.cpp
    src/systemstatus.h
    src/systemstatus.cpp
    src/virtualdesktops.h
    src/virtualdesktops.cpp
    src/kwindesktops.h
    src/kwindesktops.cpp
    src/windowtracker.h
    src/windowtracker.cpp
    src/kwinwindows.h
    src/kwinwindows.cpp
    src/notifications.h
    src/notifications.cpp
    src/lockmanager.h
    src/lockmanager.cpp
    src/shellbridge.h
    src/shellbridge.cpp
    src/layershell.h
    src/layershell.cpp
    src/layershell_qml.h
    src/layershell_qml.cpp
)

# Raiz del monorepo en el binario: AssetPaths la usa para encontrar el brand kit
# cuando el shell corre desde un build local (sin /usr/share/orion/assets).
# El fuente vive en desktop/shell/orion-shell, asi que la raiz son tres niveles.
get_filename_component(ORION_REPO_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
target_compile_definitions(orion-shell PRIVATE ORION_REPO_ROOT="${ORION_REPO_ROOT}")

qt_add_qml_module(orion-shell
    URI Orion.Shell
    VERSION 1.0
    # RESOURCE_PREFIX es el prefijo estandar de Qt 6: el QQmlEngine busca los
    # modulos embebidos en ":/qt/qml". Sin el, los recursos se compilan en
    # ":/Orion/Shell" (el qmldir generado lo delata: `prefer :/Orion/Shell/`),
    # que NO esta en importPathList, y en runtime main.cpp falla con
    #   QQmlApplicationEngine failed to load component
    #   Module "Orion.Shell" contains no type named "Main"
    # Evidencia del fallo real: docs/evidence/phase4-virgl/
    #   VIRGL-20261201T042959Z/guest-kwin.log; el shell salia con estado 3 y
    # arrastraba la sesion completa al fallback de consola.
    RESOURCE_PREFIX "/qt/qml"
    QML_FILES
        Main.qml
        Theme.qml
        TopBar.qml
        Dock.qml
    Taskbar.qml
        Launcher.qml
        OrionPanel.qml
        SessionMenu.qml
        QuickSettings.qml
        DesktopSwitcher.qml
        SettingsPanel.qml
        NotificationCenter.qml
        NotificationToast.qml
        LockScreen.qml
        # Sistema de diseno compartido. Son tipos del propio modulo Orion.Shell:
        # se registran por nombre de archivo y los paneles los usan sin import
        # extra (importarse a si mismo dentro del modulo crea un ciclo).
        OrionSurface.qml
        OrionIcon.qml
        OrionIconButton.qml
        OrionStatusPill.qml
        OrionTextField.qml
        OrionMenuRow.qml
        OrionSliderRow.qml
        OrionChip.qml
        OrionActionButton.qml
OrionButton.qml
)

target_link_libraries(orion-shell PRIVATE
    Qt6::Core
    Qt6::Gui
    Qt6::Qml
    Qt6::Quick
    Qt6::WaylandClient
    Qt6::DBus
)

if(LayerShellQt_FOUND)
    target_compile_definitions(orion-shell PRIVATE ORION_HAVE_LAYERSHELLQT)
    target_link_libraries(orion-shell PRIVATE LayerShellQt::Interface)
    message(STATUS "orion-shell: LayerShellQt habilitado")
else()
    message(WARNING "orion-shell: LayerShellQt ausente, los paneles usan ventanas ancladas")
endif()

install(TARGETS orion-shell RUNTIME DESTINATION bin)

# Script de KWin que publica las ventanas reales al shell. Se instala en disco
# porque el shell lo carga por D-Bus al arrancar (loadScript necesita una ruta
# real): share/orion/kwin/orion-windows/{metadata.json,contents/code/main.js}.
install(DIRECTORY kwin/orion-windows DESTINATION share/orion/kwin)

# --- Helper de autenticacion del bloqueo de pantalla -------------------------
# Se compila SOLO si libpam esta disponible. Sin el, el shell arranca igual y
# LockManager reporta `available=false` con el motivo exacto (no se finge un
# desbloqueo). El bit SUID lo aplica el instalador:
#   install -m 4755 -o root -g root orion-lock /usr/bin/orion-lock
#   install -m 0644 pam/orion-lock /etc/pam.d/orion-lock
find_path(PAM_INCLUDE_DIR security/pam_appl.h)
find_library(PAM_LIBRARY pam)
set(ORION_LOCK_SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/lock/orion-lock.c")
if(NOT EXISTS "${ORION_LOCK_SOURCE}")
    # Layout del monorepo: el fuente vive en desktop/lock y el script de build lo
    # copia a ./lock antes de configurar.
    set(ORION_LOCK_SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/../../lock/orion-lock.c")
endif()
if(PAM_INCLUDE_DIR AND PAM_LIBRARY AND EXISTS "${ORION_LOCK_SOURCE}")
    add_executable(orion-lock ${ORION_LOCK_SOURCE})
    set_target_properties(orion-lock PROPERTIES AUTOMOC OFF)
    target_include_directories(orion-lock PRIVATE ${PAM_INCLUDE_DIR})
    target_link_libraries(orion-lock PRIVATE ${PAM_LIBRARY})
    install(TARGETS orion-lock RUNTIME DESTINATION bin)
    message(STATUS "orion-shell: helper PAM orion-lock habilitado")
else()
    message(WARNING "orion-shell: libpam ausente, el bloqueo de pantalla no se compila")
endif()
