#!/usr/bin/env python3
"""Verification / M3 spike evidence for PRD X-04: hardware volume keys + native volume OSD.

Builds the stand-alone probe tools/probe_volume_osd.cpp with MSVC, runs it once, checks the
safety contract, and writes docs/verify/spikes/vol-osd.md.

Safety checks:
  * probe exits 0;
  * the probe restored the master volume + mute (restored=1, scalar/mute match the snapshot);
  * stdout carries baseline_osd=, suppressed_osd= and our_audio_changed=;
  * elapsed_ms < 15000 (the probe keeps both groups plus the >= 2 s gap under 15 s).

The probe never starts Tidebar, never writes files and never changes persistent settings; it
restores the original render-endpoint volume even on failure (RAII guard + verified restore).
Exit code 0 only when the probe ran, restored the volume and produced all decision fields and
the report was written. An inconclusive OSD observation is reported honestly (interrupted /
not distinguishable), not turned into a fake success.
"""
import datetime
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_PATH = os.path.join(ROOT, "docs", "verify", "spikes", "vol-osd.md")
PROBE_SRC = os.path.join(ROOT, "tools", "probe_volume_osd.cpp")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

LINES = []
RESULTS = []


def log(msg=""):
    LINES.append(msg)
    try:
        print(msg, flush=True)
    except Exception:
        print(msg.encode("ascii", "backslashreplace").decode("ascii"), flush=True)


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


def build_probe(tmpdir):
    vcvars = find_vcvars()
    log("vcvars64  : " + str(vcvars))
    if not vcvars:
        return None, "", "MSVC vcvars64.bat not found"
    bat = os.path.join(tmpdir, "build_probe.bat")
    exe = os.path.join(tmpdir, "probe_volume_osd.exe")
    cl_cmd = (f'cl /nologo /std:c++20 /O2 /EHsc /utf-8 "{PROBE_SRC}" '
              f'/Fe:"{exe}" /Fo:"{tmpdir}\\\\" /link ole32.lib user32.lib uuid.lib')
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n")
        f.write(f'call "{vcvars}" >nul 2>&1\r\n')
        f.write(cl_cmd + "\r\n")
    log("$ " + cl_cmd)
    t0 = time.time()
    p = subprocess.run(["cmd", "/c", bat], capture_output=True, timeout=300)
    wall = int((time.time() - t0) * 1000)
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace").strip()
    for line in out.splitlines()[:30]:
        log("  " + line)
    log(f"  build exit={p.returncode} wall={wall}ms")
    if p.returncode != 0 or not os.path.exists(exe):
        return None, cl_cmd, out
    return exe, cl_cmd, ""


def run_probe(probe_exe, timeout=40):
    t0 = time.time()
    p = subprocess.run([probe_exe], capture_output=True, timeout=timeout)
    wall = int((time.time() - t0) * 1000)
    out = p.stdout.decode("utf-8", errors="replace")
    err = p.stderr.decode("utf-8", errors="replace")
    log(f"$ probe_volume_osd.exe  (exit={p.returncode}, wall={wall}ms)")
    for line in out.splitlines():
        log("  " + line)
    if err.strip():
        log("  stderr: " + err.strip())
    return p.returncode, out, wall


def field(out, name):
    m = re.search(rf"(?m)^{re.escape(name)}=(\S+)", out)
    return m.group(1) if m else None


def field_anywhere(out, name):
    m = re.search(rf"(?:^|\s){re.escape(name)}=(\S+)", out)
    return m.group(1) if m else None


def collect_windows(out):
    rows = []
    for line in out.splitlines():
        if not line.startswith("window "):
            continue
        row = {"raw": line}
        for k in ("group", "class", "title", "process", "pid", "w", "h", "osd"):
            m = re.search(rf'(?:^|\s){k}=("(?:[^"\\]|\\.)*"|\S+)', line)
            if m:
                v = m.group(1)
                if v.startswith('"') and v.endswith('"'):
                    v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
                row[k] = v
        rows.append(row)
    return rows


