using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace DesktopPests;

/// <summary>Where are the desktop icons? (So the weather can stay out of their way.) Asks the desktop's own
/// folder view for each icon's position, the documented way (IShellWindows -> the desktop browser ->
/// IFolderView::GetItemPosition). Read-only, and positions only: it never asks what the icons are called or
/// what they point to.</summary>
public static unsafe class DesktopIcons
{
    const int Pad = 4;
    [DllImport("ole32.dll")] static extern int CoInitializeEx(IntPtr r, uint flags);
    [DllImport("ole32.dll")] static extern int CoCreateInstance(ref Guid clsid, IntPtr outer, uint ctx, ref Guid iid, out IntPtr o);
    [DllImport("ole32.dll")] static extern void CoTaskMemFree(IntPtr p);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref Win32.POINT p);

    static Guid CLSID_ShellWindows = new("9BA05972-F6A8-11CF-A442-00A0C90A8F39");
    static Guid IID_IShellWindows = new("85CB6900-4D95-11CF-960C-0080C7F4EE85");
    static Guid IID_IServiceProvider = new("6D5140C1-7436-11CE-8034-00AA006009FA");
    static Guid SID_STopLevelBrowser = new("4C96BE40-915C-11CF-99D3-00AA004AE837");
    static Guid IID_IShellBrowser = new("000214E2-0000-0000-C000-000000000046");
    static Guid IID_IFolderView = new("CDE725B0-CCC9-4519-917E-325D72FAB4CE");
    static Guid IID_IEnumIDList = new("000214F2-0000-0000-C000-000000000046");

    static IntPtr Slot(IntPtr obj, int i) => (*(IntPtr**)obj)[i];
    static void Release(IntPtr o) { if (o != IntPtr.Zero) ((delegate* unmanaged[Stdcall]<IntPtr, uint>)Slot(o, 2))(o); }
    static void Check(int hr, string what) { if (hr < 0) throw new Exception($"{what} failed: 0x{hr:x8}"); }

    static IntPtr QI(IntPtr o, Guid iid)
    {
        IntPtr outp;
        Check(((delegate* unmanaged[Stdcall]<IntPtr, Guid*, IntPtr*, int>)Slot(o, 0))(o, &iid, &outp), "QueryInterface");
        return outp;
    }

    static IntPtr ListView()
    {
        IntPtr desk = Win32.DesktopIconsWindow();
        if (desk == IntPtr.Zero) return IntPtr.Zero;
        var dv = Win32.FindWindowExW(desk, IntPtr.Zero, "SHELLDLL_DefView", null);
        return dv == IntPtr.Zero ? IntPtr.Zero : Win32.FindWindowExW(dv, IntPtr.Zero, "SysListView32", null);
    }

    /// <summary>Screen rectangles of the desktop icons; empty if hidden; null if it can't tell.</summary>
    public static List<Area> Rects()
    {
        if (!OperatingSystem.IsWindows()) return null;
        try
        {
            var lv = ListView();
            if (lv == IntPtr.Zero) return null;
            if (!Win32.IsWindowVisible(lv)) return new List<Area>();      // "Show desktop icons" is off
            return Exact(lv);
        }
        catch (Exception e) { Log.Error("icon positions: " + e.Message); return null; }
    }

    static List<Area> Exact(IntPtr lv)
    {
        using var _ = Win32.Physical();         // Explorer places icons in real pixels
        CoInitializeEx(IntPtr.Zero, 2);
        Check(CoCreateInstance(ref CLSID_ShellWindows, IntPtr.Zero, 4, ref IID_IShellWindows, out var sw), "ShellWindows");
        IntPtr disp = IntPtr.Zero, sp = IntPtr.Zero, browser = IntPtr.Zero, view = IntPtr.Zero, fv = IntPtr.Zero, en = IntPtr.Zero;
        try
        {
            var loc = stackalloc byte[24]; loc[0] = 3;          // VARIANT VT_I4 = CSIDL_DESKTOP (0)
            var empty = stackalloc byte[24];
            int hwnd;
            // IShellWindows::FindWindowSW(loc, root, SWC_DESKTOP, &hwnd, SWFO_NEEDDISPATCH, &disp)
            Check(((delegate* unmanaged[Stdcall]<IntPtr, byte*, byte*, int, int*, int, IntPtr*, int>)Slot(sw, 15))(sw, loc, empty, 8, &hwnd, 1, &disp), "FindWindowSW");
            if (disp == IntPtr.Zero) return null;
            sp = QI(disp, IID_IServiceProvider);
            var sid = SID_STopLevelBrowser; var iidB = IID_IShellBrowser;
            Check(((delegate* unmanaged[Stdcall]<IntPtr, Guid*, Guid*, IntPtr*, int>)Slot(sp, 3))(sp, &sid, &iidB, &browser), "QueryService");
            Check(((delegate* unmanaged[Stdcall]<IntPtr, IntPtr*, int>)Slot(browser, 15))(browser, &view), "QueryActiveShellView");
            fv = QI(view, IID_IFolderView);
            Win32.POINT spacing;
            Check(((delegate* unmanaged[Stdcall]<IntPtr, Win32.POINT*, int>)Slot(fv, 12))(fv, &spacing), "GetSpacing");
            var iidE = IID_IEnumIDList;
            Check(((delegate* unmanaged[Stdcall]<IntPtr, uint, Guid*, IntPtr*, int>)Slot(fv, 8))(fv, 2, &iidE, &en), "Items");
            var origin = new Win32.POINT();
            ClientToScreen(lv, ref origin);
            var rects = new List<Area>();
            for (int i = 0; i < 2000; i++)
            {
                IntPtr pidl; uint fetched;
                int hr = ((delegate* unmanaged[Stdcall]<IntPtr, uint, IntPtr*, uint*, int>)Slot(en, 3))(en, 1, &pidl, &fetched);
                if (hr != 0 || fetched == 0) break;
                try
                {
                    Win32.POINT pt;
                    if (((delegate* unmanaged[Stdcall]<IntPtr, IntPtr, Win32.POINT*, int>)Slot(fv, 11))(fv, pidl, &pt) >= 0)
                    {
                        int x = origin.X + pt.X, y = origin.Y + pt.Y;
                        rects.Add(new Area(x - Pad, y - Pad, x + spacing.X + Pad, y + spacing.Y + Pad));
                    }
                }
                finally { CoTaskMemFree(pidl); }
            }
            return rects;
        }
        finally
        {
            Release(en); Release(fv); Release(view); Release(browser); Release(sp); Release(disp); Release(sw);
        }
    }
}
