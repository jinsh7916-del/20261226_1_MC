"""Small Win32 helper for a verified 1.16.1 window or the official launcher."""
import ctypes as C
from ctypes.wintypes import RECT, DWORD, HWND, HANDLE, BOOL
import sys, time
from pathlib import Path
from PIL import ImageGrab, Image

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / 'runs/survey-work/20261223-1639'
u, k, g = C.windll.user32, C.windll.kernel32, C.windll.gdi32
u.SetProcessDPIAware()
u.GetForegroundWindow.restype = HWND
k.OpenProcess.restype = HANDLE
k.QueryFullProcessImageNameW.argtypes = [HANDLE,DWORD,C.c_wchar_p,C.POINTER(DWORD)]
k.CloseHandle.argtypes = [HANDLE]

def identify(h):
    t, cls, p = C.create_unicode_buffer(256), C.create_unicode_buffer(256), DWORD()
    u.GetWindowThreadProcessId(h, C.byref(p))
    u.GetClassNameW(h, cls, 256)
    if cls.value not in ('MCLWindow','GLFW30','GLFW'):return
    u.GetWindowTextW(h,t,256)
    if not t.value.startswith('Minecraft'):return
    ph = k.OpenProcess(0x1000,False,p.value)
    if not ph:return
    name, n = C.create_unicode_buffer(1024), DWORD(1024)
    try:
        if not k.QueryFullProcessImageNameW(ph,0,name,C.byref(n)):return
    finally:k.CloseHandle(ph)
    exe = Path(name.value).name.lower()
    if cls.value=='MCLWindow' and exe in ('minecraft.exe','minecraftlauncher.exe') and t.value=='Minecraft Launcher':
        return ('launcher',p.value,t.value)
    if cls.value.startswith('GLFW') and exe in ('java.exe','javaw.exe') and t.value.startswith('Minecraft 1.16.1'):
        return ('game',p.value,t.value)

def find():
    wins = {}
    @C.WINFUNCTYPE(BOOL,HWND,C.c_ssize_t)
    def enum(h,l):
        if u.IsWindowVisible(h) and (match:=identify(h)):
            wins[h]=match
        return True
    u.EnumWindows(enum,0)
    return wins

def rect(h):
    r=RECT()
    u.GetClientRect(h,C.byref(r))
    u.MapWindowPoints(h,0,C.byref(r),2)
    return (r.left,r.top,r.right,r.bottom)

def focus(h):
    if u.IsIconic(h):u.ShowWindow(h,9)
    if h==u.GetForegroundWindow():return
    cur=k.GetCurrentThreadId()
    active=u.GetWindowThreadProcessId(u.GetForegroundWindow(),None)
    attached=u.AttachThreadInput(cur,active,True)
    try:
        u.BringWindowToTop(h)
        u.SetForegroundWindow(h)
    finally:
        if attached:u.AttachThreadInput(cur,active,False)
    time.sleep(.45)

def check(h,pid):
    if u.GetForegroundWindow()!=h or not (a:=identify(h)) or a[1]!=pid:
        raise SystemExit('Stopped: verified window is not in foreground.')

def click(h,pid,x,y):
    check(h,pid)
    l,t,r,b=rect(h)
    if not (0<=x<r-l and 0<=y<b-t):raise SystemExit('Coordinates outside client area')
    point=((y+t)<<32)|((x+l)&0xffffffff)
    if u.GetAncestor(u.WindowFromPoint(C.c_int64(point)),2)!=h:raise SystemExit('Window obstructed')
    if not u.SetCursorPos(l+x,t+y):raise SystemExit('Cannot position pointer')
    time.sleep(.09)
    check(h,pid)
    p=C.wintypes.POINT()
    u.GetCursorPos(C.byref(p))
    if abs(p.x-l-x)>2 or abs(p.y-t-y)>2:raise SystemExit('Pointer moved')
    u.mouse_event(2,0,0,0,0)
    time.sleep(.06)
    u.mouse_event(4,0,0,0,0)
    time.sleep(.25)

def press(h,pid,v,mod=None):
    check(h,pid)
    if v in (191,84) and mod is None:
        scan={191:0x35,84:0x14}[v]
        lparam=(scan<<16)|1
        if not u.PostMessageW(h,0x100,v,lparam):raise SystemExit('Cannot open chat')
        time.sleep(.045)
        u.PostMessageW(h,0x101,v,lparam|0xc0000000)
        return
    def key(n,up):
        u.keybd_event(n,u.MapVirtualKeyW(n,0),2 if up else 0,0)
    try:
        if mod:key(mod,False)
        key(v,False)
        time.sleep(.031)
        key(v,True)
    finally:
        if mod:key(mod,True)
    time.sleep(.028)

def entertext(h,pid,s):
    for ch in s:
        check(h,pid)
        if not (32<=ord(ch)<127 and u.PostMessageW(h,0x102,ord(ch),1)):
            raise SystemExit('Cannot send character')
        time.sleep(.012)
    time.sleep(.22)

def main():
    wins=find()
    for h,v in wins.items():print(v,rect(h), 'focused' if h==u.GetForegroundWindow() else 'background')
    if len(sys.argv)<2:return
    matched=[h for h,v in wins.items() if v[0]==sys.argv[1]]
    if len(matched)!=1:raise SystemExit('Need exactly one matching window')
    h=matched[0]
    role,pid,_=wins[h]
    for act in sys.argv[2:]:
        op,_,val=act.partition('=')
        if op=='focus':focus(h)
        elif op=='wait':time.sleep(float(val))
        elif op=='click':click(h,pid,*map(int,val.split(',')))
        elif op=='key' and role=='game':
            keys={'escape':27,'return':13,'back':8,'f1':112,'tab':9,'slash':191,'t':84}
            if val=='all':press(h,pid,65,17)
            else:press(h,pid,keys[val])
            time.sleep(.18)
        elif op=='type' and role=='game':entertext(h,pid,val)
        elif op=='cmd' and role=='game':
            if val not in ['seed','datapack list enabled','function mcsurvey:start','function mcsurvey:stop','execute in minecraft:overworld run forceload query','execute in minecraft:the_nether run forceload query']:
                raise SystemExit('Not a survey command')
            press(h,pid,191)
            time.sleep(.25)
            entertext(h,pid,val)
            press(h,pid,13)
            time.sleep(.5)
        elif op=='snap':
            check(h,pid)
            l,t,r,b=rect(h)
            print('client',r-l,b-t)
            if role=='launcher':t+=145
            im=ImageGrab.grab(bbox=(l,t,r,b),all_screens=True)
            check(h,pid)
            im.thumbnail((1480,920),Image.Resampling.LANCZOS)
            path=WORK/((val or 'view')+'.png')
            if path.parent.resolve()!=WORK.resolve():raise SystemExit('Invalid path')
            im.save(path)
            print('image=',path.name,im.size)
        else:raise SystemExit('Unexpected action')

if __name__=='__main__':main()
