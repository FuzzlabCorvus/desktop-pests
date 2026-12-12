using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

/// <summary>Building blocks for the app's windows, in the current palette: cards, labels, pill buttons,
/// switches, sliders and text boxes.</summary>
public static class Kit
{
    public static float D => App.Dpi;
    public static int Px(float v) => (int)Math.Round(v * App.Dpi);

    public static Label Text(Node parent, string text, float pt = 10, bool bold = false, bool muted = false, float wrap = 0, Color? color = null)
    {
        var l = new Label { Text = text };
        l.AddThemeFontOverride("font", bold ? Look.Bold : Look.UiFont);
        l.AddThemeFontSizeOverride("font_size", Look.Pt(pt));
        l.AddThemeColorOverride("font_color", color ?? (muted ? Look.T.Muted : Look.T.Ink));
        if (wrap > 0) { l.AutowrapMode = TextServer.AutowrapMode.WordSmart; l.CustomMinimumSize = new Vector2(Px(wrap), 0); }
        parent?.AddChild(l);
        return l;
    }

    public static Label Title(Node parent, string text, float pt = 16)
    {
        var l = Text(parent, text, pt, true);
        l.AddThemeFontOverride("font", Look.Title);
        return l;
    }

    public static VBoxContainer Card(Node parent, float pad = 14, Color? bg = null)
    {
        var p = new PanelContainer();
        p.AddThemeStyleboxOverride("panel", UiTheme.Box(bg ?? Look.T.Card, Px(14), Look.T.Line, 1, Px(pad)));
        parent?.AddChild(p);
        var v = new VBoxContainer();
        v.AddThemeConstantOverride("separation", Px(6));
        p.AddChild(v);
        return v;
    }

    public static HBoxContainer Row(Node parent, float sep = 8)
    {
        var h = new HBoxContainer();
        h.AddThemeConstantOverride("separation", Px(sep));
        parent?.AddChild(h);
        return h;
    }

    public static VBoxContainer Col(Node parent, float sep = 6)
    {
        var v = new VBoxContainer();
        v.AddThemeConstantOverride("separation", Px(sep));
        parent?.AddChild(v);
        return v;
    }

    public static Control Spacer(Node parent, bool expand = true, float size = 0)
    {
        var c = new Control { CustomMinimumSize = new Vector2(Px(size), Px(size)) };
        if (expand) c.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        parent?.AddChild(c);
        return c;
    }

    /// <summary>A rounded button. kind: "primary" (accent), "soft" or "ghost".</summary>
    public static Button Pill(Node parent, string text, Action click, string kind = "soft", bool big = false, bool small = false)
    {
        var b = new Button { Text = text, FocusMode = Control.FocusModeEnum.None, MouseDefaultCursorShape = Control.CursorShape.PointingHand };
        if (kind == "primary") b.ThemeTypeVariation = "Primary";
        else if (kind == "ghost") b.ThemeTypeVariation = "Ghost";
        b.AddThemeFontSizeOverride("font_size", Look.Pt(small ? 9 : big ? 12 : 10));
        if (big) b.CustomMinimumSize = new Vector2(0, Px(42));
        else if (!small) b.CustomMinimumSize = new Vector2(0, Px(32));
        if (click != null) b.Pressed += () => { try { click(); } catch (Exception e) { Log.Error("button: " + e); } };
        parent?.AddChild(b);
        return b;
    }

    /// <summary>A switch with a label (and an optional muted line under it).</summary>
    public static CheckButton Toggle(Node parent, string text, bool on, Action<bool> changed, string sub = null, float wrap = 420)
    {
        var box = Col(parent, 0);
        var c = new CheckButton { Text = text, ButtonPressed = on, FocusMode = Control.FocusModeEnum.None, Alignment = HorizontalAlignment.Left, TooltipText = sub ?? "" };
        c.AddThemeFontSizeOverride("font_size", Look.Pt(10));
        c.Toggled += v => { try { changed?.Invoke(v); } catch (Exception e) { Log.Error("toggle: " + e); } };
        box.AddChild(c);
        if (!string.IsNullOrEmpty(sub))
        {
            var m = new MarginContainer();
            m.AddThemeConstantOverride("margin_left", Px(6));
            box.AddChild(m);
            Text(m, sub, 9, muted: true, wrap: wrap);
        }
        return c;
    }

