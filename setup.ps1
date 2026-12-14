$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath '.venv')) {
        # Prefer the Python already on PATH, including actions/setup-python.
        $check = 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))'
        if (Get-Command python.exe -ErrorAction SilentlyContinue) {
            & python.exe -c $check
            if ($LASTEXITCODE -eq 0) {
                & python.exe -m venv .venv
                if ($LASTEXITCODE -ne 0) { throw 'Cannot create the virtual environment.' }
            }
        }
        if (-not (Test-Path $python) -and (Get-Command py.exe -ErrorAction SilentlyContinue)) {
            foreach ($version in '-3.13', '-3.12', '-3.11') {
                & py.exe $version -c $check
                if ($LASTEXITCODE -eq 0) {
                    & py.exe $version -m venv .venv
                    if ($LASTEXITCODE -ne 0) { throw 'Cannot create the virtual environment.' }
                    break
                }
            }
        }
    }
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Install 64-bit Python 3.11-3.13 from python.org, then run setup.bat again.'
    }
    & $python -m pip install --only-binary=:all: -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Installed dependencies are inconsistent.' }
    Write-Host 'Ready. Run launch.bat to play or train.bat for headless training.'
}
finally {
    Pop-Location
}