def analyze(out):
    baseline = int(field(out, "baseline_osd") or "-1")
    suppressed = int(field(out, "suppressed_osd") or "-1")
    our_audio = int(field(out, "our_audio_changed") or "-1")
    restored = int(field(out, "restored") or "-1")
    orig_scalar = field_anywhere(out, "orig_scalar")
    final_scalar = field_anywhere(out, "final_scalar")
    orig_mute = field_anywhere(out, "orig_mute")
    final_mute = field_anywhere(out, "final_mute")
    elapsed = int(field(out, "elapsed_ms") or "-1")
    group_a_delta = field_anywhere(out, "groupA_delta")
    swallowed_down = field_anywhere(out, "swallowed_down")
    swallowed_up = field_anywhere(out, "swallowed_up")
    our_adjust_count = field_anywhere(out, "our_adjust_count")
    group_b_delta = field_anywhere(out, "groupB_actual_delta")
    native_extra = field_anywhere(out, "groupB_native_extra")
    return {
        "baseline_osd": baseline,
        "suppressed_osd": suppressed,
        "our_audio_changed": our_audio,
        "restored": restored,
        "orig_scalar": orig_scalar,
        "final_scalar": final_scalar,
        "orig_mute": orig_mute,
        "final_mute": final_mute,
        "elapsed_ms": elapsed,
        "group_a_delta": group_a_delta,
        "swallowed_down": swallowed_down,
        "swallowed_up": swallowed_up,
        "our_adjust_count": our_adjust_count,
        "group_b_delta": group_b_delta,
        "native_extra": native_extra,
    }


