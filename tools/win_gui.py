"""Minimal Win32 GUI input helpers (ctypes only) for driving SynthV locally."""
import ctypes, ctypes.wintypes as wt, time

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.SetProcessDPIAware()

VK = {'ctrl':0x11,'alt':0x12,'shift':0x10,'win':0x5B,'enter':0x0D,'esc':0x1B,'escape':0x1B,'tab':0x09,
      'space':0x20,'backspace':0x08,'delete':0x2E,'home':0x24,'end':0x23,'left':0x25,'up':0x26,'right':0x27,'down':0x28,
      'f1':0x70,'f2':0x71,'f3':0x72,'f4':0x73,'f5':0x74,'f6':0x75,'f7':0x76,'f8':0x77,'f9':0x78,'f10':0x79,'f11':0x7A,'f12':0x7B,
      **{c:ord(c.upper()) for c in 'abcdefghijklmnopqrstuvwxyz'}, **{c:ord(c) for c in '0123456789'}, '-':0xBD,'.':0xBE,'/':0xBF,'\\':0xDC}

def find_windows(pid=None, title_substr=None):
    out=[]
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd): return True
        buf=ctypes.create_unicode_buffer(512); user32.GetWindowTextW(hwnd,buf,512)
        p=wt.DWORD(); user32.GetWindowThreadProcessId(hwnd,ctypes.byref(p))
        if (pid is None or p.value==pid) and (title_substr is None or title_substr.lower() in buf.value.lower()):
            out.append((hwnd,p.value,buf.value))
        return True
    user32.EnumWindows(cb,0); return out

def focus(hwnd):
    if user32.IsIconic(hwnd): user32.ShowWindow(hwnd, 9)
    user32.ShowWindow(hwnd, 5)
    user32.SetForegroundWindow(hwnd)
    user32.SetActiveWindow(hwnd); user32.BringWindowToTop(hwnd)
    time.sleep(0.25)

def click(x, y, button='left', double=False):
    user32.SetCursorPos(int(x), int(y)); time.sleep(0.08)
    down,up = (0x0002,0x0004) if button=='left' else (0x0008,0x0010)
    for _ in range(2 if double else 1):
        user32.mouse_event(down,0,0,0,0); time.sleep(0.04); user32.mouse_event(up,0,0,0,0); time.sleep(0.08)

def _key(vk, up=False):
    user32.keybd_event(vk, 0, 0x0002 if up else 0, 0)

def key(combo, interval=0.04):
    if isinstance(combo,str): combo=[p.strip() for p in combo.split('+') if p.strip()]
    vks=[VK.get(p.lower()) or (ord(p.upper()) if len(p)==1 else 0) for p in combo]
    for vk in vks: _key(vk,False); time.sleep(interval)
    for vk in reversed(vks): _key(vk,True); time.sleep(interval)
    time.sleep(0.08)

def type_text(text):
    # clipboard + ctrl+v
    kernel32.GlobalAlloc.restype=wt.HGLOBAL; kernel32.GlobalLock.restype=wt.LPVOID; kernel32.GlobalLock.argtypes=[wt.HGLOBAL]
    kernel32.GlobalUnlock.argtypes=[wt.HGLOBAL]; user32.SetClipboardData.argtypes=[wt.UINT, wt.HANDLE]; user32.SetClipboardData.restype=wt.HANDLE
    data=(text+'\0').encode('utf-16-le')
    h=kernel32.GlobalAlloc(0x0002, len(data)); p=kernel32.GlobalLock(h); ctypes.memmove(p, data, len(data)); kernel32.GlobalUnlock(h)
    for _ in range(20):
        if user32.OpenClipboard(0): break
        time.sleep(0.05)
    user32.EmptyClipboard(); user32.SetClipboardData(13, h); user32.CloseClipboard()
    key(['ctrl','v']); time.sleep(0.15)

def paste_text_raw(text):
    type_text(text)

def get_clipboard():
    user32.GetClipboardData.restype=wt.HANDLE; kernel32.GlobalLock.restype=ctypes.c_void_p; kernel32.GlobalLock.argtypes=[wt.HANDLE]
    kernel32.GlobalUnlock.argtypes=[wt.HANDLE]
    if not user32.OpenClipboard(0): return ''
    try:
        h=user32.GetClipboardData(13)
        if not h: return ''
        p=kernel32.GlobalLock(h)
        if not p: return ''
        s=ctypes.wstring_at(p); kernel32.GlobalUnlock(h); return s
    finally: user32.CloseClipboard()
