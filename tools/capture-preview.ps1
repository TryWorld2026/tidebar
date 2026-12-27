param(
    [string]$Exe = (Join-Path $PSScriptRoot "..\dist\tidebar.exe"),
    [string]$OutPng = (Join-Path $PSScriptRoot "..\design\m0-glass-preview.png"),
    [string[]]$LaunchArgs = @("--demo", "--liquid")
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class TbWin32 {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr hWnd, uint msg, IntPtr wp, IntPtr lp);
}
"@

[void][TbWin32]::SetProcessDPIAware()
$Exe = (Resolve-Path $Exe).Path
$argLine = $LaunchArgs -join ' '
$proc = Start-Process -FilePath $Exe -ArgumentList $argLine -PassThru
try {
    $hwnd = [IntPtr]::Zero
    for ($i = 0; $i -lt 50; $i++) {
        Start-Sleep -Milliseconds 100
        $proc.Refresh()
        if ($proc.HasExited) { throw "tidebar exited early with code $($proc.ExitCode)" }
        if ($proc.MainWindowHandle -ne [IntPtr]::Zero) { $hwnd = $proc.MainWindowHandle; break }
    }
    if ($hwnd -eq [IntPtr]::Zero) { throw "Main window handle not found within 5s" }
    Start-Sleep -Milliseconds 900

    $r = New-Object TbWin32+RECT
    [void][TbWin32]::GetWindowRect($hwnd, [ref]$r)
    $margin = 72
    $x = [Math]::Max(0, $r.Left - $margin)
    $y = [Math]::Max(0, $r.Top - $margin)
    $w = ($r.Right - $r.Left) + 2 * $margin
    $h = ($r.Bottom - $r.Top) + 2 * $margin

    $bmp = New-Object System.Drawing.Bitmap($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($x, $y, 0, 0, (New-Object System.Drawing.Size($w, $h)))
    $dir = Split-Path -Parent $OutPng
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
    $bmp.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Output "Saved screenshot: $OutPng (${w}x${h})"

    # Clean close via WM_CLOSE
    [void][TbWin32]::PostMessageW($hwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
    $exited = $proc.WaitForExit(4000)
    if (-not $exited) { Write-Output "WARN: process did not exit within 4s after WM_CLOSE"; $proc.Kill() }
    else { Write-Output "Clean WM_CLOSE exit code: $($proc.ExitCode)" }

    # Measure idle CPU over 3 seconds in non-demo mode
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
    $idleHwnd = $idle.MainWindowHandle
    if ($idleHwnd -eq [IntPtr]::Zero) {
        for ($j = 0; $j -lt 20; $j++) { Start-Sleep -Milliseconds 100; $idle.Refresh(); if ($idle.MainWindowHandle -ne [IntPtr]::Zero) { $idleHwnd = $idle.MainWindowHandle; break } }
    }
    if ($idleHwnd -ne [IntPtr]::Zero) { [void][TbWin32]::PostMessageW($idleHwnd, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero) }
    [void]$idle.WaitForExit(3000)
    if (-not $idle.HasExited) { $idle.Kill() }
    Write-Output "Idle metrics (mouse away, 3s window): CPU=$cpuPct% (of total machine), WorkingSet=${wsMB}MB, Private=${privMB}MB, idleExit=$($idle.HasExited)"
}
finally {
    if (-not $proc.HasExited) { $proc.Kill() }
}
