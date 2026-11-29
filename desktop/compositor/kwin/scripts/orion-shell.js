// ORION OS — script de KWin.
// Objetivo unico en Fase 4: que el shell ORION no participe de la gestion de
// ventanas normales (sin decoracion, sin entrada en la lista de tareas) y que
// sus paneles queden siempre sobre las ventanas de las aplicaciones.
//
// Cargado por KWin desde ~/.local/share/kwin/scripts/orion-shell/ y habilitado
// con `kwriteconfig6 --file kwinrc --group Plugins --key orion-shellEnabled true`.

const shellClasses = ["orion-shell", "org.orion.Shell", "org.orion.shell"];

function isShell(window) {
    return window && shellClasses.indexOf(window.resourceClass.toString()) !== -1;
}

function setupWindow(window) {
    if (!isShell(window)) {
        return;
    }
    window.noBorder = true;
    window.skipTaskbar = true;
    window.skipSwitcher = true;
    window.keepAbove = true;
    window.onAllDesktops = true;
}

workspace.windowAdded.connect(setupWindow);

workspace.windowList().forEach(setupWindow);