    public static HSlider Slider(Node parent, string label, double min, double max, double step, double value, Action<double> changed, Func<double, string> fmt = null)
    {
        var col = Col(parent, 2);
        var head = Row(col);
        Text(head, label, 10);
        Spacer(head);
        var val = Text(head, fmt != null ? fmt(value) : value.ToString("0.##"), 9, muted: true);
        // Scrollable off: the wheel scrolls the page, never a slider that happens to be under the pointer. A taller
        // control is easier to catch. While dragging, the label follows every move but the setting itself is applied
        // at most ~12 times a second (some rebuild windows or retune the music) and once more where it's let go, so
        // the drag stays smooth and the knob stays under the mouse.
        var s = new HSlider { MinValue = min, MaxValue = max, Step = step, Value = value, FocusMode = Control.FocusModeEnum.None,
                              Scrollable = false, CustomMinimumSize = new Vector2(Px(260), Px(30)) };
        bool dragging = false, pending = false;
        ulong lastApply = 0;
        void Apply(double v) { pending = false; lastApply = Time.GetTicksMsec(); changed?.Invoke(v); }
        s.DragStarted += () => dragging = true;
        s.DragEnded += valueChanged => { dragging = false; if (pending || valueChanged) Apply(s.Value); };
        s.ValueChanged += v =>
        {
            val.Text = fmt != null ? fmt(v) : v.ToString("0.##");
            if (!dragging || Time.GetTicksMsec() - lastApply >= 80) Apply(v);
            else pending = true;
        };
        col.AddChild(s);
        return s;
    }

    public static OptionButton Choice(Node parent, IList<(string id, string label)> items, string current, Action<string> changed)
    {
        var o = new OptionButton { FocusMode = Control.FocusModeEnum.None };
        int sel = 0;
        for (int i = 0; i < items.Count; i++) { o.AddItem(items[i].label, i); if (items[i].id == current) sel = i; }
        o.Select(sel);
        o.ItemSelected += i => changed?.Invoke(items[(int)i].id);
        o.GetPopup().Theme = UiTheme.Get();
        parent?.AddChild(o);
        return o;
    }

    public static LineEdit Entry(Node parent, string text = "", string placeholder = "", float width = 240)
    {
        var e = new LineEdit { Text = text, PlaceholderText = placeholder, CustomMinimumSize = new Vector2(Px(width), Px(32)) };
        e.AddThemeFontSizeOverride("font_size", Look.Pt(10));
        parent?.AddChild(e);
        return e;
    }

    public static SpinBox Number(Node parent, string label, int min, int max, int value, Action<int> changed, string suffix = "")
    {
        var row = Row(parent);
        Text(row, label, 10).SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        var s = new SpinBox { MinValue = min, MaxValue = max, Value = value, Step = 1, CustomMinimumSize = new Vector2(Px(84), 0) };
        s.ValueChanged += v => changed?.Invoke((int)v);
        row.AddChild(s);
        if (suffix.Length > 0) Text(row, suffix.Trim(), 9, muted: true).SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        return s;
    }

    /// <summary>smooth: blend pixels when scaled (the painted style); null follows the art style, so painted art
    /// never comes out blocky and pixel art stays crisp.</summary>
    public static TextureRect Picture(Node parent, Texture2D tex, float zoom = 1, bool? smoothOr = null)
    {
        bool smooth = smoothOr ?? Settings.Str("style", "painted") != "pixel";
        var t = new TextureRect
        {
            Texture = tex, StretchMode = TextureRect.StretchModeEnum.KeepAspectCentered, ExpandMode = TextureRect.ExpandModeEnum.IgnoreSize,
            TextureFilter = smooth ? CanvasItem.TextureFilterEnum.Linear : CanvasItem.TextureFilterEnum.Nearest,
        };
        if (tex != null) t.CustomMinimumSize = new Vector2(tex.GetWidth() * zoom, tex.GetHeight() * zoom);
        parent?.AddChild(t);
        return t;
    }

    /// <summary>A rounded progress bar (needs).</summary>
    public static Control Bar(Node parent, Color colour, Func<double> frac, float width = 120, float height = 8)
    {
        var c = new BarControl { Colour = colour, Frac = frac, CustomMinimumSize = new Vector2(Px(width), Px(height)) };
        parent?.AddChild(c);
        return c;
    }
}

