#!/usr/bin/env python3
"""Black-box verification for PRD G-02: UI Automation Provider (win/uia.cpp) via .NET UIA.

Builds a throw-away fixture exe (win/uia.cpp + tools/uia_host_fixture.cpp, never part of
Tidebar, never dist/tidebar.exe), launches it in the bottom-right corner without activation,
and drives it with the real .NET System.Windows.Automation client (UIAutomationClient):
  1. AutomationElement.FromHandle(hwnd) returns the window root with a screen BoundingRectangle;
  2. the provider tree exposes four named descendants (Button 音量，按钮 / Slider 音量滑条 /
     ToggleButton 勿扰模式 / Text CPU 占用 42%) with the right ControlTypes and AutomationIds;
  3. every child BoundingRectangle lies inside the root window rect;
  4. ValuePattern reads "42", ValuePattern.SetValue("75") changes the fixture state and reads
     back "75" (IValueProvider + UIA_ValueValuePropertyId change);
  5. InvokePattern.Invoke() on the 音量 button reaches the fixture (clicks=1);
  6. TogglePattern.Toggle() flips ToggleState Off -> On and reaches the fixture (toggle=1);
  7. the fixture mirrors state into the title and a state file, and republishes nodes
     (structure change) so a re-query still sees 4 nodes with the new value 75;
  8. the fixture exits cleanly on WM_CLOSE.
Exit code 0 only when every check passes. Log: docs/verify/m2/verify-uia.log
"""
import ctypes
import datetime
import json
import os
import platform
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "docs", "verify", "m2")
LOG_PATH = os.path.join(LOG_DIR, "verify-uia.log")
CREATE_NO_WINDOW = 0x08000000

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

LINES = []
RESULTS = []


def log(msg=""):
    LINES.append(str(msg))
    try:
        print(msg, flush=True)
    except Exception:
        print(str(msg).encode("ascii", "backslashreplace").decode("ascii"), flush=True)


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    log(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""))
    return bool(ok)


