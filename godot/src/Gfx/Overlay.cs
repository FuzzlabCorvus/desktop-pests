using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace DesktopPests;

/// <summary>One see-through, click-through window covering one monitor's work area. Everything on that monitor
/// (pests, the can, snacks, bubbles, weather) is drawn in it. Clicks pass through to whatever is underneath,
/// except while the pointer is over something of ours.</summary>
public sealed class Overlay
{
    public Area Area;
    public Window Win;
    public IntPtr Hwnd;
    public Vector2 Origin;              // the window's top-left in screen coordinates, as Windows reports it
    public Vector2 Scale = Vector2.One; // window pixels per screen pixel (1 unless Windows is scaling us)
    public Node2D Sky, World, Front, Ui;
    public bool Clickable;
    long baseEx;

    public Vector2 ToLocal(Vector2 screen) => (screen - Origin) * Scale;
    public Vector2 ToScreen(Vector2 local) => local / Scale + Origin;
    public Vector2 SizePx => new(Area.W * Scale.X, Area.H * Scale.Y);

    public Overlay(Node parent, Area a, int index, string title = "Desktop Pests overlay")
    {
        Area = a;
        Win = new Window
        {
            Title = title,
            Borderless = true, Transparent = true, TransparentBg = true, Unfocusable = true, Unresizable = true,
            AlwaysOnTop = !Win32.IsWindows && Settings.Bool("topmost"),      // on Windows: set below, Windows' own way
            Position = Overlays.GodotPos(new Vector2(a.L, a.T)), Size = new Vector2I((int)a.W, (int)a.H),
            Name = "Overlay" + index,
        };
        Win.CanvasItemDefaultTextureFilter = Viewport.DefaultCanvasItemTextureFilter.Nearest;
        // Made per-monitor DPI aware, so Windows never stretches it: on a monitor scaled differently from the main
        // one a stretched overlay turns the pixel art soft or ragged. It's sized and placed in real pixels anyway.
        if (NativeDpi) using (Win32.Physical()) parent.AddChild(Win);
        else parent.AddChild(Win);
        Sky = Layer("Sky", -10);
        World = Layer("World", 0);
        Front = Layer("Front", 10);
        Ui = Layer("Ui", 20);
        Win.AddChild(new OverlayInput { Ov = this });
        Origin = new Vector2(a.L, a.T);
        Hwnd = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, Win.GetWindowId());
        if (Win32.IsWindows && Hwnd != IntPtr.Zero)
        {
            baseEx = (Win32.GetExStyle(Hwnd) | Win32.WS_EX_LAYERED | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE) & ~Win32.WS_EX_APPWINDOW & ~Win32.WS_EX_TOPMOST;
            Win32.SetExStyle(Hwnd, (Win32.GetExStyle(Hwnd) & Win32.WS_EX_TOPMOST) | baseEx | Win32.WS_EX_TRANSPARENT);
            Win32.SetLayeredWindowAttributes(Hwnd, 0, 255, Win32.LWA_ALPHA);
            Win32.KeepDpi(Hwnd, NativeDpi);      // also hears lock / unlock / sleep / wake, for keeping quiet
            Place();
            SetTopmost(Settings.Bool("topmost"));
            if (TouchCatcher.Wanted()) Touch = new TouchCatcher(this);
        }
    }

    public TouchCatcher Touch;
    public static bool NativeDpi => Win32.IsWindows && Settings.Str("overlay_dpi", "native") == "native";     // sharp on every monitor (see Win32.MakeThreadPerMonitor)

    Node2D Layer(string name, int z)
    {
        var n = new Node2D { Name = name, ZIndex = z };
        Win.AddChild(n);
        return n;
    }

    /// <summary>Put the window exactly over the work area, in Windows' own coordinates.</summary>
    public void Place()
    {
        if (!Win32.IsWindows || Hwnd == IntPtr.Zero) return;
        Win32.PlaceWindow(Hwnd, IntPtr.Zero, (int)Area.L, (int)Area.T, (int)Area.W, (int)Area.H,
            Win32.SWP_NOZORDER | Win32.SWP_NOACTIVATE | Win32.SWP_FRAMECHANGED);
        Measure();
    }

    public void Measure()
    {
        if (!Win32.IsWindows || Hwnd == IntPtr.Zero) { Origin = new Vector2(Area.L, Area.T); return; }
        // Godot rewrites a window's style when some of its settings change: keep ours (see-through, click-through,
        // out of the taskbar), and keep it shown
        long ex = Win32.GetExStyle(Hwnd);
        long want = Clickable ? baseEx : baseEx | Win32.WS_EX_TRANSPARENT;
        if ((ex & (Win32.WS_EX_LAYERED | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_TRANSPARENT)) != (want & (Win32.WS_EX_LAYERED | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_TRANSPARENT)))
        {
            Win32.SetExStyle(Hwnd, (ex & Win32.WS_EX_TOPMOST) | (want & ~Win32.WS_EX_TOPMOST));
            Win32.SetLayeredWindowAttributes(Hwnd, 0, 255, Win32.LWA_ALPHA);
        }
        if (Win.Visible && !Win32.IsWindowVisible(Hwnd)) Win32.ShowWindow(Hwnd, 4);      // SW_SHOWNOACTIVATE
        if (Win32.WindowRect(Hwnd, out var r) && r.Right > r.Left)
        {
            Origin = new Vector2(r.Left, r.Top);
            var sz = Win.Size;
            Scale = new Vector2(sz.X / (float)Math.Max(1, r.Right - r.Left), sz.Y / (float)Math.Max(1, r.Bottom - r.Top));
            if (Math.Abs(Scale.X - 1) < 0.01f) Scale = Vector2.One;
        }
    }

    public void SetClickable(bool on)
    {
        if (on == Clickable) return;
        Clickable = on;
        if (Win32.IsWindows && Hwnd != IntPtr.Zero)
        {
            long top = Win32.GetExStyle(Hwnd) & Win32.WS_EX_TOPMOST;
            Win32.SetExStyle(Hwnd, top | (on ? baseEx : baseEx | Win32.WS_EX_TRANSPARENT));
        }
    }

    /// <summary>In front of everything, or not. Done with Windows' own call: changing Godot's always-on-top setting
    /// on a live window makes Godot rebuild its style, which hides it and drops the see-through flags.</summary>
    public void SetTopmost(bool on)
    {
        if (!Win32.IsWindows) { Win.AlwaysOnTop = on; return; }
        if (Hwnd != IntPtr.Zero)
            Win32.SetWindowPos(Hwnd, on ? Win32.HWND_TOPMOST : Win32.HWND_NOTOPMOST, 0, 0, 0, 0, Win32.SWP_QUIET);
    }

    public void Free() { Win32.ForgetDpi(Hwnd); Touch?.Free(); Touch = null; Win.QueueFree(); }
}

