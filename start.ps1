param([switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = 'python' }
if (-not $env:DB_PASSWORD -and -not (Test-Path (Join-Path $PSScriptRoot '.env'))) {
    $securePassword = Read-Host 'PostgreSQL password' -AsSecureString
    $env:DB_PASSWORD = [System.Net.NetworkCredential]::new('', $securePassword).Password
}
& $python manage.py migrate
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python manage.py seed_shop
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python manage.py seed_reports
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python manage.py setup_report_reader
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python manage.py check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($CheckOnly) { exit 0 }
$probe = [System.Net.Sockets.TcpClient]::new()
try {
    $probe.Connect('127.0.0.1', 8020)
    Write-Host 'Port 8020 is already in use. Stop the old server with Ctrl+C, then run .\start.ps1 again.'
    exit 1
} catch [System.Net.Sockets.SocketException] {
    # The port is free; start the current project below.
} finally { $probe.Dispose() }
& $python -u (Join-Path $PSScriptRoot 'manage.py') runserver 127.0.0.1:8020 --noreload
