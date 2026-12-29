#!/usr/bin/env python3
"""PRD Pass 2A black-box verification (real dist/tidebar.exe).

Covers the Pass 2A wiring:
  1. Home todo/note persistence across a full Tidebar restart (C-06): a pre-written
     home.json (2 todos + 2 notes, Chinese + English) renders on Home, survives a full
     close/relaunch, and a click on a todo row persists done=true back to home.json.
  2. Notes Markdown mirror (C-06): the 2 pre-written notes produce two non-empty
     <stem>_<id>.md files under %LOCALAPPDATA%\\Tidebar\\notes\\ with the note bodies.
  3. Local + external .ics calendar feeding Home (C-07): pre-written Tidebar-local.ics +
     calendar.ics appear on Home's 日程 tab; removing them clears the list within one 2 s
     poll, restoring them brings it back. calendar.ics (external) is never modified.
  4. Quick add via the native text dialog (TIDEBAR_TIN_AUTO hook): a todo lands in
     home.json, an event lands in %APPDATA%\\Tidebar\\Tidebar-local.ics as a VEVENT
     (valid <=75-byte folded lines, SUMMARY + tomorrow 15:00 DTSTART), and a note lands
     in home.json + notes\\.md. A real dialog (no auto hook) shows and Esc cancels safely
     with no files changed.
  5. Calendar month panel (panel_id 13 / cmd 311): opens from 面板与工具 at 420x480
     (window 500x608), paints content, ‹ ›/今天 clicks + PageUp/PageDown keys change the
     view while keeping the size, F2 adds an event on the selected day, Esc closes to bar.
  6. Home card switch menu (S6e / cmd 326..333): top-level "Home 卡片显示开关" submenu
     lists 8 cards with cmd ids 326..333 and MF_CHECKED mirroring the mask (weather off,
     others on); toggling 待办事项 persists to home_cards.json and hides the tabs+list
     region on Home (no click hit there); re-enabling restores it.

The whole test runs in a throw-away sandbox: child processes get APPDATA / LOCALAPPDATA
redirected to temp dirs, so the user's real %APPDATA%\\Tidebar, %LOCALAPPDATA%\\Tidebar and
clipboard are never written. (A manifest snapshot of the real dirs is compared at the end.)
Screenshots land in docs/verify/m2/p2a-*.png. Exit code 0 iff every check passes.
"""
import ctypes
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
OUT_DIR = os.path.join(ROOT, "docs", "verify", "m2")

_spec = importlib.util.spec_from_file_location("verify_panels_mod", os.path.join(ROOT, "tools", "verify-panels.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
X = P.X
V = P.V
u = P.u

from PIL import Image, ImageGrab  # noqa: E402

u.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
u.GetMenuItemID.restype = ctypes.c_uint

PAD_X, PAD_Y, PILL_H, PREV_GAP = 40.0, 30.0, 56.0, 12.0
BAR0 = 376.0
WIN0_W, WIN0_H = 456.0, 116.0
HOME_PW, HOME_PH = 600.0, 560.0
HOME_WIN_W, HOME_WIN_H = 680.0, 688.0
CAL_PW, CAL_PH = 420.0, 480.0
CAL_WIN_W, CAL_WIN_H = 500.0, 608.0

HOME_CARD_ITEMS = ["日历月视图", "日程列表", "待办事项", "媒体大卡片", "番茄钟与专注", "快捷笔记", "天气", "系统状态"]
HOME_CARD_IDS = [326, 327, 328, 329, 330, 331, 332, 333]
DEFAULT_CARD_STATES = {
    "日历月视图": True, "日程列表": True, "待办事项": True, "媒体大卡片": True,
    "番茄钟与专注": True, "快捷笔记": True, "天气": False, "系统状态": True,
}

TODAY = date.today()
TOMORROW = TODAY + timedelta(days=1)
EPOCH = date(1970, 1, 1)
TODAY_DAY = (TODAY - EPOCH).days

TODO_ZH = "买牛奶测试123"
TODO_EN = "Ship release notes"
NOTE_1 = "记住带伞\n第二行"
NOTE_2 = "Second note body"
MEAL_TITLE = "午餐测试1230"
EXT_TITLE = "外部订阅测试"
QUICK_EVENT_TITLE = "看牙医"
QUICK_EVENT_TEXT = "明天下午3点 看牙医"
QUICK_NOTE_TEXT = "自动便签8472"
AUTO_TODO_TEXT = "测试待办8471"
CAL_ADD_TEXT = "15:00 月历测试"

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" :: " + str(detail) if detail != "" else ""), flush=True)


# ---- sandbox / real-config safety ----

ORIG_APPDATA = os.environ.get("APPDATA", "")
ORIG_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
REAL_CFG = os.path.join(ORIG_APPDATA, "Tidebar") if ORIG_APPDATA else ""
REAL_LOCAL = os.path.join(ORIG_LOCALAPPDATA, "Tidebar") if ORIG_LOCALAPPDATA else ""


def dir_manifest(d):
    out = {}
    if not d or not os.path.isdir(d):
        return out
    for root, _dirs, files in os.walk(d):
        for fn in files:
            fp = os.path.join(root, fn)
            try:
                st = os.stat(fp)
                out[os.path.relpath(fp, d)] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
    return out


REAL_MANIFEST_BEFORE = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL))

SANDBOX = tempfile.mkdtemp(prefix="tidebar-p2a-")
ROAM = os.path.join(SANDBOX, "Roaming")
LOCAL = os.path.join(SANDBOX, "Local")
CFG = os.path.join(ROAM, "Tidebar")
NOTES_DIR = os.path.join(LOCAL, "Tidebar", "notes")
os.makedirs(CFG, exist_ok=True)
os.makedirs(os.path.join(LOCAL, "Tidebar"), exist_ok=True)
os.environ["APPDATA"] = ROAM
os.environ["LOCALAPPDATA"] = LOCAL

