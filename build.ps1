# Builds dist\H265Compressor.exe: a single file, without ffmpeg inside.
#
#   .\build.ps1
#   .\build.ps1 -Dist build\new       (to another folder: Windows won't replace an open .exe)
#   .\build.ps1 -WithFfmpeg           (also copies ffmpeg.exe and ffprobe.exe from the PATH to dist\ffmpeg)
#   .\build.ps1 -Python C:\path\python.exe
#
# Needs Python 3.11 or later with PyInstaller and Pillow:
#   python -m pip install pyinstaller pillow
# They are only needed to build: the program uses nothing outside Python.
param([string]$Dist = "dist", [string]$Python = "", [switch]$WithFfmpeg)

# PyInstaller writes its progress to standard error: with "Stop" PowerShell would
# take it for a failure. Every step is checked by its exit code instead.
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
    throw "No Python with PyInstaller and Pillow found. Install them:  python -m pip install pyinstaller pillow"
}

# A function returns its items one by one: @() puts them back together, even if there is only one.
$py = @(Find-BuildPython)
$exe = $py[0]
$pre = @($py | Select-Object -Skip 1)
Write-Host ("Python: " + ($py -join " "))
New-Item -ItemType Directory -Force $work | Out-Null

Write-Host "Tests..."
$env:PYTHONPATH = "$root\src;$root"
Push-Location $root
$global:LASTEXITCODE = -1
& $exe @pre -W error (Join-Path $root "tests\run.py")
$code = $LASTEXITCODE
Pop-Location
$env:PYTHONPATH = $null
if ($code -ne 0) { throw "The tests fail: not building." }

Write-Host "Icon..."
$global:LASTEXITCODE = -1
& $exe @pre (Join-Path $root "packaging\icon.py") $icon
if ($LASTEXITCODE -ne 0) { throw "Could not create the icon." }

Write-Host "Building (takes a minute)..."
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
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

if ($WithFfmpeg) {
    $ffmpeg = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    $ffprobe = Get-Command ffprobe.exe -ErrorAction SilentlyContinue
    if (-not $ffmpeg -or -not $ffprobe) { throw "There are no ffmpeg.exe and ffprobe.exe on the PATH to copy." }
    $beside = Join-Path $out "ffmpeg"
    New-Item -ItemType Directory -Force $beside | Out-Null
    Copy-Item -LiteralPath $ffmpeg.Source, $ffprobe.Source -Destination $beside -Force
    Write-Host "ffmpeg copied to $beside"
}

$built = Get-Item (Join-Path $out "H265Compressor.exe")
Write-Host ("Done: {0}  ({1:N1} MB)" -f $built.FullName, ($built.Length / 1MB))
