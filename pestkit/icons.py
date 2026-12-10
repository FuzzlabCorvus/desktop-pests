"""Where are the desktop icons? (So the weather can stay out of their way.)

Asks the desktop's own folder view for each icon's position, the documented way (IShellWindows -> the desktop
browser -> IFolderView::GetItemPosition), using plain ctypes. It's read-only and returns rectangles only: it never
asks what the icons are called or what they point to, and it doesn't touch Explorer's memory.

If that fails for any reason, it falls back to a rough guess from the number of icons and the grid spacing,
assuming Windows' default arrangement (columns down the left)."""

import ctypes
import sys

from .core import IS_WIN, log_error

if IS_WIN:
    from ctypes import wintypes
    _ole32 = ctypes.windll.ole32
    _user32_i = ctypes.windll.user32
    _ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    def _guid(text):
        g = GUID()
        _ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
        return g

    CLSID_ShellWindows = "{9BA05972-F6A8-11CF-A442-00A0C90A8F39}"
    IID_IShellWindows = "{85CB6900-4D95-11CF-960C-0080C7F4EE85}"
    IID_IServiceProvider = "{6D5140C1-7436-11CE-8034-00AA006009FA}"
    SID_STopLevelBrowser = "{4C96BE40-915C-11CF-99D3-00AA004AE837}"
    IID_IShellBrowser = "{000214E2-0000-0000-C000-000000000046}"
    IID_IFolderView = "{CDE725B0-CCC9-4519-917E-325D72FAB4CE}"
    IID_IEnumIDList = "{000214F2-0000-0000-C000-000000000046}"

HRESULT = ctypes.c_long
PAD = 4                     # a little breathing room around each icon


def _call(obj, index, argtypes, *args):
    """Call method number `index` of a COM interface pointer (its vtable slot)."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, *argtypes)(vtbl[index])
    hr = fn(obj, *args)
    if hr < 0:
        raise OSError(f"COM call {index} failed: 0x{hr & 0xFFFFFFFF:08x}")
    return hr


def _release(obj):
    if obj:
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])(obj)


def _qi(obj, iid):
    out = ctypes.c_void_p()
    _call(obj, 0, [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(_guid(iid)),
          ctypes.byref(out))
    return out


def _folder_view():
    """-> (IFolderView pointer, desktop browser hwnd)."""
    _ole32.CoInitialize(None)                 # fine to call again; Tk's thread is single-threaded
    shell_windows = ctypes.c_void_p()
    hr = _ole32.CoCreateInstance(ctypes.byref(_guid(CLSID_ShellWindows)), None, 4,       # CLSCTX_LOCAL_SERVER
                                 ctypes.byref(_guid(IID_IShellWindows)), ctypes.byref(shell_windows))
    if hr < 0 or not shell_windows:
        raise OSError(f"ShellWindows unavailable: 0x{hr & 0xFFFFFFFF:08x}")
    disp = browser = view = sp = None
    try:
        loc = (ctypes.c_byte * 24)()          # VARIANT VT_I4 = CSIDL_DESKTOP (0)
        loc[0] = 3
        empty = (ctypes.c_byte * 24)()        # VARIANT VT_EMPTY
        hwnd = ctypes.c_long()
        disp = ctypes.c_void_p()
        # IShellWindows::FindWindowSW(loc, root, SWC_DESKTOP, &hwnd, SWFO_NEEDDISPATCH, &disp)
        _call(shell_windows, 15, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_long),
                                  ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)],
              ctypes.byref(loc), ctypes.byref(empty), 8, ctypes.byref(hwnd), 1, ctypes.byref(disp))
        if not disp:
            raise OSError("no desktop window")
        sp = _qi(disp, IID_IServiceProvider)
        browser = ctypes.c_void_p()
        _call(sp, 3, [ctypes.POINTER(GUID), ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
              ctypes.byref(_guid(SID_STopLevelBrowser)), ctypes.byref(_guid(IID_IShellBrowser)),
              ctypes.byref(browser))
        view = ctypes.c_void_p()
        _call(browser, 15, [ctypes.POINTER(ctypes.c_void_p)], ctypes.byref(view))   # QueryActiveShellView
        return _qi(view, IID_IFolderView), hwnd.value
    finally:
        for p in (view, browser, sp, disp, shell_windows):
            _release(p)


def _list_view():
    """The desktop's icon list window (SysListView32), wherever Explorer keeps it."""
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        dv = _user32_i.FindWindowExW(h, None, "SHELLDLL_DefView", None)
        if dv:
            found.append(dv)
            return False
        return True
    _user32_i.EnumWindows(proc(cb), 0)
    if not found:
        progman = _user32_i.FindWindowW("Progman", None)
        dv = _user32_i.FindWindowExW(progman, None, "SHELLDLL_DefView", None) if progman else None
        if dv:
            found.append(dv)
    return _user32_i.FindWindowExW(found[0], None, "SysListView32", None) if found else None


