using System;
using System.Collections.Concurrent;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

namespace DesktopPests;

/// <summary>The notification-area icon: click it for the full menu (handy when every pest is hidden or snoozed).
/// Its hidden window also hears from a second copy of the app being started (and wakes things up), and gets
/// raw mouse input for the input watcher (mouse only, never the keyboard). Godot's own message loop dispatches
/// its messages, so it needs no thread of its own.</summary>
public sealed class Tray
{
    const uint Callback = 0x8000 + 1;          // WM_APP + 1
    public const uint Wake = 0x8000 + 2;       // WM_APP + 2: sent by a second copy of the app being started
    const string ClassName = "DesktopPestsTray";
    readonly App app;
    public bool Ok;
    string tip;
    string balloonAction;
    readonly ConcurrentQueue<string> pending = new();
    IntPtr hwnd, hicon;
    uint taskbarCreated;
    static WndProc proc;          // kept alive for as long as the window exists

    delegate IntPtr WndProc(IntPtr h, uint msg, IntPtr w, IntPtr l);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct WNDCLASSW
    {
        public uint style; public IntPtr lpfnWndProc; public int cbClsExtra, cbWndExtra; public IntPtr hInstance, hIcon, hCursor, hbrBackground;
        public string lpszMenuName, lpszClassName;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct NOTIFYICONDATAW
    {
        public int cbSize; public IntPtr hWnd; public uint uID, uFlags, uCallbackMessage; public IntPtr hIcon;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string szTip;
        public uint dwState, dwStateMask;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string szInfo;
        public uint uVersion;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)] public string szInfoTitle;
        public uint dwInfoFlags; public Guid guidItem; public IntPtr hBalloonIcon;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct RAWINPUTDEVICE { public ushort usUsagePage, usUsage; public uint dwFlags; public IntPtr hwndTarget; }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern ushort RegisterClassW(ref WNDCLASSW wc);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateWindowExW(uint ex, string cls, string name, uint style, int x, int y, int w, int h, IntPtr parent, IntPtr menu, IntPtr inst, IntPtr param);
    [DllImport("user32.dll")] static extern IntPtr DefWindowProcW(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadImageW(IntPtr inst, string name, uint type, int cx, int cy, uint flags);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern uint RegisterWindowMessageW(string s);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool RegisterRawInputDevices(RAWINPUTDEVICE[] d, uint n, uint size);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandleW(string name);
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern bool Shell_NotifyIconW(uint msg, ref NOTIFYICONDATAW d);

    public Tray(App app)
    {
        this.app = app;
        if (!OperatingSystem.IsWindows()) return;
        try
        {
            proc = WindowProc;
            var inst = GetModuleHandleW(null);
            var wc = new WNDCLASSW { lpfnWndProc = Marshal.GetFunctionPointerForDelegate(proc), hInstance = inst, lpszClassName = ClassName };
            RegisterClassW(ref wc);          // fails harmlessly if already registered
            hwnd = CreateWindowExW(0, ClassName, App.Name, 0, 0, 0, 0, 0, IntPtr.Zero, IntPtr.Zero, inst, IntPtr.Zero);
            string ico = IconFile();
            int size = GetSystemMetrics(49);           // SM_CXSMICON
            if (ico != null) hicon = LoadImageW(IntPtr.Zero, ico, 1, size, size, 0x10);   // IMAGE_ICON, LR_LOADFROMFILE
            taskbarCreated = RegisterWindowMessageW("TaskbarCreated");
            Ok = hwnd != IntPtr.Zero && Notify(0);     // NIM_ADD
            // raw mouse input (generic desktop / mouse, RIDEV_INPUTSINK): tells mouse input from keyboard input
            var dev = new[] { new RAWINPUTDEVICE { usUsagePage = 1, usUsage = 2, dwFlags = 0x100, hwndTarget = hwnd } };
            app.Watcher.RawMouse = hwnd != IntPtr.Zero && RegisterRawInputDevices(dev, 1, (uint)Marshal.SizeOf<RAWINPUTDEVICE>());
        }
        catch (Exception e) { Log.Error("tray: " + e.Message); }
    }

    /// <summary>LoadImage needs a real file: copy the icon out of the game's files once.</summary>
    static string IconFile()
    {
        try
        {
            string dst = Path.Combine(Settings.Dir, "app.ico");
            var bytes = Godot.FileAccess.GetFileAsBytes("res://art/app.ico");
            if (bytes.Length == 0) return File.Exists(dst) ? dst : null;
            if (!File.Exists(dst) || new FileInfo(dst).Length != bytes.Length) File.WriteAllBytes(dst, bytes);
            return dst;
        }
        catch { return null; }
    }

    NOTIFYICONDATAW Data() => new()
    {
        cbSize = Marshal.SizeOf<NOTIFYICONDATAW>(), hWnd = hwnd, uID = 1, uFlags = 0x1 | 0x2 | 0x4,    // NIF_MESSAGE | NIF_ICON | NIF_TIP
        uCallbackMessage = Callback, hIcon = hicon, szTip = Trim(tip ?? $"{App.Name} -- click for the menu", 127),
        szInfo = "", szInfoTitle = "",
    };

    static string Trim(string s, int n) => s.Length > n ? s[..n] : s;

    bool Notify(uint action) { var d = Data(); return Shell_NotifyIconW(action, ref d); }

    /// <summary>The hover text (null: the usual).</summary>
    public void SetTip(string text)
    {
        tip = text;
        if (Ok) Notify(1);         // NIM_MODIFY
    }

    /// <summary>A quiet Windows notification from the tray icon (used when no pest is around to say it).
    /// action: "wake" or "back", what clicking the notification does.</summary>
    public bool Balloon(string title, string text, string action = null)
    {
        if (!Ok) return false;
        balloonAction = action;
        try
        {
            var d = Data();
            d.uFlags |= 0x10;                        // NIF_INFO
            d.szInfo = Trim(text, 255);
            d.szInfoTitle = Trim(title, 63);
            d.dwInfoFlags = 0x1 | 0x10;              // NIIF_INFO | NIIF_NOSOUND
            return Shell_NotifyIconW(1, ref d);
        }
        catch (Exception e) { Log.Error("tray balloon: " + e.Message); return false; }
    }

    // Runs inside Godot's own message pump: only note what happened; the main loop acts on it (Drain).
    IntPtr WindowProc(IntPtr h, uint msg, IntPtr w, IntPtr l)
    {
        try
        {
            if (msg == Callback)
            {
                int ev = (int)((long)l & 0xFFFF);
                if (ev == 0x0202) pending.Enqueue("left");           // WM_LBUTTONUP
                else if (ev == 0x0205) pending.Enqueue("menu");      // WM_RBUTTONUP
                else if (ev == 0x0405)                               // NIN_BALLOONUSERCLICK
                {
                    var act = balloonAction;
                    balloonAction = null;
                    if (act != null) pending.Enqueue(act);
                }
                return IntPtr.Zero;
            }
            if (msg == 0x00FF) { app.Watcher.MouseEvent(); return DefWindowProcW(h, msg, w, l); }   // WM_INPUT (mouse only)
            if (msg == Wake) { pending.Enqueue("outside"); return IntPtr.Zero; }
            if (Ok && msg == taskbarCreated) { Notify(0); return IntPtr.Zero; }     // Explorer restarted: put the icon back
        }
        catch (Exception e) { Log.Error("tray msg: " + e.Message); }
        return DefWindowProcW(h, msg, w, l);
    }

    public void Drain()
    {
        while (pending.TryDequeue(out var act))
        {
            try
            {
                if (!app.Released) { app.Splash?.Lift(); continue; }
                switch (act)
                {
                    case "left": if (app.Snoozed()) app.Unsnooze(); else app.OpenTrayMenu(); break;
                    case "menu": app.OpenTrayMenu(); break;
                    case "wake": if (app.Snoozed()) app.Unsnooze(); break;
                    case "back": app.BringAllBack(); break;
                    case "outside": app.WakeFromOutside(); break;
                }
            }
            catch (Exception e) { Log.Error($"tray action {act}: {e}"); }
        }
    }

    public void Remove()
    {
        if (!Ok) return;
        try { Notify(2); DestroyWindow(hwnd); } catch { }     // NIM_DELETE
        Ok = false;
    }

    static Mutex mutex;
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowW(string cls, string title);

    /// <summary>If Desktop Pests is already running (this version or the Python one), ask it to wake up and
    /// return true, so this copy can just exit instead of starting a second set of pests.</summary>
    public static bool AlreadyRunning()
    {
        if (!OperatingSystem.IsWindows()) return false;
        try
        {
            mutex = new Mutex(false, @"Local\DesktopPests.SingleInstance", out bool created);
            if (created) return false;
            var h = FindWindowW(ClassName, null);
            if (h != IntPtr.Zero) { PostMessageW(h, Wake, IntPtr.Zero, IntPtr.Zero); return true; }
        }
        catch (Exception e) { Log.Error("single instance: " + e.Message); }
        return false;
    }
}