public partial class BarControl : Control
{
    public Color Colour;
    public Func<double> Frac;
    public override void _Draw()
    {
        float h = Size.Y, w = Size.X;
        DrawStyleBox(UiTheme.Box(Look.T.Track, h / 2), new Rect2(0, 0, w, h));
        float f = (float)Math.Clamp(Frac?.Invoke() ?? 0, 0, 1);
        if (f > 0.02f) DrawStyleBox(UiTheme.Box(Colour, h / 2), new Rect2(0, 0, Math.Max(h, w * f), h));
    }
    public override void _Process(double delta) => QueueRedraw();
}

/// <summary>A themed app window (a real Windows window with a title bar, dark when the theme is dark).</summary>
/// <summary>Clicking anywhere outside the text box you're typing in lets go of it (and so saves it: a pest's
/// name, a to-do being edited), the way a text field on a web page or in Windows behaves.</summary>
public partial class ClickAway : Node
{
    public override void _Input(InputEvent e)
    {
        if (e is not InputEventMouseButton { Pressed: true } mb) return;
        var vp = GetViewport();
        var f = vp?.GuiGetFocusOwner();
        if (f is not (LineEdit or TextEdit)) return;
        if (f.GetGlobalRect().HasPoint(mb.Position)) return;
        // a click on a button keeps working; the field just lets go first
        f.ReleaseFocus();
    }
}

public class Dialog
{
    public readonly Window Win;
    public readonly VBoxContainer Body;
    protected readonly PanelContainer Back;
    public bool Open => GodotObject.IsInstanceValid(Win) && Win.Visible;
    public Action Closed;

    public Dialog(string title, bool borderless = false, bool resizable = false, float pad = 22)
    {
        Win = new Window
        {
            Title = title, Borderless = borderless, Unresizable = !resizable, WrapControls = true, Visible = false,
            Transient = false, Exclusive = false, Theme = UiTheme.Get(), AlwaysOnTop = borderless,
        };
        Back = new PanelContainer();
        Back.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        Back.AddThemeStyleboxOverride("panel", borderless ? UiTheme.Box(Look.T.Card, 0, Look.T.Line, 1, Kit.Px(pad)) : UiTheme.Box(Look.T.Bg, 0, null, 0, Kit.Px(pad)));
        Win.AddChild(Back);
        Body = new VBoxContainer();
        Body.AddThemeConstantOverride("separation", Kit.Px(10));
        Back.AddChild(Body);
        Win.CloseRequested += Close;
        Win.AddChild(new ClickAway());
        App.I.Root.AddChild(Win);
    }

    /// <summary>Show it, centred on the main monitor (a little above the middle), in front, with focus.</summary>
    public void Show(float yFrac = 0.4f)
    {
        Win.ResetSize();
        var sz = Win.GetContentsMinimumSize();
        var a = App.I.Primary;
        var pos = new Vector2(a.L + (a.W - sz.X) / 2, a.T + Math.Max(20, (a.H - sz.Y) * yFrac));
        Win.Position = Overlays.GodotPos(pos);
        Win.Show();
        Win.ResetSize();
        var h = Hwnd;
        if (Win32.IsWindows && h != IntPtr.Zero)
        {
            int dark = Look.IsDark ? 1 : 0;
            Win32.DwmSetWindowAttributeInt(h, 20, ref dark, 4);      // DWMWA_USE_IMMERSIVE_DARK_MODE
            int round = 2;
            Win32.DwmSetWindowAttributeInt(h, 33, ref round, 4);     // DWMWCP_ROUND (Windows 11)
            // a taskbar button, so a window that opens behind others can always be found
            long ex = Win32.GetExStyle(h);
            Win32.SetExStyle(h, (ex | Win32.WS_EX_APPWINDOW) & ~Win32.WS_EX_TOOLWINDOW);
        }
        Focus();
    }

    public IntPtr Hwnd => GodotObject.IsInstanceValid(Win) ? (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, Win.GetWindowId()) : IntPtr.Zero;

    /// <summary>In front, with focus. Windows only lets the app that owns the foreground window hand it on, so
    /// briefly join that app's input queue; a quick topmost on/off brings the window up even if that fails.</summary>
    public void Focus()
    {
        if (!Open) return;
        Win.GrabFocus();
        var h = Hwnd;
        if (Win32.IsWindows && h != IntPtr.Zero) Win32.BringToFront(h, !Win.AlwaysOnTop);
    }

    public virtual void Close()
    {
        if (!GodotObject.IsInstanceValid(Win)) return;
        Win.Hide();
        Win.QueueFree();
        Closed?.Invoke();
    }

    public HBoxContainer Buttons()
    {
        var r = Kit.Row(Body);
        Kit.Spacer(r);
        return r;
    }
}
