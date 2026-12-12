using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;

namespace DesktopPests;

/// <summary>The Windows calls the app needs. Window positions and window *types* (class names) only: never titles
/// or contents. Every rectangle here is in Windows' own screen coordinates, which is also what the whole app
/// works in (Godot's window positions are measured from a different corner and are only used for placing our
/// own windows).</summary>
public static class Win32
{
    public static readonly bool IsWindows = OperatingSystem.IsWindows();

    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }

    public const int GWL_EXSTYLE = -20, GWL_STYLE = -16;
    public const long WS_EX_TRANSPARENT = 0x20, WS_EX_TOOLWINDOW = 0x80, WS_EX_LAYERED = 0x80000,
        WS_EX_NOACTIVATE = 0x08000000, WS_EX_APPWINDOW = 0x40000, WS_EX_TOPMOST = 0x8;
    public const uint LWA_ALPHA = 0x2;
    public const uint SWP_NOSIZE = 0x1, SWP_NOMOVE = 0x2, SWP_NOZORDER = 0x4, SWP_NOACTIVATE = 0x10, SWP_FRAMECHANGED = 0x20,
        SWP_SHOWWINDOW = 0x40, SWP_NOOWNERZORDER = 0x200;
    public const uint SWP_QUIET = SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE;
    public static readonly IntPtr HWND_TOPMOST = new(-1), HWND_BOTTOM = new(1), HWND_NOTOPMOST = new(-2), HWND_TOP = IntPtr.Zero;

    [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")] static extern IntPtr GetWindowLongPtr(IntPtr h, int i);
    [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")] static extern IntPtr SetWindowLongPtr(IntPtr h, int i, IntPtr v);
    [DllImport("user32.dll")] public static extern bool SetLayeredWindowAttributes(IntPtr h, uint key, byte alpha, uint flags);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int vk);
    [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h, uint cmd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowW(string cls, string title);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowExW(IntPtr parent, IntPtr after, string cls, string title);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] public static extern IntPtr MonitorFromWindow(IntPtr h, uint flags);
    [DllImport("user32.dll")] public static extern IntPtr MonitorFromPoint(POINT p, uint flags);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool GetMonitorInfoW(IntPtr mon, ref MONITORINFO mi);
    delegate bool MonitorEnumProc(IntPtr mon, IntPtr hdc, IntPtr rect, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr clip, MonitorEnumProc cb, IntPtr data);
    delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT r, int size);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int attr, out int v, int size);
    [DllImport("dwmapi.dll", EntryPoint = "DwmGetWindowAttribute")] static extern int DwmGetWindowAttributeInt(IntPtr h, int attr, out int v, int size);
    [DllImport("dwmapi.dll", EntryPoint = "DwmSetWindowAttribute")] public static extern int DwmSetWindowAttributeInt(IntPtr h, int attr, ref int v, int size);
    [DllImport("kernel32.dll")] static extern bool GetSystemPowerStatus(out SYSTEM_POWER_STATUS s);
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LASTINPUTINFO li);
    [DllImport("kernel32.dll")] static extern uint GetTickCount();

    [StructLayout(LayoutKind.Sequential)]
    struct MONITORINFO { public int cbSize; public RECT rcMonitor, rcWork; public uint dwFlags; }
    [StructLayout(LayoutKind.Sequential)]
    struct SYSTEM_POWER_STATUS { public byte ACLineStatus, BatteryFlag, BatteryLifePercent, SystemStatusFlag; public uint BatteryLifeTime, BatteryFullLifeTime; }
    [StructLayout(LayoutKind.Sequential)]
    struct LASTINPUTINFO { public uint cbSize, dwTime; }

    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool attach);
    [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();

    /// <summary>Bring one of our windows to the front and give it focus (see Dialog.Focus).</summary>
    public static void BringToFront(IntPtr h, bool dropTopmost)
    {
        SetWindowPos(h, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
        if (dropTopmost) SetWindowPos(h, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
        var fg = GetForegroundWindow();
        uint fgThread = fg != IntPtr.Zero ? GetWindowThreadProcessId(fg, out _) : 0, me = GetCurrentThreadId();
        bool joined = fgThread != 0 && fgThread != me && AttachThreadInput(me, fgThread, true);
        SetForegroundWindow(h);
        BringWindowToTop(h);
        if (joined) AttachThreadInput(me, fgThread, false);
    }

    // ---- keeping Windows' "your scaling changed" message (WM_DPICHANGED) away from Godot for our overlays. Godot
    // answers it by rescaling the window it thinks it has, after which a per-monitor-aware overlay draws nothing.
    // The overlays are sized and placed in real pixels by us anyway, so they just need putting back in place.
    public delegate IntPtr WndProc(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll", EntryPoint = "CallWindowProcW")] static extern IntPtr CallWindowProc(IntPtr prev, IntPtr h, uint msg, IntPtr w, IntPtr l);
    const uint WM_DPICHANGED = 0x02E0;
    static readonly Dictionary<IntPtr, (IntPtr old, WndProc keep, bool dpi)> dpiHooks = new();
    public static readonly HashSet<IntPtr> DpiMoved = new();       // overlays to put back in place (read each frame)

    /// <summary>Listen to an overlay's window messages: lock, unlock, sleep and wake always, and (dpi) keep the
    /// scaling message from Godot.</summary>
    public static void KeepDpi(IntPtr h, bool dpi = true)
    {
        if (!IsWindows || h == IntPtr.Zero || dpiHooks.ContainsKey(h)) return;
        WndProc proc = (hh, msg, w, l) =>
        {
            if (msg == WM_DPICHANGED && dpiHooks.TryGetValue(hh, out var me) && me.dpi) { lock (DpiMoved) DpiMoved.Add(hh); return IntPtr.Zero; }
            if (msg == 0x02B1)                                  // WM_WTSSESSION_CHANGE: only lock and unlock are read
            {
                long ev = (long)w;
                if (ev == 7) SessionLockNote = true;            // WTS_SESSION_LOCK
                else if (ev == 8) SessionLockNote = false;      // WTS_SESSION_UNLOCK
            }
            else if (msg == 0x0218)                             // WM_POWERBROADCAST: going to sleep, waking up
            {
                long ev = (long)w;
                if (ev == 4) Asleep = true;                     // PBT_APMSUSPEND
                else if (ev is 7 or 0x12) Asleep = false;       // PBT_APMRESUMESUSPEND / PBT_APMRESUMEAUTOMATIC
            }
            return dpiHooks.TryGetValue(hh, out var hk) ? CallWindowProc(hk.old, hh, msg, w, l) : IntPtr.Zero;
        };
        dpiHooks[h] = (GetWindowLongPtr(h, -4), proc, dpi);              // GWLP_WNDPROC: the old one first, then ours
        SetWindowLongPtr(h, -4, Marshal.GetFunctionPointerForDelegate(proc));
        try { if (WTSRegisterSessionNotification(h, 0)) sessionHooked.Add(h); } catch { }   // NOTIFY_FOR_THIS_SESSION
    }

    [DllImport("wtsapi32.dll")] static extern bool WTSRegisterSessionNotification(IntPtr h, int flags);
    [DllImport("wtsapi32.dll")] static extern bool WTSUnRegisterSessionNotification(IntPtr h);
    static readonly HashSet<IntPtr> sessionHooked = new();
    /// <summary>What Windows last told us: locked (true), unlocked (false), or nothing yet (null).</summary>
    public static bool? SessionLockNote;
    /// <summary>Windows said it's going to sleep, and hasn't said it woke up yet.</summary>
    public static bool Asleep;
    /// <summary>Do we hear about locking and unlocking from Windows (so there's no need to check)?</summary>
    public static bool HearsLocks => sessionHooked.Count > 0;

    public static void ForgetDpi(IntPtr h)
    {
        if (!dpiHooks.TryGetValue(h, out var hk)) return;
        if (sessionHooked.Remove(h)) try { WTSUnRegisterSessionNotification(h); } catch { }
        SetWindowLongPtr(h, -4, hk.old);
        dpiHooks.Remove(h);
    }

    public static long GetExStyle(IntPtr h) => (long)GetWindowLongPtr(h, GWL_EXSTYLE);
    public static void SetExStyle(IntPtr h, long v) => SetWindowLongPtr(h, GWL_EXSTYLE, new IntPtr(v));
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode)] static extern bool WTSQuerySessionInformationW(IntPtr server, int session, int cls, out IntPtr buf, out int bytes);
    [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr p);

    [DllImport("user32.dll")] static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool GetUserObjectInformationW(IntPtr h, int index, char[] buf, int len, out int needed);

    /// <summary>Is this computer locked (the lock or sign-in screen is showing)? Only the session's lock state and
    /// the name of the desktop taking input are read, nothing else. Both have to say locked, so a session Windows
    /// merely calls locked (no one at a screen, as on a build machine) isn't silenced. False when it can't tell.</summary>
    public static bool SessionLocked()
    {
        if (!IsWindows) return false;
        try
        {
            // WTSSessionInfoEx (25) → WTSINFOEXW: Level, then SessionId, SessionState, SessionFlags (0 = locked, 1 = unlocked)
            if (!WTSQuerySessionInformationW(IntPtr.Zero, -1, 25, out var buf, out int bytes) || buf == IntPtr.Zero) return false;
            bool wts;
            try { wts = bytes >= 16 && Marshal.ReadInt32(buf, 0) == 1 && Marshal.ReadInt32(buf, 12) == 0; }
            finally { WTSFreeMemory(buf); }
            if (!wts) return false;
            // At the lock screen, input goes to the secure "Winlogon" desktop, which we aren't allowed to open.
            var d = OpenInputDesktop(0, false, 0x0001 /* DESKTOP_READOBJECTS */);
            if (d == IntPtr.Zero) return true;
            try
            {
                var name = new char[64];
                return GetUserObjectInformationW(d, 2 /* UOI_NAME */, name, name.Length * 2, out _)
                    && !new string(name).TrimEnd('\0').Equals("Default", StringComparison.OrdinalIgnoreCase);
            }
            finally { CloseDesktop(d); }
        }
        catch { return false; }
    }

    public static bool MouseDown(int vk = 0x01) => IsWindows && (GetAsyncKeyState(vk) & 0x8000) != 0;

    public static string ClassOf(IntPtr h)
    {
        var sb = new StringBuilder(64);
        GetClassNameW(h, sb, 64);
        return sb.ToString();
    }

    // ---- screen coordinates
    // Godot makes the app "system DPI aware": Windows hands it coordinates scaled for the main monitor, and on a
    // monitor with different scaling those don't match the real pixels (and gaps or overlaps appear between
    // monitors). So everything the app measures or places on screen (monitors, windows, the cursor, the desktop
    // icons, our own overlays) goes through Windows in real pixels, per-monitor aware just for those calls; only
    // the windows Godot positions itself (the Den, menus, bubbles) use Godot's coordinates, via Overlays.GodotPos.

    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr ctx);
    static bool noDpiContexts;

    /// <summary>While alive, this thread's Windows calls use one coordinate space (see Physical / AppScaled).</summary>
    public readonly struct DpiScope : IDisposable
    {
        readonly IntPtr old;
        public DpiScope(IntPtr ctx)
        {
            old = IntPtr.Zero;
            if (!IsWindows || noDpiContexts) return;
            try { old = SetThreadDpiAwarenessContext(ctx); }
            catch (EntryPointNotFoundException) { noDpiContexts = true; }     // before Windows 10 1607: one space anyway
        }
        public void Dispose() { if (old != IntPtr.Zero) SetThreadDpiAwarenessContext(old); }
    }
    /// <summary>"Sharp on every monitor": the main thread is put in per-monitor mode (v2) for good, before any of our
    /// windows exist, so every window it makes and every call Godot makes on it uses real pixels. (Switching it
    /// only around each overlay's creation left Godot handling those windows in the main monitor's scaling, and on
    /// a monitor scaled differently they drew nothing.)</summary>
    public static bool ThreadPerMonitor { get; private set; }

    public static bool MakeThreadPerMonitor()
    {
        if (!IsWindows || noDpiContexts) return false;
        try { ThreadPerMonitor = SetThreadDpiAwarenessContext(new IntPtr(-4)) != IntPtr.Zero; }
        catch (EntryPointNotFoundException) { noDpiContexts = true; }
        return ThreadPerMonitor;
    }

    /// <summary>Real screen pixels on every monitor (per-monitor aware v2).</summary>
    public static DpiScope Physical() => new(new IntPtr(-4));
    /// <summary>The coordinates Godot's own window positions use (system aware).</summary>
    public static DpiScope AppScaled() => new(new IntPtr(ThreadPerMonitor ? -4 : -2));     // per-monitor thread: Godot places windows in real pixels too

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern int GetCurrentPackageFullName(ref uint length, StringBuilder name);

    /// <summary>Running from an MSIX package (the Microsoft Store build)?</summary>
    public static bool IsPackaged()
    {
        if (!IsWindows) return false;
        try { uint n = 0; return GetCurrentPackageFullName(ref n, null) != 15700; }      // 15700: APPMODEL_ERROR_NO_PACKAGE
        catch { return false; }
    }

    /// <summary>A window's visible frame (without the invisible resize borders), in real screen pixels.</summary>
    public static RECT FrameOf(IntPtr h)
    {
        using var _ = Physical();
        if (DwmGetWindowAttribute(h, 9, out RECT r, Marshal.SizeOf<RECT>()) != 0) GetWindowRect(h, out r);    // DWM's frame is always real pixels
        return r;
    }

    /// <summary>A window's rectangle in real screen pixels.</summary>
    public static bool WindowRect(IntPtr h, out RECT r)
    {
        using var _ = Physical();
        return GetWindowRect(h, out r);
    }

    /// <summary>Move/size a window, in real screen pixels.</summary>
    public static bool PlaceWindow(IntPtr h, IntPtr after, int x, int y, int w, int hgt, uint flags)
    {
        using var _ = Physical();
        return SetWindowPos(h, after, x, y, w, hgt, flags);
    }

    public static Godot.Vector2 Cursor()
    {
        using var _ = Physical();
        if (IsWindows && GetCursorPos(out var p)) return new Godot.Vector2(p.X, p.Y);
        return Godot.DisplayServer.MouseGetPosition();
    }

    /// <summary>Each monitor in real pixels and in Godot's coordinates, in the same order.</summary>
    public static List<(RECT phys, RECT godot)> MonitorPairs()
    {
        var list = new List<(RECT, RECT)>();
        if (!IsWindows) return list;
        var handles = new List<IntPtr>();
        using (Physical()) EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (m, hdc, r, d) => { handles.Add(m); return true; }, IntPtr.Zero);
        foreach (var m in handles)
        {
            var a = new MONITORINFO { cbSize = Marshal.SizeOf<MONITORINFO>() };
            var b = new MONITORINFO { cbSize = Marshal.SizeOf<MONITORINFO>() };
            using (Physical()) GetMonitorInfoW(m, ref a);
            using (AppScaled()) GetMonitorInfoW(m, ref b);
            list.Add((a.rcMonitor, b.rcMonitor));
        }
        return list;
    }

    /// <summary>Seconds since the last keyboard or mouse input anywhere (GetLastInputInfo).</summary>
    public static double IdleSeconds()
    {
        if (!IsWindows) return 0;
        var li = new LASTINPUTINFO { cbSize = (uint)Marshal.SizeOf<LASTINPUTINFO>() };
        if (!GetLastInputInfo(ref li)) return 0;
        return unchecked(GetTickCount() - li.dwTime) / 1000.0;
    }

    public static uint LastInputTick()
    {
        if (!IsWindows) return 0;
        var li = new LASTINPUTINFO { cbSize = (uint)Marshal.SizeOf<LASTINPUTINFO>() };
        return GetLastInputInfo(ref li) ? li.dwTime : 0;
    }

    /// <summary>Work areas (screen minus taskbar) of every monitor, and which one is the main monitor.</summary>
    /// <summary>Every monitor's work area and full rectangle, in real screen pixels.</summary>
    public static List<(RECT work, RECT mon, bool primary)> Monitors()
    {
        var list = new List<(RECT, RECT, bool)>();
        if (!IsWindows) return list;
        using var _ = Physical();
        EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (m, hdc, r, d) =>
        {
            var mi = new MONITORINFO { cbSize = Marshal.SizeOf<MONITORINFO>() };
            if (GetMonitorInfoW(m, ref mi)) list.Add((mi.rcWork, mi.rcMonitor, (mi.dwFlags & 1) != 0));
            return true;
        }, IntPtr.Zero);
        return list;
    }

    [DllImport("user32.dll")] static extern IntPtr GetThreadDpiAwarenessContext();
    [DllImport("user32.dll")] static extern int GetAwarenessFromDpiAwarenessContext(IntPtr c);
    [DllImport("user32.dll")] static extern IntPtr GetWindowDpiAwarenessContext(IntPtr h);
    [DllImport("user32.dll")] static extern bool AreDpiAwarenessContextsEqual(IntPtr a, IntPtr b);
    [DllImport("user32.dll")] static extern uint GetDpiForSystem();
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll", EntryPoint = "GetClientRect")] static extern bool GetClientRectRaw(IntPtr h, out RECT r);
    public static uint WindowDpi(IntPtr h) { try { return IsWindows && h != IntPtr.Zero ? GetDpiForWindow(h) : 0; } catch { return 0; } }
    public static (int w, int h) ClientSize(IntPtr h)
    {
        if (!IsWindows || h == IntPtr.Zero) return (0, 0);
        using var _ = Physical();
        return GetClientRectRaw(h, out var r) ? (r.Right - r.Left, r.Bottom - r.Top) : (0, 0);
    }
    [DllImport("shcore.dll")] static extern int GetDpiForMonitor(IntPtr m, int type, out uint x, out uint y);

    /// <summary>Tests: how Windows treats this app's coordinates (unaware / system / per-monitor, v2 or not), and each
    /// monitor's scaling.</summary>
    public static Dictionary<string, object> DpiInfo(IntPtr someWindow)
    {
        var d = new Dictionary<string, object>();
        if (!IsWindows) return d;
        try
        {
            var c = GetThreadDpiAwarenessContext();
            d["thread"] = GetAwarenessFromDpiAwarenessContext(c);
            d["thread_v2"] = AreDpiAwarenessContextsEqual(c, new IntPtr(-4));
            if (someWindow != IntPtr.Zero)
            {
                var w = GetWindowDpiAwarenessContext(someWindow);
                d["window"] = GetAwarenessFromDpiAwarenessContext(w);
                d["window_v2"] = AreDpiAwarenessContextsEqual(w, new IntPtr(-4));
                d["window_dpi"] = GetDpiForWindow(someWindow);
            }
            d["system_dpi"] = GetDpiForSystem();
            var mons = new List<object>();
            EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (m, hdc, r, x) =>
            {
                var mi = new MONITORINFO { cbSize = Marshal.SizeOf<MONITORINFO>() };
                GetMonitorInfoW(m, ref mi);
                GetDpiForMonitor(m, 0, out uint dx, out _);
                mons.Add(new { rect = new[] { mi.rcMonitor.Left, mi.rcMonitor.Top, mi.rcMonitor.Right, mi.rcMonitor.Bottom }, dpi = dx });
                return true;
            }, IntPtr.Zero);
            d["monitors"] = mons;
        }
        catch (Exception e) { d["error"] = e.Message; }
        return d;
    }

    /// <summary>How round a window's top corners are, in real pixels: Windows 11 rounds them (8 px at 100%
    /// scaling), unless the window is maximized; Windows 10 doesn't.</summary>
    public static float CornerRadius(IntPtr h)
    {
        if (!IsWindows || Environment.OSVersion.Version.Build < 22000) return 0;
        try
        {
            if (IsZoomed(h)) return 0;
            if (DwmGetWindowAttribute(h, 33, out int pref, 4) == 0 && pref == 1) return 0;    // DWMWA_WINDOW_CORNER_PREFERENCE: do not round
            uint dpi = GetDpiForWindow(h);
            return 8f * (dpi == 0 ? 96 : dpi) / 96f;
        }
        catch (Exception) { return 0; }
    }

    public static bool OnBattery()
    {
        if (!IsWindows) return false;
        return GetSystemPowerStatus(out var s) && (s.ACLineStatus == 0 || s.SystemStatusFlag == 1);
    }

    static readonly HashSet<string> ShellClasses = new() {
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
        "Windows.UI.Core.CoreWindow", "ApplicationManager_ImmersiveShellWindow", "XamlExplorerHostIslandWindow",
        "TopLevelWindowForOverflowXamlIsland",
    };
    public static bool IsShell(IntPtr h) => ShellClasses.Contains(ClassOf(h));

    /// <summary>The on-screen frame of every visible app window, front to back (screen rectangles). Of our own
    /// windows only the real ones count (the Pest Den and the other dialogs, which have a taskbar button); the
    /// see-through overlays, weather layers and touch layer don't. Only positions are read.</summary>
    public static List<(IntPtr h, RECT r)> VisibleWindows(uint ownPid, int minW = 80, int minH = 40)
    {
        var list = new List<(IntPtr, RECT)>();
        if (!IsWindows) return list;
        using var _ = Physical();
        var cls = new StringBuilder(64);
        EnumWindows((h, _) =>
        {
            if (!IsWindowVisible(h) || IsIconic(h)) return true;
            GetWindowThreadProcessId(h, out uint pid);
            long ex = GetExStyle(h);
            if (pid == ownPid && (ex & WS_EX_APPWINDOW) == 0) return true;
            if (DwmGetWindowAttributeInt(h, 14, out int cloaked, 4) == 0 && cloaked != 0) return true;   // DWMWA_CLOAKED
            if ((ex & WS_EX_TOOLWINDOW) != 0 && (ex & WS_EX_APPWINDOW) == 0) return true;
            cls.Clear();
            GetClassNameW(h, cls, 64);
            if (ShellClasses.Contains(cls.ToString())) return true;
            var r = FrameOf(h);
            if (r.Right - r.Left < minW || r.Bottom - r.Top < minH) return true;
            list.Add((h, r));
            return true;
        }, IntPtr.Zero);
        return list;
    }

    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr h, uint affinity);
    [DllImport("user32.dll")] static extern bool GetWindowDisplayAffinity(IntPtr h, out uint affinity);

    /// <summary>Leave a window out of screen captures (OBS display capture, screen sharing, screenshots) while it
    /// stays on screen for you (WDA_EXCLUDEFROMCAPTURE, Windows 10 2004 and later), or put it back.</summary>
    public static void SetExcludedFromCapture(IntPtr h, bool hide)
    {
        if (!IsWindows || h == IntPtr.Zero) return;
        uint want = hide ? 0x11u : 0u;
        if (GetWindowDisplayAffinity(h, out var cur) && cur == want) return;
        SetWindowDisplayAffinity(h, want);
    }

    public static bool ExcludedFromCapture(IntPtr h) => IsWindows && GetWindowDisplayAffinity(h, out var cur) && cur == 0x11;

    /// <summary>Every top-level window of ours.</summary>
    public static List<IntPtr> OwnTopWindows(uint ownPid)
    {
        var list = new List<IntPtr>();
        if (!IsWindows) return list;
        EnumWindows((h, _) => { GetWindowThreadProcessId(h, out uint pid); if (pid == ownPid) list.Add(h); return true; }, IntPtr.Zero);
        return list;
    }

    static readonly string[] NotACall = { "obs64.exe", "obs32.exe", "obs-studio", "streamlabs", "xsplit", "voicemeeter", "nvidia broadcast", "elgato", "desktoppests" };

    /// <summary>Is the camera or a microphone in use right now (a call or meeting)? Windows keeps, per app, when it
    /// last started and stopped using them; a stop time of 0 means "now". Only that is read. Streaming apps
    /// (OBS and the like keep the mic open all the time) don't count.</summary>
    public static bool CameraOrMicInUse()
    {
        if (!OperatingSystem.IsWindows()) return false;
        try
        {
            foreach (var cap in new[] { "webcam", "microphone" })
            {
                using var root = Microsoft.Win32.Registry.CurrentUser.OpenSubKey($@"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\{cap}");
                if (root == null) continue;
                foreach (var name in root.GetSubKeyNames())
                {
                    using var k = root.OpenSubKey(name);
                    if (k == null) continue;
                    if (name == "NonPackaged")
                    {
                        foreach (var n2 in k.GetSubKeyNames())
                        {
                            using var k2 = k.OpenSubKey(n2);
                            if (k2 != null && InUse(n2, k2)) return true;
                        }
                    }
                    else if (InUse(name, k)) return true;
                }
            }
        }
        catch { }
        return false;
    }

    static bool InUse(string app, Microsoft.Win32.RegistryKey k)
    {
        if (!OperatingSystem.IsWindows()) return false;
        string lower = app.ToLowerInvariant();
        if (NotACall.Any(lower.Contains)) return false;
        try
        {
            long start = Convert.ToInt64(k.GetValue("LastUsedTimeStart") ?? 0L), stop = Convert.ToInt64(k.GetValue("LastUsedTimeStop") ?? -1L);
            return start > 0 && stop == 0;
        }
        catch { return false; }
    }

    /// <summary>The program name of the window in front (e.g. "Code" for code.exe), for the music's per-app vibes.
    /// Only the process name is read: never a window title or contents. Null for our own windows or if unknown.</summary>
    public static string ForegroundProcessName(uint ownPid)
    {
        if (!IsWindows) return null;
        var h = GetForegroundWindow();
        if (h == IntPtr.Zero) return null;
        GetWindowThreadProcessId(h, out uint pid);
        if (pid == 0 || pid == ownPid) return null;
        try { return System.Diagnostics.Process.GetProcessById((int)pid).ProcessName; }
        catch { return null; }
    }

    /// <summary>The program names of the apps with windows open now (for picking one in a music rule; names only).</summary>
    public static List<string> OpenAppNames(uint ownPid)
    {
        var names = new SortedSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var (h, _) in VisibleWindows(ownPid))
        {
            GetWindowThreadProcessId(h, out uint pid);
            if (pid == ownPid) continue;
            try { names.Add(System.Diagnostics.Process.GetProcessById((int)pid).ProcessName); } catch { }
        }
        return new List<string>(names);
    }

    /// <summary>If the foreground window is a full-screen app (game, video, slideshow), its monitor; else null.</summary>
    public static RECT? FullscreenMonitor(uint ownPid)
    {
        if (!IsWindows) return null;
        var h = GetForegroundWindow();
        if (h == IntPtr.Zero || !IsWindowVisible(h)) return null;
        GetWindowThreadProcessId(h, out uint pid);
        if (pid == ownPid || IsShell(h)) return null;
        using var _ = Physical();
        if (!GetWindowRect(h, out var r)) return null;
        var mi = new MONITORINFO { cbSize = Marshal.SizeOf<MONITORINFO>() };
        if (!GetMonitorInfoW(MonitorFromWindow(h, 2), ref mi)) return null;
        var m = mi.rcMonitor;
        bool covers = r.Left <= m.Left && r.Top <= m.Top && r.Right >= m.Right && r.Bottom >= m.Bottom;
        if (covers && !IsZoomed(h)) return m;
        return null;
    }

    /// <summary>Is the window you're using maximised or full-screen over this area? (Near-camera weather hides.)</summary>
    public static bool ForegroundCovers(Area a, uint ownPid)
    {
        if (!IsWindows) return false;
        var h = GetForegroundWindow();
        if (h == IntPtr.Zero) return false;
        GetWindowThreadProcessId(h, out uint pid);
        if (pid == ownPid || IsShell(h)) return false;
        var r = FrameOf(h);
        return r.Left <= a.L + 8 && r.Top <= a.T + 8 && r.Right >= a.R - 8 && r.Bottom >= a.B - 8;
    }

    /// <summary>The window holding the desktop icons (Progman, or a WorkerW on some setups).</summary>
    public static IntPtr DesktopIconsWindow()
    {
        if (!IsWindows) return IntPtr.Zero;
        var progman = FindWindowW("Progman", null);
        if (progman != IntPtr.Zero && FindWindowExW(progman, IntPtr.Zero, "SHELLDLL_DefView", null) != IntPtr.Zero) return progman;
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, _) =>
        {
            if (FindWindowExW(h, IntPtr.Zero, "SHELLDLL_DefView", null) != IntPtr.Zero) { found = h; return false; }
            return true;
        }, IntPtr.Zero);
        return found != IntPtr.Zero ? found : progman;
    }

    /// <summary>Behind-windows mode: put these windows just above the desktop icons, below every app window, in
    /// this order from top to bottom, without activating or raising anything.</summary>
    public static void StackOnDesktop(IList<IntPtr> wins)
    {
        if (!IsWindows || wins.Count == 0) return;
        var anchor = DesktopIconsWindow();
        if (anchor == IntPtr.Zero)
        {
            foreach (var h in wins) SetWindowPos(h, HWND_BOTTOM, 0, 0, 0, 0, SWP_QUIET);
            return;
        }
        var below = anchor;
        for (int i = wins.Count - 1; i >= 0; i--)
        {
            var h = wins[i];
            var above = GetWindow(below, 3);            // GW_HWNDPREV
            if (above != h) SetWindowPos(h, above, 0, 0, 0, 0, SWP_QUIET);
            below = h;
        }
    }
}

/// <summary>A screen rectangle (left, top, right, bottom) in Windows coordinates: a monitor's work area.</summary>
public readonly record struct Area(float L, float T, float R, float B)
{
    public float W => R - L;
    public float H => B - T;
    public float Cx => (L + R) / 2;
    public bool Contains(float x, float y) => x >= L && x < R && y >= T && y < B;
    public static Area Of(Win32.RECT r) => new(r.Left, r.Top, r.Right, r.Bottom);
    public override string ToString() => $"({L},{T},{R},{B})";
}
