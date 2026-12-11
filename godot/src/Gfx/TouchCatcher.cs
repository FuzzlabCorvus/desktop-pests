using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Godot;

namespace DesktopPests;

/// <summary>Makes touch screens work. The overlays let clicks through except where the mouse pointer is over one
/// of our things, and they find that out by watching the pointer, but a finger has no hover: the first touch would
/// fall through to the desktop. So on a PC with touch, each overlay gets a companion: an invisible window (alpha
/// 1/255) owned by the overlay, so it always sits just above it, shaped to the pixels of our things. A touch on a
/// pest lands on it and goes to the same click handling the mouse uses. When the mouse already has the overlay
/// clickable, the companion steps aside (HTTRANSPARENT) and the overlay takes the click, as before. Everything
/// else on screen is outside its shape, so it never gets in the way.</summary>
public sealed class TouchCatcher
{
    const int Grid = 3;                       // the shape follows the pictures to within 3 pixels
    static WndProc proc;
    static bool registered;
    static readonly Dictionary<IntPtr, TouchCatcher> byHwnd = new();
    static readonly Dictionary<Frame, List<(int x, int y, int w, int h)>> shapes = new();
    delegate IntPtr WndProc(IntPtr h, uint msg, IntPtr w, IntPtr l);

    readonly Overlay ov;
    public IntPtr Hwnd { get; private set; }
    Win32.RECT at;
    readonly List<(int, int, int, int)> lastRects = new(), rects = new();
    bool shapeEmpty = true;

    /// <summary>On, when Windows reports touch (or a pen); the "touch" setting can force it on or off.</summary>
    public static bool Wanted()
    {
        if (!Win32.IsWindows) return false;
        string mode = Settings.Str("touch", "auto");
        if (mode == "on" || Main.Args.ContainsKey("touch")) return true;
        if (mode == "off") return false;
        int dig = GetSystemMetrics(94);                       // SM_DIGITIZER
        return (dig & 0x80) != 0 && (dig & 0x05) != 0 || GetSystemMetrics(95) > 0;   // ready, and touch or pen; SM_MAXIMUMTOUCHES
    }

    public TouchCatcher(Overlay ov)
    {
        this.ov = ov;
        var inst = GetModuleHandleW(null);
        if (!registered)
        {
            proc = Proc;
            var wc = new WNDCLASSW { style = 0x0008, lpfnWndProc = Marshal.GetFunctionPointerForDelegate(proc), hInstance = inst, lpszClassName = "DesktopPestsTouch" };   // CS_DBLCLKS
            RegisterClassW(ref wc);
            registered = true;
        }
        Win32.WindowRect(ov.Hwnd, out at);
        // owned by the overlay: always just above it, in front or behind like it; not in the taskbar or Alt+Tab
        using var dpi = Overlay.NativeDpi ? Win32.Physical() : default;      // like its overlay: never stretched
        Hwnd = CreateWindowExW((uint)(Win32.WS_EX_LAYERED | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE), "DesktopPestsTouch", "", 0x80000000,   // WS_POPUP
            at.Left, at.Top, at.Right - at.Left, at.Bottom - at.Top, ov.Hwnd, IntPtr.Zero, inst, IntPtr.Zero);
        if (Hwnd == IntPtr.Zero) return;
        Win32.PlaceWindow(Hwnd, IntPtr.Zero, at.Left, at.Top, at.Right - at.Left, at.Bottom - at.Top, 0x0010 | 0x0004 | 0x0200);   // real pixels
        byHwnd[Hwnd] = this;
        Win32.SetLayeredWindowAttributes(Hwnd, 0, 1, Win32.LWA_ALPHA);
        SetWindowRgn(Hwnd, CreateRectRgn(0, 0, 0, 0), false);           // no shape until there's something to touch
        ShowWindow(Hwnd, 4);                                            // SW_SHOWNOACTIVATE
    }

    public void Free()
    {
        if (Hwnd == IntPtr.Zero) return;
        byHwnd.Remove(Hwnd);
        DestroyWindow(Hwnd);
        Hwnd = IntPtr.Zero;
    }

