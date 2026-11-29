# ORION OS - check-env.ps1
# Diagnostico de entorno de desarrollo (solo lectura, no instala nada).
# Imprime una linea por item: "OK <nombre> <version>" o "NOT FOUND <nombre>".
# Cada comando corre con timeout propio para no colgar el diagnostico.
# Termina con exit 0 tras imprimir el resumen.

$ErrorActionPreference = 'SilentlyContinue'
$script:results = New-Object System.Collections.Generic.List[string]

function Emit([string]$line) {
    $script:results.Add($line)
    Write-Output $line
}

function Run-Timed {
    param(
        [string]$FileName,
        [string[]]$ToolArgs,
        [int]$TimeoutMs = 8000
    )
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $FileName
        $psi.Arguments = [string]::Join(' ', $ToolArgs)
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $p = New-Object System.Diagnostics.Process
        $p.StartInfo = $psi
        [void]$p.Start()
        if (-not $p.WaitForExit($TimeoutMs)) {
            try { $p.Kill() } catch {}
            return 'TIMEOUT'
        }
        $out = $p.StandardOutput.ReadToEnd()
        $err = $p.StandardError.ReadToEnd()
        $text = ($out + " " + $err).Trim()
        if ($text.Length -gt 0) { return $text } else { return $p.ExitCode }
    } catch {
        return $null
    }
}

function First-Line([string]$text) {
    if ($null -eq $text) { return $null }
    $lines = @($text -split "`r?`n" | Where-Object { $_.Trim() -ne '' })
    if ($lines.Count -gt 0) { return ([string]$lines[0]).Trim() }
    return $null
}

function Check-Tool {
    param(
        [string]$Label,
        [string[]]$Names,
        [string[]]$ToolArgs = @()
    )
    foreach ($n in $Names) {
        $cmd = Get-Command $n -ErrorAction SilentlyContinue
        if ($cmd) {
            $raw = Run-Timed -FileName $cmd.Source -ToolArgs $ToolArgs
            if ($raw -eq 'TIMEOUT') {
                Emit ("OK " + $Label + " (presente, sin respuesta en timeout)")
                return
            }
            $line = First-Line ($raw -as [string])
            if ($line) {
                Emit ("OK " + $Label + " " + $line)
            } else {
                Emit ("OK " + $Label + " (presente, version no determinada)")
            }
            return
        }
    }
    Emit ("NOT FOUND " + $Label)
}

# --- Sistema y CPU ---
try {
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
    if ($os) {
        Emit ("OK OS " + $os.Caption + " " + $os.Version)
    } else {
        Emit "NOT FOUND OS"
    }
} catch { Emit "NOT FOUND OS" }

try {
    $cpu = Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue
    if ($cpu) {
        Emit ("OK CPU_ARCH x86-" + $cpu.AddressWidth)
        if ($cpu.Name) { Emit ("OK CPU " + $cpu.Name) }
    } else {
        Emit "NOT FOUND CPU"
    }
} catch { Emit "NOT FOUND CPU" }

# --- Herramientas ---
Check-Tool -Label 'gcc' -Names @('gcc') -ToolArgs @('--version')
Check-Tool -Label 'clang' -Names @('clang') -ToolArgs @('--version')
Check-Tool -Label 'rustc' -Names @('rustc') -ToolArgs @('--version')
Check-Tool -Label 'cmake' -Names @('cmake') -ToolArgs @('--version')
Check-Tool -Label 'ninja' -Names @('ninja') -ToolArgs @('--version')
Check-Tool -Label 'make' -Names @('make') -ToolArgs @('--version')
Check-Tool -Label 'git' -Names @('git') -ToolArgs @('--version')
Check-Tool -Label 'python' -Names @('python') -ToolArgs @('--version')
Check-Tool -Label 'node' -Names @('node') -ToolArgs @('--version')
Check-Tool -Label 'qmake6' -Names @('qmake6') -ToolArgs @('-v')
Check-Tool -Label 'qml' -Names @('qml') -ToolArgs @('-v')
Check-Tool -Label 'qemu-system-x86_64' -Names @('qemu-system-x86_64') -ToolArgs @('--version')
Check-Tool -Label 'qemu-img' -Names @('qemu-img') -ToolArgs @('--version')

# --- WSL2 (con timeout, puede colgar si WSL no esta configurado) ---
if (Get-Command wsl -ErrorAction SilentlyContinue) {
    $wslRaw = Run-Timed -FileName 'wsl.exe' -ToolArgs @('--status') -TimeoutMs 10000
    if ($wslRaw -eq 'TIMEOUT') {
        Emit "OK wsl (presente, --status sin respuesta)"
    } elseif ($wslRaw) {
        $wslClean = ([string]$wslRaw -replace [char]0, '').Trim()
        Emit ("OK wsl " + (First-Line $wslClean))
    } else {
        Emit "OK wsl (presente, estado no determinable)"
    }
} else {
    Emit "NOT FOUND wsl"
}

# --- Espacio en disco (unidad del directorio actual) ---
$driveLetter = (Get-Location).Drive.Name
try {
    $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$driveLetter`:'" -ErrorAction SilentlyContinue
    if ($disk) {
        $freeGB = [math]::Round($disk.FreeSpace / 1GB, 2)
        $sizeGB = [math]::Round($disk.Size / 1GB, 2)
        Emit ("OK DISK_" + $driveLetter + " " + $freeGB + " GB libre de " + $sizeGB + " GB")
    } else {
        Emit ("NOT FOUND DISK_" + $driveLetter)
    }
} catch { Emit ("NOT FOUND DISK_" + $driveLetter) }

# --- Resumen ---
$okCount = ($script:results | Where-Object { $_ -like 'OK *' }).Count
$nfCount = ($script:results | Where-Object { $_ -like 'NOT FOUND *' }).Count
Emit ("RESUMEN " + $okCount + " OK, " + $nfCount + " NOT FOUND")
exit 0
