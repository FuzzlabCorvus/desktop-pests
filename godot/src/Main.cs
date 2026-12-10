using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using Godot;

namespace DesktopPests;

/// <summary>The overlay: one transparent, borderless window over the desktop's work area. Clicks pass through
/// it to your windows everywhere except on a pest; that switch is made every frame from the cursor position.</summary>
public partial class Main : Node2D
{
    Roofs roofs = new();
    Rain rain;
    readonly List<Pest> pests = new();
    IntPtr hwnd = IntPtr.Zero;
    uint ownPid;
    bool clickable;            // false = clicks fall through to the windows underneath
    Pest dragging;
    PopupMenu menu;
    readonly Dictionary<string, string> args = new();
    readonly List<string> events = new();
    string statusPath;
    double statusT, quitAfter = -1, life;
    int frames;
    double fpsT;
    float fps;
    List<Rect2> fakeWindows;
    bool shotDone, embedded;

    public override void _Ready()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
        {
            var kv = a.TrimStart('-').Split('=', 2);
            args[kv[0]] = kv.Length > 1 ? kv[1] : "1";
        }
        statusPath = args.GetValueOrDefault("status");
        if (args.TryGetValue("quit-after", out var q)) quitAfter = double.Parse(q, System.Globalization.CultureInfo.InvariantCulture);
        if (args.TryGetValue("fake-window", out var fw))
        {
            var p = fw.Split(',').Select(s => float.Parse(s, System.Globalization.CultureInfo.InvariantCulture)).ToArray();
            fakeWindows = new() { new Rect2(p[0], p[1], p[2], p[3]) };
        }
        ownPid = (uint)OS.GetProcessId();

        // cover the primary monitor's work area (everything but the taskbar): the pests stand on its bottom edge
        // Playing inside the Godot editor's Game tab: no overlay tricks (they'd fight the editor), just a preview
        // with a pretend window for the rain to land on
        if (Engine.IsEmbeddedInEditor())
        {
            embedded = true;
            RenderingServer.SetDefaultClearColor(new Color(0.16f, 0.27f, 0.35f));
            GetWindow().Transparent = false;
            var sz = GetWindow().Size;
            roofs.Resize(sz.X, sz.Y);
            fakeWindows ??= new() { new Rect2(sz.X * 0.3f, sz.Y * 0.3f, sz.X * 0.35f, sz.Y * 0.3f) };
            BuildScene(new Rect2I(Vector2I.Zero, sz));
            return;
        }
        int screen = DisplayServer.GetPrimaryScreen();
        var area = DisplayServer.ScreenGetUsableRect(screen);
        if (area.Size.X < 100 || area.Size.Y < 100)                    // headless test runs: pretend 1600x900
            area = new Rect2I(0, 0, 1600, 900);
        var win = GetWindow();
        win.Position = area.Position;
        win.Size = area.Size;
        roofs.Resize(area.Size.X, area.Size.Y);

