cmake_minimum_required(VERSION 3.16)

project(orion-shell
    VERSION 0.1.0
    DESCRIPTION "ORION OS graphical shell (Qt 6 / QML over Wayland)"
    LANGUAGES CXX
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

# QuickControls2 NO se enlaza: el shell usa los modulos QML de Controls solo a
# traves de los paquetes de runtime (qml6-module-qtquick-controls). Enlazar la
# libreria C++ obligaria a las cabeceras de QuickControls2 en el rootfs sin
# aportar nada al shell.
find_package(Qt6 6.4 REQUIRED COMPONENTS Core Gui Qml Quick WaylandClient)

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
    src/sessionmanager.h
    src/sessionmanager.cpp
    src/shellbridge.h
    src/shellbridge.cpp
    src/layershell.h
    src/layershell.cpp
    src/layershell_qml.h
    src/layershell_qml.cpp
)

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
        Launcher.qml
        OrionPanel.qml
        SessionMenu.qml
)

target_link_libraries(orion-shell PRIVATE
    Qt6::Core
    Qt6::Gui
    Qt6::Qml
    Qt6::Quick
    Qt6::WaylandClient
)

if(LayerShellQt_FOUND)
    target_compile_definitions(orion-shell PRIVATE ORION_HAVE_LAYERSHELLQT)
    target_link_libraries(orion-shell PRIVATE LayerShellQt::Interface)
    message(STATUS "orion-shell: LayerShellQt habilitado")
else()
    message(WARNING "orion-shell: LayerShellQt ausente, los paneles usan ventanas ancladas")
endif()

install(TARGETS orion-shell RUNTIME DESTINATION bin)