/// <summary>Clicks on an overlay go to whatever of ours is under the pointer.</summary>
public partial class OverlayInput : Node
{
    public Overlay Ov;
    public override void _Input(InputEvent e)
    {
        if (e is InputEventMouseButton mb && Ov != null)
        {
            var screen = Win32.IsWindows ? Win32.Cursor() : Ov.ToScreen(mb.Position);
            Overlays.I?.MouseButton(mb.ButtonIndex, mb.Pressed, screen, mb.DoubleClick);
        }
    }
}

/// <summary>Something of ours on screen: a pest, the can, a snack, a bubble, a badge. Positions are screen
/// coordinates; the thing moves itself into the overlay of the monitor it's on.</summary>
public abstract class Thing
{
    public Node2D Node;
    public Overlay Ov;
    public bool Visible = true;
    public bool Interactive = true;
    public int Z;
    public float X, Y;
    public int W, H;
    public Action<Vector2> OnPress, OnRelease, OnRight, OnMotion;
    public Action<Vector2> OnDouble;
    public string Layer = "World";

    protected Thing(int w, int h) { W = w; H = h; Overlays.I.Things.Add(this); }

    public abstract bool Hit(Vector2 screen);

    public virtual void Move(float x, float y)
    {
        X = x; Y = y;
        var ov = Overlays.I.At(x + W / 2f, y + H / 2f, Ov);
        if (ov != Ov) Attach(ov);
        if (Ov != null && Node != null)
        {
            Node.Position = Ov.ToLocal(new Vector2(MathF.Round(x), MathF.Round(y)));
            Node.Scale = Ov.Scale;
        }
    }

    public void Attach(Overlay ov)
    {
        Ov = ov;
        if (Node == null || ov == null) return;
        var parent = Layer switch { "Sky" => ov.Sky, "Front" => ov.Front, "Ui" => ov.Ui, _ => ov.World };
        if (Node.GetParent() == parent) return;
        if (Node.GetParent() != null) Node.Reparent(parent, false);
        else parent.AddChild(Node);
    }

    public void Hide() { if (Visible) { Visible = false; if (Node != null) Node.Visible = false; } }
    public void Unhide() { if (!Visible) { Visible = true; if (Node != null) Node.Visible = true; } }

    public virtual void Destroy()
    {
        Overlays.I.Things.Remove(this);
        if (Overlays.I.Pressed == this) Overlays.I.Pressed = null;
        Node?.QueueFree();
        Node = null;
    }
}

