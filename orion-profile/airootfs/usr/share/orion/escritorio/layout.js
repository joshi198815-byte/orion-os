/* Escritorio ORION armado con el interprete de scripts de Plasma (evaluateScript).
 *
 * Misma via que MoonOS (estilos/dock.js): las barras se CREAN DESDE CERO porque
 * modificar las de Plasma las dejaba invisibles, y asi el escritorio no depende
 * de que Plasma respete un appletsrc escrito a mano (medido en ORION: descartaba
 * el containment del escritorio, duplicaba widgets y dejaba el assistent 3 veces).
 *
 * Reglas: NO usar comentarios de linea (//) porque el script se puede pasar
 * aplanado por dbus-send; todo va con /* * / o sin comentarios.
 */

var LANZADORES = [
    'applications:firefox.desktop',
    'applications:org.kde.dolphin.desktop',
    'applications:vlc.desktop',
    'applications:org.kde.discover.desktop',
    'applications:systemsettings.desktop'
];
var ASSIST = 'org.orion.asistente';
var MENU = 'org.orion.menu';
var ESPACIOS = 'org.orion.espacios';
var CONFIG = 'org.orion.configuracion';

function hay(id) {
    return typeof knownWidgetTypes !== 'undefined' && knownWidgetTypes.indexOf(id) >= 0;
}

/* Configura una tarea/programa con su lista de lanzadores. */
function conLanzadores(w, apps) {
    try {
        w.currentConfigGroup = ['General'];
        w.writeConfig('launchers', apps.join(','));
        w.writeConfig('showOnlyCurrentDesktop', 'false');
        w.reloadConfig();
    } catch (e) {}
}

/* 1. Limpiar: paneles y widgets previos (idempotente: se corre en cada login). */
panels().forEach(function (p) { p.remove(); });
desktops().forEach(function (d) {
    [ASSIST, MENU, ESPACIOS].forEach(function (t) {
        try { d.widgets(t).forEach(function (w) { w.remove(); }); } catch (e) {}
    });
});

/* 2. Barra superior flotante: menu ORION, espacios de trabajo, reloj, bandeja. */
var arriba = new Panel;
arriba.location = 'top';
arriba.height = Math.round(gridUnit * 2.75);
arriba.addWidget(hay(MENU) ? MENU : 'org.kde.plasma.kickoff');
arriba.addWidget('org.kde.plasma.panelspacer');
if (hay(ESPACIOS)) {
    arriba.addWidget(ESPACIOS);
} else {
    arriba.addWidget('org.kde.plasma.pager');
}
arriba.addWidget('org.kde.plasma.panelspacer');
var reloj = arriba.addWidget('org.kde.plasma.digitalclock');
try {
    reloj.currentConfigGroup = ['Appearance'];
    reloj.writeConfig('showDate', 'true');
    reloj.writeConfig('dateFormat', 'custom');
    reloj.writeConfig('customDateFormat', 'd MMM, yyyy');
    reloj.reloadConfig();
} catch (e) {}
arriba.addWidget('org.kde.plasma.systemtray');
if (hay(CONFIG)) { arriba.addWidget(CONFIG); }
try {
    arriba.floating = true;
    arriba.opacity = 'translucent';
    arriba.lengthMode = 'fill';
} catch (e) {}

/* 3. Dock inferior capsula: menu ORION, tareas con lanzadores, papelera. */
var abajo = new Panel;
abajo.location = 'bottom';
abajo.height = Math.round(gridUnit * 4);
if (hay(MENU)) { abajo.addWidget(MENU); }
var tareas = abajo.addWidget('org.kde.plasma.icontasks');
conLanzadores(tareas, LANZADORES);
abajo.addWidget('org.kde.plasma.trash');
try {
    abajo.floating = true;
    abajo.opacity = 'translucent';
    abajo.lengthMode = 'fit';
    abajo.alignment = 'center';
} catch (e) {}

/* 4. Mostrar escritorio en la esquina inferior derecha (panel minimo). */
var esquina = new Panel;
esquina.location = 'bottom';
esquina.height = Math.round(gridUnit * 3);
esquina.addWidget('org.kde.plasma.showdesktop');
try {
    esquina.floating = true;
    esquina.opacity = 'translucent';
    esquina.lengthMode = 'fit';
    esquina.alignment = 'right';
} catch (e) {}

/* 5. Tarjeta del asistente en el escritorio, a la derecha, UNA sola vez. */
var d = (typeof desktopForScreen === 'function' && desktopForScreen(0)) || desktops()[0];
if (d && hay(ASSIST)) {
    var g = gridUnit;
    var ancho = d.width;
    if (!ancho || ancho < 400) { ancho = 1280; }
    d.addWidget(ASSIST, ancho - g * 20, g * 5, g * 16.5, g * 27.5);
}

print('ORION_LAYOUT=OK paneles=' + panels().length);
