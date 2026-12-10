$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot '..\tmp\pgvector'
$pg = 'C:\Program Files\PostgreSQL\18'
Copy-Item -LiteralPath (Join-Path $source 'vector.dll') -Destination (Join-Path $pg 'lib\vector.dll')
Copy-Item -LiteralPath (Join-Path $source 'vector.control') -Destination (Join-Path $pg 'share\extension\vector.control')
Get-ChildItem (Join-Path $source 'sql\vector--*.sql') | Copy-Item -Destination (Join-Path $pg 'share\extension')
'installed' | Set-Content -LiteralPath (Join-Path $PSScriptRoot '..\tmp\pgvector_installed.txt')
