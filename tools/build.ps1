# Build a Windows GUI executable with the same Blood entry point as the console build.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    $compiler = (Get-Command blood -CommandType Application).Source
    $objcopy = (Get-Command llvm-objcopy -CommandType Application).Source
    $null = New-Item -Path build, dist -ItemType Directory -Force
    & $compiler --db build/blood-db build --release -o build/Tidebar-console.exe
    if ($LASTEXITCODE -ne 0) { throw 'Blood release build failed' }
    & $objcopy --subsystem=windows build/Tidebar-console.exe build/Tidebar-gui.exe
    if ($LASTEXITCODE -ne 0) { throw 'PE subsystem conversion failed' }
    $pe = [IO.File]::ReadAllBytes((Join-Path $root 'build/Tidebar-gui.exe'))
    $header = [BitConverter]::ToInt32($pe, 0x3c)
    if ([BitConverter]::ToUInt16($pe, $header + 92) -ne 2) { throw 'Expected Windows GUI subsystem' }
    Copy-Item -LiteralPath 'build/Tidebar-gui.exe' -Destination 'dist/Tidebar.exe' -Force
    & (Join-Path $PSScriptRoot 'embed-resources.ps1') -ExePath (Join-Path $root 'dist/Tidebar.exe')
    Copy-Item -LiteralPath 'LICENSE', 'LICENSE-Smooth-MIT', 'NOTICE.md', 'UPSTREAM' -Destination 'dist' -Force
    Write-Output (Join-Path $root 'dist/Tidebar.exe')
} finally {
    Pop-Location
}
