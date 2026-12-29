# Embed Tidebar icon, manifest and version info with LLVM rc + Win32 UpdateResource.
# Aligns with Smooth crates/shell/build.rs (GPL-3.0-only, Smooth contributors).
# res/smooth.ico reuses upstream crates/shell/res/smooth.ico byte-for-byte (GPL-3.0-only).
# res/tidebar.manifest is adapted from upstream crates/shell/res/smooth.manifest (GPL-3.0-only).
[CmdletBinding()]
param(
    [string]$ExePath
)
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($ExePath)) {
    $ExePath = Join-Path $root 'dist/Tidebar.exe'
}
$ExePath = [IO.Path]::GetFullPath($ExePath)
if (-not (Test-Path -LiteralPath $ExePath)) {
    throw "Executable not found: $ExePath"
}

$manifestText = Get-Content -LiteralPath (Join-Path $root 'package.blood') -Raw
$vm = [regex]::Match($manifestText, '(?m)^\s*version\s*:\s*"([^"]+)"')
if (-not $vm.Success) { throw 'Cannot find version in package.blood' }
$version = $vm.Groups[1].Value
if ($version -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$') {
    throw "Unsupported version in package.blood: $version"
}
$coreParts = $version.Split('-')[0].Split('+')[0].Split('.')
$nums = New-Object System.Collections.Generic.List[int]
foreach ($part in $coreParts) { $nums.Add([int]$part) }
while ($nums.Count -lt 4) { $nums.Add(0) }
if ($nums.Count -gt 4 -or ($nums | Where-Object { $_ -lt 0 -or $_ -gt 65535 }).Count -gt 0) {
    throw "Version components out of range: $version"
}
$fileVersionNums = ($nums -join ',')
$fileVersionDot = ($nums -join '.')

$iconPath = Join-Path $root 'res/smooth.ico'
$tplManifestPath = Join-Path $root 'res/tidebar.manifest'
if (-not (Test-Path -LiteralPath $iconPath)) { throw "Missing icon: $iconPath" }
if (-not (Test-Path -LiteralPath $tplManifestPath)) { throw "Missing manifest: $tplManifestPath" }

$buildDir = Join-Path $root 'build'
$null = New-Item -ItemType Directory -Force -Path $buildDir
$buildIcon = Join-Path $buildDir 'tidebar-icon.ico'
$outManifest = Join-Path $buildDir 'tidebar.manifest'
$resOut = Join-Path $buildDir 'tidebar.res'
$rcPath = Join-Path $buildDir 'tidebar.rc'
Copy-Item -LiteralPath $iconPath -Destination $buildIcon -Force

$manifestOutText = (Get-Content -LiteralPath $tplManifestPath -Raw) -replace '(<assemblyIdentity\b[^>]*\bname="Tidebar"[^>]*\bversion=")[^"]*(")', ('${1}' + $fileVersionDot + '${2}')
if ($manifestOutText -notmatch 'name="Tidebar"') { throw 'res/tidebar.manifest must keep assemblyIdentity name="Tidebar"' }
[IO.File]::WriteAllText($outManifest, $manifestOutText, (New-Object System.Text.UTF8Encoding($false)))

# Keep resource references relative ASCII names and run llvm-rc inside $buildDir so
# non-ASCII checkout paths (for example Chinese directories) never enter the .rc file.
$iconRc = 'tidebar-icon.ico'
$manifestRc = 'tidebar.manifest'
$rcText = @"
// Generated from package.blood version $version. GPL-3.0-only.
1 ICON "$iconRc"
1 24 "$manifestRc"
1 VERSIONINFO
FILEVERSION $fileVersionNums
PRODUCTVERSION $fileVersionNums
FILEFLAGSMASK 0x3fL
FILEFLAGS 0x0L
FILEOS 0x40004L
FILETYPE 0x1L
FILESUBTYPE 0x0L
BEGIN
    BLOCK "StringFileInfo"
    BEGIN
        BLOCK "040904b0"
        BEGIN
            VALUE "CompanyName", "Smooth contributors"
            VALUE "FileDescription", "Tidebar"
            VALUE "FileVersion", "$version"
            VALUE "InternalName", "Tidebar"
            VALUE "LegalCopyright", "Smooth contributors, GPL-3.0"
            VALUE "OriginalFilename", "Tidebar.exe"
            VALUE "ProductName", "Tidebar"
            VALUE "ProductVersion", "$version"
        END
    END
    BLOCK "VarFileInfo"
    BEGIN
        VALUE "Translation", 0x409, 1200
    END
