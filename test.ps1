# Runs the tests. Extra arguments name the tests to run, e.g.  .\test.ps1 tests.test_media
$root = $PSScriptRoot
$python = if (Test-Path "$root\.venv\Scripts\python.exe") { "$root\.venv\Scripts\python.exe" } else { 'python' }
$env:PYTHONPATH = "$root\src;$root"
Push-Location $root
try {
    & $python -W error "$root\tests\run.py" @args
    $code = $LASTEXITCODE
} finally { Pop-Location }
exit $code
