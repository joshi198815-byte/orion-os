// ORION OS — puente de ventanas entre KWin y el shell.
//
// Lo carga el propio shell (org.kde.KWin.Scripting.loadScript + start) al
// arrancar; no se instala en la sesion del usuario ni requiere reiniciar KWin.
//
// Direccion KWin -> shell: `callDBus` a org.orion.WindowTracker con un JSON por
// ventana. Direccion shell -> KWin: el shell escribe el id a activar en
// [Script-orion-windows] ActivateId y llama a org.kde.kwin.Script.run(); este
// script lee esa clave con readConfig() al ejecutarse. No hay temporizadores ni
// sondeo: solo eventos del compositor.
//
// El script NUNCA ejecuta codigo que venga de fuera: solo lee propiedades del
// compositor y un identificador de ventana.

var SERVICE = "org.orion.WindowTracker";
var PATH = "/org/orion/WindowTracker";
var IFACE = "org.orion.WindowTracker";
var VERSION = "1.0";

// El shell pide activaciones volviendo a ejecutar este archivo (Script.run).
// El motor JS de KWin conserva el objeto global entre ejecuciones, asi que se
// deja una marca para no volver a conectar senales ni republicar el snapshot:
// si se reconectara, cada evento llegaria dos veces al shell.
var connected = (typeof connected !== "undefined" && connected) ? connected : {};

function orionLoaded() {
    try {
        if (typeof globalThis !== "undefined" && globalThis.__orionWindowsLoaded === true) {
            return true;
        }
    } catch (error) {
        // Sin globalThis (motores viejos): se prueba la marca global suelta.
    }
    try {
        return typeof __orionWindowsLoaded !== "undefined" && __orionWindowsLoaded === true;
    } catch (error) {
        return false;
    }
}

function markLoaded() {
    try {
        globalThis.__orionWindowsLoaded = true;
    } catch (error) {
        // Sin globalThis: se usa la marca suelta de abajo.
    }
    try {
        __orionWindowsLoaded = true;
    } catch (error) {
        // Nada mas que marcar: peor caso se reconecta, no se rompe.
    }
}

function log(message) {
    print("orion-windows: " + message);
}

// Llama a un metodo del shell. Se envuelve en try/catch para que una caida del
// shell no rompa el script ni el compositor.
function notify(method, arg) {
    try {
        if (arg === undefined) {
            callDBus(SERVICE, PATH, IFACE, method);
        } else {
            callDBus(SERVICE, PATH, IFACE, method, String(arg));
        }
        return true;
    } catch (error) {
        log("fallo " + method + ": " + error);
        return false;
    }
}

// Lee una propiedad sin romper el script si esa version de KWin no la expone.
function prop(object, names, fallback) {
    for (var i = 0; i < names.length; ++i) {
        try {
            var value = object[names[i]];
            if (value === undefined || value === null) {
                continue;
            }
            if (typeof value === "function") {
                value = value.call(object);
            }
            if (value !== undefined && value !== null && value !== "") {
                return value;
            }
        } catch (error) {
            // Propiedad ausente en esta version: se prueba la siguiente.
        }
    }
    return fallback;
}

function windowId(window) {
    var id = prop(window, ["internalId", "windowId"], "");
    return id === "" ? "" : String(id);
}

function appId(window) {
    // Wayland publica desktopFileName (el app_id); X11 solo resourceClass.
    var value = prop(window, ["desktopFileName", "resourceClass", "windowClass"], "");
    return value === "" ? "" : String(value).toLowerCase();
}

function desktopOf(window) {
    var result = { id: "", name: "" };
    try {
        var desktops = window.desktops;
        if (desktops && desktops.length > 0) {
            var first = desktops[0];
            var id = prop(first, ["id", "x11DesktopNumber"], "");
            var name = prop(first, ["name"], "");
            result.id = id === "" ? "" : String(id);
            result.name = name === "" ? "" : String(name);
            return result;
        }
    } catch (error) {
        // Sin lista de escritorios (KWin 5 la publica como numero suelto).
    }
    var legacy = prop(window, ["desktop"], 0);
    if (legacy) {
        result.id = String(legacy);
        result.name = String(legacy);
    }
    return result;
}

function describe(window) {
    var desktop = desktopOf(window);
    var minimized = prop(window, ["minimized"], false);
    var active = prop(window, ["active"], false);
    var pid = prop(window, ["pid"], 0);
    var payload = {
        id: windowId(window),
        appId: appId(window),
        title: String(prop(window, ["caption", "resourceName"], "")),
        active: active === true,
        minimized: minimized === true,
        desktopId: desktop.id,
        desktopName: desktop.name,
        pid: pid === 0 ? 0 : Number(pid)
    };
    return JSON.stringify(payload);
}