HOME_JSON = os.path.join(CFG, "home.json")
EVENTS_JSON = os.path.join(CFG, "events.json")
LOCAL_ICS = os.path.join(CFG, "Tidebar-local.ics")
EXT_ICS = os.path.join(CFG, "calendar.ics")
CARDS_JSON = os.path.join(CFG, "home_cards.json")


# ---- geometry / capture helpers ----

def win_dip(hwnd):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    return (rc.right - rc.left) / s, (rc.bottom - rc.top) / s, rc, s


def wait_dip(hwnd, ew, eh, tol=3.0, timeout=2.6):
    t0 = time.time()
    while time.time() - t0 < timeout:
        w, h, _rc, _s = win_dip(hwnd)
        if abs(w - ew) <= tol and abs(h - eh) <= tol:
            return True, (round(w, 1), round(h, 1))
        X.pump()
        time.sleep(0.08)
    w, h, _rc, _s = win_dip(hwnd)
    return False, (round(w, 1), round(h, 1))


def panel_origin(pw):
    win_w = max(BAR0, pw) + PAD_X * 2.0
    ox = (win_w - BAR0) * 0.5
    px = min(max(ox + BAR0 * 0.5 - pw * 0.5, PAD_X), win_w - PAD_X - pw)
    return px, PAD_Y


def snap(hwnd, pad=24):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    im = ImageGrab.grab(bbox=(rc.left - pad, rc.top - pad, rc.right + pad, rc.bottom + pad),
                        all_screens=True).convert("RGB")
    return im, s, pad


def crop_region(im, s, pad, region):
    x, y, w, h = region
    return im.crop((int(round(pad + x * s)), int(round(pad + y * s)),
                    int(round(pad + (x + w) * s)), int(round(pad + (y + h) * s))))


def bright(img, thr=150):
    raw = img.tobytes()
    return sum(1 for i in range(0, len(raw) - 2, 3) if min(raw[i], raw[i + 1], raw[i + 2]) > thr)


def diff_px(a, b, thr=18):
    da, db = a.tobytes(), b.tobytes()
    if len(da) != len(db):
        return 10 ** 9
    return sum(1 for x, y in zip(da, db) if abs(x - y) > thr)


def click_at(hwnd, win_x, win_y, settle=0.45):
    rc = X.wrect(hwnd)
    s = X.scale_of(hwnd)
    px = rc.left + win_x * s
    py = rc.top + win_y * s
    X.mmove(int(round(px)), int(round(py)))
    time.sleep(0.2)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(settle)


def click_panel(hwnd, pw, lx, ly, settle=0.45):
    px, py = panel_origin(pw)
    click_at(hwnd, px + lx, py + ly, settle=settle)


def close_panel_to_bar(hwnd, panel_h):
    P.g_hwnd = hwnd
    P.close_panel(panel_h)
    return wait_dip(hwnd, WIN0_W, WIN0_H, timeout=3.0)


# ---- Tidebar process helpers ----

def start_tb(extra_env=None):
    env = dict(os.environ)
    env["TIDEBAR_NO_IMPORT"] = "1"
    env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
    for k in ("TIDEBAR_TIN_AUTO", "TIDEBAR_TIN_AUTO_EMPTY", "TIDEBAR_TIN_AUTO_CANCEL"):
        env.pop(k, None)
    if extra_env:
        env.update(extra_env)
    tb = subprocess.Popen([EXE, "--reset"], cwd=ROOT, env=env)
    hwnd = 0
    for _ in range(160):
        hwnd = V.u32.FindWindowW("TidebarGlassWnd", "Tidebar")
        if hwnd and V.u32.IsWindow(hwnd):
            break
        time.sleep(0.05)
    if not hwnd or not V.u32.IsWindow(hwnd):
        raise RuntimeError("Tidebar window not found")
    time.sleep(0.9)
    P.g_hwnd = hwnd
    return tb, hwnd


def stop_tb(tb, hwnd):
    if tb is None:
        return 0
    if tb.poll() is None and hwnd and V.u32.IsWindow(hwnd):
        V.u32.PostMessageW(hwnd, 0x0010, 0, 0)
    try:
        rc = tb.wait(timeout=6.0)
    except Exception:
        tb.kill()
        try:
            rc = tb.wait(timeout=3.0)
        except Exception:
            rc = -999
    if hwnd:
        t0 = time.time()
        while time.time() - t0 < 3.0 and V.u32.IsWindow(hwnd):
            time.sleep(0.05)
    return rc


# ---- file fixture helpers ----

def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(text.encode("utf-8"))


def read_text(path):
    with open(path, "rb") as fh:
        return fh.read().decode("utf-8", errors="replace")


def read_board():
    with open(HOME_JSON, "r", encoding="utf-8") as fh:
        return json.load(fh)


def board_fixture():
    return {
        "next_todo_id": 10,
        "next_note_id": 11,
        "todos": [
            {"id": 1, "text": TODO_ZH, "done": False, "priority": 1, "due_day": 0, "created_day": 20700},
            {"id": 2, "text": TODO_EN, "done": False, "priority": 1, "due_day": 0, "created_day": 20700},
        ],
        "notes": [
            {"id": 3, "text": NOTE_1, "color": 0, "pinned": False, "updated_min": 29700000},
            {"id": 4, "text": NOTE_2, "color": 1, "pinned": True, "updated_min": 29700001},
        ],
    }