        if (Win32.IsWindows)
        {
            hwnd = new IntPtr(DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle));
            long ex = Win32.GetExStyle(hwnd);
            ex |= Win32.WS_EX_LAYERED | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE;
            ex &= ~Win32.WS_EX_APPWINDOW;
            if (args.ContainsKey("no-layered")) ex &= ~Win32.WS_EX_LAYERED;
            Win32.SetExStyle(hwnd, ex);
            if (!args.ContainsKey("no-layered")) Win32.SetLayeredWindowAttributes(hwnd, 0, 255, Win32.LWA_ALPHA);
            Win32.SetWindowPos(hwnd, Win32.HWND_TOPMOST, 0, 0, 0, 0, Win32.SWP_NOMOVE | Win32.SWP_NOSIZE | Win32.SWP_NOACTIVATE | Win32.SWP_FRAMECHANGED);
            SetClickable(false, true);
        }

        BuildScene(area);
    }

    void BuildScene(Rect2I area)
    {
        rain = new Rain { Roofs = roofs, Amount = args.ContainsKey("rain") ? float.Parse(args["rain"], System.Globalization.CultureInfo.InvariantCulture) : 1f };
        AddChild(rain);
        var j = new Pest { Id = "jimothy", Roofs = roofs };
        AddChild(j);
        pests.Add(j);
        if (args.TryGetValue("pest-x", out var px)) j.Position = new Vector2(float.Parse(px, System.Globalization.CultureInfo.InvariantCulture), j.Position.Y);

        menu = new PopupMenu();
        menu.AddItem("Pet", 0);
        menu.AddItem("Make it rain harder", 1);
        menu.AddItem("Stop the rain", 2);
        menu.AddSeparator();
        menu.AddItem("Quit", 9);
        menu.IdPressed += OnMenu;
        menu.PopupHide += () => Log("menu closed");
        AddChild(menu);
        Log($"ready renderer={RenderingServer.GetCurrentRenderingDriverName()} method={RenderingServer.GetCurrentRenderingMethod()} area={area}");
    }

    Pest menuPest;

    void OnMenu(long id)
    {
        Log($"menu item {id}");
        switch (id)
        {
            case 0: menuPest?.Pet(); break;
            case 1: rain.Amount = 2f; break;
            case 2: rain.Amount = rain.Amount > 0 ? 0 : 1; break;
            case 9: GetTree().Quit(); break;
        }
    }

    void Log(string s)
    {
        events.Add($"{life:F2} {s}");
        GD.Print(s);
    }

    void SetClickable(bool on, bool force = false)
    {
        if (on == clickable && !force) return;
        clickable = on;
        if (hwnd == IntPtr.Zero) return;
        long ex = Win32.GetExStyle(hwnd);
        ex = on ? ex & ~Win32.WS_EX_TRANSPARENT : ex | Win32.WS_EX_TRANSPARENT;
        Win32.SetExStyle(hwnd, ex);
    }

    // The overlay's frame in Windows' own screen coordinates (the same ones the cursor and other windows use), and
    // overlay pixels per Windows pixel. Godot measures window positions from the top-left of all monitors
    // together, Windows from the main monitor: with a monitor left of or above the main one the two differ, so
    // nothing here mixes them.
    Win32.RECT ovl;
    Vector2 ovlScale = Vector2.One;

    void MeasureOverlay()
    {
        if (hwnd == IntPtr.Zero || !Win32.GetWindowRect(hwnd, out var r)) return;
        ovl = r;
        var size = GetWindow().Size;
        float w = r.Right - r.Left, h = r.Bottom - r.Top;
        ovlScale = w > 0 && h > 0 ? new Vector2(size.X / w, size.Y / h) : Vector2.One;
    }

    Vector2 CursorLocal()
    {
        if (hwnd != IntPtr.Zero && Win32.GetCursorPos(out var p))
            return new Vector2((p.X - ovl.Left) * ovlScale.X, (p.Y - ovl.Top) * ovlScale.Y);
        return GetLocalMousePosition();
    }

    public override void _Process(double delta)
    {
        life += delta;
        frames++;
        fpsT += delta;
        if (fpsT >= 1) { fps = (float)(frames / fpsT); frames = 0; fpsT = 0; }

        // where the windows are, every frame, so rain lands on a window you're dragging
        if (fakeWindows != null) roofs.SetRects(fakeWindows);
        else if (hwnd != IntPtr.Zero)
        {
            MeasureOverlay();
            roofs.Rebuild(Win32.VisibleWindows(ownPid), ovl, ovlScale);
        }
        else roofs.SetRects(Array.Empty<Rect2>());

        // clicks go to us only while the cursor is on a pest (or one is being carried, or the menu is open)
        var cur = CursorLocal();
        bool over = pests.Any(p => p.Hit(cur));
        SetClickable(over || dragging != null);
        if (dragging != null)
        {
            dragging.DragTo(cur, new Vector2(roofs.Width, roofs.Ground));
            if (Win32.IsWindows && (Win32.GetAsyncKeyState(0x01) & 0x8000) == 0) EndDrag();
        }

        if (args.TryGetValue("shot", out var shot) && !shotDone && life > 4)           // --shot=path: save a frame (tests)
        {
            shotDone = true;
            GetViewport().GetTexture().GetImage().SavePng(shot);
            Log("frame saved");
        }
        if (statusPath != null && life - statusT > 0.5) { statusT = life; WriteStatus(); }
        if (quitAfter > 0 && life > quitAfter) { WriteStatus(); GetTree().Quit(); }
    }

    void EndDrag()
    {
        if (dragging == null) return;
        Log($"dropped at {dragging.Position.X:F0},{dragging.Position.Y:F0}");
        dragging.Drop();
        dragging = null;
    }

    public override void _Input(InputEvent e)
    {
        if (e is InputEventMouseButton mb)
        {
            var cur = mb.Position;
            var pest = pests.LastOrDefault(p => p.Hit(cur));
            if (mb.ButtonIndex == MouseButton.Left && mb.Pressed && pest != null)
            {
                dragging = pest;
                pest.PickUp(cur);
                Log($"picked up {pest.Id}");
            }
            else if (mb.ButtonIndex == MouseButton.Left && !mb.Pressed) EndDrag();
            else if (mb.ButtonIndex == MouseButton.Right && mb.Pressed && pest != null)
            {
                menuPest = pest;
                menu.SetItemText(0, $"Pet {pest.DisplayName}");
                var at = (Vector2I)(cur + (Vector2)GetWindow().Position);
                menu.Popup(new Rect2I(at, Vector2I.Zero));
                if (Win32.IsWindows)     // the overlay never takes focus; the menu must, so Esc and clicks elsewhere close it
                    Win32.SetForegroundWindow(new IntPtr(DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, menu.GetWindowId())));
                menu.GrabFocus();
                Log("menu opened");
            }
        }
    }

    void WriteStatus()
    {
        var p = pests[0];
        var o = new Dictionary<string, object>
        {
            ["t"] = Math.Round(life, 2),
            ["fps"] = Math.Round(fps, 1),
            ["renderer"] = RenderingServer.GetCurrentRenderingDriverName(),
            ["method"] = RenderingServer.GetCurrentRenderingMethod(),
            ["window"] = new[] { GetWindow().Position.X, GetWindow().Position.Y, GetWindow().Size.X, GetWindow().Size.Y },
            ["exstyle"] = hwnd != IntPtr.Zero ? Win32.GetExStyle(hwnd) : 0,
            ["overlay_rect"] = new[] { ovl.Left, ovl.Top, ovl.Right, ovl.Bottom },
            ["rain_amount"] = rain.Amount,
            ["menu"] = menu.Visible ? new[] { menu.Position.X, menu.Position.Y, menu.Size.X, menu.Size.Y } : null,
            ["embedded"] = embedded,
            ["clickable"] = clickable,
            ["pest"] = new { id = p.Id, x = Math.Round(p.Position.X), y = Math.Round(p.Position.Y), w = p.Size.X, h = p.Size.Y, feet = p.FeetRow, state = p.State },
            ["drops"] = rain.LiveDrops,
            ["landed"] = rain.Landed,
            ["roofs"] = roofs.Rects.Select(r => new[] { r.Position.X, r.Position.Y, r.Size.X, r.Size.Y }).Take(12).ToArray(),
            ["events"] = events.ToArray(),
        };
        try { System.IO.File.WriteAllText(statusPath, JsonSerializer.Serialize(o)); } catch (Exception ex) { GD.PrintErr(ex.Message); }
    }
}
