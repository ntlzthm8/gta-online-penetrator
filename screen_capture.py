import ctypes as C
from ctypes import wintypes as W
import sys
if sys.platform!="win32":
    sys.exit("Windows only.")
u=C.windll.user32; g=C.windll.gdi32
try: u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
except Exception:
    try: u.SetProcessDPIAware()
    except Exception: pass

class BIH(C.Structure):
    _fields_=[("biSize",W.DWORD),("biWidth",W.LONG),("biHeight",W.LONG),
              ("biPlanes",W.WORD),("biBitCount",W.WORD),("biCompression",W.DWORD),
              ("biSizeImage",W.DWORD),("biXPelsPerMeter",W.LONG),("biYPelsPerMeter",W.LONG),
              ("biClrUsed",W.DWORD),("biClrImportant",W.DWORD)]
class BI(C.Structure):
    _fields_=[("bmiHeader",BIH),("bmiColors",W.DWORD)]
def signature(fn,return_type,*args):
    fn.restype=return_type;fn.argtypes=args
H=C.c_void_p
signature(u.GetDC,H,W.HWND)
signature(u.ReleaseDC,C.c_int,W.HWND,H)
signature(g.CreateCompatibleDC,H,H)
signature(g.CreateDIBSection,H,H,C.POINTER(BI),W.UINT,C.POINTER(H),H,W.DWORD)
signature(g.SelectObject,H,H,H)
signature(g.BitBlt,W.BOOL,H,C.c_int,C.c_int,C.c_int,C.c_int,H,C.c_int,C.c_int,W.DWORD)
signature(g.DeleteObject,W.BOOL,H)
signature(g.DeleteDC,W.BOOL,H)
def grab(x,y,w,h):
    src=u.GetDC(None)
    if not src: raise RuntimeError("GetDC failed")
    dc=g.CreateCompatibleDC(src)
    if not dc:
        u.ReleaseDC(None,src)
        raise RuntimeError("CreateCompatibleDC failed")
    info=BI();info.bmiHeader=BIH(C.sizeof(BIH),w,-h,1,32,0,w*h*4,0,0,0,0)
    bits=H();bm=g.CreateDIBSection(dc,C.byref(info),0,C.byref(bits),None,0)
    old=None
    try:
        if not bm or not bits: raise RuntimeError("CreateDIBSection failed")
        old=g.SelectObject(dc,bm)
        if not g.BitBlt(dc,0,0,w,h,src,x,y,0x40CC0020):
            raise RuntimeError("Screen capture failed")
        return C.string_at(bits,w*h*4)
    finally:
        if old: g.SelectObject(dc,old)
        if bm: g.DeleteObject(bm)
        g.DeleteDC(dc);u.ReleaseDC(None,src)

class MONINFO(C.Structure):
    _fields_=[("cbSize",W.DWORD),("rcMonitor",W.RECT),("rcWork",W.RECT),("dwFlags",W.DWORD)]
MONPROC=C.WINFUNCTYPE(W.BOOL,H,H,C.POINTER(W.RECT),W.LPARAM)
signature(u.GetMonitorInfoW,W.BOOL,H,C.POINTER(MONINFO))
signature(u.EnumDisplayMonitors,W.BOOL,H,C.POINTER(W.RECT),MONPROC,W.LPARAM)
def monitors():
    result=[]
    @MONPROC
    def callback(mon,dc,rect,param):
        info=MONINFO();info.cbSize=C.sizeof(info)
        if u.GetMonitorInfoW(mon,C.byref(info)):
            r=info.rcMonitor
            result.append((r.left,r.top,r.right-r.left,r.bottom-r.top,bool(info.dwFlags&1)))
        return 1
    u.EnumDisplayMonitors(None,None,callback,0)
    return sorted(result,key=lambda m:not m[4])
MONITORS=monitors()