    /// <summary>Every frame: follow the overlay, and reshape to the things on it (only when they changed).</summary>
    public void Update(IReadOnlyList<Thing> things, bool menuOpen)
    {
        if (Hwnd == IntPtr.Zero) return;
        if (Win32.WindowRect(ov.Hwnd, out var r) && (r.Left != at.Left || r.Top != at.Top || r.Right != at.Right || r.Bottom != at.Bottom))
        {
            at = r;
            Win32.PlaceWindow(Hwnd, IntPtr.Zero, r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top, 0x0010 | 0x0004 | 0x0200);   // NOACTIVATE|NOZORDER|NOOWNERZORDER
            lastRects.Clear(); lastRects.Add((-1, -1, -1, -1));
        }
        rects.Clear();
        if (!menuOpen)
            foreach (var t in things)
            {
                if (t.Ov != ov || !t.Visible || !t.Interactive || t.Node == null || !t.Node.IsVisibleInTree()) continue;
                int ox = (int)MathF.Round((t.X - at.Left) * ov.Scale.X), oy = (int)MathF.Round((t.Y - at.Top) * ov.Scale.Y);
                if (t is SpriteWin sw && sw.Img != null)
                    foreach (var (x, y, w, h) in Shape(sw.Img)) rects.Add((ox + x, oy + y, w, h));
                else
                    rects.Add((ox, oy, t.W, t.H));
            }
        if (rects.Count == lastRects.Count && Same()) return;
        lastRects.Clear(); lastRects.AddRange(rects);
        Reshape();
    }

    bool Same()
    {
        for (int i = 0; i < rects.Count; i++) if (rects[i] != lastRects[i]) return false;
        return true;
    }

    /// <summary>A picture's opaque pixels as rows of runs, Grid pixels tall (cached per frame of animation).</summary>
    static List<(int, int, int, int)> Shape(Frame f)
    {
        if (shapes.TryGetValue(f, out var s)) return s;
        s = new List<(int, int, int, int)>();
        int W = f.W, H = f.H;
        for (int y = 0; y < H; y += Grid)
        {
            int run = -1;
            for (int x = 0; x <= W; x += Grid)
            {
                bool hit = x < W && f.Hit(x + Grid / 2f, y + Grid / 2f, 1);
                if (hit && run < 0) run = x;
                else if (!hit && run >= 0) { s.Add((run, y, x - run, Grid)); run = -1; }
            }
        }
        if (shapes.Count > 4000) shapes.Clear();
        shapes[f] = s;
        return s;
    }

    void Reshape()
    {
        IntPtr rgn;
        if (rects.Count == 0) rgn = CreateRectRgn(0, 0, 0, 0);
        else
        {
            // one call for all the rectangles: an RGNDATA header (32 bytes) followed by the RECTs
            var data = new int[8 + rects.Count * 4];
            int minX = int.MaxValue, minY = int.MaxValue, maxX = int.MinValue, maxY = int.MinValue;
            for (int i = 0; i < rects.Count; i++)
            {
                var (x, y, w, h) = rects[i];
                int k = 8 + i * 4;
                data[k] = x; data[k + 1] = y; data[k + 2] = x + w; data[k + 3] = y + h;
                minX = Math.Min(minX, x); minY = Math.Min(minY, y); maxX = Math.Max(maxX, x + w); maxY = Math.Max(maxY, y + h);
            }
            data[0] = 32; data[1] = 1; data[2] = rects.Count; data[3] = rects.Count * 16;   // dwSize, RDH_RECTANGLES, nCount, nRgnSize
            data[4] = minX; data[5] = minY; data[6] = maxX; data[7] = maxY;
            rgn = ExtCreateRegion(IntPtr.Zero, (uint)(data.Length * 4), data);
            if (rgn == IntPtr.Zero) return;
        }
        if (SetWindowRgn(Hwnd, rgn, false) == 0) DeleteObject(rgn);     // on success the window owns it
        shapeEmpty = rects.Count == 0;
    }

    public bool HasShape => !shapeEmpty;