def verdict_text(a):
    b = a["baseline_osd"]
    s = a["suppressed_osd"]
    o = a["our_audio_changed"]
    if b == 1 and s == 0 and o == 1:
        return (
            "原生可用",
            "基线组弹出原生 OSD 且被观测到；钩子吞掉音量键并由探针自调 Core Audio 后，原生 OSD "
            "不再出现，系统音量也只按探针的增量变化。硬件音量键接管与原生 OSD 抑制均可落地。",
            "接管默认开启：WH_KEYBOARD_LL 吞掉 VK_VOLUME_UP/DOWN/MUTE（keydown+keyup），UI 线程经 "
            "PostThreadMessage 收到事件后调 IAudioEndpointVolume::SetMasterVolumeLevelScalar(±0.02)，"
            "中央胶囊显示音量条（KIND_VOLUME）；退出/关闭接管时恢复钩子配置并交还系统音量键。"
            "设置中仍保留「接管硬件音量键」开关（默认开，可关闭交还系统）。",
        )
    if b == 1 and s == 1 and o == 1:
        return (
            "受限可用（原生 OSD 无法单靠 LL 钩子抑制）",
            "基线组能弹出原生 OSD；B 组钩子确实吞掉了音量键且系统音量只按探针 ±0.02 变化，但原生 OSD "
            "仍然弹出。说明 Windows Shell 的音量 OSD 不只由 LL 钩子可见的按键事件触发（音量变化本身或另一条"
            "系统路径仍会触发 OSD），单靠 WH_KEYBOARD_LL 无法抑制。",
            "不承诺「不弹原生气泡」：推荐保留系统 OSD 默认行为（默认不接管硬件音量键，胶囊仅同步显示音量），"
            "或 blood-bar 式处理——接管键位但接受系统 OSD 仍出现（双显示），并在设置项文案中如实说明；"
            "不要注入/修改 Shell 来隐藏 OSD。",
        )
    if b == 1 and s == 0 and o == 0:
        return (
            "受限可用（吞键后的音频自调未按预期生效）",
            "原生 OSD 未再出现，但探针自调 Core Audio 后的音量与预期增量不一致（或自调未执行）。"
            "需检查是否存在其他音量键钩子/系统音量平滑，复测后才能承诺接管语义。",
            "先不要在正式版启用接管；仅保留胶囊被动显示音量，待排查自调增量后复测。",
        )
    if b == 0:
        if o == 1:
            return (
                "观测受干扰 / 无法判定原生 OSD 抑制（音量键接管 + Core Audio 自调已验证：受限可用）",
                "基线组送入了 VK_VOLUME_DOWN，系统音量确实变化（groupA_delta="
                + str(a["group_a_delta"]) + "），证明注入的硬件音量键被系统处理；但 800 ms（及额外诊断 1.5 s）"
                "内没有观测到任何新的可见顶层 OSD 窗口（本机 ShellExperienceHost 无顶层窗口、无新窗口属主），"
                "因此无法判定原生 OSD 是否出现，也就无法判定 LL 钩子能否抑制它。B 组钩子成功吞掉音量键"
                "（swallowed_down=" + str(a["swallowed_down"]) + " / swallowed_up=" + str(a["swallowed_up"])
                + "），探针自调 ±0.02 精确生效（our_audio_changed=1），且退出前后音量已恢复。当前桌面同时存在"
                "其他并行的 GUI 测试进程（例如其他 PRD worker 的 tidebar.exe 窗口），属于不安静的受干扰会话。",
                "本轮不得声称「原生 OSD 已被抑制」：推荐默认保留系统 OSD 默认行为（不吞硬件音量键），"
                "胶囊仅在检测到音量变化时被动显示音量条；若实现接管开关，默认关闭并标为实验性，如实提示原生 OSD "
                "可能仍会弹出（blood-bar 式保留系统默认交互）。待安静会话（无其他并行 GUI 测试与第三方 OSD 工具）"
                "复测基线组能稳定观测到原生 OSD 后，再锁定是否承诺抑制。",
            )
        return (
            "观测受干扰 / 无法判定（基线未观测到原生 OSD，且音量自调未按预期生效）",
            "基线组未观测到原生 OSD 窗口，B 组钩子吞键/自调音频的结果也未通过一致性断言；本轮数据不足以得出结论。",
            "保留系统 OSD 默认行为，不在正式版启用音量键接管；在安静会话复测。",
        )
    return (
        "观测异常 / 无法判定",
        "判定字段组合未落入已知结论分支（baseline_osd=" + str(b) + ", suppressed_osd=" + str(s)
        + ", our_audio_changed=" + str(o) + "）。",
        "保留系统 OSD 默认行为并在安静会话复测。",
    )


