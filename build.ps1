$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --console --noupx --log-level WARN --add-data "$PSScriptRoot/src/editor:editor" --specpath build --name simple-custom-dg-lab-server --exclude-module pytest --exclude-module httpx2 --exclude-module httpx src/main.py
    if ($LASTEXITCODE -ne 0) { throw "Service build failed" }
    Copy-Item -LiteralPath src/config.toml -Destination dist/config.toml
} finally {
    Pop-Location
}
