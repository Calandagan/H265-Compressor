# Compila dist\H265Compressor.exe: un solo archivo, sin ffmpeg dentro.
#
#   .\build.ps1
#   .\build.ps1 -Dist build\nuevo     (a otra carpeta: Windows no deja sustituir un .exe abierto)
#   .\build.ps1 -ConFfmpeg            (copia ademas ffmpeg.exe y ffprobe.exe del PATH a dist\ffmpeg)
#   .\build.ps1 -Python C:\ruta\python.exe
#
# Necesita un Python 3.11 o posterior con PyInstaller y Pillow:
#   python -m pip install pyinstaller pillow
# Solo hacen falta para compilar: el programa no usa nada fuera de Python.
param([string]$Dist = "dist", [string]$Python = "", [switch]$ConFfmpeg)

# PyInstaller escribe su progreso por la salida de error: con "Stop" PowerShell lo
# tomaria por un fallo. Cada paso se comprueba por su codigo de salida.
$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
$work = Join-Path $root "build"
$icon = Join-Path $work "H265Compressor.ico"
$out = Join-Path $root $Dist
$static = Join-Path $root "src\h265_compressor\web\static"

function Find-BuildPython {
    $candidates = @()
    if ($Python) { $candidates += , @($Python) }
    if (Test-Path "$root\.venv\Scripts\python.exe") { $candidates += , @("$root\.venv\Scripts\python.exe") }
    $candidates += , @("py", "-3.11")
    $candidates += , @("python")
    $candidates += , @("py")
    foreach ($candidate in $candidates) {
        $rest = @($candidate | Select-Object -Skip 1)
        try {
            & $candidate[0] @rest -c "import PyInstaller, PIL" 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        } catch { }
    }
    throw "No hay un Python con PyInstaller y Pillow. Instala:  python -m pip install pyinstaller pillow"
}

# Una funcion devuelve sus elementos sueltos: @() los vuelve a juntar aunque sea uno solo.
$py = @(Find-BuildPython)
$exe = $py[0]
$pre = @($py | Select-Object -Skip 1)
Write-Host ("Python: " + ($py -join " "))
New-Item -ItemType Directory -Force $work | Out-Null

Write-Host "Pruebas..."
$env:PYTHONPATH = "$root\src;$root"
Push-Location $root
$global:LASTEXITCODE = -1
& $exe @pre -W error (Join-Path $root "tests\run.py")
$code = $LASTEXITCODE
Pop-Location
$env:PYTHONPATH = $null
if ($code -ne 0) { throw "Las pruebas fallan: no se compila." }

Write-Host "Icono..."
$global:LASTEXITCODE = -1
& $exe @pre (Join-Path $root "packaging\icon.py") $icon
if ($LASTEXITCODE -ne 0) { throw "No se pudo crear el icono." }

Write-Host "Compilando (tarda un minuto)..."
$global:LASTEXITCODE = -1
& $exe @pre -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "H265Compressor" `
    --icon $icon `
    --paths (Join-Path $root "src") `
    --add-data "$static;h265_compressor\web\static" `
    --exclude-module tkinter `
    --exclude-module PIL `
    --exclude-module psutil `
    --distpath $out `
    --workpath (Join-Path $work "pyinstaller") `
    --specpath $work `
    (Join-Path $root "src\h265_compressor\__main__.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller ha fallado." }

if ($ConFfmpeg) {
    $ffmpeg = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    $ffprobe = Get-Command ffprobe.exe -ErrorAction SilentlyContinue
    if (-not $ffmpeg -or -not $ffprobe) { throw "No hay ffmpeg.exe y ffprobe.exe en el PATH para copiar." }
    $beside = Join-Path $out "ffmpeg"
    New-Item -ItemType Directory -Force $beside | Out-Null
    Copy-Item -LiteralPath $ffmpeg.Source, $ffprobe.Source -Destination $beside -Force
    Write-Host "ffmpeg copiado a $beside"
}

$built = Get-Item (Join-Path $out "H265Compressor.exe")
Write-Host ("Listo: {0}  ({1:N1} MB)" -f $built.FullName, ($built.Length / 1MB))
