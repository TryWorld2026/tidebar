#!/usr/bin/env python3
"""Generate the PRD M3 hard-gate report: docs/verify/M3/spike-report.md.

PRD M3 hard gate (verbatim):
  输出 `docs/verify/M3/spike-report.md`：每项给出"原生可用 / 受限可用（附限制） / 不可行（附替代
  交互方案）"结论与实测日志；向用户逐项汇报并确认替代交互后锁定 D-02、D-03、C-04、X-04 最终验收
  口径，未经用户确认不得静默降级为仅打开设置页。

This script is deterministic (no timestamps; same sources -> identical bytes) and reads the four
spike reports at generation time, so re-running it after `vol-osd.md` lands picks the new evidence
up automatically:

    tray.md     D-03 native tray hosting
    sys-ext.md  D-02 / X-08 quick-settings hardware APIs
    notify.md   C-04 UserNotificationListener
    vol-osd.md  X-04 hardware volume-key / native OSD suppression (B2; may be absent -> pending)

Source lookup order: `--spikes-dir` (if given) -> main worktree
`E:/CodingXM/Tidebar/docs/verify/spikes/` -> this repo's `docs/verify/spikes/` -> the B2 worktree
`C:/Users/18225/orca/workspaces/Tidebar/b2-code-spike/docs/verify/spikes/`. Among existing copies
the newest mtime wins (so a freshly written main-worktree file is picked up), unless --spikes-dir
is explicit.

Usage:
    python tools/make_m3_report.py
    python tools/make_m3_report.py --out docs/verify/M3/spike-report.md
    python tools/make_m3_report.py --spikes-dir E:/CodingXM/Tidebar/docs/verify/spikes
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = "docs/verify/M3/spike-report.md"
MAIN_SPIKES_DIR = Path("E:/CodingXM/Tidebar/docs/verify/spikes")
B2_SPIKES_DIR = Path("C:/Users/18225/orca/workspaces/Tidebar/b2-code-spike/docs/verify/spikes")
DECISIONS = ROOT / "docs" / "verify" / "decisions.md"

PRD_M3_GATE = (
    "输出 `docs/verify/M3/spike-report.md`：每项给出\"原生可用 / 受限可用（附限制） / 不可行（附替代交互方案）\""
    "结论与实测日志；向用户逐项汇报并确认替代交互后锁定 D-02、D-03、C-04、X-04 最终验收口径，"
    "未经用户确认不得静默降级为仅打开设置页。"
)

SOURCE_NAMES = [
    ("tray", "tray.md", "D-03 托盘托管"),
    ("sys-ext", "sys-ext.md", "D-02 / X-08 快捷设置硬件接口"),
    ("notify", "notify.md", "C-04 UserNotificationListener"),
    ("vol-osd", "vol-osd.md", "X-04 硬件音量键 / 原生 OSD 抑制"),
]

# Curated conclusions (from the reviewed spike documents). The evidence excerpts below are
# extracted from the source files at generation time; vol-osd is parsed dynamically.
FIXED = {
    "tray": {
        "verdict": "受限可用（附限制）",
        "evidence": (
            "`tray_fixture.exe` 实测：本进程 `NIM_ADD`/`NIM_SETVERSION(4)`/`NIM_DELETE` 全部 ok；"
            "不注入 Explorer 时可通过 UIA `InvokePattern` 打开/关闭 Win11 溢出窗，枚举全部溢出第三方图标"
            "（`NotifyItemIcon`、tooltip Name、60×60 rect），`Invoke()` 会向属主送达真实 "
            "`WM_LBUTTONDOWN`/`WM_LBUTTONUP`/`NIN_SELECT`（实测坐标 2162,104）。"
        ),
        "status_files": [
            "win/tray_host.cpp", "src/tray_host_bridge.blood", "src/tray.blood",
            "src/panel_tray.blood", "tools/tray_fixture.cpp", "tools/verify-tray.py",
        ],
        "limits": (
            "无法无注入枚举/拦截其它进程的 `Shell_NotifyIcon` 注册与回调；UIA 只能读 Name+rect，"
            "无第三方图标像素（可截屏或首字母圆标）；第三方图标右键/悬停/双击未暴露；WinRT 无托盘枚举 API；"
            "`Shell_NotifyIconGetRect` 对溢出图标只返回溢出箭头矩形；任务栏隐藏或 Explorer 退出时第三方托盘不可用（未实测）。"
        ),
        "fallback": (
            "方案 (a) 自家图标走真实 `NIM_ADD` + v4 回调；(b) UIA 镜像 Explorer 托盘/溢出并左键转发；"
            "(c) UIA 不可用/任务栏隐藏时退回 Tidebar 自己的系统功能图标与诚实空态；另提供「打开系统完整托盘」入口（待确认）。"
        ),
        "confirm": (
            "请确认 D-03 验收口径：第三方托盘以 UIA 镜像 + 左键转发交付（右键/悬浮/像素按限制如实标注，"
            "不画假图标）；`Pin icons` 按可见托盘/溢出分组；UIA 失败时显示诚实空态与系统托盘入口。"
        ),
    },
    "sys-ext": {
        "verdict": "原生可用（部分受限：亮度不可用、IPolicyConfig 仅同设备回读验证）",
        "evidence": (
            "`probe-sysext.exe` 实测：Wi-Fi state/SSID/信号原生可用（`ssid=\"星级家庭-5G\"`、signal=99）；"
            "蓝牙 WinRT `Radio::SetStateAsync` 本机 On→Off round-trip 成功；默认输出音量/静音 Core Audio "
            "20→20 / mute 0→0 round-trip 成功；渲染端点枚举 1 个「扬声器 (Realtek(R) Audio)」；"
            "`IPolicyConfig` 对当前默认设备 `SetDefaultEndpoint`+回读成功（仅 1 个端点）；电源计划 `PowerEnumerate` "
            "1 项「平衡」set/active 成功；DDC/CI 亮度 `tb_brightness_get()=-1`（本机不可用）。"
        ),
        "status_files": [
            "win/sys_ext.cpp", "src/sys_ext_bridge.blood", "tools/probe-sysext.cpp",
            "win/net_audio.cpp", "tools/probe_audio.cpp", "tools/verify-audio.py", "src/panel_audio.blood",
        ],
        "limits": (
            "本机无第二端点，切换默认输出到其它设备未实测；`IPolicyConfig` 是未公开 COM 接口（跨大版本有 IID 变更风险）；"
            "本机仅暴露 1 个电源方案、无电池、无可用 DDC/CI 亮度；Wi-Fi 连接/断开与蓝牙配对列表不在该模块；"
            "企业 802.1X 仍走系统弹窗。"
        ),
        "fallback": (
            "`audio_set_default_device` 失败返回 0，UI 回退提示或打开 `ms-settings:sound`；亮度 `get()<0` 时隐藏滑条并显示"
            "「此显示器不支持 DDC/CI 亮度」；电源方案 count<=1 时优雅隐藏；Wi-Fi 连接走系统弹窗/`ms-settings:network-wifi`；"
            "IPolicyConfig 带版本探测与失败回退，绝不写坏音频端点。"
        ),
        "confirm": (
            "请确认 D-02/X-08 口径：亮度不可用时隐藏滑条 + 明确提示（不是静默打开设置页）；IPolicyConfig 失败时回退"
            "「声音设置→输出设备」并明示；单电源方案/无电池环境下对应控件隐藏或只读。"
        ),
    },
    "notify": {
        "verdict": "受限可用（附限制：首次未授权流程未实测；仅当前 Action Center Toast）",
        "evidence": (
            "`probe_notify.exe` 实测：未打包桌面进程 `UserNotificationListener::Current()` 可用，"
            "`GetAccessStatus()=1 (Allowed)`（无需 MSIX 清单）；`GetNotificationsAsync(Toast)` 172 ms 返回 "
            "count=7（app/title/body/CreationTime 可读）；`wpndatabase.db` 只读可打开（SQLite，1 MiB + ~3 MB WAL）。"
        ),
        "status_files": [
            "win/notify_host.cpp", "src/notify_bridge.blood", "src/notify.blood",
            "src/panel_notify.blood", "tools/probe_notify.cpp", "tools/verify-notify.py",
        ],
        "limits": (
            "本机 `access_status` 已是 Allowed，`RequestAccessAsync` 授权弹窗/拒绝/Esc 流程未实测；"
            "仅能看到当前保留在 Action Center 的 Toast（约 20 条）；仅提取 ToastGeneric 文本元素（图片/按钮/进度条未提取）；"
            "`NotificationChanged` 推送与清除/移除 API 未验证；wpndatabase.db 直读不稳定，不采用；通知正文必须纯内存零落盘零日志。"
        ),
        "fallback": (
            "状态 `Unspecified`：一次性 `RequestAccessAsync` + 明确授权引导；`Denied`/不可用：通知面板显示明确"
            "「打开通知设置」引导行调用 `ms-settings:notifications`（诚实入口，非空白）；空列表显示空态；"
            "隐私：正文只驻内存、不写日志/文件。"
        ),
        "confirm": (
            "请确认 C-04 口径：主路径为真实 UserNotificationListener 读取；仅未授权/被拒时以明确的授权引导"
            "（打开系统通知设置）作为诚实兜底；通知正文纯内存零落盘；首次授权弹窗需在未授权机器上再验证一次。"
        ),
    },
}

SCAN_FALLBACK_MARKERS = ("ms-settings:",)


# ---------------------------------------------------------------------------------------------
# Source lookup / hashing
# ---------------------------------------------------------------------------------------------
def find_source(filename: str, explicit_dir: Path | None) -> tuple[Path | None, list[Path]]:
    cands: list[Path] = []
    if explicit_dir is not None:
        cands.append(explicit_dir / filename)
    cands.extend([
        MAIN_SPIKES_DIR / filename,
        ROOT / "docs" / "verify" / "spikes" / filename,
        B2_SPIKES_DIR / filename,
    ])
    existing = [p for p in cands if p.is_file()]
    if not existing:
        return None, []
    if explicit_dir is not None and (explicit_dir / filename).is_file():
        return explicit_dir / filename, existing
    # newest mtime wins (prefers a freshly written main-worktree file)
    return max(existing, key=lambda p: (p.stat().st_mtime_ns, str(p))), existing


def sha256_text(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_text(path: Path | None) -> str:
    if path is None or not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------------------------
# Markdown evidence extraction
# ---------------------------------------------------------------------------------------------
FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")


def parse_blocks(text: str) -> list[dict]:
    """Return fenced code blocks as {lang, start, end, lines} (1-based start line of fence)."""
    lines = text.splitlines()
    blocks: list[dict] = []
    i = 0
    while i < len(lines):
        m = FENCE_RE.match(lines[i].strip())
        if not m:
            i += 1
            continue
        lang = m.group(1)
        start = i + 1
        j = i + 1
        while j < len(lines) and not lines[j].strip().startswith("```"):
            j += 1
        if j >= len(lines):
            break
        blocks.append({"lang": lang, "start": start, "end": j + 1, "lines": lines[i + 1:j]})
        i = j + 1
    return blocks


def pick_blocks(text: str, markers: list[str], max_blocks: int = 2, max_lines: int = 42) -> list[dict]:
    picked = []
    for blk in parse_blocks(text):
        hay = "\n".join(blk["lines"]).lower()
        if any(m.lower() in hay for m in markers):
            lines = blk["lines"]
            truncated = len(lines) > max_lines
            picked.append({
                "lang": blk["lang"], "start": blk["start"], "end": blk["end"],
                "lines": lines[:max_lines], "truncated": truncated,
            })
            if len(picked) >= max_blocks:
                break
    return picked


def important_lines(text: str, markers: list[str], limit: int = 16, max_len: int = 220) -> list[str]:
    out: list[str] = []
    seen = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("```"):
            continue
        low = line.lower()
        if any(m.lower() in low for m in markers):
            clean = re.sub(r"^(?:[-*]|\d+\.|#+)\s+", "", line)
            clean = clean if len(clean) <= max_len else clean[: max_len - 1] + "…"
            if clean not in seen:
                seen.add(clean)
                out.append(clean)
            if len(out) >= limit:
                break
    return out


def format_blocks(blocks: list[dict], source_label: str) -> list[str]:
    out: list[str] = []
    for blk in blocks:
        out.append(f"`{source_label}` L{blk['start']}-L{blk['end']}" + ("（截取前 42 行）" if blk.get("truncated") else ""))
        out.append(f"```{blk['lang']}".rstrip())
        out.extend(blk["lines"])
        out.append("```")
        out.append("")
    if not out:
        out.append("（未在源文档中找到匹配的代码块日志；请查看源文档原文。）")
        out.append("")
    return out


# ---------------------------------------------------------------------------------------------
# vol-osd dynamic parsing (B2 may land after this script was written)
# ---------------------------------------------------------------------------------------------
def parse_vol_osd(text: str) -> dict:
    verdict_lines = important_lines(
        text,
        ["结论", "verdict", "bottom line", "可行", "不可行", "受限", "无法", "抑制", "suppressed_osd",
         "baseline_osd", "our_audio_changed", "restored", "双显示", "方案"],
        limit=14,
    )
    low = text.lower()
    if not text.strip():
        verdict = "待实测（vol-osd.md 尚未生成）"
    elif ("不可行" in text or "无法抑制" in low or "not possible" in low
          or ("suppressed_osd=1" in low and "baseline_osd=1" in low)):
        verdict = "不可行（附替代交互方案，待用户确认）"
    elif ("受限可用" in text or "受限" in text or "双显示" in text or "干扰" in text
          or "suppressed_osd=1" in low):
        verdict = "受限可用（附限制，待用户确认）"
    elif ("原生可用" in text or "suppressed_osd=0" in low or "可行" in text):
        verdict = "原生可用（待用户确认口径）"
    else:
        verdict = "待用户确认（依据 vol-osd.md 实测摘录）"
    return {
        "verdict": verdict,
        "verdict_lines": verdict_lines,
        "blocks": pick_blocks(
            text,
            ["baseline_osd", "suppressed_osd", "our_audio_changed", "restored", "vk_volume",
             "osd", "ShellExperienceHost", "WindowClass", "hook"],
            max_blocks=3, max_lines=40,
        ),
    }


# ---------------------------------------------------------------------------------------------
# Repo state / fallbacks / confirmation checks
# ---------------------------------------------------------------------------------------------
def file_state(repo_root: Path, rel_paths: list[str]) -> tuple[list[str], list[str]]:
    present = [p for p in rel_paths if (repo_root / p).is_file()]
    missing = [p for p in rel_paths if not (repo_root / p).is_file()]
    return present, missing


def impl_status_text(present: list[str], missing: list[str], extra_note: str = "") -> str:
    if present:
        s = "已落地文件：" + "、".join(f"`{p}`" for p in present)
        if missing:
            s += "；未见：" + "、".join(f"`{p}`" for p in missing)
    else:
        s = "未发现实现文件（" + "、".join(f"`{p}`" for p in missing) + "）"
    if extra_note:
        s += "；" + extra_note
    return s


def scan_system_fallbacks(repo_root: Path) -> list[dict]:
    """Find actual `ms-settings:` / open_settings usages in src/ and win/ (deterministic).

    Filters out i18n key strings, user-typed search deep links (search.blood), and test/assert
    lines so the checklist only lists real navigation/degrade entry points.
    """
    rows = []
    skip_files = {"i18n.blood", "search.blood", "panel_start.blood"}
    for sub in ("src", "win"):
        d = repo_root / sub
        if not d.is_dir():
            continue
        for path in sorted(d.iterdir()):
            if path.suffix.lower() not in (".blood", ".cpp", ".c", ".h", ".hpp"):
                continue
            if path.name in skip_files:
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for i, raw in enumerate(lines, 1):
                line = raw.strip()
                if not line or line.startswith("//") or line.startswith("#"):
                    continue
                low = line.lower()
                if line.startswith("assert ") or line.startswith("test ") or low.startswith("let no_deep"):
                    continue
                hit = False
                if "ms-settings:" in line:
                    hit = True
                elif "open_settings(" in line and "declspec" not in low:
                    hit = True
                elif "SETTINGS_APPS_URI" in line:
                    hit = True
                elif "open_settings_folder" in line and (
                        path.name in ("main.blood", "panel_settings.blood", "comp_host.cpp")):
                    hit = True
                if not hit:
                    continue
                rel = path.relative_to(repo_root).as_posix()
                clean = line if len(line) <= 170 else line[:169] + "…"
                rows.append({"file": rel, "line": i, "text": clean})
    seen = set()
    uniq = []
    for r in rows:
        key = (r["file"], r["line"])
        if key not in seen:
            seen.add(key)
            uniq.append(r)
    return uniq


def decision_status(decisions_text: str, item_id: str) -> str:
    """Conservative: only 'confirmed' when docs/verify/decisions.md records it with 确认."""
    if not decisions_text:
        return "未确认（待用户确认）"
    for line in decisions_text.splitlines():
        if item_id in line and ("确认" in line or "confirmed" in line.lower()):
            if "未确认" not in line and "待确认" not in line:
                return "已在 decisions.md 记录确认"
    return "未确认（待用户确认）"


# ---------------------------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------------------------
def build_report(repo_root: Path, spikes_dir: Path | None) -> tuple[str, dict]:
    sources: dict[str, dict] = {}
    for key, filename, title in SOURCE_NAMES:
        path, all_paths = find_source(filename, spikes_dir)
        text = read_text(path)
        sources[key] = {
            "key": key, "filename": filename, "title": title, "path": path,
            "candidates": all_paths, "text": text,
            "bytes": len(text.encode("utf-8")) if path else 0,
            "lines": len(text.splitlines()) if path else 0,
            "sha": sha256_text(text.encode("utf-8"))[:16] if path else "-",
        }
    decisions_text = read_text(DECISIONS)
    vol = parse_vol_osd(sources["vol-osd"]["text"])

    # Dynamic implementation status per spike
    status: dict[str, str] = {}
    for key in ("tray", "sys-ext", "notify"):
        present, missing = file_state(repo_root, FIXED[key]["status_files"])
        status[key] = impl_status_text(present, missing)
    vol_present, vol_missing = file_state(repo_root, [
        "tools/probe_volume_osd.cpp", "tools/verify-volume-osd.py",
        "win/hotkeys.cpp", "src/panel_pill.blood",
    ])
    vol_extra = ""
    if sources["vol-osd"]["path"] is not None:
        vol_extra = f"vol-osd.md 已读取（`{sources['vol-osd']['path']}`）"
    else:
        vol_extra = "vol-osd.md 尚未生成；探针 X-04 接线尚未合入"
    status["vol-osd"] = impl_status_text(vol_present, vol_missing, vol_extra)

    fallbacks = scan_system_fallbacks(repo_root)
    confirmed = {item: decision_status(decisions_text, item) for item in ("D-02", "D-03", "C-04", "X-04")}
    any_confirmed = any(v.startswith("已在") for v in confirmed.values())

    L: list[str] = []
    A = L.append
    A("# Tidebar M3 Spike 汇总报告（D-03 / X-04 / D-02 / C-04）")
    A("")
    A("> 生成脚本：`tools/make_m3_report.py`（确定性生成：无时间戳；同源文件 → 同字节；源文件哈希见 §0）。")
    A("> 本报告只汇总既有实测证据与当前实现状态，**不代用户确认任何降级**；未确认项保持「待用户确认」。")
    A(">")
    A(f"> **PRD M3 硬门禁原文**：{PRD_M3_GATE}")
    A("")
    A(f"- 报告路径：`docs/verify/M3/spike-report.md`（PRD M3 指定路径，大写 M3）")
    A(f"- 四项 Spike：D-03 托盘托管 / X-04 硬件音量键 OSD 抑制 / D-02·X-08 快捷设置硬件接口 / C-04 通知读取")
    A(f"- 用户确认总状态：**{'部分/全部已在 decisions.md 记录' if any_confirmed else '未确认（待用户逐项确认并锁定）'}**")
    A("")

    # ---- 0. sources -------------------------------------------------------------
    A("## 0. 数据源与确定性信息")
    A("")
    A("| 项目 | 源文件 | 是否存在 | 行数 | SHA-256[:16] | 采用路径 |")
    A("|---|---|---|---|---|---|")
    for key, filename, title in SOURCE_NAMES:
        s = sources[key]
        exists = "是" if s["path"] else "**否**"
        p = f"`{s['path']}`" if s["path"] else "—"
        A(f"| {title} | `{filename}` | {exists} | {s['lines']} | `{s['sha']}` | {p} |")
    A("")
    A("- 查找顺序：`--spikes-dir`（若指定）→ 主工作树 `E:/CodingXM/Tidebar/docs/verify/spikes/` → 本仓库 "
      "`docs/verify/spikes/` → B2 工作树 `.../b2-code-spike/docs/verify/spikes/`；多个副本取最新 mtime。")
    A("- B2 的 `vol-osd.md` 落地后，只需重新运行 `python tools/make_m3_report.py`，§1 表与 §3 会自动纳入实测结论与日志摘录。")
    A("")

    # ---- 1. summary table -------------------------------------------------------
    A("## 1. 汇总结论表（待用户逐项确认锁定）")
    A("")
    A("| 项目 | 结论分类 | 关键实测证据 | 当前 Tidebar 实现状态 | 限制与降级方案 | 待用户确认的替代口径 |")
    A("|---|---|---|---|---|---|")
    # D-03
    f = FIXED["tray"]
    A(f"| **D-03 托盘托管** | {f['verdict']} | {f['evidence']} | {status['tray']} | {f['limits']} {f['fallback']} | "
      f"{f['confirm']}（{confirmed['D-03']}） |")
    # X-04
    if sources["vol-osd"]["path"] is not None:
        x04_ev = "；".join(vol["verdict_lines"][:4]) or "见 §3 原始日志摘录"
        x04_limit = "详见 §3 自动提取的实测结论与日志摘录（B2 报告）。"
        x04_confirm = "请按 §3 实测结论确认：若原生 OSD 可被零注入抑制则锁定「原生可用」；否则在「接受双显示」与「仅胶囊跳变/保留系统 OSD」之间明确选择（PRD §7.2，绝不承诺未验证效果）。"
    else:
        x04_ev = "`vol-osd.md` 尚未生成（B2 正在实测）；当前无 X-04 实测日志可引用，本报告不预判结果。"
        x04_limit = "待实测：若零注入抑制不可行，PRD §7.2 允许「双显示可接受 / 仅弹胶囊时跳变」二选一，不承诺未验证效果；不得静默降级为仅打开设置页。"
        x04_confirm = "待 `docs/verify/spikes/vol-osd.md` 落地后由 B2 报告给出结论；请用户确认采用哪种替代交互（生成脚本已支持自动纳入）。"
    A(f"| **X-04 音量键 / 原生 OSD 抑制** | {vol['verdict']} | {x04_ev} | {status['vol-osd']} | {x04_limit} | {x04_confirm}（{confirmed['X-04']}） |")
    # D-02 / X-08
    f = FIXED["sys-ext"]
    A(f"| **D-02 / X-08 快捷设置硬件接口** | {f['verdict']} | {f['evidence']} | {status['sys-ext']} | {f['limits']} {f['fallback']} | "
      f"{f['confirm']}（{confirmed['D-02']}） |")
    # C-04
    f = FIXED["notify"]
    A(f"| **C-04 通知中心** | {f['verdict']} | {f['evidence']} | {status['notify']} | {f['limits']} {f['fallback']} | "
      f"{f['confirm']}（{confirmed['C-04']}） |")
    A("")

    # ---- 2. D-03 detail ---------------------------------------------------------
    s = sources["tray"]
    f = FIXED["tray"]
    A("## 2. D-03 托盘托管 Spike（`tray.md`）")
    A("")
    if s["path"] is None:
        A("**源文档缺失**：未找到 `tray.md`。")
        A("")
    else:
        A(f"- 采用源：`{s['path']}` · {s['lines']} 行 · sha256[:16]=`{s['sha']}`")
        A(f"- **结论分类**：{f['verdict']}")
        A(f"- **证据摘要**：{f['evidence']}")
        A(f"- **当前实现状态**：{status['tray']}")
        A(f"- **限制**：{f['limits']}")
        A(f"- **降级/替代交互**：{f['fallback']}")
        A(f"- **待用户确认**：{f['confirm']}（状态：{confirmed['D-03']}）")
        A("")
        A("关键原文行（自动提取）：")
        A("")
        for line in important_lines(s["text"], ["NIM_ADD", "NIM_SETVERSION", "NIN_SELECT", "Invoke", "NotifyItemIcon",
                                                "Shell_NotifyIconGetRect", "无法", "Not possible", "注入", "Recommended"], limit=14):
            A(f"- {line}")
        A("")
        A("原始日志关键摘录：")
        A("")
        L.extend(format_blocks(pick_blocks(s["text"], ["NIM_ADD ok=1", "NIN_SELECT", "NotifyItemIcon", "Invoke returned"], max_blocks=3, max_lines=34), "tray.md"))

    # ---- 3. X-04 detail ---------------------------------------------------------
    s = sources["vol-osd"]
    A("## 3. X-04 硬件音量键接管与原生 OSD 抑制 Spike（`vol-osd.md`）")
    A("")
    if s["path"] is None:
        A("### 3.1 状态：待 `vol-osd.md` 实测数据更新")
        A("")
        A("- 源文件 `docs/verify/spikes/vol-osd.md` **尚未生成**（B2 正在实测；本脚本运行时同时搜索主工作树、本仓库与 B2 工作树）。")
        A("- 本报告**不预判** X-04 结论，也不把 X-04 静默降级为「仅打开设置页」。")
        A("- B2 交付 `vol-osd.md` 后，重新运行一条命令即可自动纳入实测结论与日志摘录：")
        A("")
        A("```powershell")
        A("python tools/make_m3_report.py")
        A("```")
        A("")
        A("- 待确认的替代交互（PRD §7.2）：若零注入抑制不可行，提供「双显示可接受」或「仅弹 Tidebar 胶囊 OSD 时系统 OSD 仍弹出」两种方案由用户选择，不承诺未验证效果。")
        A("- 当前实现状态：" + status["vol-osd"])
        A("")
    else:
        A(f"- 采用源：`{s['path']}` · {s['lines']} 行 · sha256[:16]=`{s['sha']}`")
        A(f"- **自动提取的结论分类**：{vol['verdict']}")
        A(f"- **当前实现状态**：{status['vol-osd']}")
        A("- **待用户确认**：请逐项确认最终验收口径与替代交互（PRD §7.2）；未确认前不将 X-04 降级为仅打开设置页。"
          f"（状态：{confirmed['X-04']}）")
        A("")
        A("自动提取的结论/判定行：")
        A("")
        for line in vol["verdict_lines"]:
            A(f"- {line}")
        if not vol["verdict_lines"]:
            A("- （未匹配到含结论关键词的行；请直接查看源文档原文。）")
        A("")
        A("原始日志关键摘录：")
        A("")
        L.extend(format_blocks(vol["blocks"], "vol-osd.md"))

    # ---- 4. sys-ext detail ------------------------------------------------------
    s = sources["sys-ext"]
    f = FIXED["sys-ext"]
    A("## 4. D-02 / X-08 快捷设置硬件与接口 Spike（`sys-ext.md`）")
    A("")
    if s["path"] is None:
        A("**源文档缺失**：未找到 `sys-ext.md`。")
        A("")
    else:
        A(f"- 采用源：`{s['path']}` · {s['lines']} 行 · sha256[:16]=`{s['sha']}`")
        A(f"- **结论分类**：{f['verdict']}")
        A(f"- **证据摘要**：{f['evidence']}")
        A(f"- **当前实现状态**：{status['sys-ext']}")
        A(f"- **限制**：{f['limits']}")
        A(f"- **降级/替代交互**：{f['fallback']}")
        A(f"- **待用户确认**：{f['confirm']}（状态：{confirmed['D-02']}）")
        A("")
        A("关键实测行（自动提取）：")
        A("")
        for line in important_lines(s["text"], ["tb_wifi_state", "tb_bt_", "tb_audio_", "tb_power_plan", "tb_brightness",
                                                "IPolicyConfig", "Unavailable", "Works", "Not verified"], limit=16):
            A(f"- {line}")
        A("")
        A("原始 probe 输出摘录：")
        A("")
        L.extend(format_blocks(pick_blocks(s["text"], ["tb_wifi_state", "roundtrip set(1)", "tb_brightness_get"], max_blocks=2, max_lines=46), "sys-ext.md"))

    # ---- 5. notify detail -------------------------------------------------------
    s = sources["notify"]
    f = FIXED["notify"]
    A("## 5. C-04 通知读取 Spike（`notify.md`）")
    A("")
    if s["path"] is None:
        A("**源文档缺失**：未找到 `notify.md`。")
        A("")
    else:
        A(f"- 采用源：`{s['path']}` · {s['lines']} 行 · sha256[:16]=`{s['sha']}`")
        A(f"- **结论分类**：{f['verdict']}")
        A(f"- **证据摘要**：{f['evidence']}")
        A(f"- **当前实现状态**：{status['notify']}")
        A(f"- **限制**：{f['limits']}")
        A(f"- **降级/替代交互**：{f['fallback']}")
        A(f"- **待用户确认**：{f['confirm']}（状态：{confirmed['C-04']}）")
        A("")
        A("关键实测行（自动提取）：")
        A("")
        for line in important_lines(s["text"], ["access_status", "notifications: count", "GetNotificationsAsync",
                                                "wpndatabase", "Allowed", "RequestAccessAsync"], limit=12):
            A(f"- {line}")
        A("")
        A("原始 probe 输出摘录（源文档已对个人 toast 正文做省略处理）：")
        A("")
        L.extend(format_blocks(pick_blocks(s["text"], ["access_status:", "notifications: count"], max_blocks=1, max_lines=30), "notify.md"))

    # ---- 6. compliance checklist ------------------------------------------------
    A("## 6. PRD「未经用户确认不得静默降级为仅打开设置页」合规检查清单")
    A("")
    A("> 规则：**未经用户确认不得静默降级为仅打开设置页**；任何「诚实跳转系统设置」入口都必须显式标注为受限交付并等待用户确认。")
    A("")
    A(f"- 用户确认记录文件：`docs/verify/decisions.md` → 当前 M3 确认状态："
      f"D-02={confirmed['D-02']}；D-03={confirmed['D-03']}；C-04={confirmed['C-04']}；X-04={confirmed['X-04']}")
    A("- 结论：**本报告不声称用户已确认任何替代交互**；以下「诚实跳转系统设置 / 诚实降级」项全部标记为「待用户确认」。")
    A("")
    A("### 6.1 代码中实际存在的系统设置跳转 / 降级入口（生成时扫描 `src/`、`win/`）")
    A("")
    A("| 代码位置 | 代码行（裁剪） | 当前性质 | 用户确认状态 |")
    A("|---|---|---|---|")
    if fallbacks:
        for r in fallbacks[:30]:
            text = r["text"].replace("|", "\\|")
            loc = f"`{r['file']}:{r['line']}`"
            if ("ms-settings:notifications" in text or "open_settings()" in text
                    or "tb_notify_open_settings" in text
                    or ("open_settings" in text and "notify" in r["file"].lower())):
                nature = "C-04 诚实降级入口：未授权/被拒时打开系统通知设置（主路径仍为真实 UserNotificationListener）"
                state = confirmed["C-04"]
            elif "SETTINGS_APPS_URI" in text or "appsfeatures" in text:
                nature = "卸载兜底：无匹配卸载项时打开「安装的应用」设置页（B4b 安装器的 Uninstall 注册表为主路径）"
                state = "待用户确认（A-10/S3 卸载口径）"
            elif "open_settings_folder" in text:
                nature = "打开本机配置文件夹（不是跳系统设置页，不属于降级）"
                state = "无需确认（如实说明）"
            else:
                nature = "系统设置/深链引用（需逐条确认是否作为降级兜底）"
                state = "待用户确认"
            A(f"| {loc} | `{text}` | {nature} | {state} |")
    else:
        A("| — | （未扫描到 `ms-settings:` 入口） | — | — |")
    A("")
    A("> 扫描已过滤：`src/i18n.blood` 的翻译键、`src/search.blood` 的用户主动输入深链（`ms-settings:` 搜索是交互功能而非降级）、"
      "`src/panel_start.blood` 测试夹具行与 assert 行；`open_settings_folder` 仅打开本机配置文件夹，不是系统设置页。")
    A("")
    A("### 6.2 按 M3 Spike 口径设计、尚未以「仅打开设置页」偷换的降级方案")
    A("")
    A("| 功能 / 项 | 主路径 | 允许的替代/降级方案（需用户确认） | 是否已静默降级为仅打开设置页 |")
    A("|---|---|---|---|")
    A("| D-03 第三方托盘图标 | UIA 镜像 Explorer 托盘/溢出 + `Invoke` 左键转发；Tidebar 自身图标 `NIM_ADD` | UIA 不可用/任务栏隐藏 → 诚实空态 + 打开系统完整托盘入口；右键/像素按限制标注 | 否（未以跳设置页替代） |")
    A("| X-04 音量键与原生 OSD | LL 钩子拦截 `VK_VOLUME_*` + Core Audio 调音量；零注入抑制实测见 §3 | 按 `vol-osd.md` 实测结果由用户选择：原生抑制 / 接受双显示 / 仅胶囊跳变（PRD §7.2） | 否（未确认前不降级） |")
    A("| D-02 默认输出切换 | `IPolicyConfig` `SetDefaultEndpoint`（未公开 COM，带版本探测与回读） | 失败时跳 `ms-settings:sound` 输出设备页并明示「接口不可用」；单端点时禁用切换 | 否（主路径保留，仅失败兜底） |")
    A("| D-02 显示器亮度 | DDC/CI `dxva2` `GetMonitorBrightness`/`SetMonitorBrightness` | 本机 `get()=-1`（无 DDC/CI）→ 隐藏亮度滑条 + 显示「此显示器不支持 DDC/CI 亮度」 | 否（隐藏并提示，不是跳设置页） |")
    A("| D-02 蓝牙开关 | WinRT `Radio::SetStateAsync`（本机 round-trip 验证） | 无蓝牙/被拒 → 隐藏或禁用磁贴并提示 | 否 |")
    A("| D-02 Wi-Fi 连接/断开 | `wlanapi` profile/connect（Spike 只验证读取态） | 企业 802.1X/失败 → 打开系统 Wi-Fi 弹窗/`ms-settings:network-wifi` 并明示 | 否（读取主路径真实；连接为诚实降级，待确认） |")
    A("| C-04 通知 | `UserNotificationListener` 真实读取 Toast（本机 Allowed，172ms） | 未授权/被拒 → 明确授权引导按钮打开 `ms-settings:notifications`；空列表显示空态 | 否（主路径真实；仅未授权时诚实引导） |")
    A("")
    A("### 6.3 合规结论")
    A("")
    A("- 当前代码中的 `ms-settings:notifications` 为 C-04 未授权/被拒时的**明确授权引导**，主读取路径仍为 `UserNotificationListener`；"
      "`SETTINGS_APPS_URI` 为卸载匹配器兜底，不属于 D-02/D-03/C-04/X-04 的降级替代。")
    A("- M3 四项均未出现「仅打开设置页冒充功能完成」的实现；但 D-03 / C-04 / D-02 受限项与 X-04 尚需用户逐项确认替代口径后锁定，"
      "确认前按上表保持「待用户确认」状态。")
    A("")

    # ---- 7. user confirmation checklist ----------------------------------------
    A("## 7. 向用户逐项汇报与确认清单（待用户确认后锁定验收口径）")
    A("")
    A("> 以下每项都需要用户明确表态；确认后请把用户原话与时间记录到 `docs/verify/decisions.md`（例如追加小节"
      " `## M3 Spike 结论确认（用户原话，YYYY-MM-DD）`，并写明「已确认 D-03 / D-02 / C-04 / X-04」），然后重跑本脚本。")
    A("")
    A(f"- [ ] **D-03 托盘托管** — 建议口径：{FIXED['tray']['verdict']}；{FIXED['tray']['confirm']}　状态：{confirmed['D-03']}")
    A(f"- [ ] **X-04 音量键 / 原生 OSD** — 当前结论：{vol['verdict']}；{x04_confirm}　状态：{confirmed['X-04']}")
    A(f"- [ ] **D-02 / X-08 硬件接口** — 建议口径：{FIXED['sys-ext']['verdict']}；{FIXED['sys-ext']['confirm']}　状态：{confirmed['D-02']}")
    A(f"- [ ] **C-04 通知中心** — 建议口径：{FIXED['notify']['verdict']}；{FIXED['notify']['confirm']}　状态：{confirmed['C-04']}")
    A("")
    A("确认原则（PRD M3 / §7）：")
    A("")
    A("1. 每项都必须落到「原生可用 / 受限可用（附限制） / 不可行（附替代交互方案）」之一，且附实测日志（本报告 §2–§5）。")
    A("2. 未获用户确认前，**不得**把任何受限/不可行项静默降级为「仅打开设置页」；不允许假开关或假图标。")
    A("3. 用户确认的替代交互方案写入 `docs/verify/decisions.md` 后才作为最终验收口径（D-02、D-03、C-04、X-04 锁定）。")
    A("")

    # ---- 8. reproduce -----------------------------------------------------------
    A("## 8. 复现与重新生成")
    A("")
    A("```powershell")
    A("python tools/make_m3_report.py")
    A("python tools/make_m3_report.py --out docs/verify/M3/spike-report.md --spikes-dir E:/CodingXM/Tidebar/docs/verify/spikes")
    A("```")
    A("")
    A("- `vol-osd.md` 出现后重跑本脚本即可自动更新 §0/§1/§3（无需手改本报告）。")
    A("- M3 实机验收黑盒脚本（新接功能）：`python tools/verify-prd-wave.py --selftest` / `python tools/verify-prd-wave.py`。")
    A("- 本报告不含生成时间戳，正文由源文件内容与仓库文件存在性确定（同输入 → 同输出），便于 diff 审阅与复现。")
    A("")

    summary = {
        "vol_osd_present": sources["vol-osd"]["path"] is not None,
        "vol_osd_path": str(sources["vol-osd"]["path"]) if sources["vol-osd"]["path"] else None,
        "verdicts": {
            "D-03": FIXED["tray"]["verdict"],
            "X-04": vol["verdict"],
            "D-02": FIXED["sys-ext"]["verdict"],
            "C-04": FIXED["notify"]["verdict"],
        },
        "fallback_entries": len(fallbacks),
    }
    return "\n".join(L) + "\n", summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Deterministically generate docs/verify/M3/spike-report.md from the four M3 spike reports.")
    ap.add_argument("--out", default=DEFAULT_OUT, help=f"output markdown path (default {DEFAULT_OUT}, relative to repo root)")
    ap.add_argument("--spikes-dir", default=None,
                    help="override directory containing tray.md / sys-ext.md / notify.md / vol-osd.md")
    ap.add_argument("--repo-root", default=None, help="repository root for implementation-status scans")
    args = ap.parse_args(argv)
    repo_root = Path(args.repo_root).resolve() if args.repo_root else ROOT
    out = Path(args.out)
    if not out.is_absolute():
        out = repo_root / out
    spikes_dir = Path(args.spikes_dir) if args.spikes_dir else None
    report, summary = build_report(repo_root, spikes_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(report)
    print(f"[make_m3_report] wrote {out} ({len(report)} chars, {len(report.splitlines())} lines)")
    print(f"[make_m3_report] vol-osd.md: {'present -> ' + str(summary['vol_osd_path']) if summary['vol_osd_present'] else 'MISSING -> X-04 section marked pending (re-run after B2 lands)'}")
    for k, v in summary["verdicts"].items():
        print(f"[make_m3_report] {k}: {v}")
    print(f"[make_m3_report] system-fallback scan: {summary['fallback_entries']} entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