    static IntPtr Proc(IntPtr h, uint msg, IntPtr w, IntPtr l)
    {
        if (!byHwnd.TryGetValue(h, out var me)) return DefWindowProcW(h, msg, w, l);
        try
        {
            switch (msg)
            {
                case 0x0084:                                            // WM_NCHITTEST: the mouse has the overlay clickable already? then it takes this
                    return me.ov.Clickable ? (IntPtr)(-1) : (IntPtr)1;  // HTTRANSPARENT : HTCLIENT
                case 0x0021: return (IntPtr)3;                          // WM_MOUSEACTIVATE: MA_NOACTIVATE
                case 0x024B: return (IntPtr)3;                          // WM_POINTERACTIVATE: PA_NOACTIVATE
                case 0x0020: return (IntPtr)1;                          // WM_SETCURSOR: leave the cursor alone
                case 0x0201: case 0x0203:                               // WM_LBUTTONDOWN, WM_LBUTTONDBLCLK
                {
                    var p = me.ScreenPoint(l);
                    me.ov.SetClickable(true);                           // what follows (the drag, the release) can go to the overlay
                    var o = Overlays.I;
                    if (o == null) return IntPtr.Zero;
                    o.MouseButton(Godot.MouseButton.Left, true, p, msg == 0x0203);
                    if (o.Pressed != null) { o.TouchPress = true; o.TouchAlive(); SetCapture(h); }   // the rest of this touch comes here
                    Main.Event("touch press");
                    return IntPtr.Zero;
                }
                case 0x0200:                                            // WM_MOUSEMOVE: the finger moving (a drag)
                    if (Overlays.I is { TouchPress: true } om) { om.TouchAlive(); om.Follow(me.ScreenPoint(l)); }
                    break;
                case 0x0202:                                            // WM_LBUTTONUP
                    ReleaseCapture();
                    Overlays.I?.MouseButton(Godot.MouseButton.Left, false, me.ScreenPoint(l), false);
                    return IntPtr.Zero;
                case 0x0204:                                            // WM_RBUTTONDOWN (a touch press-and-hold arrives as a right click)
                    me.ov.SetClickable(true);
                    Overlays.I?.MouseButton(Godot.MouseButton.Right, true, me.ScreenPoint(l), false);
                    return IntPtr.Zero;
                case 0x0205: return IntPtr.Zero;                        // WM_RBUTTONUP
                case 0x000F:                                            // WM_PAINT: nothing to draw
                    ValidateRect(h, IntPtr.Zero);
                    return IntPtr.Zero;
                case 0x0014: return (IntPtr)1;                          // WM_ERASEBKGND
            }
        }
        catch (Exception e) { Log.Error("touch: " + e); }
        return DefWindowProcW(h, msg, w, l);
    }

    Vector2 ScreenPoint(IntPtr l)
    {
        long v = l.ToInt64();
        int x = (short)(v & 0xFFFF), y = (short)((v >> 16) & 0xFFFF);
        return new Vector2(at.Left + x / ov.Scale.X, at.Top + y / ov.Scale.Y);     // the window's pixels -> real ones
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct WNDCLASSW
    {
        public uint style; public IntPtr lpfnWndProc; public int cbClsExtra, cbWndExtra; public IntPtr hInstance, hIcon, hCursor, hbrBackground;
        public string lpszMenuName, lpszClassName;
    }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern ushort RegisterClassW(ref WNDCLASSW wc);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateWindowExW(uint ex, string cls, string name, uint style, int x, int y, int w, int h, IntPtr parent, IntPtr menu, IntPtr inst, IntPtr param);
    [DllImport("user32.dll")] static extern IntPtr DefWindowProcW(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr SetCapture(IntPtr h);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] static extern bool ValidateRect(IntPtr h, IntPtr r);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    [DllImport("user32.dll")] static extern int SetWindowRgn(IntPtr h, IntPtr rgn, bool redraw);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandleW(string name);
    [DllImport("gdi32.dll")] static extern IntPtr CreateRectRgn(int l, int t, int r, int b);
    [DllImport("gdi32.dll")] static extern IntPtr ExtCreateRegion(IntPtr xform, uint count, int[] data);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr o);
}
