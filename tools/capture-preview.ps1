param(
    [string]$Exe = (Join-Path $PSScriptRoot "..\dist\tidebar.exe"),
    [string]$OutPng = (Join-Path $PSScriptRoot "..\design\m1-liquid-glass.png"),
    [string[]]$LaunchArgs = @("--demo")
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class TbWin32 {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindowW(string cls, string name);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@ -ReferencedAssemblies System.Drawing
[TbWin32]::SetProcessDPIAware() | Out-Null

$Exe = (Resolve-Path $Exe).Path
$argLine = $LaunchArgs -join ' '
$proc = Start-Process -FilePath $Exe -ArgumentList $argLine -PassThru
try {
    $hwnd = [IntPtr]::Zero
    for ($i = 0; $i -lt 50; $i++) {
        Start-Sleep -Milliseconds 100
        $hwnd = [TbWin32]::FindWindowW('TidebarGlassWnd', 'Tidebar')
        if ($hwnd -ne [IntPtr]::Zero) { break }
    }
    if ($hwnd -eq [IntPtr]::Zero) { throw 'TidebarGlassWnd front window not found' }
    Start-Sleep -Milliseconds 900

    $r = New-Object TbWin32+RECT
    [void][TbWin32]::GetWindowRect($hwnd, [ref]$r)
    $bmp = New-Object System.Drawing.Bitmap(($r.Right - $r.Left), ($r.Bottom - $r.Top))
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
    $dir = Split-Path -Parent $OutPng
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
    $bmp.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Output "Saved screenshot: $OutPng ($($r.Right - $r.Left)x$($r.Bottom - $r.Top))"

    [void][TbWin32]::PostMessageW($hwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
    if ($proc.WaitForExit(4000)) { Write-Output "Clean WM_CLOSE exit code: $($proc.ExitCode)" }
    else { Write-Output "WARN: process did not exit within 4s after WM_CLOSE"; $proc.Kill() }

    $idle = Start-Process -FilePath $Exe -PassThru
    Start-Sleep -Milliseconds 1200
    $idle.Refresh()
    $cpu0 = $idle.TotalProcessorTime.TotalSeconds
    Start-Sleep -Milliseconds 3000
    $idle.Refresh()
    $cpu1 = $idle.TotalProcessorTime.TotalSeconds
    $wsMB = [Math]::Round($idle.WorkingSet64 / 1MB, 2)
    $privMB = [Math]::Round($idle.PrivateMemorySize64 / 1MB, 2)
    $cores = [Environment]::ProcessorCount
    $cpuPct = [Math]::Round((($cpu1 - $cpu0) / 3.0 / $cores) * 100.0, 3)
    $idleHwnd = [TbWin32]::FindWindowW('TidebarGlassWnd', 'Tidebar')
    if ($idleHwnd -ne [IntPtr]::Zero) { [void][TbWin32]::PostMessageW($idleHwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero) }
    [void]$idle.WaitForExit(3000)
    if (-not $idle.HasExited) { $idle.Kill() }
    Write-Output "Idle metrics (mouse away, 3s window): CPU=$cpuPct% (of total machine), WorkingSet=${wsMB}MB, Private=${privMB}MB, idleExit=$($idle.HasExited)"
}
finally {
    if (-not $proc.HasExited) { $proc.Kill() }
}