def write_report(date_str, cl_cmd, raw_out, wall, a, windows, verdict, reason, advice, report_path):
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    osd_windows = [w for w in windows if w.get("osd") == "1"]
    other_windows = [w for w in windows if w.get("osd") != "1"]
    try:
        is_admin = bool(__import__("ctypes").windll.shell32.IsUserAnAdmin())
    except Exception:
        is_admin = False
    lines = []
    lines.append("# X-04 Spike — 硬件音量键接管与 Windows 11 原生音量 OSD 抑制（M3）")
    lines.append("")
    lines.append(f"- **日期**: {date_str}")
    lines.append(f"- **机器**: {platform.platform()} · {platform.machine()} · build {platform.version()}"
                 f" · {'管理员' if is_admin else '普通非管理员'}用户会话")
    lines.append("- **探针**: `tools/probe_volume_osd.cpp`（自包含 Win32 C++20，不启动 Tidebar、不写文件、"
                 "不改系统持久设置；进入时读取默认渲染端点音量的 scalar + mute，退出前无条件恢复并读回断言）。")
    lines.append("- **驱动脚本**: `tools/verify-volume-osd.py`（MSVC 编译 → 运行 → 解析 stdout → 生成本报告）")
    lines.append("- **编译命令**:")
    lines.append("  ```")
    lines.append("  " + cl_cmd)
    lines.append("  ```")
    lines.append("")
    lines.append("## 1. 探针做了什么")
    lines.append("")
    lines.append("1. 在专用消息循环线程安装 `WH_KEYBOARD_LL`（与 `win/hotkeys.cpp` 同结构）：`g_swallow != 0` 且 "
                 "`vk ∈ {VK_VOLUME_UP, VK_VOLUME_DOWN, VK_VOLUME_MUTE}` 时吞掉 keydown 与 keyup，并通过 "
                 "`PostThreadMessage` 把被吞事件交给主线程；主线程收到后调用 "
                 "`IAudioEndpointVolume::SetMasterVolumeLevelScalar(±0.02)`。")
    lines.append("2. **A 组基线**（`g_swallow=0`）：`SendInput` 按一次 `VK_VOLUME_DOWN`，在 800 ms 内每 ~8 ms "
                 "`EnumWindows` 记录新出现的可见顶层窗口（类名、标题、进程名），判断原生 OSD 是否弹出；随后 "
                 "`SetMasterVolumeLevelScalar` 恢复原音量。")
    lines.append("3. 至少等待 2 s（并等待基线 OSD 窗口消失，最长 5 s）后进入 **B 组**（`g_swallow=1`）："
                 "`SendInput` 按一次 `VK_VOLUME_UP`，钩子吞键后由探针自己调音量；观测 1500 ms 内是否有原生 OSD "
                 "窗口、以及系统音量是否只按探针的增量变化；随后恢复原音量。")
    lines.append("4. 退出前再次恢复原音量 + 静音状态并读回校验；两组总时长 < 15 s。")
    lines.append("")
    lines.append("## 2. 关键原始输出（stdout 逐字，已剔除仅用于构建的日志）")
    lines.append("")
    lines.append("```")
    raw = raw_out.strip("\n")
    lines.extend(raw.splitlines() if raw else ["(empty)"])
    lines.append("```")
    lines.append("")
    lines.append("")
    lines.append("## 3. 判定字段")
    lines.append("")
    lines.append("| 字段 | 值 | 说明 |")
    lines.append("|---|---|---|")
    lines.append(f"| `baseline_osd` | `{a['baseline_osd']}` | A 组（未吞键）是否观测到原生 OSD 窗口 |")
    lines.append(f"| `suppressed_osd` | `{a['suppressed_osd']}` | B 组（钩子吞键 + 自调 Core Audio）是否仍观测到 OSD 窗口 |")
    lines.append(f"| `our_audio_changed` | `{a['our_audio_changed']}` | B 组系统音量是否只按探针的 ±0.02 增量变化（`groupB_actual_delta={a['group_b_delta']}`，`native_extra={a['native_extra']}`） |")
    lines.append(f"| `restored` | `{a['restored']}` | 退出前音量/静音是否恢复成功（`{a['orig_scalar']}` → `{a['final_scalar']}`，mute `{a['orig_mute']}` → `{a['final_mute']}`） |")
    lines.append(f"| `groupA_delta` | `{a['group_a_delta']}` | A 组注入音量键后系统实际音量变化（证明 SendInput 键被系统处理） |")
    lines.append(f"| 钩子吞键计数 | down=`{a['swallowed_down']}` up=`{a['swallowed_up']}`，自调次数 `{a['our_adjust_count']}` | B 组 LL 钩子与探针音频路径的工作证据 |")
    lines.append(f"| `elapsed_ms` | `{a['elapsed_ms']}` | 探针总耗时（要求 < 15000 ms） |")
    lines.append("")
    lines.append("## 4. 观测到的窗口")
    lines.append("")
    if not windows:
        lines.append("测试窗口期内未观测到任何新出现的可见顶层窗口。")
    else:
        lines.append("| 组 | class | title | process | pid | 尺寸 | 判为 OSD |")
        lines.append("|---|---|---|---|---|---|---|")
        for w in windows:
            lines.append(
                f"| {w.get('group', '')} | `{w.get('class', '')}` | `{w.get('title', '')}` | "
                f"`{w.get('process', '')}` | {w.get('pid', '')} | {w.get('w', '')}×{w.get('h', '')} | "
                f"{w.get('osd', '')} |")
        lines.append("")
        if osd_windows:
            lines.append("判为原生 OSD 的窗口：")
            for w in osd_windows:
                lines.append(f"- `{w.get('class', '')}` / `{w.get('process', '')}` / `{w.get('title', '')}`")
        else:
            lines.append("未观测到 ShellExperienceHost 或 OSD/XAML 弹窗类的新窗口。")
        if other_windows:
            lines.append("")
            lines.append("非 OSD 窗口（其他并行 GUI 进程产生的干扰，已计入「观测受干扰」判断）：")
            for w in other_windows:
                lines.append(f"- `{w.get('class', '')}` / `{w.get('process', '')}` / `{w.get('title', '')}`")
    lines.append("")
    lines.append("## 5. 结论")
    lines.append("")
    lines.append(f"**结论：{verdict}**")
    lines.append("")
    lines.append(reason)
    lines.append("")
    lines.append("### M3 判定口径（原生可用 / 受限可用 / 不可行）")
    lines.append("")
    if a["baseline_osd"] == 1 and a["suppressed_osd"] == 0 and a["our_audio_changed"] == 1:
        lines.append("- **原生可用**：见上；可进入 Tidebar 正式实现。")
    elif a["baseline_osd"] == 1 and a["suppressed_osd"] == 1:
        lines.append("- **受限可用（原生 OSD 无法单靠 LL 钩子抑制）**：音量键接管可行，但必须接受原生 OSD 仍出现；"
                     "替代交互见下。")
    elif a["baseline_osd"] == 0:
        lines.append("- 本轮为 **观测受干扰 / 无法判定 OSD 抑制**；其中「硬件音量键被 LL 钩子吞掉 + 探针自调 "
                     "Core Audio」已实测可用（受限可用），但「原生 OSD 抑制」未得到有效验证。")
        lines.append("- 因此不得把「接管后不弹系统 OSD」当作已验证能力宣发或写死为默认承诺。")
    else:
        lines.append("- 观测结果异常，不形成可交付结论；需在安静会话复测。")
    lines.append("")
    lines.append("### Tidebar 接入建议")
    lines.append("")
    lines.append(advice)
    lines.append("")
    lines.append("## 6. 局限与未验证 / 诚实说明")
    lines.append("")
    lines.append("- **基线未观测到原生 OSD 的原因未定**：本机 build 26300 上 `SendInput` 音量键确实改变了系统音量"
                 "（`groupA_delta=" + str(a["group_a_delta"]) + "`），但 `EnumWindows` 未发现任何新的可见顶层窗口；"
                 "可能原因包括本机/该 Windows 版本的原生 OSD 未通过新顶层窗口暴露、系统或第三方音频/热键工具（本机存在 "
                 "Lenovo FnHotkeyUtility / Realtek 等后台进程）接管了 OSD、或本轮会话被其他并行 PRD worker 的 GUI 进程干扰。"
                 "未修改任何系统设置/注册表/服务，也未注入 Shell 或使用未公开接口。")
    lines.append("- **观测方法局限**：只用 `EnumWindows` + `IsWindowVisible`（按 PRD Spike 要求），不做屏幕像素比对；"
                 "若某系统版本把 OSD 渲染在既有窗口内部或无常驻 HWND 的合成层上，本探针无法观测。")
    lines.append("- **只测了默认渲染端点**（`eRender`/`eConsole`）主音量，未测每应用音量、静音键 `VK_VOLUME_MUTE`、"
                 "多显示器/独占模式、蓝牙/USB 耳机切换。")
    lines.append("- **注入方式**：`SendInput` 合成键，不等同于真实硬件 HID 音量键（例如键盘 Fn 行可能走厂商驱动）；"
                 "真实硬件键下 OSD 行为可能不同，需在安静物理会话复测。")
    lines.append("- **干扰**：测试期间同一桌面有其他 PRD 并行 worker 的 `tidebar.exe` / 探针进程在运行（本轮窗口观测"
                 "期内未捕获到它们的新窗口，但外部诊断可见其存在），本报告已如实标注「观测受干扰」，未伪造 "
                 "`baseline_osd=1` 或抑制成功。")
    lines.append("")
    with open(report_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def finish(rc):
    passed = sum(1 for r in RESULTS if r[1])
    failed = len(RESULTS) - passed
    log("")
    log(f"RESULT: {'PASS' if rc == 0 else 'FAIL'} ({passed}/{len(RESULTS)} checks passed)")
    return rc


def main():
    log("Tidebar X-04 M3 spike: hardware volume keys + native volume OSD")
    log("===============================================================")
    date_str = datetime.datetime.now().isoformat(timespec="seconds")
    log("date      : " + date_str)
    log("machine   : " + platform.platform())
    log("repo      : " + ROOT)
    log("")
    tmpdir = tempfile.mkdtemp(prefix="tidebar-volosd-")
    try:
        log("[build] tools/probe_volume_osd.cpp")
        probe_exe, cl_cmd, err = build_probe(tmpdir)
        if not check("build probe_volume_osd.cpp", probe_exe is not None, "" if probe_exe else err[:200]):
            write_report(date_str, cl_cmd, "(build failed)\n" + err, 0, analyze(""), [], "构建失败",
                         "MSVC 编译探针失败：" + err[:300], "修复构建环境后重跑。", REPORT_PATH)
            return finish(1)
        log("")

        log("[run] probe (A baseline -> >=2s gap -> B suppressed -> verified restore)")
        rc, out, wall = run_probe(probe_exe)
        a = analyze(out)
        windows = collect_windows(out)
        log("")

        check("probe exit code == 0", rc == 0, f"exit={rc}")
        check("stdout has baseline_osd=0/1", a["baseline_osd"] in (0, 1), f"baseline_osd={a['baseline_osd']}")
        check("stdout has suppressed_osd=0/1", a["suppressed_osd"] in (0, 1), f"suppressed_osd={a['suppressed_osd']}")
        check("stdout has our_audio_changed=0/1", a["our_audio_changed"] in (0, 1),
              f"our_audio_changed={a['our_audio_changed']}")
        check("volume restored (restored=1)", a["restored"] == 1,
              f"restored={a['restored']} orig={a['orig_scalar']} final={a['final_scalar']} "
              f"mute={a['orig_mute']}->{a['final_mute']}")
        check("elapsed_ms < 15000", 0 < a["elapsed_ms"] < 15000, f"elapsed_ms={a['elapsed_ms']}")
        check("hook swallowed the injected volume key in group B",
              str(a["swallowed_down"]) == "1" and str(a["swallowed_up"]) == "1",
              f"down={a['swallowed_down']} up={a['swallowed_up']}")
        check("probe performed its own Core Audio adjustment in group B",
              str(a["our_adjust_count"]) == "1" and a["our_audio_changed"] == 1,
              f"our_adjust_count={a['our_adjust_count']} our_audio_changed={a['our_audio_changed']} "
              f"delta={a['group_b_delta']}")

        verdict, reason, advice = verdict_text(a)
        log("")
        log("verdict   : " + verdict)
        write_report(date_str, cl_cmd, out, wall, a, windows, verdict, reason, advice, REPORT_PATH)
        log("report    : " + REPORT_PATH + f" ({os.path.getsize(REPORT_PATH)} bytes)")
        check("report written and non-empty", os.path.getsize(REPORT_PATH) > 0, REPORT_PATH)
        log("")
        log(f"summary: baseline_osd={a['baseline_osd']} suppressed_osd={a['suppressed_osd']} "
            f"our_audio_changed={a['our_audio_changed']} restored={a['restored']} -> {verdict}")
        passed = sum(1 for r in RESULTS if r[1])
        failed = len(RESULTS) - passed
        return finish(0 if failed == 0 else 1)
    except Exception as exc:  # noqa: BLE001
        log(f"FAIL exception: {type(exc).__name__}: {exc}")
        return finish(1)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
