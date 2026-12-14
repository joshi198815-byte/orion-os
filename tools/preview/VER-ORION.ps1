# VER ORION EN VIVO - arranca la VM y abre el escritorio en el navegador.
#
# Un solo doble clic. Hace todo:
#   1. Arranca la VM con la ISO mas nueva y valida (via WSL).
#   2. Espera a que el puerto 6080 escuche DE VERDAD (no confia en el mensaje).
#   3. Abre la pagina del escritorio en el navegador por defecto.
#
# Si algo falla, imprime el comando exacto para arreglarlo en vez de abrir
# una pagina en blanco (que es peor que un error claro).

$ErrorActionPreference = 'Continue'
$puerto = 6080
$url = "http://localhost:$puerto/vnc.html?autoconnect=1&resize=scale"
$wslScript = '/mnt/c/ORION OS/tools/preview/ver-ahora.sh'

function Test-Puerto([int]$p) {
    $c = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    return [bool]$c
}

Write-Host ""
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "  ORION OS - ESCRITORIO EN VIVO" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host ""

if (Test-Puerto $puerto) {
    Write-Host "Ya estaba corriendo. Abriendo el escritorio..." -ForegroundColor Green
    Start-Process $url
    Write-Host ""
    Write-Host "URL: $url" -ForegroundColor White
    Start-Sleep -Seconds 3
    exit 0
}

Write-Host "[1/3] Arrancando la VM (puede tardar ~30s)..." -ForegroundColor Yellow
$salida = wsl -d archlinux -u root -- bash $wslScript 2>&1 | Out-String
Write-Host $salida

if ($salida -match 'VIVO=FAIL') {
    Write-Host ""
    Write-Host "No se pudo arrancar. Que hacer:" -ForegroundColor Red
    Write-Host "  - Si no hay ISO:  wsl -d archlinux -u root -- bash ""/mnt/c/ORION OS/tools/preview/rebuild-con-preparar.sh""" -ForegroundColor Yellow
    Write-Host "  - Si falta noVNC: wsl -d archlinux -u root -- bash ""/mnt/c/ORION OS/tools/preview/instalar-novnc.sh""" -ForegroundColor Yellow
    Write-Host ""
    Read-Host "Enter para cerrar"
    exit 1
}

Write-Host ""
Write-Host "[2/3] Esperando el puente web..." -ForegroundColor Yellow
$listo = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Milliseconds 1500
    if (Test-Puerto $puerto) { $listo = $true; break }
    Write-Host "." -NoNewline
}
Write-Host ""

if (-not $listo) {
    Write-Host "El puerto $puerto no responde." -ForegroundColor Red
    Write-Host "Diagnostico:" -ForegroundColor Yellow
    wsl -d archlinux -u root -- bash -lc 'ss -ltn | grep -E "5900|6080" || echo SIN_PUERTOS'
    Read-Host "Enter para cerrar"
    exit 1
}

Write-Host ""
Write-Host "[3/3] Abriendo el escritorio en el navegador..." -ForegroundColor Green
Start-Process $url

Write-Host ""
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host "  ESCRITORIO DE ORION" -ForegroundColor White
Write-Host "  $url" -ForegroundColor White
Write-Host "==============================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Sin KVM el arranque tarda varios minutos." -ForegroundColor Gray
Write-Host "  La pagina ya muestra el progreso en vivo." -ForegroundColor Gray
Write-Host ""
Write-Host "  Para apagar la VM:" -ForegroundColor Gray
Write-Host "    wsl -d archlinux -u root -- pkill -f qemu" -ForegroundColor DarkGray
Write-Host ""
Read-Host "Enter para cerrar esta ventana (la VM sigue corriendo)"
