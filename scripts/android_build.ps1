#Requires -Version 5.1
<#
.SYNOPSIS
  Compila sin Gradle los dos APK Android de LazarilloOS y valida el toolchain.

.DESCRIPTION
  Requiere JDK 17+, Android SDK (build-tools 35.0.0 y platforms;android-36),
  Python 3 con Pillow y Git Bash (MSYS) para ejecutar los build.sh del repo.

  Variables de entorno reconocidas: JAVA_HOME, ANDROID_SDK_ROOT (o
  ANDROID_HOME), PYTHON3.

.PARAMETER Check
  Solo valida el toolchain; no compila.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\android_build.ps1 -Check

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\android_build.ps1
#>
[CmdletBinding()]
param(
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

function Fail([string]$Message) {
    [Console]::Error.WriteLine("ERROR: $Message")
    exit 1
}

# --- JDK 17+ ---------------------------------------------------------------
$javaHome = $env:JAVA_HOME
$javac = $null
if ($javaHome) {
    $javac = Join-Path $javaHome 'bin\javac.exe'
    if (-not (Test-Path -LiteralPath $javac)) { $javaHome = $null; $javac = $null }
}
if (-not $javac) {
    $cmd = Get-Command javac.exe -ErrorAction SilentlyContinue
    if ($cmd) {
        $javac = $cmd.Source
        $javaHome = Split-Path -Parent (Split-Path -Parent $javac)
    }
}
if (-not $javac -or -not (Test-Path -LiteralPath $javac)) {
    Fail "No hay JAVA_HOME valido ni javac.exe en PATH. Instala JDK 17 (Temurin) y define JAVA_HOME."
}

$javaVer = (& $javac -version 2>&1 | Out-String).Trim()
if ($javaVer -notmatch 'javac\s+(\d+)(?:\.(\d+))?') {
    Fail "No pude interpretar 'javac -version': $javaVer"
}
$javaMajor = [int]$Matches[1]
if ($javaMajor -eq 1 -and $Matches[2]) { $javaMajor = [int]$Matches[2] }
if ($javaMajor -lt 17) {
    Fail "JDK $javaVer demasiado antiguo: se exige JDK 17+ (CI usa Temurin 17)."
}

# --- Android SDK -----------------------------------------------------------
$sdk = $env:ANDROID_SDK_ROOT
if (-not $sdk) { $sdk = $env:ANDROID_HOME }
if (-not $sdk) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Android\Sdk'),
        (Join-Path $env:USERPROFILE 'AppData\Local\Android\Sdk'),
        'C:\Android\Sdk'
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { $sdk = $candidate; break }
    }
}
if (-not $sdk) {
    Fail "Android SDK no encontrado. Define ANDROID_SDK_ROOT (p. ej. `$env:ANDROID_SDK_ROOT = 'C:\Android\Sdk')."
}

$buildTools = Join-Path $sdk 'build-tools\35.0.0'
$androidJar = Join-Path $sdk 'platforms\android-36\android.jar'
$aapt2 = Join-Path $buildTools 'aapt2.exe'
$d8 = Join-Path $buildTools 'd8.bat'
$apksigner = Join-Path $buildTools 'apksigner.bat'
if (-not (Test-Path -LiteralPath $buildTools)) {
    Fail "Falta $buildTools. Instala con sdkmanager `"build-tools;35.0.0`"."
}
if (-not (Test-Path -LiteralPath $androidJar)) {
    Fail "Falta $androidJar. Instala con sdkmanager `"platforms;android-36`"."
}
foreach ($tool in @($aapt2, $d8, $apksigner)) {
    if (-not (Test-Path -LiteralPath $tool)) { Fail "Falta $tool (build-tools 35.0.0)." }
}

# --- Python + Pillow -------------------------------------------------------
$python = $null
$pilVersion = $null
$previousEap = $ErrorActionPreference
$ErrorActionPreference = 'SilentlyContinue'
foreach ($name in @('python3.exe', 'python.exe')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    $version = (& $cmd.Source -I -c 'import PIL; print(PIL.__version__)' 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) {
        $version = (& $cmd.Source -c 'import PIL; print(PIL.__version__)' 2>$null | Out-String).Trim()
    }
    if ($LASTEXITCODE -eq 0) {
        $python = $cmd.Source
        $pilVersion = $version
        break
    }
}
$ErrorActionPreference = $previousEap
if (-not $python) {
    Fail "Falta Python 3 con Pillow. Instala con: python -m pip install pillow (o define PYTHON3)."
}

# --- Git Bash (MSYS) -------------------------------------------------------
$bashCandidates = @()
if ($env:ProgramFiles) {
    $bashCandidates += (Join-Path $env:ProgramFiles 'Git\bin\bash.exe')
}
if (${env:ProgramFiles(x86)}) {
    $bashCandidates += (Join-Path ${env:ProgramFiles(x86)} 'Git\bin\bash.exe')
}
if ($env:LOCALAPPDATA) {
    $bashCandidates += (Join-Path $env:LOCALAPPDATA 'Programs\Git\bin\bash.exe')
}
$bash = $null
foreach ($candidate in $bashCandidates) {
    if ($candidate -and (Test-Path -LiteralPath $candidate)) { $bash = $candidate; break }
}
if (-not $bash) {
    $cmd = Get-Command bash.exe -ErrorAction SilentlyContinue
    if ($cmd) { $bash = $cmd.Source }
}
if ($bash) {
    $uname = (& $bash -c 'uname -s' 2>$null | Out-String).Trim()
    if ($uname -notmatch '^(MINGW|MSYS|CYGWIN)') { $bash = $null }
}
if (-not $bash) {
    Fail "En Windows hace falta Git Bash para ejecutar apps/*/build.sh. Instala Git for Windows."
}

# --- Entorno para build.sh ------------------------------------------------
$env:JAVA_HOME = $javaHome
$env:ANDROID_SDK_ROOT = $sdk
$env:PYTHON3 = $python
$javaBin = Join-Path $javaHome 'bin'
$adbDir = Join-Path $sdk 'platform-tools'
$env:PATH = "$javaBin;$adbDir;$env:PATH"

Write-Host "Java:   $javaVer ($javaHome)"
Write-Host "SDK:    $sdk"
Write-Host "Tools:  aapt2.exe / d8.bat / apksigner.bat"
Write-Host "Python: $python (Pillow $pilVersion)"

if ($Check) {
    Write-Host "Toolchain OK (--check: no se compilo ningun APK)."
    exit 0
}

# --- Compilar -------------------------------------------------------------
foreach ($app in @('lazarilloos', 'familia-android')) {
    Write-Host ""
    Write-Host "== $app"
    $appDir = Join-Path $Root "apps\$app"
    Push-Location -LiteralPath $appDir
    try {
        & $bash -c 'exec bash build.sh'
        $code = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($code -ne 0) { Fail "Fallo la compilacion de $app (codigo $code)." }
}

Write-Host ""
Write-Host "== Verificacion"
foreach ($rel in @('apps\lazarilloos\lazarilloos.apk', 'apps\familia-android\familia.apk')) {
    $apk = Join-Path $Root $rel
    if (-not (Test-Path -LiteralPath $apk)) { Fail "No se genero $rel" }
    & $apksigner verify $apk | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "Firma invalida en $rel" }
    $sizeKb = [math]::Round((Get-Item -LiteralPath $apk).Length / 1KB)
    Write-Host ("OK  {0} ({1} KB)" -f $rel, $sizeKb)
}