END
"@
[IO.File]::WriteAllText($rcPath, $rcText, [System.Text.Encoding]::ASCII)

$rcCompiler = (Get-Command llvm-rc -CommandType Application -ErrorAction Stop).Source
Push-Location -LiteralPath $buildDir
try {
    & $rcCompiler /fo tidebar.res tidebar.rc
    if ($LASTEXITCODE -ne 0) { throw "llvm-rc failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}

if (-not ('TidebarResourceNative' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class TidebarResourceNative {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr BeginUpdateResourceW(string pFileName, bool bDeleteExistingResources);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool UpdateResourceW(IntPtr hUpdate, IntPtr lpType, IntPtr lpName, ushort wLanguage, IntPtr lpData, uint cbData);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool EndUpdateResourceW(IntPtr hUpdate, bool fDiscard);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr LoadLibraryExW(string lpFileName, IntPtr hFile, uint dwFlags);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr FindResourceW(IntPtr hModule, IntPtr lpName, IntPtr lpType);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern uint SizeofResource(IntPtr hModule, IntPtr hResInfo);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr LoadResource(IntPtr hModule, IntPtr hResInfo);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr LockResource(IntPtr hResData);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool FreeLibrary(IntPtr hLibModule);
}
'@
}

function Read-ResId([byte[]]$bytes, [int]$pos) {
    $w = [BitConverter]::ToUInt16($bytes, $pos)
    if ($w -eq 0xFFFF) {
        $ord = [BitConverter]::ToUInt16($bytes, $pos + 2)
        return @{ Value = $ord; IsOrdinal = $true; Next = ($pos + 4) }
    }
    $sb = New-Object System.Text.StringBuilder
    while ($w -ne 0) {
        [void]$sb.Append([char]$w)
        $pos += 2
        $w = [BitConverter]::ToUInt16($bytes, $pos)
    }
    $next = ($pos + 2 + 3) -band (-4)
    return @{ Value = $sb.ToString(); IsOrdinal = $false; Next = $next }
}

$resBytes = [IO.File]::ReadAllBytes($resOut)
$entries = New-Object System.Collections.Generic.List[object]
$pos = 0
while ($pos -lt $resBytes.Length) {
    $ds = [BitConverter]::ToUInt32($resBytes, $pos)
    $hs = [BitConverter]::ToUInt32($resBytes, $pos + 4)
    if ($hs -lt 28 -or ($pos + $hs + $ds) -gt $resBytes.Length) { throw 'Malformed llvm-rc .res header' }
    $t = Read-ResId $resBytes ($pos + 8)
    $n = Read-ResId $resBytes $t.Next
    # Fixed tail starts at ($n.Next): DataVersion(4), MemoryFlags(2), LanguageId(2), ...
    $lang = [BitConverter]::ToUInt16($resBytes, $n.Next + 6)
    if ($ds -gt 0 -and $t.Value -ne 0) {
        $data = New-Object byte[] $ds
        [Array]::Copy($resBytes, ($pos + $hs), $data, 0, [int]$ds)
        $entries.Add(@{ Type = $t; Name = $n; Lang = $lang; Data = $data })
    }
    $pos = $pos + $hs + $ds
    $pos = ($pos + 3) -band (-4)
}

$hUpdate = [TidebarResourceNative]::BeginUpdateResourceW($ExePath, $false)
if ($hUpdate -eq [IntPtr]::Zero) {
    throw "BeginUpdateResourceW failed (Win32 error $([Runtime.InteropServices.Marshal]::GetLastWin32Error())) for $ExePath"
}
$committed = $false
try {
    foreach ($e in $entries) {
        $typePtr = if ($e.Type.IsOrdinal) { [IntPtr]$e.Type.Value } else { [Runtime.InteropServices.Marshal]::StringToHGlobalUni($e.Type.Value) }
        $namePtr = if ($e.Name.IsOrdinal) { [IntPtr]$e.Name.Value } else { [Runtime.InteropServices.Marshal]::StringToHGlobalUni($e.Name.Value) }
        $ptrData = [Runtime.InteropServices.Marshal]::AllocHGlobal($e.Data.Length)
        try {
            [Runtime.InteropServices.Marshal]::Copy($e.Data, 0, $ptrData, $e.Data.Length)
            $ok = [TidebarResourceNative]::UpdateResourceW($hUpdate, $typePtr, $namePtr, [uint16]$e.Lang, $ptrData, [uint32]$e.Data.Length)
            if (-not $ok) {
                throw "UpdateResourceW failed (Win32 error $([Runtime.InteropServices.Marshal]::GetLastWin32Error()))"
            }
        } finally {
            [Runtime.InteropServices.Marshal]::FreeHGlobal($ptrData)
            if (-not $e.Type.IsOrdinal) { [Runtime.InteropServices.Marshal]::FreeHGlobal($typePtr) }
            if (-not $e.Name.IsOrdinal) { [Runtime.InteropServices.Marshal]::FreeHGlobal($namePtr) }
        }
    }
    if (-not [TidebarResourceNative]::EndUpdateResourceW($hUpdate, $false)) {
        throw "EndUpdateResourceW commit failed (Win32 error $([Runtime.InteropServices.Marshal]::GetLastWin32Error()))"
    }
    $committed = $true
} finally {
    if (-not $committed) { [void][TidebarResourceNative]::EndUpdateResourceW($hUpdate, $true) }
}

# Read-only verification: GUI subsystem preserved, version strings, icon group, manifest identity.
$pe = [IO.File]::ReadAllBytes($ExePath)
$lfanew = [BitConverter]::ToInt32($pe, 0x3c)
if ([BitConverter]::ToUInt16($pe, $lfanew + 92) -ne 2) { throw 'Embedded executable is no longer GUI subsystem' }
$vi = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($ExePath)
if ($vi.ProductName -ne 'Tidebar' -or $vi.FileDescription -ne 'Tidebar' -or $vi.OriginalFilename -ne 'Tidebar.exe') {
    throw "Version strings mismatch: ProductName=$($vi.ProductName), FileDescription=$($vi.FileDescription), OriginalFilename=$($vi.OriginalFilename)"
}
if ($vi.FileVersion -ne $version -or $vi.ProductVersion -ne $version -or $vi.FileMajorPart -ne $nums[0]) {
    throw "FileVersion/ProductVersion mismatch: $($vi.FileVersion) / $($vi.ProductVersion), expected $version"
}

$hLib = [TidebarResourceNative]::LoadLibraryExW($ExePath, [IntPtr]::Zero, 2)
if ($hLib -eq [IntPtr]::Zero) { throw "LoadLibraryExW datafile failed for $ExePath" }
try {
    foreach ($pair in @(@(14, 1), @(3, 1), @(24, 1), @(16, 1))) {
        $hr = [TidebarResourceNative]::FindResourceW($hLib, [IntPtr]$pair[1], [IntPtr]$pair[0])
        if ($hr -eq [IntPtr]::Zero -or [TidebarResourceNative]::SizeofResource($hLib, $hr) -eq 0) {
            throw "Missing embedded resource type $($pair[0]) id $($pair[1])"
        }
    }
    $hm = [TidebarResourceNative]::FindResourceW($hLib, [IntPtr]1, [IntPtr]24)
    $msz = [int][TidebarResourceNative]::SizeofResource($hLib, $hm)
    $mptr = [TidebarResourceNative]::LockResource([TidebarResourceNative]::LoadResource($hLib, $hm))
    $mbuf = New-Object byte[] $msz
    [Runtime.InteropServices.Marshal]::Copy($mptr, $mbuf, 0, $msz)
    $mtext = [Text.Encoding]::UTF8.GetString($mbuf)
    if ($mtext -notmatch 'name="Tidebar"' -or $mtext -notmatch 'level="asInvoker"' -or $mtext -match 'name="Smooth"') {
        throw 'Embedded manifest identity or execution level mismatch'
    }
} finally {
    [void][TidebarResourceNative]::FreeLibrary($hLib)
}

Write-Verbose "Embedded icon, manifest and version $version into $ExePath"