def find_vcvars():
    candidates = []
    vswhere = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
    if os.path.exists(vswhere):
        try:
            out = subprocess.run(
                [vswhere, "-latest", "-products", "*", "-requires",
                 "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                capture_output=True, timeout=30)
            inst = out.stdout.decode("utf-8", errors="replace").strip().splitlines()
            for p in inst:
                candidates.append(os.path.join(p, "VC", "Auxiliary", "Build", "vcvars64.bat"))
        except Exception:
            pass
    for base in (r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools",
                 r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools",
                 r"C:\Program Files\Microsoft Visual Studio\2022\Community",
                 r"C:\Program Files\Microsoft Visual Studio\2022\Professional",
                 r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise"):
        candidates.append(os.path.join(base, "VC", "Auxiliary", "Build", "vcvars64.bat"))
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def build_fixture(tmpdir):
    vcvars = find_vcvars()
    log("vcvars64  : " + str(vcvars))
    if not vcvars:
        return None, "MSVC vcvars64.bat not found"
    bat = os.path.join(tmpdir, "build_fixture.bat")
    exe = os.path.join(tmpdir, "uia_fixture.exe")
    uia_src = os.path.join(ROOT, "win", "uia.cpp")
    fix_src = os.path.join(ROOT, "tools", "uia_host_fixture.cpp")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 "{uia_src}" "{fix_src}" '
                f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" '
                f'/link uiautomationcore.lib ole32.lib oleaut32.lib user32.lib gdi32.lib\r\n')
    cmd = ["cmd", "/c", bat]
    log("$ cl /std:c++20 /O2 /EHsc /utf-8 win\\uia.cpp tools\\uia_host_fixture.cpp "
        "/link uiautomationcore.lib ole32.lib oleaut32.lib user32.lib gdi32.lib")
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, timeout=300)
    wall = int((time.time() - t0) * 1000)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    if out:
        for line in out.splitlines()[:40]:
            log("  " + line)
    log(f"  build exit={p.returncode} wall={wall}ms")
    if p.returncode != 0 or not os.path.exists(exe):
        return None, out
    return exe, ""


PS_SCRIPT = r"""
param([long]$hwnd, [string]$outpath)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]::Descendants
$trueCond = [System.Windows.Automation.Condition]::TrueCondition

function RectOf($e) {
    $r = $e.Current.BoundingRectangle
    if ([double]::IsInfinity($r.Left) -or [double]::IsNaN($r.Left)) { return $null }
    return @{ left = $r.Left; top = $r.Top; width = $r.Width; height = $r.Height }
}

function Dump($e) {
    $c = $e.Current
    $d = @{
        aid = $c.AutomationId
        name = $c.Name
        type = $c.ControlType.ProgrammaticName
        typeId = $c.ControlType.Id
        rect = (RectOf $e)
        isEnabled = $c.IsEnabled
        isKeyboardFocusable = $c.IsKeyboardFocusable
        hasFocus = $c.HasKeyboardFocus
        hasValue = $false
        value = $null
        hasInvoke = $false
        hasToggle = $false
        toggle = $null
        hasSelection = $false
    }
    try {
        $vp = $e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
        $d.hasValue = $true
        $d.value = $vp.Current.Value
    } catch {}
    try {
        $ip = $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $d.hasInvoke = $true
    } catch {}
    try {
        $tp = $e.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
        $d.hasToggle = $true
        $d.toggle = $tp.Current.ToggleState.ToString()
    } catch {}
    try {
        $sp = $e.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $d.hasSelection = $true
    } catch {}
    return $d
}

$res = @{ ok = $false }

$root = $AE::FromHandle([IntPtr]$hwnd)
$res.root = Dump $root

$all = $root.FindAll($scope, $trueCond)
$res.count = $all.Count
$items = @()
foreach ($e in $all) { $items += (Dump $e) }
$res.items = $items

$btn = $all | Where-Object { $_.Current.AutomationId -eq "tb-101" } | Select-Object -First 1
$sl  = $all | Where-Object { $_.Current.AutomationId -eq "tb-102" } | Select-Object -First 1
$tg  = $all | Where-Object { $_.Current.AutomationId -eq "tb-103" } | Select-Object -First 1
$txt = $all | Where-Object { $_.Current.AutomationId -eq "tb-104" } | Select-Object -First 1

$res.found = @{ btn = ($null -ne $btn); sl = ($null -ne $sl); tg = ($null -ne $tg); txt = ($null -ne $txt) }
$res.btnNameHasVolume = ($null -ne $btn) -and $btn.Current.Name.Contains("音量")
$res.txtName = if ($txt) { $txt.Current.Name } else { "" }

$vp0 = $null; $vp1 = $null; $vp2 = $null
if ($sl) {
    $vp = $sl.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    $vp0 = $vp.Current.Value
    $vp.SetValue("75")
    $vp1 = $vp.Current.Value
}

if ($btn) {
    $inv = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    $inv.Invoke()
}

$ts0 = $null; $ts1 = $null
if ($tg) {
    $tp = $tg.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    $ts0 = $tp.Current.ToggleState.ToString()
    $tp.Toggle()
    $ts1 = $tp.Current.ToggleState.ToString()
}

# give the fixture loop time to apply the queued actions and republish its nodes
Start-Sleep -Milliseconds 500

$res.vp0 = $vp0
$res.vp1 = $vp1
$res.ts0 = $ts0
$res.ts1 = $ts1

# focus event round trip: SetFocus on the button -> provider raises focus-changed + reports focus
if ($btn) {
    try {
        $btn.SetFocus()
        Start-Sleep -Milliseconds 150
        $btn2 = $AE::FromHandle([IntPtr]$hwnd).FindFirst($scope,
            (New-Object System.Windows.Automation.PropertyCondition($AE::AutomationIdProperty, "tb-101")))
        $res.focusAfter = if ($btn2) { [bool]$btn2.Current.HasKeyboardFocus } else { $false }
    } catch {
        $res.focusAfter = $false
    }
}

# re-query after the structure-changed republish
$root2 = $AE::FromHandle([IntPtr]$hwnd)
$res.root2Name = $root2.Current.Name
$all2 = $root2.FindAll($scope, $trueCond)
$res.count2 = $all2.Count
$sl2 = $all2 | Where-Object { $_.Current.AutomationId -eq "tb-102" } | Select-Object -First 1
if ($sl2) {
    $vp2 = ($sl2.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)).Current.Value
}
$res.vp2 = $vp2
$tg2 = $all2 | Where-Object { $_.Current.AutomationId -eq "tb-103" } | Select-Object -First 1
if ($tg2) {
    $res.tg2 = ($tg2.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)).Current.ToggleState.ToString()
}
$btn2b = $all2 | Where-Object { $_.Current.AutomationId -eq "tb-101" } | Select-Object -First 1
$res.focusAfter2 = if ($btn2b) { [bool]$btn2b.Current.HasKeyboardFocus } else { $false }

$res.ok = $true
$json = $res | ConvertTo-Json -Depth 8
[System.IO.File]::WriteAllText($outpath, $json, (New-Object System.Text.UTF8Encoding($false)))
"""


def read_state(path):
    out = {"clicks": None, "val": None, "toggle": None}
    if not os.path.exists(path):
        return out
    try:
        txt = open(path, "r", encoding="utf-8", errors="replace").read()
    except Exception:
        return out
    for part in txt.split():
        if "=" in part:
            k, v = part.split("=", 1)
            if k in out:
                try:
                    out[k] = int(v)
                except Exception:
                    pass
    return out


def run_ps(ps1_path, hwnd, outpath):
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1_path, str(hwnd), outpath],
        capture_output=True, timeout=120)


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(LINES) + "\n")
        print("log: " + LOG_PATH, flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"failed to write log {LOG_PATH}: {exc}", flush=True)
    return rc


