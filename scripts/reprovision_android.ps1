#Requires -Version 5.1
<#
.SYNOPSIS
  Reprovisiona un movil que tenia la aplicacion Android anterior de LazarilloOS.

.DESCRIPTION
  Lee LEGACY_PACKAGE (applicationId de la app anterior) del entorno; nunca
  hardcodea ese nombre. Retira Device Owner, desinstala el paquete anterior,
  instala el APK nuevo y ejecuta apps/lazarilloos/scripts/provision_phone.sh.

  DESTRUCTIVO: el desinstalado borra preferencias y datos locales del paquete
  anterior (PIN, credenciales de nube, contactos guardados). Lee
  docs/MIGRACION-ANDROID.md antes de ejecutarlo.

  Requisitos: adb, Git Bash (MSYS), Python 3 y el APK nuevo. Si falta el APK,
  se compila con scripts/android_build.ps1.

.PARAMETER Yes
  No pide confirmacion interactiva.

.PARAMETER Help
  Muestra esta ayuda.

.EXAMPLE
  $env:LEGACY_PACKAGE = '<applicationId-anterior>'
  powershell -ExecutionPolicy Bypass -File scripts\reprovision_android.ps1 -Yes
#>
[CmdletBinding()]
param(
    [switch]$Yes,
    [switch]$Help
)

# adb escribe sus errores esperados por stderr (sin dispositivo, DO presente,
# etc.): no debe abortar el script; cada salida se comprueba a mano.
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$NewPackage = 'org.lazarillo.os'
$Apk = if ($env:APK) { $env:APK } else { Join-Path $Root 'apps\lazarilloos\lazarilloos.apk' }

function Fail([string]$Message) {
    [Console]::Error.WriteLine("ERROR: $Message")
    exit 1
}

if ($Help) {
    Get-Help $PSCommandPath -Full
    exit 0
}

$LegacyPackage = $env:LEGACY_PACKAGE
if (-not $LegacyPackage) {
    Fail "Define LEGACY_PACKAGE con el applicationId de la app anterior (no se hardcodea)."
}
if ($LegacyPackage -notmatch '^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$') {
    Fail "LEGACY_PACKAGE no parece un applicationId valido: $LegacyPackage"
}
if ($LegacyPackage -eq $NewPackage) {
    Fail "LEGACY_PACKAGE es el paquete nuevo ($NewPackage); no hay nada que migrar."
}

# --- adb -------------------------------------------------------------------
$adb = $env:ADB
if (-not $adb) {
    $sdk = $env:ANDROID_SDK_ROOT
    if (-not $sdk) { $sdk = $env:ANDROID_HOME }
    if ($sdk) {
        $candidate = Join-Path $sdk 'platform-tools\adb.exe'
        if (Test-Path -LiteralPath $candidate) { $adb = $candidate }
    }
}
if (-not $adb) {
    $cmd = Get-Command adb.exe -ErrorAction SilentlyContinue
    if ($cmd) { $adb = $cmd.Source }
}
if (-not $adb -or -not (Test-Path -LiteralPath $adb)) {
    Fail "adb no encontrado. Define ANDROID_SDK_ROOT (platform-tools) o pon adb en PATH."
}

$state = (& $adb get-state 2>$null | Out-String).Trim()
if ($state -ne 'device') {
    Fail "No hay un movil autorizado por USB. Revisa 'adb devices -l' y acepta la huella RSA."
}
$model = (& $adb shell getprop ro.product.model 2>$null | Out-String).Trim()
$sdkVer = (& $adb shell getprop ro.build.version.sdk 2>$null | Out-String).Trim()
Write-Host "Movil: $model (Android SDK $sdkVer)"

if (-not (Test-Path -LiteralPath $Apk)) {
    Write-Host "== APK nuevo no encontrado; compilando ambos APK..."
    & (Join-Path $PSScriptRoot 'android_build.ps1')
}
if (-not (Test-Path -LiteralPath $Apk)) { Fail "Falta el APK nuevo: $Apk" }

if (-not $Yes) {
    Write-Host ""
    Write-Host "Esto RETIRA Device Owner, DESINSTALA $LegacyPackage y BORRA sus datos locales."
    $answer = Read-Host "Escribe REPROVISION para continuar"
    if ($answer -ne 'REPROVISION') { Fail "Cancelado sin cambios." }
}

function Get-PolicyText {
    $owners = (& $adb shell dpm list-owners 2>$null | Out-String)
    $policy = (& $adb shell dumpsys device_policy 2>$null | Out-String)
    return @{ Owners = $owners; Policy = $policy; All = "$owners`n$policy" }
}

