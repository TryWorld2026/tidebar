import ctypes, os, shutil, subprocess, sys, tempfile, time
from ctypes import wintypes
u = ctypes.windll.user32
u.SetProcessDPIAware()
from PIL import ImageGrab

ROOT = r"E:\CodingXM\Tidebar"
EXE = os.path.join(ROOT, "dist", "tidebar.exe")
tmp = tempfile.mkdtemp(prefix="sw-smoke-")
base = os.path.join(tmp, "base.exe")
src = os.path.join(ROOT, "tools", "dummy_window.cpp")
r = subprocess.run(["clang++", "-O2", "-mwindows", src, "-o", base], capture_output=True, text=True)
if r.returncode != 0:
    r = subprocess.run(["g++", "-O2", "-mwindows", src, "-o", base], capture_output=True, text=True)
print("compile", r.returncode, r.stderr[:200])
exes = []
for i in range(3):
    e = os.path.join(tmp, f"app{i}.exe"); shutil.copyfile(base, e); exes.append(e)

subprocess.run(["taskkill", "/F", "/IM", "tidebar.exe"], capture_output=True)
dummies = []
names = ["Sw Alpha", "Sw Beta", "Sw Gamma"]
for i in range(3):
    dummies.append(subprocess.Popen([exes[i], names[i], str(12+i), str(80 + i*120), str(60 + i*40)]))
time.sleep(1.0)

env = dict(os.environ)
env["TIDEBAR_NO_IMPORT"] = "1"
env["TIDEBAR_TEST_CLASS"] = "DockProbeWindowClass"
env["TIDEBAR_TEST_KEYS"] = "1"
tb = subprocess.Popen([EXE, "--reset"], cwd=ROOT, env=env)
gh = 0
for _ in range(80):
    gh = u.FindWindowW("TidebarGlassWnd", "Tidebar")
    if gh and u.IsWindow(gh): break
    time.sleep(0.05)
print("gh", gh)
time.sleep(1.2)

def rect(h):
    rc = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(rc)); return rc
def title(h):
    b = ctypes.create_unicode_buffer(256); u.GetWindowTextW(h, b, 256); return b.value

print("bar rect", rect(gh), "fg", title(u.GetForegroundWindow()))
# focus beta first so Alt+Tab should target alpha/previous? bring beta to front
hb = u.FindWindowW("DockProbeWindowClass", "Sw Beta")
u.SetForegroundWindow(hb); time.sleep(0.3)
print("after focus beta fg=", title(u.GetForegroundWindow()))
# Alt down, Tab
u.keybd_event(0x12, 0, 0, 0); time.sleep(0.08)
u.keybd_event(0x09, 0, 0, 0); time.sleep(0.05); u.keybd_event(0x09, 0, 2, 0); time.sleep(0.6)
rc = rect(gh)
print("overlay rect", rc, "size", (rc.right-rc.left)/1.5, (rc.bottom-rc.top)/1.5)
try:
    ImageGrab.grab(bbox=(rc.left-10, rc.top-10, rc.right+10, rc.bottom+10), all_screens=True).save(os.path.join(ROOT, ".collab", "sw-smoke-1.png"))
    print("saved shot")
except Exception as e:
    print("shot fail", e)
# second tab
u.keybd_event(0x09, 0, 0, 0); time.sleep(0.05); u.keybd_event(0x09, 0, 2, 0); time.sleep(0.5)
rc = rect(gh)
ImageGrab.grab(bbox=(rc.left-10, rc.top-10, rc.right+10, rc.bottom+10), all_screens=True).save(os.path.join(ROOT, ".collab", "sw-smoke-2.png"))
# release Alt -> commit
u.keybd_event(0x12, 0, 2, 0); time.sleep(0.8)
print("after alt up fg=", title(u.GetForegroundWindow()), "rect", rect(gh))
tb.terminate()
for d in dummies: d.terminate()