def main():
    log("Tidebar UIA provider verification (PRD G-02, .NET System.Windows.Automation)")
    log("==========================================================================")
    log("date      : " + datetime.datetime.now().isoformat(timespec="seconds"))
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("mode      : FIXTURE (win/uia.cpp + tools/uia_host_fixture.cpp; never tidebar.exe)")
    log("")

    # Static audit: self-contained TU, plain C ABI exports, no Tidebar host coupling.
    with open(os.path.join(ROOT, "win", "uia.cpp"), "r", encoding="utf-8") as fh:
        src = fh.read()
    check("win/uia.cpp does not include native.h", '#include "native.h"' not in src and "#include <native.h>" not in src)
    exports = ["tb_uia_attach_hwnd", "tb_uia_set_nodes", "tb_uia_take_action", "tb_uia_take_value",
               "tb_uia_provider", "tb_uia_shutdown", "tb_uia_set_focus", "tb_uia_node_count"]
    missing = [e for e in exports if ("__declspec(dllexport)" not in src or (e + "(") not in src)]
    check("win/uia.cpp exports the tb_uia_* C ABI", not missing, ",".join(missing))
    check("win/uia.cpp implements all UIA provider interfaces + patterns",
          all(k in src for k in ("IRawElementProviderSimple", "IRawElementProviderFragment",
                                 "IRawElementProviderFragmentRoot", "IInvokeProvider",
                                 "IValueProvider", "IToggleProvider", "ISelectionItemProvider")))
    log("")

    tmpdir = tempfile.mkdtemp(prefix="tidebar-uia-")
    fixture = None
    try:
        log("[build] win/uia.cpp + tools/uia_host_fixture.cpp")
        exe, err = build_fixture(tmpdir)
        if not check("build fixture (win/uia.cpp + tools/uia_host_fixture.cpp)", exe is not None,
                     "" if exe else err[:400]):
            return finish(1)
        log("")

        state_path = os.path.join(tmpdir, "state.txt")
        out_json = os.path.join(tmpdir, "uia.json")
        ps1_path = os.path.join(tmpdir, "probe.ps1")
        with open(ps1_path, "w", encoding="utf-8-sig") as f:
            f.write(PS_SCRIPT)

        log("[fixture] launch (WS_EX_NOACTIVATE, bottom-right)")
        fixture = subprocess.Popen([exe, "--state", state_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   creationflags=CREATE_NO_WINDOW)
        line = fixture.stdout.readline().decode("ascii", "replace").strip()
        log("  " + line)
        hwnd = None
        if line.startswith("READY hwnd="):
            try:
                hwnd = int(line.split("hwnd=", 1)[1])
            except Exception:
                hwnd = None
        if not check("fixture reports READY hwnd", hwnd is not None and hwnd != 0, line):
            return finish(1)
        time.sleep(0.35)
        st0 = read_state(state_path)
        check("initial fixture state (clicks=0 val=42 toggle=0)",
              st0 == {"clicks": 0, "val": 42, "toggle": 0}, st0)
        log("")

        log("[uia] .NET UIAutomationClient black-box query + actions")
        t0 = time.time()
        p = run_ps(ps1_path, hwnd, out_json)
        wall = int((time.time() - t0) * 1000)
        log(f"  powershell exit={p.returncode} wall={wall}ms")
        if p.stderr.strip():
            log("  stderr: " + p.stderr.decode("utf-8", errors="replace").strip()[-600:])
        if not check("powershell UIA client script exits 0", p.returncode == 0):
            return finish(1)
        if not os.path.exists(out_json):
            check("UIA results json written", False, out_json)
            return finish(1)
        res = json.loads(open(out_json, "r", encoding="utf-8-sig").read())
        log("")

        root = res.get("root") or {}
        root_rect = root.get("rect") or {}
        log(f"  root: name={root.get('name')!r} type={root.get('type')} rect={root_rect}")
        check("AutomationElement.FromHandle returns the Window root",
              root.get("type") == "ControlType.Window" and str(root.get("name", "")).startswith("Tidebar UIA Fixture"),
              f"{root.get('type')} {root.get('name')!r}")
        check("root BoundingRectangle is a real screen rect",
              float(root_rect.get("width", 0)) >= 200 and float(root_rect.get("height", 0)) >= 100,
              root_rect)

        items = res.get("items") or []
        for it in items:
            log(f"  el {it.get('aid')} name={it.get('name')!r} type={it.get('type')} rect={it.get('rect')} "
                f"value={it.get('value')!r} invoke={it.get('hasInvoke')} toggle={it.get('toggle')} sel={it.get('hasSelection')}")
        by_aid = {it.get("aid"): it for it in items}
        check("tree exposes 4 descendants with tb-101..tb-104",
              res.get("count") == 4 and list(by_aid.keys()) == ["tb-101", "tb-102", "tb-103", "tb-104"],
              f"count={res.get('count')} aids={list(by_aid.keys())}")

        btn = by_aid.get("tb-101") or {}
        sl = by_aid.get("tb-102") or {}
        tg = by_aid.get("tb-103") or {}
        txt = by_aid.get("tb-104") or {}

        # (1) named button node
        check("named Button node '音量，按钮' found (Name contains 音量)",
              btn.get("type") == "ControlType.Button" and "音量" in str(btn.get("name", ""))
              and bool(res.get("btnNameHasVolume")), f"{btn.get('type')} {btn.get('name')!r}")
        check("Slider node '音量滑条' found", sl.get("type") == "ControlType.Slider" and sl.get("name") == "音量滑条",
              f"{sl.get('type')} {sl.get('name')!r}")
        check("ToggleButton node '勿扰模式' found (Button + TogglePattern)",
              tg.get("type") == "ControlType.Button" and tg.get("name") == "勿扰模式" and bool(tg.get("hasToggle")),
              f"{tg.get('type')} {tg.get('name')!r} toggle={tg.get('toggle')}")
        check("Text node 'CPU 占用 42%' found", txt.get("type") == "ControlType.Text"
              and "CPU" in str(txt.get("name", "")) and "42%" in str(txt.get("name", "")),
              f"{txt.get('type')} {txt.get('name')!r}")
        check("Slider exposes SelectionItemPattern (flags bit 8)", bool(sl.get("hasSelection")))
        log("")

        # (2) BoundingRectangle containment in window rect
        rl, rt = float(root_rect.get("left", 0)), float(root_rect.get("top", 0))
        rr, rb = rl + float(root_rect.get("width", 0)), rt + float(root_rect.get("height", 0))
        inside = True
        detail = []
        for it in items:
            r = it.get("rect") or {}
            l, t = float(r.get("left", 0)), float(r.get("top", 0))
            w, h = float(r.get("width", 0)), float(r.get("height", 0))
            ok = w > 0 and h > 0 and l >= rl - 1 and t >= rt - 1 and l + w <= rr + 1 and t + h <= rb + 1
            if not ok:
                inside = False
                detail.append(f"{it.get('aid')}:{l},{t},{w},{h}")
        check("every child BoundingRectangle lies inside the window screen rect", inside,
              ";".join(detail) if detail else f"root=({rl:.0f},{rt:.0f},{rr:.0f},{rb:.0f})")
        log("")

        # (3) ValuePattern read/write
        check("ValuePattern.Current.Value starts at '42'", res.get("vp0") == "42", res.get("vp0"))
        check("ValuePattern.SetValue('75') reads back '75' immediately", res.get("vp1") == "75", res.get("vp1"))
        check("ValuePattern change republished to a fresh query (value '75', 4 nodes)",
              res.get("vp2") == "75" and res.get("count2") == 4,
              f"vp2={res.get('vp2')} count2={res.get('count2')}")

        # (4) Invoke + Toggle round trip through fixture state
        check("TogglePattern flips Off -> On", res.get("ts0") == "Off" and res.get("ts1") == "On",
              f"{res.get('ts0')}->{res.get('ts1')}")
        check("fresh query after republish sees ToggleState On", res.get("tg2") == "On", res.get("tg2"))
        st1 = read_state(state_path)
        log(f"  fixture state after actions: {st1}")
        check("InvokePattern.Invoke() reached the fixture (clicks=1)", st1.get("clicks") == 1, st1)
        check("SetValue('75') reached the fixture (val=75)", st1.get("val") == 75, st1)
        check("TogglePattern.Toggle() reached the fixture (toggle=1)", st1.get("toggle") == 1, st1)
        title2 = str(res.get("root2Name", ""))
        check("fixture title mirrors state (clicks=1 val=75 toggle=1)",
              "clicks=1" in title2 and "val=75" in title2 and "toggle=1" in title2, title2)
        log("")

        # (5) focus event round trip (SetFocus -> provider focus state)
        focus_ok = bool(res.get("focusAfter2")) or bool(res.get("focusAfter"))
        check("SetFocus reaches the provider (HasKeyboardFocus true on tb-101)", focus_ok,
              f"focusAfter={res.get('focusAfter')} focusAfter2={res.get('focusAfter2')}")
        log("")

        # (6) clean shutdown via WM_CLOSE
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)
        try:
            fixture.wait(timeout=6)
        except Exception:
            fixture.terminate()
            fixture.wait(timeout=3)
        check("fixture exits cleanly on WM_CLOSE", fixture.returncode == 0, f"rc={fixture.returncode}")
        fixture = None
    finally:
        if fixture is not None:
            try:
                fixture.terminate()
                fixture.wait(timeout=3)
            except Exception:
                pass
        try:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            pass

    failed = [x for x in RESULTS if not x[1]]
    return finish(0 if not failed else 1)


if __name__ == "__main__":
    sys.exit(main())