function Test-LegacyPolicy {
    $text = Get-PolicyText
    return $text.All.Contains($LegacyPackage)
}

# --- Device Owner ----------------------------------------------------------
Write-Host "== 1. Retirando Device Owner de $LegacyPackage"
if (Test-LegacyPolicy) {
    $text = Get-PolicyText
    $component = $null
    foreach ($m in [regex]::Matches($text.Owners, 'ComponentInfo\{([^}]+)\}')) {
        if ($m.Groups[1].Value.StartsWith("$LegacyPackage/")) {
            $component = $m.Groups[1].Value
            break
        }
    }
    if (-not $component) {
        $m = [regex]::Match($text.Policy, [regex]::Escape($LegacyPackage) + '/([A-Za-z0-9_.$]+)')
        if ($m.Success) { $component = "$LegacyPackage/$($m.Groups[1].Value)" }
    }
    if (-not $component) {
        Fail "No pude identificar el componente Device Owner. Revisa 'adb shell dpm list-owners' y retiralo a mano."
    }
    Write-Host "   dpm remove-active-admin --user 0 $component"
    & $adb shell dpm remove-active-admin --user 0 $component | Out-Null
    if ($LASTEXITCODE -ne 0) {
        & $adb shell dpm remove-active-admin $component | Out-Null
    }
    if (Test-LegacyPolicy) {
        Fail "Android no permitio retirar Device Owner de $LegacyPackage. En builds de produccion suele hacer falta restablecer de fabrica (ver docs/MIGRACION-ANDROID.md)."
    }
    Write-Host "   Device Owner retirado."
} else {
    Write-Host "   El paquete anterior no figura como Device Owner."
}

# --- Desinstalar -----------------------------------------------------------
Write-Host "== 2. Desinstalando $LegacyPackage"
& $adb shell pm path $LegacyPackage 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) {
    $out = (& $adb uninstall $LegacyPackage 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) {
        Fail "No se pudo desinstalar ${LegacyPackage}: $out. Si sigue como admin/DO, retiralo primero o restablece de fabrica."
    }
    Write-Host "   $out"
} else {
    Write-Host "   Ya no estaba instalado."
}

# --- Instalar --------------------------------------------------------------
Write-Host "== 3. Instalando $Apk"
$out = (& $adb install -r $Apk 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0) {
    Fail "adb install fallo: $out. Si es INSTALL_FAILED_UPDATE_INCOMPATIBLE (firma distinta), desinstala a mano $NewPackage (perderas sus datos) y repite."
}
Write-Host "   $(($out -split "`r?`n")[-1])"

# --- Provisionar -----------------------------------------------------------
Write-Host "== 4. Provisionando el movil (roles, Device Owner y ajustes)"
$bash = $null
$candidates = @()
if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles 'Git\bin\bash.exe') }
if (${env:ProgramFiles(x86)}) { $candidates += (Join-Path ${env:ProgramFiles(x86)} 'Git\bin\bash.exe') }
if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Git\bin\bash.exe') }
foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate) { $bash = $candidate; break }
}
if (-not $bash) {
    $cmd = Get-Command bash.exe -ErrorAction SilentlyContinue
    if ($cmd) { $bash = $cmd.Source }
}
if ($bash) {
    $uname = (& $bash -c 'uname -s' 2>$null | Out-String).Trim()
    if ($uname -notmatch '^(MINGW|MSYS|CYGWIN)') { $bash = $null }
}
if (-not $bash) { Fail "En Windows hace falta Git Bash para ejecutar provision_phone.sh." }

$env:ANDROID_SDK_ROOT = if ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT } else { $env:ANDROID_HOME }
$env:PATH = "$(Split-Path -Parent $adb);$env:PATH"
if (-not $env:PYTHON3) {
    foreach ($name in @('python3.exe', 'python.exe')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) { $env:PYTHON3 = $cmd.Source; break }
    }
}

Push-Location -LiteralPath $Root
try {
    & $bash -c 'exec bash apps/lazarilloos/scripts/provision_phone.sh'
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($code -ne 0) { Fail "provision_phone.sh fallo (codigo $code)." }

Write-Host ""
Write-Host "Reprovision completado."
Write-Host "- Datos del paquete anterior ($LegacyPackage): BORRADOS (preferencias, PIN, credenciales y contactos locales)."
Write-Host "- La nube familiar (Supabase) no se borra, pero hay que reconectar el movil con"
Write-Host "  apps/lazarilloos/scripts/connect_cloud.sh y revisar docs/MIGRACION-ANDROID.md."
Write-Host "- Si provision_phone.sh desactivo ADB, reactivalo en Ajustes > Opciones para"
Write-Host "  desarrolladores para volver a usar este script."