def desktop_icon_rects():
    """Screen rectangles (l, t, r, b) of the desktop icons, [] if there are none or they're hidden, or None if
    it can't tell."""
    if not IS_WIN:
        return None
    lv = _list_view()
    if not lv:
        return None
    if not _user32_i.IsWindowVisible(lv):
        return []                                         # "Show desktop icons" is off
    try:
        return _exact_rects(lv)
    except OSError as e:
        log_error(f"icon positions: {e}; guessing instead")
        return _guessed_rects(lv)


def _exact_rects(lv):
    fv, _ = _folder_view()
    enum = None
    try:
        spacing = wintypes.POINT()
        _call(fv, 12, [ctypes.POINTER(wintypes.POINT)], ctypes.byref(spacing))          # GetSpacing
        enum = ctypes.c_void_p()
        _call(fv, 8, [ctypes.c_uint, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
              2, ctypes.byref(_guid(IID_IEnumIDList)), ctypes.byref(enum))           # Items(SVGIO_ALLVIEW)
        origin = wintypes.POINT(0, 0)
        _user32_i.ClientToScreen(lv, ctypes.byref(origin))
        rects = []
        for _ in range(2000):
            pidl = ctypes.c_void_p()
            fetched = ctypes.c_ulong()
            hr = _call(enum, 3, [ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_ulong)],
                       1, ctypes.byref(pidl), ctypes.byref(fetched))                 # Next
            if hr != 0 or not fetched.value:
                break
            try:
                pt = wintypes.POINT()
                _call(fv, 11, [ctypes.c_void_p, ctypes.POINTER(wintypes.POINT)], pidl, ctypes.byref(pt))
                x, y = origin.x + pt.x, origin.y + pt.y
                rects.append((x - PAD, y - PAD, x + spacing.x + PAD, y + spacing.y + PAD))
            finally:
                _ole32.CoTaskMemFree(pidl)
        return rects
    finally:
        _release(enum)
        _release(fv)


def _guessed_rects(lv):
    """No positions available: assume the default layout, columns from the top-left of the main screen."""
    res = ctypes.c_size_t()
    _user32_i.SendMessageTimeoutW(lv, 0x1004, 0, 0, 0x0002, 500, ctypes.byref(res))       # LVM_GETITEMCOUNT
    count = int(res.value)
    _user32_i.SendMessageTimeoutW(lv, 0x1033, 0, 0, 0x0002, 500, ctypes.byref(res))       # LVM_GETITEMSPACING
    sx, sy = res.value & 0xFFFF, (res.value >> 16) & 0xFFFF
    if count <= 0 or not (16 <= sx <= 400 and 16 <= sy <= 400):
        return None
    wa = wintypes.RECT()
    _user32_i.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0)                       # SPI_GETWORKAREA
    per = max(1, (wa.bottom - wa.top) // sy)
    return [(wa.left + (i // per) * sx, wa.top + (i % per) * sy, wa.left + (i // per + 1) * sx,
             wa.top + (i % per + 1) * sy) for i in range(count)]


if __name__ == "__main__" and IS_WIN:
    print(desktop_icon_rects(), file=sys.stdout)
