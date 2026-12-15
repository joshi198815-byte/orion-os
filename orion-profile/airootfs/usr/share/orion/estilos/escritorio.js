// Escritorio ORION: se construye ENTERO por scripting de Plasma (evaluateScript).
//
// Mismo camino que usa MoonOS (us/share/moonos/estilos/dock.js): su perfil NO
// versiona `plasma-org.kde.plasma.desktop-appletsrc`; las barras se crean desde
// cero con la API oficial y por eso no hay que pelear con Plasma, que descarta
// los containments que vienen del archivo (medido en ORION: runs 49441135799 y
// 49446937227: Plasma borro [Containments][1] y reescribio [ScreenMapping]).
//
// API usada (la misma del script de MoonOS):
//   panels() / new Panel / .location / .height / .floating / .opacity /
//   .lengthMode / .addWidget(tipo) / .remove()
//   desktops() / d.widgets(tipo) / d.addWidget(tipo, x, y) / d.geometry
//   gridUnit, knownWidgetTypes (globales del interprete de Plasma)
//   w.currentConfigGroup = [...] ; w.writeConfig(clave, valor) ; w.reloadConfig()
//
// Todo va en try/catch: un error de escritura de una clave no puede abortar el
// resto del guion (es lo que hace MoonOS y evita quedarse sin escritorio).

var APPS = 'applications:firefox.desktop,applications:org.kde.dolphin.desktop,' +
           'applications:vlc.desktop,applications:org.kde.discover.desktop,' +
           'applications:systemsettings.desktop';

// Limpia lo que haya: se rehace de cero (idempotente).
panels().forEach(function (p) { try { p.remove(); } catch (e) {} });

// --- 1. Barra superior: menu ORION, espacios de trabajo, reloj y bandeja ---
var arriba = new Panel;
arriba.location = 'top';
arriba.height = 44;
try { arriba.floating = true; arriba.opacity = 'translucent'; } catch (e) {}
try { arriba.lengthMode = 'fill'; } catch (e) {}

try { arriba.addWidget('org.orion.menu'); } catch (e) {}
try { arriba.addWidget('org.orion.espacios'); } catch (e) {}
try { arriba.addWidget('org.kde.plasma.panelspacer'); } catch (e) {}

var reloj = null;
try { reloj = arriba.addWidget('org.kde.plasma.digitalclock'); } catch (e) {}
if (reloj) {
    try {
        reloj.currentConfigGroup = ['Appearance'];
        reloj.writeConfig('showDate', 'true');
        reloj.writeConfig('dateFormat', 'custom');
        reloj.writeConfig('customDateFormat', 'd MMM, yyyy');
        reloj.reloadConfig();
    } catch (e) {}
}
try { arriba.addWidget('org.kde.plasma.systemtray'); } catch (e) {}

// --- 2. Dock inferior: capsula flotante centrada --------------------------
var dock = new Panel;
dock.location = 'bottom';
dock.height = 64;
try { dock.floating = true; dock.opacity = 'translucent'; } catch (e) {}
// 'fit' = la barra mide lo que ocupan sus widgets (capsula), no todo el ancho.
try { dock.lengthMode = 'fit'; } catch (e) {}
try { dock.alignment = Qt.AlignHCenter; } catch (e) {}

try { dock.addWidget('org.orion.menu'); } catch (e) {}
var tareas = null;
try { tareas = dock.addWidget('org.kde.plasma.icontasks'); } catch (e) {}
if (tareas) {
    try {
        tareas.currentConfigGroup = ['General'];
        tareas.writeConfig('launchers', APPS);
        tareas.writeConfig('showOnlyCurrentDesktop', 'false');
        tareas.reloadConfig();
    } catch (e) {}
}
try { dock.addWidget('org.kde.plasma.trash'); } catch (e) {}
try { dock.addWidget('org.kde.plasma.showdesktop'); } catch (e) {}

// --- 3. Escritorio: tarjeta del asistente a la derecha --------------------
var ds = desktops();
if (ds.length > 0) {
    var d = ds[0];
    try { d.wallpaperPlugin = 'org.kde.image'; } catch (e) {}
    try {
        d.currentConfigGroup = ['Wallpaper', 'org.kde.image', 'General'];
        d.writeConfig('Image', 'file:///usr/share/orion/wallpapers/escritorio-futurista-orion-os-espacial.png');
        d.writeConfig('FillMode', '2');
        d.reloadConfig();
    } catch (e) {}
    // Una sola tarjeta: si ya esta, no se agrega otra (era el bug de las 3 copias).
    var ya = [];
    try { ya = d.widgets('org.orion.asistente'); } catch (e) {}
    var tarjeta = (ya && ya.length > 0) ? ya[0] : null;
    if (!tarjeta) {
        try { tarjeta = d.addWidget('org.orion.asistente', 980, 80); } catch (e) {}
    }
    if (tarjeta) {
        try { tarjeta.geometry = Qt.rect(d.width - 290, 80, 260, 440); } catch (e) {}
    }
}

print('ORION_ESCRITORIO_JS=OK paneles=' + panels().length);