function track(window) {
    var id = windowId(window);
    if (id === "" || connected[id]) {
        return;
    }
    connected[id] = true;
    var update = function () {
        notify("WindowUpdated", describe(window));
    };
    // Cada senal se conecta por separado: si una version de KWin no la expone,
    // el resto sigue funcionando.
    var names = ["captionChanged", "minimizedChanged", "activeChanged",
                 "desktopsChanged", "desktopFileNameChanged", "skipTaskbarChanged"];
    for (var i = 0; i < names.length; ++i) {
        try {
            if (window[names[i]] && window[names[i]].connect) {
                window[names[i]].connect(update);
            }
        } catch (error) {
            // Senal ausente: se ignora.
        }
    }
}

function untrack(id) {
    if (connected[id]) {
        delete connected[id];
    }
}

function publishAll(reason) {
    var list = [];
    try {
        list = typeof workspace.windowList === "function"
            ? workspace.windowList()
            : workspace.clientList();
    } catch (error) {
        notify("TrackerError", "no se pudo listar ventanas: " + error);
        return;
    }
    var payloads = [];
    for (var i = 0; i < list.length; ++i) {
        var window = list[i];
        if (!prop(window, ["normalWindow"], true)) {
            continue;
        }
        if (prop(window, ["skipTaskbar"], false) === true) {
            continue;
        }
        track(window);
        payloads.push(describe(window));
    }
    notify("Snapshot", "[" + payloads.join(",") + "]");
    log("snapshot (" + reason + "): " + payloads.length + " ventana(s)");
}

function connectWorkspace() {
    // KWin 6 renombro client* a window*; se prueban las dos familias.
    var events = [
        { names: ["windowAdded", "clientAdded"], method: "WindowOpened" },
        { names: ["windowRemoved", "clientRemoved"], method: "WindowClosed" }
    ];
    for (var i = 0; i < events.length; ++i) {
        var event = events[i];
        for (var j = 0; j < event.names.length; ++j) {
            try {
                var signal = workspace[event.names[j]];
                if (!signal || !signal.connect) {
                    continue;
                }
                if (event.method === "WindowOpened") {
                    signal.connect(function (window) {
                        // Una ventana ya seguida no vuelve a entrar como alta:
                        // se republica como cambio y el modelo no duplica filas.
                        var fresh = !connected[windowId(window)];
                        track(window);
                        notify(fresh ? "WindowOpened" : "WindowUpdated", describe(window));
                    });
                } else {
                    signal.connect(function (window) {
                        var id = windowId(window);
                        untrack(id);
                        notify("WindowClosed", id);
                    });
                }
                break;
            } catch (error) {
                // Probamos el siguiente nombre.
            }
        }
    }
    var activated = ["windowActivated", "clientActivated"];
    for (var k = 0; k < activated.length; ++k) {
        try {
            var signal = workspace[activated[k]];
            if (signal && signal.connect) {
                signal.connect(function (window) {
                    if (window) {
                        track(window);
                        notify("WindowActivated", windowId(window));
                    } else {
                        notify("WindowActivated", "");
                    }
                });
                break;
            }
        } catch (error) {
            // Probamos el siguiente nombre.
        }
    }
}

// Canal shell -> KWin. El shell deja el id en la configuracion del script y
// vuelve a ejecutar este archivo; aqui se atiende la peticion y se responde.
function serveActivationRequest() {
    var requested = "";
    var action = "activate";
    try {
        requested = String(readConfig("ActivateId", ""));
        // `Action` es la clave nueva: activate | minimize | close. Sin ella se
        // asume "activate" para no romper a un shell que solo pedia activar.
        action = String(readConfig("Action", "activate"));
    } catch (error) {
        notify("TrackerError", "readConfig no disponible: " + error);
        return;
    }
    if (requested === "") {
        return;
    }
    var list = [];
    try {
        list = typeof workspace.windowList === "function"
            ? workspace.windowList()
            : workspace.clientList();
    } catch (error) {
        list = [];
    }
    for (var i = 0; i < list.length; ++i) {
        if (windowId(list[i]) !== requested) {
            continue;
        }
        var window = list[i];
        try {
            if (action === "minimize") {
                window.minimized = true;
                notify("TrackerAction", "minimize|" + requested + "|ok");
                log("minimizada por peticion: " + requested);
            } else if (action === "close") {
                window.closeWindow();
                notify("TrackerAction", "close|" + requested + "|ok");
                log("cerrada por peticion: " + requested);
            } else {
                if (window.minimized) {
                    window.minimized = false;
                }
                workspace.activeWindow = window;
                notify("TrackerActivated", requested + "|ok");
                log("activada por peticion: " + requested);
            }
        } catch (error) {
            notify("TrackerAction", action + "|" + requested + "|" + error);
            log("fallo " + action + " sobre " + requested + ": " + error);
        }
        return;
    }
    notify("TrackerActivated", requested + "|no existe esa ventana");
}

if (orionLoaded()) {
    // Segunda ejecucion (peticion de activacion): solo se atiende el pedido.
    serveActivationRequest();
} else {
    markLoaded();
    connected = (typeof connected !== "undefined" && connected) ? connected : {};
    notify("TrackerHello", VERSION);
    connectWorkspace();
    publishAll("arranque");
    serveActivationRequest();
}