/// <summary>A picture that can be moved around: a pest, the can, a snack.</summary>
public class SpriteWin : Thing
{
    public readonly Sprite2D Spr;
    public Frame Img;
    public float Extra = 1;               // drawn this much bigger or smaller than the art (decorations vary in size)

    public SpriteWin(int w, int h, int z = 0) : base(w, h)
    {
        Z = z;
        Spr = new Sprite2D { Centered = false, ZIndex = z };
        Node = Spr;
    }

    public void Resize(int w, int h) { W = w; H = h; }

    public void Show(Frame f)
    {
        if (f == null || f == Img) return;
        Img = f;
        Spr.Texture = f.Tex;
        Spr.Offset = Vector2.Zero;
    }

    public override void Move(float x, float y)
    {
        base.Move(x, y);
        if (Ov != null && Img != null) Spr.Scale = Ov.Scale * Img.Draw * Extra;
    }

    public override bool Hit(Vector2 s)
    {
        if (!Visible || Img == null || Ov == null) return false;
        float lx = (s.X - MathF.Round(X)) * Ov.Scale.X / Extra, ly = (s.Y - MathF.Round(Y)) * Ov.Scale.Y / Extra;   // in the picture's pixels
        if (lx < -3 || ly < -3 || lx > Img.W + 3 || ly > Img.H + 3) return false;
        return Img.Hit(lx, ly);
    }
}

/// <summary>Keeps one overlay per monitor, decides which one is clickable, and routes clicks.</summary>
public sealed class Overlays
{
    public static Overlays I;
    public readonly List<Overlay> List = new();
    public readonly List<Thing> Things = new();
    public Thing Pressed;
    Vector2 pressAt, lastMotion;
    public Node Root;
    public static Vector2 VirtualOrigin;
    static List<(Win32.RECT phys, Win32.RECT godot)> pairs = new();
    public bool Headless;

    public Overlays(Node root) { I = this; Root = root; }

    /// <summary>A point in real screen pixels as Godot's window coordinates: Godot measures from the top-left of
    /// the whole desktop (Windows from the main monitor's corner), and in the main monitor's scaling, so on a
    /// monitor scaled differently the point is rescaled within that monitor.</summary>
    public static Vector2 GodotPoint(Vector2 screen)
    {
        var p = screen;
        if (pairs.Count > 0)
        {
            var (ph, go) = Nearest(pairs, screen, true);
            float sx = (go.Right - go.Left) / (float)Math.Max(1, ph.Right - ph.Left), sy = (go.Bottom - go.Top) / (float)Math.Max(1, ph.Bottom - ph.Top);
            p = new Vector2(go.Left + (screen.X - ph.Left) * sx, go.Top + (screen.Y - ph.Top) * sy);
        }
        return p - VirtualOrigin;
    }
    public static Vector2I GodotPos(Vector2 screen) { var g = GodotPoint(screen); return new((int)MathF.Round(g.X), (int)MathF.Round(g.Y)); }

    /// <summary>Godot's window coordinates back to real screen pixels.</summary>
    public static Vector2 ScreenPoint(Vector2 godot)
    {
        var g = godot + VirtualOrigin;
        if (pairs.Count == 0) return g;
        var (ph, go) = Nearest(pairs, g, false);
        float sx = (ph.Right - ph.Left) / (float)Math.Max(1, go.Right - go.Left), sy = (ph.Bottom - ph.Top) / (float)Math.Max(1, go.Bottom - go.Top);
        return new Vector2(ph.Left + (g.X - go.Left) * sx, ph.Top + (g.Y - go.Top) * sy);
    }

    static (Win32.RECT phys, Win32.RECT godot) Nearest(List<(Win32.RECT phys, Win32.RECT godot)> list, Vector2 p, bool physical)
    {
        var best = list[0]; float bd = float.MaxValue;
        foreach (var m in list)
        {
            var r = physical ? m.phys : m.godot;
            float dx = Math.Max(Math.Max(r.Left - p.X, p.X - r.Right), 0), dy = Math.Max(Math.Max(r.Top - p.Y, p.Y - r.Bottom), 0);
            float d = dx * dx + dy * dy;
            if (d < bd) { bd = d; best = m; }
        }
        return best;
    }