def ics_event(uid, day, start_min, dur_min, title):
    d0 = EPOCH + timedelta(days=day)
    total = start_min + dur_min
    d1 = EPOCH + timedelta(days=day + total // 1440)
    sm = start_min % 1440
    em = total % 1440
    return "\r\n".join([
        "BEGIN:VEVENT",
        "UID:%s@tidebar.test" % uid,
        "DTSTAMP:20261229T000000Z",
        "DTSTART:%sT%02d%02d00" % (d0.strftime("%Y%m%d"), sm // 60, sm % 60),
        "DTEND:%sT%02d%02d00" % (d1.strftime("%Y%m%d"), em // 60, em % 60),
        "SUMMARY:%s" % title,
        "END:VEVENT",
    ]) + "\r\n"


def ics_doc(events):
    body = "".join(ics_event(*e) for e in events)
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Tidebar//Local//CN\r\n"
            "CALSCALE:GREGORIAN\r\n" + body + "END:VCALENDAR\r\n")


def ics_lines(text):
    return [ln for ln in text.split("\r\n") if ln != ""]


def vevent_count(text):
    return len(re.findall(r"(?im)^BEGIN:VEVENT\s*$", text))


def ics_local_events_before():
    return read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""


EXT_ICS_TEXT = ics_doc([("ext-meal", TODAY_DAY, 9 * 60, 60, EXT_TITLE)])
LOCAL_ICS_TEXT = ics_doc([("local-meal", TODAY_DAY, 12 * 60 + 30, 30, MEAL_TITLE)])


# ---- menu helpers ----

def submenu_snapshot(parent, click_child=None):
    """Open the dock menu, hover `parent`, read the submenu labels/states/cmd ids, and
    optionally click `click_child`. Returns (ok, labels, states, ids)."""
    ms, labels = P.dock_menu()
    if not ms or not any(parent in l for l in labels):
        P.X.close_menu()
        return False, [], {}, []
    sm, labs = P.hover_sub(ms, parent)
    if sm is None:
        P.X.close_menu()
        return False, [], {}, []
    hm = P.hmenu_of(sm[0])
    states = {}
    ids = []
    for i, lab in enumerate(labs):
        states[lab] = bool(u.GetMenuState(hm, i, 0x400) & 0x8)
        ids.append(int(u.GetMenuItemID(hm, i)))
    if click_child is not None:
        pos = None
        for i, lab in enumerate(labs):
            if lab == click_child:
                pos = i
                break
        if pos is None:
            P.X.close_menu()
            time.sleep(0.25)
            return False, labs, states, ids
        ir = wintypes.RECT()
        u.GetMenuItemRect(sm[0], hm, pos, ctypes.byref(ir))
        px, py = (ir.left + ir.right) // 2, (ir.top + ir.bottom) // 2
        X.mmove(px, py)
        time.sleep(0.3)
        X.mclick(px, py, hover=0.1)
        time.sleep(0.9)
        P.X.pump()
        return True, labs, states, ids
    P.X.close_menu()
    time.sleep(0.25)
    return True, labs, states, ids


def open_home(hwnd):
    P.g_hwnd = hwnd
    opened = P.open_panel("主页")
    ok, dims = wait_dip(hwnd, HOME_WIN_W, HOME_WIN_H, timeout=3.0)
    return opened and ok, dims


def ensure_home_panel(hwnd):
    """Open Home (from the dock menu) and wait for its 680x688 window."""
    P.g_hwnd = hwnd
    if not P.open_panel("主页"):
        return False, (0.0, 0.0)
    return wait_dip(hwnd, HOME_WIN_W, HOME_WIN_H, timeout=3.0)


# ---- region constants ----
HOX, HOY = panel_origin(HOME_PW)          # 40, 30
COX, COY = panel_origin(CAL_PW)           # 40, 30
HOME_FULL = (HOX, HOY, HOME_PW, HOME_PH)
HOME_LIST_BLOCK = (HOX + 20.0, HOY + 184.0, 560.0, 186.0)   # tabs + list
HOME_LIST = (HOX + 20.0, HOY + 222.0, 560.0, 148.0)         # rows only
HOME_TAB_REGION = (HOX + 20.0, HOY + 184.0, 560.0, 30.0)
HOME_ADD_REGION = (HOX + 20.0, HOY + 518.0, 560.0, 30.0)
CAL_FULL = (COX, COY, CAL_PW, CAL_PH)
CAL_HEAD = (COX + 20.0, COY + 14.0, 380.0, 30.0)
CAL_TITLE = (COX + 22.0, COY + 14.0, 210.0, 30.0)
CAL_GRID = (COX + 20.0, COY + 70.0, 380.0, 252.0)
CAL_LIST = (COX + 20.0, COY + 360.0, 380.0, 104.0)


def snap_region(hwnd, region):
    im, s, pad = snap(hwnd)
    return crop_region(im, s, pad, region), im


def clean_snap(hwnd, region=None):
    """Park the cursor, let hover states clear, then grab the window (and crop `region`)."""
    V.park_mouse()
    time.sleep(0.28)
    im, s, pad = snap(hwnd)
    if region is None:
        return im, s, pad
    return crop_region(im, s, pad, region), im, s, pad


# ============================ scenarios ============================

def scenario_main():
    """Launch 1: persistence render, notes mirror, .ics display + 2 s poll, card mask."""
    write_text(HOME_JSON, json.dumps(board_fixture(), ensure_ascii=False, indent=1))
    write_text(LOCAL_ICS, LOCAL_ICS_TEXT)
    write_text(EXT_ICS, EXT_ICS_TEXT)
    if os.path.isdir(NOTES_DIR):
        shutil.rmtree(NOTES_DIR, ignore_errors=True)

    tb, hwnd = start_tb()
    try:
        ok, dims = wait_dip(hwnd, WIN0_W, WIN0_H, timeout=4.0)
        check("sandbox: clean bar rests at 456 x 116 DIP", ok, dims)

        ok, dims = ensure_home_panel(hwnd)
        check("主页: opens from 面板与工具 at 600x560 (680x688 window)", ok, dims)
        time.sleep(0.4)
        V.park_mouse()
        time.sleep(0.25)
        im_persist, s1, pad1 = snap(hwnd)
        im_persist.save(os.path.join(OUT_DIR, "p2a-home-persist.png"))
        full_bright = bright(crop_region(im_persist, s1, pad1, HOME_FULL))
        check("主页: paints live Home content", full_bright > 3000, "bright=%d" % full_bright)
        list_todo_img = crop_region(im_persist, s1, pad1, HOME_LIST)
        list_todo_bright = bright(list_todo_img)
        block_on_img = crop_region(im_persist, s1, pad1, HOME_LIST_BLOCK)
        block_on_bright = bright(block_on_img)
        check("主页: pre-written todos render in the list region",
              list_todo_bright > 120, "bright=%d" % list_todo_bright)

        board0 = read_board()
        check("home.json: pre-written 2 todos + 2 notes are loaded untouched",
              len(board0.get("todos", [])) == 2 and len(board0.get("notes", [])) == 2
              and [t["text"] for t in board0["todos"]] == [TODO_ZH, TODO_EN],
              [t["text"] for t in board0.get("todos", [])])

        # ---- notes Markdown mirror (1.5 s debounce from startup) ----
        def notes_ready():
            if not os.path.isdir(NOTES_DIR):
                return []
            return sorted(f for f in os.listdir(NOTES_DIR) if f.endswith(".md"))

        t0 = time.time()
        mds = []
        while time.time() - t0 < 4.0:
            mds = notes_ready()
            if len(mds) == 2:
                break
            time.sleep(0.15)
        check("notes\\: startup mirror writes 2 <stem>_<id>.md files", len(mds) == 2, mds)
        md_ok = len(mds) == 2
        md_blob = ""
        if md_ok:
            for fn in mds:
                p = os.path.join(NOTES_DIR, fn)
                if not re.match(r"^.+_\d+\.md$", fn) or os.path.getsize(p) <= 0:
                    md_ok = False
                md_blob += read_text(p)
            md_ok = md_ok and NOTE_1 in md_blob and NOTE_2 in md_blob and "<!-- tidebar:id=3" in md_blob and "<!-- tidebar:id=4" in md_blob
        check("notes\\: markdown files are non-empty and contain note bodies + metadata", md_ok,
              [os.path.getsize(os.path.join(NOTES_DIR, f)) for f in mds])

        # ---- Home 日程 tab: local + external .ics merged ----
        click_panel(hwnd, HOME_PW, 486.7, 199.0)   # 日程 tab (tab 2)
        time.sleep(0.5)
        V.park_mouse()
        time.sleep(0.2)
        im_sched, s2, pad2 = snap(hwnd)
        im_sched.save(os.path.join(OUT_DIR, "p2a-home-schedule.png"))
        sched_list = crop_region(im_sched, s2, pad2, HOME_LIST)
        sched_bright = bright(sched_list)
        tab_diff = diff_px(crop_region(im_sched, s2, pad2, HOME_TAB_REGION),
                           crop_region(im_persist, s1, pad1, HOME_TAB_REGION))
        list_diff_todo = diff_px(sched_list, list_todo_img)
        check("主页 日程 tab: switches tab and renders .ics events (not the todo list)",
              tab_diff > 200 and list_diff_todo > 400 and sched_bright > 120,
              "tab_diff=%d list_diff=%d bright=%d" % (tab_diff, list_diff_todo, sched_bright))

        # 2 s poll: remove both .ics files -> list becomes empty; restore -> events return.
        os.remove(LOCAL_ICS)
        os.remove(EXT_ICS)
        time.sleep(3.0)
        V.park_mouse()
        time.sleep(0.2)
        im_empty, s3, pad3 = snap(hwnd)
        empty_list = crop_region(im_empty, s3, pad3, HOME_LIST)
        empty_bright = bright(empty_list)
        empty_diff = diff_px(sched_list, empty_list)
        check(".ics 2 s poll: removing local+external calendars clears Home events",
              empty_diff > 400 and abs(sched_bright - empty_bright) > 80,
              "diff=%d before=%d after=%d" % (empty_diff, sched_bright, empty_bright))
        write_text(LOCAL_ICS, LOCAL_ICS_TEXT)
        write_text(EXT_ICS, EXT_ICS_TEXT)
        time.sleep(3.0)
        V.park_mouse()
        time.sleep(0.2)
        im_back, s4, pad4 = snap(hwnd)
        back_list = crop_region(im_back, s4, pad4, HOME_LIST)
        back_diff = diff_px(back_list, empty_list)
        back_bright = bright(back_list)
        check(".ics 2 s poll: restoring the calendars brings the events back",
              back_diff > 400 and abs(back_bright - sched_bright) <= max(120, sched_bright * 0.25),
              "diff=%d bright=%d (was %d)" % (back_diff, back_bright, sched_bright))

        # Back to the 待办 tab for the mask comparison.
        click_panel(hwnd, HOME_PW, 300.0, 199.0)
        time.sleep(0.4)
        V.park_mouse()

        # Close Home (bar click) and verify the empty bar.
        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("主页: closes back to the 456 DIP bar", ok, dims)

        # ---- Home card toggle submenu (S6e / cmd 326..333) ----
        okm, labs, states, ids = submenu_snapshot("Home 卡片显示开关")
        check("Home 卡片显示开关: top-level submenu lists 8 cards with cmd 326..333",
              okm and labs == HOME_CARD_ITEMS and ids == HOME_CARD_IDS, (labs, ids))
        check("Home 卡片显示开关: default MF_CHECKED = all on except 天气",
              okm and states == DEFAULT_CARD_STATES, states)

        okp, labs2, st2, _ = submenu_snapshot("Home 卡片显示开关", click_child="待办事项")
        check("Home 卡片显示开关: picking 待办事项 closes the menu", okp, labs2)
        time.sleep(0.4)
        cards = None
        try:
            cards = json.load(open(CARDS_JSON, "r", encoding="utf-8"))
        except Exception as exc:
            cards = {"_err": repr(exc)}
        todo_card = next((c for c in cards.get("cards", []) if c.get("id") == 3), None) if isinstance(cards, dict) else None
        check("home_cards.json: 待办事项 (id 3) persisted enabled=0",
              todo_card is not None and todo_card.get("enabled") == 0, todo_card)

        _, _, st3, _ = submenu_snapshot("Home 卡片显示开关")
        check("Home 卡片显示开关: 待办事项 now unchecked, others unchanged",
              st3.get("待办事项") is False and st3.get("日历月视图") is True
              and st3.get("天气") is False and st3.get("系统状态") is True, st3)

        ok, dims = ensure_home_panel(hwnd)
        time.sleep(0.5)
        V.park_mouse()
        time.sleep(0.2)
        im_off, s5, pad5 = snap(hwnd)
        im_off.save(os.path.join(OUT_DIR, "p2a-home-mask-todo-off.png"))
        block_off_bright = bright(crop_region(im_off, s5, pad5, HOME_LIST_BLOCK))
        check("主页 mask: disabling 待办事项 hides the whole tabs+list block",
              ok and block_off_bright < max(140, block_on_bright * 0.3),
              "off=%d on=%d" % (block_off_bright, block_on_bright))

        # Hidden cards must not be clickable: clicking where the tabs were changes nothing.
        before_click, _ = snap_region(hwnd, HOME_LIST_BLOCK)
        click_panel(hwnd, HOME_PW, 300.0, 199.0)
        time.sleep(0.35)
        after_click, _ = snap_region(hwnd, HOME_LIST_BLOCK)
        check("主页 mask: hidden tabs do not respond to clicks",
              diff_px(before_click, after_click) <= 20, diff_px(before_click, after_click))

        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("主页 mask: closes back to the bar", ok, dims)

        okp, _, _, _ = submenu_snapshot("Home 卡片显示开关", click_child="待办事项")
        check("Home 卡片显示开关: re-picking 待办事项", okp, "")
        time.sleep(0.3)
        try:
            cards2 = json.load(open(CARDS_JSON, "r", encoding="utf-8"))
        except Exception:
            cards2 = {}
        todo_card2 = next((c for c in cards2.get("cards", []) if c.get("id") == 3), None)
        check("home_cards.json: 待办事项 re-enabled (enabled=1)",
              todo_card2 is not None and todo_card2.get("enabled") == 1, todo_card2)

        ok, dims = ensure_home_panel(hwnd)
        time.sleep(0.5)
        V.park_mouse()
        time.sleep(0.2)
        block_restored = clean_snap(hwnd, HOME_LIST_BLOCK)[0]
        block_restored_bright = bright(block_restored)
        check("主页 mask: re-enabling 待办事项 restores the tabs+list block",
              ok and block_restored_bright >= block_on_bright * 0.7,
              "restored=%d on=%d" % (block_restored_bright, block_on_bright))

        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("主页: closes again after mask test", ok, dims)
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 1: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def scenario_restart():
    """Launch 2: todo persistence across a full restart + toggle persistence."""
    tb, hwnd = start_tb()
    try:
        # The pre-written 2 todos + 2 notes must still be intact on disk after launch 1.
        b = read_board()
        check("restart: home.json still holds the 2 todos before opening Home",
              [t["text"] for t in b.get("todos", [])] == [TODO_ZH, TODO_EN]
              and len(b.get("notes", [])) == 2,
              [t["text"] for t in b.get("todos", [])])
        ok, dims = ensure_home_panel(hwnd)
        check("restart: 主页 reopens at 600x560 (680x688 window)", ok, dims)
        time.sleep(0.5)
        V.park_mouse()
        time.sleep(0.25)
        im_r, sr, padr = snap(hwnd)
        im_r.save(os.path.join(OUT_DIR, "p2a-home-persist-restart.png"))
        list_r = crop_region(im_r, sr, padr, HOME_LIST)
        list_r_bright = bright(list_r)
        check("restart: todos render again after full close/relaunch",
              list_r_bright > 120, "bright=%d" % list_r_bright)
        # The todo list region should look the same as in the first launch.
        try:
            im_p = Image.open(os.path.join(OUT_DIR, "p2a-home-persist.png")).convert("RGB")
            list_p = crop_region(im_p, sr, padr, HOME_LIST)
            same_px = diff_px(list_p, list_r)
            check("restart: todo list pixels match the pre-restart capture",
                  same_px <= max(400, list_p.size[0] * list_p.size[1] * 0.04),
                  "diff=%d" % same_px)
        except Exception as exc:
            check("restart: todo list pixels match the pre-restart capture", False, repr(exc))

        # Toggle the first todo row (id 1) -> home.json done=true.
        click_panel(hwnd, HOME_PW, 60.0, 236.0)   # todo_row_rect(0) = (20,222,560,28)
        time.sleep(0.6)
        b2 = read_board()
        t1 = next((t for t in b2.get("todos", []) if t["id"] == 1), None)
        check("restart: clicking todo row 0 persists done=true to home.json",
              t1 is not None and t1.get("done") is True and len(b2.get("todos", [])) == 2
              and [x["text"] for x in b2["todos"]] == [TODO_ZH, TODO_EN], t1)
        time.sleep(0.3)
        V.park_mouse()
        time.sleep(0.25)
        im_t, st_, padt = snap(hwnd)
        list_after = crop_region(im_t, st_, padt, HOME_LIST)
        toggle_diff = diff_px(list_r, list_after)
        check("restart: the checked todo disappears from the active list",
              toggle_diff > 150, "diff=%d" % toggle_diff)

        # notes mirror survives untouched (note ids 3/4 still present).
        mds = sorted(f for f in os.listdir(NOTES_DIR) if f.endswith(".md")) if os.path.isdir(NOTES_DIR) else []
        check("restart: notes\\ still has the 2 markdown files after todo toggle", len(mds) == 2, mds)

        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("restart: 主页 closes back to the bar", ok, dims)
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 2: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def scenario_quick_todo():
    """Launch 3: 710 + TIDEBAR_TIN_AUTO todo quick-add persists to home.json."""
    tb, hwnd = start_tb({"TIDEBAR_TIN_AUTO": AUTO_TODO_TEXT})
    try:
        ok, dims = ensure_home_panel(hwnd)
        check("quick todo: 主页 opens", ok, dims)
        before_list = snap_region(hwnd, HOME_LIST)[0]
        click_panel(hwnd, HOME_PW, 300.0, 533.0)   # add row 710
        time.sleep(1.2)
        ok2, dims2 = wait_dip(hwnd, HOME_WIN_W, HOME_WIN_H)
        check("quick todo: dialog auto-confirms and Home stays open", ok2, dims2)
        V.park_mouse()
        time.sleep(0.25)
        im, s, pad = snap(hwnd)
        im.save(os.path.join(OUT_DIR, "p2a-home-quickadd-todo.png"))
        after_list = crop_region(im, s, pad, HOME_LIST)
        b = read_board()
        added = [t for t in b.get("todos", []) if t.get("text") == AUTO_TODO_TEXT]
        check("quick todo: 测试待办 lands in home.json (done=false)",
              len(added) == 1 and added[0].get("done") is False and len(b["todos"]) == 3,
              [t.get("text") for t in b.get("todos", [])])
        check("quick todo: the todo list repaints with the new row",
              diff_px(before_list, after_list) > 150, "diff=%d" % diff_px(before_list, after_list))
        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("quick todo: closes back to the bar", ok, dims)
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 3: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def scenario_quick_event():
    """Launch 4: 710 + TIDEBAR_TIN_AUTO event -> Tidebar-local.ics VEVENT + 日程 tab."""
    before_local = read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""
    before_ext = read_text(EXT_ICS) if os.path.isfile(EXT_ICS) else ""
    tb, hwnd = start_tb({"TIDEBAR_TIN_AUTO": QUICK_EVENT_TEXT})
    try:
        ok, dims = ensure_home_panel(hwnd)
        check("quick event: 主页 opens", ok, dims)
        before = snap(hwnd)[0]
        click_panel(hwnd, HOME_PW, 300.0, 533.0)
        time.sleep(1.2)
        ok2, dims2 = wait_dip(hwnd, HOME_WIN_W, HOME_WIN_H)
        check("quick event: dialog auto-confirms and Home stays open", ok2, dims2)
        V.park_mouse()
        time.sleep(0.25)
        im, s, pad = snap(hwnd)
        im.save(os.path.join(OUT_DIR, "p2a-home-quickadd-event.png"))
        tab_after = crop_region(im, s, pad, HOME_TAB_REGION)
        tab_before = crop_region(before, s, pad, HOME_TAB_REGION)
        check("quick event: Home switches to the 日程 tab",
              diff_px(tab_before, tab_after) > 200, "diff=%d" % diff_px(tab_before, tab_after))

        txt = read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""
        want_dt = "%sT150000" % TOMORROW.strftime("%Y%m%d")
        want_dtend = "%sT160000" % TOMORROW.strftime("%Y%m%d")
        lines = ics_lines(txt)
        check("Tidebar-local.ics: exists and contains the new VEVENT",
              ("BEGIN:VCALENDAR" in txt and "VERSION:2.0" in txt and "PRODID:-//Tidebar//Local//CN" in txt
               and "BEGIN:VEVENT" in txt and ("SUMMARY:%s" % QUICK_EVENT_TITLE) in txt
               and ("DTSTART:%s" % want_dt) in txt and ("DTEND:%s" % want_dtend) in txt),
              "size=%d" % len(txt))
        check("Tidebar-local.ics: first event preserved and one VEVENT appended",
              ("SUMMARY:%s" % MEAL_TITLE) in txt and vevent_count(txt) == vevent_count(before_local) + 1,
              "before=%d after=%d" % (vevent_count(before_local), vevent_count(txt)))
        max_len = max((len(ln.encode("utf-8")) for ln in lines), default=0)
        check("Tidebar-local.ics: every physical line <= 75 UTF-8 bytes", max_len <= 75,
              "max=%d lines=%d" % (max_len, len(lines)))
        check("calendar.ics (external): untouched by quick-add",
              (read_text(EXT_ICS) if os.path.isfile(EXT_ICS) else "") == before_ext, "ext hash same")
        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("quick event: closes back to the bar", ok, dims)
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 4: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def scenario_calendar():
    """Launch 5: calendar month panel (cmd 311 / panel_id 13) mouse + keys + F2 add."""
    before_local = read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""
    tb, hwnd = start_tb({"TIDEBAR_TIN_AUTO": CAL_ADD_TEXT})
    try:
        ok = P.open_panel("日历月视图")
        ok2, dims = wait_dip(hwnd, CAL_WIN_W, CAL_WIN_H, timeout=3.0)
        check("日历月视图: opens from 面板与工具 at 420x480 (500x608 window)", ok and ok2, dims)
        time.sleep(0.5)
        cal0, im0, s, pad = clean_snap(hwnd, CAL_FULL)
        im0.save(os.path.join(OUT_DIR, "p2a-calendar.png"))
        cal0_bright = bright(cal0)
        check("日历月视图: paints live calendar content", cal0_bright > 900, "bright=%d" % cal0_bright)

        # Next month via the › button.
        click_panel(hwnd, CAL_PW, 286.0, 29.0, settle=0.55)
        ok_sz, dims_sz = wait_dip(hwnd, CAL_WIN_W, CAL_WIN_H, timeout=1.5)
        cal_next, _im, _, _ = clean_snap(hwnd, CAL_FULL)
        d_next = diff_px(cal0, cal_next)
        check("日历月视图: › click changes the month and keeps the panel size",
              ok_sz and d_next > 600, "diff=%d dims=%s" % (d_next, dims_sz))

        # 今天 button brings the current month back.
        click_panel(hwnd, CAL_PW, 336.0, 29.0, settle=0.55)
        cal_today, _im, _, _ = clean_snap(hwnd, CAL_FULL)
        d_today_next = diff_px(cal_today, cal_next)
        d_today_orig = diff_px(cal_today, cal0)
        check("日历月视图: 今天 returns to the current month",
              d_today_next > 600 and d_today_orig < d_today_next, "back=%d vs next=%d" % (d_today_orig, d_today_next))

        # Click a grid cell (index 0 -> previous month's Monday cell) -> selection/month change.
        click_panel(hwnd, CAL_PW, 47.1, 89.0, settle=0.55)
        cal_cell, _im, _, _ = clean_snap(hwnd, CAL_FULL)
        d_cell = diff_px(cal_today, cal_cell)
        ok_sz, dims_sz = wait_dip(hwnd, CAL_WIN_W, CAL_WIN_H, timeout=1.0)
        check("日历月视图: clicking a grid cell changes the view, size unchanged",
              ok_sz and d_cell > 250, "diff=%d dims=%s" % (d_cell, dims_sz))
        click_panel(hwnd, CAL_PW, 336.0, 29.0, settle=0.5)
        cal_today2, im_t2, s, pad = clean_snap(hwnd, CAL_FULL)

        # Keyboard month navigation: PageDown then PageUp.
        P.key_tap(0x22)   # VK_NEXT
        time.sleep(0.55)
        cal_pgdn, im_pd, _, _ = clean_snap(hwnd, CAL_FULL)
        d_pgdn = diff_px(cal_today2, cal_pgdn)
        d_pgdn_title = diff_px(crop_region(im_t2, s, pad, CAL_TITLE), crop_region(im_pd, s, pad, CAL_TITLE))
        ok_sz, dims_sz = wait_dip(hwnd, CAL_WIN_W, CAL_WIN_H, timeout=1.0)
        check("日历月视图: PageDown flips the month (keyboard)", ok_sz and d_pgdn > 600 and d_pgdn_title > 150,
              "diff=%d title_diff=%d dims=%s" % (d_pgdn, d_pgdn_title, dims_sz))
        P.key_tap(0x21)   # VK_PRIOR
        time.sleep(0.55)
        cal_pgup, im_pu, _, _ = clean_snap(hwnd, CAL_FULL)
        d_pgup = diff_px(cal_today2, cal_pgup)
        d_pgup_title = diff_px(crop_region(im_t2, s, pad, CAL_TITLE), crop_region(im_pu, s, pad, CAL_TITLE))
        check("日历月视图: PageUp returns to the previous month (same title)",
              d_pgup_title <= 40 and d_pgup < d_pgdn,
              "title_diff=%d back=%d vs pgdn=%d" % (d_pgup_title, d_pgup, d_pgdn))

        # Select today again, then F2 adds an event on the selected day.
        click_panel(hwnd, CAL_PW, 336.0, 29.0, settle=0.5)
        cal_pre_f2, _im, _, _ = clean_snap(hwnd, CAL_FULL)
        P.key_tap(0x71)   # VK_F2
        time.sleep(1.3)
        txt = read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""
        want_dt = "%sT150000" % TODAY.strftime("%Y%m%d")
        check("日历月视图 F2: adds an event to Tidebar-local.ics on the selected day",
              ("SUMMARY:月历测试" in txt) and ("DTSTART:%s" % want_dt) in txt
              and vevent_count(txt) == vevent_count(before_local) + 1,
              "vevents=%d" % vevent_count(txt))
        ok_sz, dims_sz = wait_dip(hwnd, CAL_WIN_W, CAL_WIN_H, timeout=1.2)
        cal_post_f2, _im, _, _ = clean_snap(hwnd, CAL_FULL)
        d_f2 = diff_px(cal_pre_f2, cal_post_f2)
        check("日历月视图 F2: the new event repaints the panel", ok_sz and d_f2 > 150,
              "diff=%d dims=%s" % (d_f2, dims_sz))

        # Esc closes back to the bar. After the hidden auto-dialog the UI thread may have
        # handed activation elsewhere; click the neutral title area to re-activate the panel
        # (as a real user would) if needed, then send the real Esc key.
        fg_before = V.u32.GetForegroundWindow()
        if fg_before != hwnd:
            click_panel(hwnd, CAL_PW, 100.0, 29.0, settle=0.35)
        P.key_tap(0x1B)
        time.sleep(0.5)
        ok, dims = wait_dip(hwnd, WIN0_W, WIN0_H, timeout=2.5)
        if not ok:
            # One retry for synthetic key delivery if the panel is still open.
            if V.u32.GetForegroundWindow() != hwnd:
                click_panel(hwnd, CAL_PW, 100.0, 29.0, settle=0.35)
            P.key_tap(0x1B)
            time.sleep(0.5)
            ok, dims = wait_dip(hwnd, WIN0_W, WIN0_H, timeout=2.5)
        check("日历月视图: Esc closes back to the 456 DIP bar", ok,
              "dims=%s focus_panel=%s" % (dims, fg_before == hwnd))
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 5: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def scenario_note_add():
    """Launch 6: 710 + TIDEBAR_TIN_AUTO note -> home.json notes + notes\\ mirror."""
    tb, hwnd = start_tb({"TIDEBAR_TIN_AUTO": "便签 " + QUICK_NOTE_TEXT})
    try:
        ok, dims = ensure_home_panel(hwnd)
        check("quick note: 主页 opens", ok, dims)
        click_panel(hwnd, HOME_PW, 300.0, 533.0)
        time.sleep(2.2)   # add + 1.5 s notes debounce
        b = read_board()
        notes = b.get("notes", [])
        added = [n for n in notes if n.get("text") == QUICK_NOTE_TEXT]
        check("quick note: 便签 lands in home.json notes",
              len(notes) == 3 and len(added) == 1, [n.get("text") for n in notes])
        mds = sorted(f for f in os.listdir(NOTES_DIR) if f.endswith(".md")) if os.path.isdir(NOTES_DIR) else []
        blob = "".join(read_text(os.path.join(NOTES_DIR, f)) for f in mds)
        check("quick note: notes\\ mirror rewrites to 3 markdown files with the new body",
              len(mds) == 3 and QUICK_NOTE_TEXT in blob, mds)
        V.park_mouse()
        time.sleep(0.2)
        snap(hwnd)[0].save(os.path.join(OUT_DIR, "p2a-home-note-add.png"))
        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("quick note: closes back to the bar", ok, dims)
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 6: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def scenario_dialog_cancel():
    """Launch 7: real (non-auto) native text dialog shows; Esc cancels safely."""
    home_before = read_text(HOME_JSON) if os.path.isfile(HOME_JSON) else ""
    local_before = read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""
    tb, hwnd = start_tb()
    try:
        ok, dims = ensure_home_panel(hwnd)
        check("dialog cancel: 主页 opens", ok, dims)
        click_panel(hwnd, HOME_PW, 300.0, 533.0, settle=0.3)
        dlg = 0
        for _ in range(40):
            dlg = V.u32.FindWindowW("TidebarTextInput", None)
            if dlg and V.u32.IsWindow(dlg):
                break
            time.sleep(0.05)
        vis = bool(dlg and V.u32.IsWindow(dlg) and V.u32.IsWindowVisible(dlg))
        check("dialog cancel: clicking 添加到今天 opens the native TidebarTextInput dialog",
              bool(dlg and V.u32.IsWindow(dlg)) and vis, dlg)
        if dlg and V.u32.IsWindow(dlg):
            try:
                drc = X.wrect(dlg)
                dsc = X.scale_of(dlg)
                pad = 16
                dim = ImageGrab.grab(bbox=(drc.left - pad, drc.top - pad, drc.right + pad, drc.bottom + pad),
                                     all_screens=True).convert("RGB")
                dim.save(os.path.join(OUT_DIR, "p2a-dialog.png"))
            except Exception:
                pass
            time.sleep(0.25)
            P.key_tap(0x1B)
            t0 = time.time()
            while time.time() - t0 < 2.5 and V.u32.IsWindow(dlg):
                time.sleep(0.05)
            if V.u32.IsWindow(dlg):
                V.u32.PostMessageW(dlg, 0x0010, 0, 0)   # WM_CLOSE safety
                time.sleep(0.5)
        check("dialog cancel: Esc closes the dialog", not (dlg and V.u32.IsWindow(dlg)),
              bool(dlg and V.u32.IsWindow(dlg)))
        time.sleep(0.5)
        ok2, dims2 = wait_dip(hwnd, HOME_WIN_W, HOME_WIN_H, timeout=1.5)
        check("dialog cancel: Home panel stays open after cancelling", ok2, dims2)
        check("dialog cancel: home.json and Tidebar-local.ics are unchanged",
              read_text(HOME_JSON) == home_before and read_text(LOCAL_ICS) == local_before, "")
        ok, dims = close_panel_to_bar(hwnd, HOME_PH)
        check("dialog cancel: Home closes back to the bar", ok, dims)
    finally:
        rc = stop_tb(tb, hwnd)
    check("launch 7: Tidebar exits 0 on WM_CLOSE", rc == 0 and tb.poll() is not None, rc)


def final_checks():
    ext_now = read_text(EXT_ICS) if os.path.isfile(EXT_ICS) else ""
    check("final: external calendar.ics was never modified across all launches",
          ext_now == EXT_ICS_TEXT, hashlib.sha256(ext_now.encode("utf-8")).hexdigest()[:12])
    txt = read_text(LOCAL_ICS) if os.path.isfile(LOCAL_ICS) else ""
    max_len = max((len(ln.encode("utf-8")) for ln in ics_lines(txt)), default=0)
    check("final: Tidebar-local.ics still has <=75-byte lines and all 3 quick-added events",
          max_len <= 75 and vevent_count(txt) >= 3
          and all(("SUMMARY:%s" % t) in txt for t in (MEAL_TITLE, QUICK_EVENT_TITLE, "月历测试")),
          "vevents=%d maxline=%d" % (vevent_count(txt), max_len))
    # Real user config must be untouched (sandbox env should have kept it isolated).
    real_after = (dir_manifest(REAL_CFG), dir_manifest(REAL_LOCAL))
    check("final: user real %APPDATA%/%LOCALAPPDATA% Tidebar dirs untouched by the sandbox test",
          real_after == REAL_MANIFEST_BEFORE, "roaming=%d local=%d entries" % (len(real_after[0]), len(real_after[1])))


def main():
    global P
    if not os.path.isfile(EXE):
        print("FAIL: dist/tidebar.exe not found; build first")
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    if os.path.isdir(NOTES_DIR):
        shutil.rmtree(NOTES_DIR, ignore_errors=True)
    try:
        subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
        try:
            scenario_main()
            scenario_restart()
            scenario_quick_todo()
            scenario_quick_event()
            scenario_calendar()
            scenario_note_add()
            scenario_dialog_cancel()
            final_checks()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            check("suite_exception", False, repr(exc))
        finally:
            subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
    finally:
        # Restore env + remove sandbox.
        try:
            if ORIG_APPDATA:
                os.environ["APPDATA"] = ORIG_APPDATA
            elif "APPDATA" in os.environ:
                del os.environ["APPDATA"]
            if ORIG_LOCALAPPDATA:
                os.environ["LOCALAPPDATA"] = ORIG_LOCALAPPDATA
            elif "LOCALAPPDATA" in os.environ:
                del os.environ["LOCALAPPDATA"]
        except Exception:
            pass
        shutil.rmtree(SANDBOX, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print("SUMMARY %d/%d passed" % (passed, len(results)))
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