    public void Build(IList<Area> areas)
    {
        pairs = Win32.MonitorPairs();
        VirtualOrigin = pairs.Count > 0 ? new Vector2(pairs.Min(m => m.godot.Left), pairs.Min(m => m.godot.Top)) : Vector2.Zero;
        // keep the overlays that still match a monitor; make new ones for the rest
        var keep = new List<Overlay>();
        foreach (var a in areas)
        {
            var ov = List.FirstOrDefault(o => o.Area == a && !keep.Contains(o));
            if (ov == null) ov = new Overlay(Root, a, List.Count + keep.Count);
            keep.Add(ov);
        }
        foreach (var o in List)
            if (!keep.Contains(o))
            {
                foreach (var t in Things.Where(t => t.Ov == o).ToList()) t.Ov = null;
                o.Free();
            }
        List.Clear();
        List.AddRange(keep);
        foreach (var t in Things.ToList())
            if (t.Ov == null) t.Move(t.X, t.Y);
    }

    public Overlay At(float x, float y, Overlay prefer = null)
    {
        if (prefer != null && prefer.Area.Contains(x, y) && List.Contains(prefer)) return prefer;
        foreach (var o in List) if (o.Area.Contains(x, y)) return o;
        if (prefer != null && List.Contains(prefer)) return prefer;
        Overlay best = null; float bd = float.MaxValue;
        foreach (var o in List)
        {
            float dx = Math.Max(Math.Max(o.Area.L - x, x - o.Area.R), 0), dy = Math.Max(Math.Max(o.Area.T - y, y - o.Area.B), 0);
            float d = dx * dx + dy * dy;
            if (d < bd) { bd = d; best = o; }
        }
        return best;
    }

    public Overlay ForArea(Area a) => List.FirstOrDefault(o => o.Area == a) ?? List.FirstOrDefault();

    public Thing TopAt(Vector2 s)
    {
        Thing best = null;
        int bz = int.MinValue;
        foreach (var t in Things)
        {
            if (!t.Visible || !t.Interactive || t.Node == null || !t.Node.IsVisibleInTree()) continue;
            int z = t.Z + (t.Layer == "Ui" ? 1000 : 0);
            if (z >= bz && t.Hit(s)) { best = t; bz = z; }
        }
        return best;
    }

    public bool Dragging => Pressed != null;

    /// <summary>Every frame: re-measure the windows, make the one under the pointer clickable only over our
    /// things, and feed drags (followed with the real cursor position, even outside our windows).</summary>
    public void Update(Vector2 cursor, bool menuOpen)
    {
        if (Win32.DpiMoved.Count > 0)                 // Windows said an overlay's scaling changed: put it back where it belongs
        {
            lock (Win32.DpiMoved)
            {
                foreach (var o in List) if (Win32.DpiMoved.Contains(o.Hwnd)) { o.Place(); Main.Event("overlay kept its size through a scaling change"); }
                Win32.DpiMoved.Clear();
            }
        }
        foreach (var o in List) o.Measure();
        Thing hover = menuOpen ? null : TopAt(cursor);
        foreach (var o in List)
            o.SetClickable(Pressed != null ? o == Pressed.Ov || o.Area.Contains(cursor.X, cursor.Y) : hover != null && hover.Ov == o);
        foreach (var o in List) o.Touch?.Update(Things, menuOpen);
        if (Pressed != null)
        {
            Follow(cursor);
            // a finger's press ends with the touch layer's "button up"; the mouse button's state isn't reliable for it
            bool up = TouchPress ? Clock.Now - touchSeen > 4 && !Win32.MouseDown(0x01) : !Win32.MouseDown(0x01);
            if (Win32.IsWindows && up) Release(cursor);
        }
    }

    /// <summary>Set by the touch layer while a finger is pressing one of our things.</summary>
    public bool TouchPress;
    double touchSeen;
    public void TouchAlive() => touchSeen = Clock.Now;

    public void Follow(Vector2 p)
    {
        if (Pressed == null || p.DistanceTo(lastMotion) <= 0.5f) return;
        lastMotion = p;
        Pressed.OnMotion?.Invoke(p);
    }

    void Release(Vector2 at)
    {
        var p = Pressed;
        Pressed = null;
        TouchPress = false;
        p?.OnRelease?.Invoke(at);
    }

    public void MouseButton(MouseButton b, bool pressed, Vector2 screen, bool dbl)
    {
        if (b == Godot.MouseButton.Left)
        {
            if (pressed)
            {
                var t = TopAt(screen);
                if (t == null) return;
                if (dbl && t.OnDouble != null) { t.OnDouble(screen); return; }
                Pressed = t.OnMotion != null || t.OnRelease != null ? t : null;
                TouchPress = false;
                pressAt = lastMotion = screen;
                t.OnPress?.Invoke(screen);
            }
            else if (Pressed != null) Release(screen);
        }
        else if (b == Godot.MouseButton.Right && pressed)
        {
            var t = TopAt(screen);
            t?.OnRight?.Invoke(screen);
        }
    }
}
