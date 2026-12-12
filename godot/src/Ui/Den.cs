using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>The Pest Den: the app's one home window. Tabs for your pests, the snack stash, tools (note, to-do,
/// focus timer), weather, activity stats and settings. Its look follows the art style and light/dark.</summary>
public sealed class PestDen
{
    static readonly (string id, string label)[] Tabs = { ("pests", "Pests"), ("snacks", "Snacks"), ("tools", "Tools"), ("weather", "Weather"), ("music", "Music"), ("style", "Style"), ("stats", "Stats"), ("settings", "Settings") };
    static readonly (string icon, string what, string gets)[] Earn = {
        ("✓", "Finish a to-do", "+1 snack"), ("◷", "Finish a Pomodoro focus session", "+2 snacks"),
        ("≈", "Click the hydration reminder after a drink", "+1 water"), ("★", "Every half hour you're active at the computer", "+1 snack"),
        ("⌂", "Pests sometimes find one in the trash", "surprise") };

    readonly App app;
    Dialog d;
    string tab = "pests";
    Control page;
    Label summary;
    TabBar tabBar;
    MarginContainer bodyHost;
    readonly List<Action> refreshers = new();
    readonly List<Action> onceRefreshers = new();
    double nextRefresh;
    Vector2I? lastSize, lastPos;
    // drag a snack out of the Den
    Window ghost;
    string dragItem;
    // tools
    VBoxContainer todoList;
    Label todoCount;
    TextEdit note;
    Dialog noteWin;
    TextEdit noteWinText;
    Dialog todoWin;
    VBoxContainer todoWinList;
    Label todoWinCount;
    int todoEditing = -1;              // the item being edited (one at a time, in one list)
    VBoxContainer todoEditIn;
    double noteSaveAt;

    public PestDen(App app) { this.app = app; Look.Changed += Restyle; }

    public bool IsOpen => d != null && d.Open;
    public void CloseForTest() => d?.Close();
    public static string Mins(double m) { int n = (int)Math.Round(m); return n >= 60 ? $"{n / 60} h {n % 60:00} m" : $"{n} m"; }

    public void Open(string t = null)
    {
        if (t != null) tab = t;
        if (IsOpen)
        {
            if (d.Win.Mode == Window.ModeEnum.Minimized) d.Win.Mode = Window.ModeEnum.Windowed;
            d.Win.Show(); d.Focus(); ShowTab(tab);
            return;
        }
        Build();
        d.Show(0.2f);
        var a = app.Primary;
        var want = lastSize ?? new Vector2I(Math.Min(Kit.Px(1000), (int)a.W - 40), Math.Min(Kit.Px(680), (int)a.H - 40));
        d.Win.Size = want;
        if (lastPos == null) d.Win.Position = Overlays.GodotPos(new Vector2(a.L + (a.W - want.X) / 2, a.T + Math.Max(20, (a.H - want.Y) * 0.3f)));
        if (lastPos is { } p) d.Win.Position = p;
        Main.Event("den opened " + tab);
    }

    void Build()
    {
        float D = App.Dpi;
        d = new Dialog("Pest Den", resizable: true, pad: 0);
        d.Win.WrapControls = false;
        d.Win.MinSize = new Vector2I(Kit.Px(860), Kit.Px(560));
        d.Win.Size = new Vector2I(Kit.Px(1000), Kit.Px(680));
        var me = d;
        d.Closed += () =>
        {
            if (GodotObject.IsInstanceValid(me.Win)) { lastSize = me.Win.Size; lastPos = me.Win.Position; }
            if (d == me) d = null;
            page = null; todoList = null; note = null;          // they went with the window
            refreshers.Clear(); onceRefreshers.Clear();
        };
        var root = d.Body;
        root.AddThemeConstantOverride("separation", 0);
        var head = new MarginContainer();
        foreach (var side in new[] { "left", "right" }) head.AddThemeConstantOverride("margin_" + side, Kit.Px(24));
        head.AddThemeConstantOverride("margin_top", Kit.Px(16));
        head.AddThemeConstantOverride("margin_bottom", Kit.Px(10));
        root.AddChild(head);
        var hr = Kit.Row(head, 14);
        var badge = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(78), Kit.Px(62)) };
        badge.AddThemeStyleboxOverride("panel", UiTheme.Box(Look.T.Soft, Kit.Px(18)));
        hr.AddChild(badge);
        var logo = Portrait("jimothy", 2);
        if (logo != null) { var pic = Kit.Picture(badge, logo.Tex, logo.Draw * D); pic.SizeFlagsVertical = Control.SizeFlags.ShrinkEnd; }
        var titles = Kit.Col(hr, 0);
        titles.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        Kit.Title(titles, "Pest Den", 18);
        summary = Kit.Text(titles, "", 9, muted: true);
        var tm = new MarginContainer();
        foreach (var side in new[] { "left", "right" }) tm.AddThemeConstantOverride("margin_" + side, Kit.Px(24));
        root.AddChild(tm);
        tabBar = new TabBar { FocusMode = Control.FocusModeEnum.None, TabAlignment = TabBar.AlignmentMode.Left };
        tabBar.AddThemeFontSizeOverride("font_size", Look.Pt(10));
        foreach (var (_, label) in Tabs) tabBar.AddTab(label);
        string[] tabTips = {
            "Who's out, how they're doing, their names and personalities, and making your own pest from a picture",
            "Your stash of snacks: drag one onto the desktop and whoever wants it most comes running",
            "To-do list, sticky note, focus timer, countdowns, schedule and reminders",
            "Live or made-up weather, and how it looks on your screen",
            "The generative music: what's playing, its sound, how it changes, and the sound effects",
            "Light or dark, size, the trash can, the ground and the decorations",
            "What you and the pests have been up to",
            "Pest behaviour, where they live, startup, updates, privacy and streaming" };
        for (int i = 0; i < tabTips.Length && i < Tabs.Length; i++) tabBar.SetTabTooltip(i, tabTips[i]);
        tabBar.TabChanged += i => ShowTab(Tabs[i].id);
        tm.AddChild(tabBar);
        var line = new ColorRect { Color = Look.T.Line, CustomMinimumSize = new Vector2(0, 1) };
        var lm = new MarginContainer();
        foreach (var side in new[] { "left", "right" }) lm.AddThemeConstantOverride("margin_" + side, Kit.Px(24));
        lm.AddChild(line);
        root.AddChild(lm);
        bodyHost = new MarginContainer { SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        foreach (var side in new[] { "left", "right" }) bodyHost.AddThemeConstantOverride("margin_" + side, Kit.Px(24));
        bodyHost.AddThemeConstantOverride("margin_top", Kit.Px(14));
        bodyHost.AddThemeConstantOverride("margin_bottom", Kit.Px(18));
        root.AddChild(bodyHost);
        root.SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        ShowTab(tab);
    }

    void ShowTab(string key)
    {
        if (d == null) return;
        tab = key;
        int idx = Array.FindIndex(Tabs, x => x.id == key);
        if (tabBar.CurrentTab != idx) { tabBar.CurrentTab = idx; return; }    // (TabChanged comes back here)
        if (page != null && GodotObject.IsInstanceValid(page)) page.QueueFree();
        refreshers.Clear();
        onceRefreshers.Clear();
        todoList = null; note = null;
        page = key switch
        {
            "pests" => PagePests(), "snacks" => PageSnacks(), "tools" => PageTools(), "weather" => PageWeather(), "music" => PageMusic(),
            "stats" => PageStats(), "style" => PageStyle(), _ => PageSettings(),
        };
        bodyHost.AddChild(page);
        Refresh(true);
    }

    public void Rebuild(string t = null)
    {
        if (!IsOpen) return;
        lastSize = d.Win.Size; lastPos = d.Win.Position;
        var keep = t ?? tab;
        d.Close();
        Open(keep);
    }

    void Restyle()
    {
        if (IsOpen) Rebuild();
        if (noteWin != null && noteWin.Open) { noteWin.Close(); PopNote(); }
        if (todoWin != null && todoWin.Open) { todoWin.Close(); PopTodo(); }
        if (bag != null && bag.Open) { bag.Close(); PopBag(); }
    }

    Frame Portrait(string pid, int zoom)
    {
        try { return new Sprites(pid, zoom, Settings.Str("style", "painted")).Get("idle_0", 'r'); }
        catch { return null; }
    }

    static ScrollContainer Scroll(out VBoxContainer inner)
    {
        var sc = new ScrollContainer { HorizontalScrollMode = ScrollContainer.ScrollMode.Disabled, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        inner = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        inner.AddThemeConstantOverride("separation", Kit.Px(12));
        sc.AddChild(inner);
        return sc;
    }

    static HBoxContainer TwoCols(Control parent, out VBoxContainer left, out VBoxContainer right)
    {
        var row = Kit.Row(parent, 14);
        left = Kit.Col(row, 14); right = Kit.Col(row, 14);
        left.SizeFlagsHorizontal = right.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        left.SizeFlagsStretchRatio = right.SizeFlagsStretchRatio = 1;
        return row;
    }

    // ---------------------------------------------------------------- Pests
    Control PagePests()
    {
        var pg = Kit.Col(null, 8);
        pg.SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        var bar = Kit.Row(pg, 10);
        var snoozeCard = Kit.Card(bar, 8, Look.T.Soft);
        var snoozeParent = (Control)snoozeCard.GetParent();
        snoozeParent.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var sr = Kit.Row(snoozeCard);
        var snoozeText = Kit.Text(sr, "", 10, true);
        Kit.Spacer(sr);
        Kit.Pill(sr, "Wake them up", app.Unsnooze, "primary", small: true);
        var gap = Kit.Spacer(bar);
        var allOut = Kit.Pill(bar, "Bring everyone out", () => { app.BringEveryoneOut(); Refresh(true); }, "primary");
        var crew = Kit.Pill(bar, "Send everyone home", () => { app.SendAllHome(); Refresh(true); }, "ghost");
        refreshers.Add(() =>
        {
            allOut.Disabled = app.EveryoneOut();
            crew.Disabled = app.EveryoneHome();
            snoozeParent.Visible = app.Snoozed();
            gap.Visible = !app.Snoozed();
            if (app.Snoozed()) snoozeText.Text = $"zzz  Everyone's snoozing ({(int)((app.SnoozeUntil - Clock.Wall) / 60) + 1} min left)";
        });
        var sc = Scroll(out var inner);
        pg.AddChild(sc);
        var grid = new GridContainer { Columns = 2, SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        grid.AddThemeConstantOverride("h_separation", Kit.Px(12));
        grid.AddThemeConstantOverride("v_separation", Kit.Px(12));
        inner.AddChild(grid);
        foreach (var pid in app.Available) PestRow(grid, pid);
        var add = Kit.Card(grid, 14, Look.T.Bg);
        ((Control)add.GetParent()).SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        Kit.Text(add, "+  Make a pet from a picture", 11, true);
        Kit.Text(add, "Any PNG with a see-through background: a drawing, a sticker, your own pixel art. It gets idle, walk, hop, sleep and drag animations automatically.", 9, muted: true, wrap: 380);
        var ar = Kit.Row(add);
        Kit.Pill(ar, "Choose a picture...", () => PictureWizard.Open(app), "primary");
        return pg;
    }

    void PestRow(GridContainer grid, string pid)
    {
        var T = Look.T;
        var st = app.PestState(pid);
        var card = Kit.Card(grid);
        ((Control)card.GetParent()).SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var row = Kit.Row(card, 12);
        var picBox = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(92), Kit.Px(76)) };
        picBox.AddThemeStyleboxOverride("panel", UiTheme.Box(T.Card2, Kit.Px(14)));
        row.AddChild(picBox);
        var portrait = Portrait(pid, 2);
        if (portrait != null)
        {
            var pic = Kit.Picture(picBox, portrait.Tex, portrait.Draw * App.Dpi);
            pic.SizeFlagsVertical = Control.SizeFlags.ShrinkEnd;
        }
        var col = Kit.Col(row, 4);
        col.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var top = Kit.Row(col);
        string species = app.Names.GetValueOrDefault(pid) ?? ArtFiles.SpeciesName(pid);
        var name = Kit.Entry(top, st.Nick.Length > 0 ? st.Nick : species, "", 150);
        name.TooltipText = "Their name. Type a nickname and press Enter; clear it to go back to " + species;
        name.AddThemeFontOverride("font", Look.Bold);
        name.AddThemeFontSizeOverride("font_size", Look.Pt(12));
        name.AddThemeStyleboxOverride("normal", UiTheme.Box(Colors.Transparent, 6, null, 0, 2));
        name.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var sub = Kit.Text(null, "", 8, muted: true);
        void Rename()
        {
            string nick = name.Text.Trim();
            if (nick.Length > 24) nick = nick[..24];
            var s2 = app.PestState(pid);
            s2.Nick = nick == "" || nick == species ? "" : nick;
            if (app.Critters.TryGetValue(pid, out var c)) c.Name = s2.Nick.Length > 0 ? s2.Nick : species;
            sub.Text = s2.Nick.Length > 0 ? species : "";
            Settings.Save();
        }
        name.TextSubmitted += _ => { Rename(); name.ReleaseFocus(); };
        name.FocusExited += Rename;
        var pers = Kit.Choice(top, Needs.Personalities.Select(p => (p.id, $"{p.label}  –  {p.blurb}")).ToList(), st.Pers, v => { app.PestState(pid).Pers = v; Settings.Save(); });
        // show just the trait name on the button itself
        pers.TooltipText = "Personality: how hungry, sleepy, chatty and adventurous they are";
        for (int i = 0; i < pers.ItemCount; i++) if (i == pers.Selected) pers.Text = Needs.Personalities[i].label;
        pers.ItemSelected += i => pers.Text = Needs.Personalities[(int)i].label;
        pers.AddThemeFontSizeOverride("font_size", Look.Pt(9));
        pers.FitToLongestItem = false;
        sub.Text = st.Nick.Length > 0 && st.Nick != species ? species : "";
        col.AddChild(sub);
        var bars = Kit.Row(col, 12);
        if (Settings.Bool("needs"))
            foreach (var (label, colour, frac) in new (string, Color, Func<double>)[] {
                ("Food", T.Food, () => 1 - app.PestState(pid).Hunger), ("Water", T.Water, () => 1 - app.PestState(pid).Thirst),
                ("Energy", T.Energy, () => app.PestState(pid).Energy) })
            {
                var bc = Kit.Col(bars, 2);
                Kit.Text(bc, label, 8, muted: true);
                Kit.Bar(bc, colour, frac, 84, 8);
            }
        var hearts = Kit.Text(col, "", 10, color: T.Heart);
        var foot = Kit.Row(col, 6);
        var status = Kit.Text(foot, "", 9, muted: true);
        status.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        Kit.Spacer(foot);
        Kit.Pill(foot, "Pet", () => { if (app.Critters.TryGetValue(pid, out var c) && c.Departing == null) c.Petted(); }, "ghost", small: true);
        if (ArtFiles.IsUser(pid)) Kit.Pill(foot, "Delete", () => PictureWizard.Delete(app, pid), "ghost", small: true);
        var outB = Kit.Pill(foot, "Send home", () =>
        {
            bool on = !app.Critters.TryGetValue(pid, out var c) || c.Departing != null;
            app.TogglePest(pid, on);
            Refresh(true);
        }, small: true);
        outB.CustomMinimumSize = new Vector2(Kit.Px(92), 0);
        refreshers.Add(() =>
        {
            bool isOut = app.Critters.TryGetValue(pid, out var c) && c.Departing == null;
            outB.Text = isOut ? "Send home" : "Bring out";
            outB.ThemeTypeVariation = isOut ? "Ghost" : "Primary";
            int h = (int)Math.Round(app.PestState(pid).Fond * 5);
            hearts.Text = new string('♥', h) + new string('♡', 5 - h);
            status.Text = app.PestMood(pid, isOut ? c : null);
        });
    }

    // ---------------------------------------------------------------- Snacks
    Control PageSnacks()
    {
        var T = Look.T;
        var pg = Kit.Row(null, 14);
        var left = Kit.Card(pg, 16);
        ((Control)left.GetParent()).SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var stashHdr = Kit.Row(left);
        Kit.Text(stashHdr, "Your stash", 13, true);
        Kit.Spacer(stashHdr);
        Kit.Pill(stashHdr, "Pop out the snack bag", PopBag, "ghost", small: true);
        Kit.Text(left, "Drag a snack onto your desktop. Whoever wants it most comes running.", 9, muted: true);
        var grid = new GridContainer { Columns = 4 };
        grid.AddThemeConstantOverride("h_separation", Kit.Px(10));
        grid.AddThemeConstantOverride("v_separation", Kit.Px(10));
        left.AddChild(grid);
        foreach (var kv in app.ItemMeta) Tile(grid, kv.Key);
        var right = Kit.Col(pg, 14);
        right.CustomMinimumSize = new Vector2(Kit.Px(340), 0);
        var earn = Kit.Card(right, 16);
        Kit.Text(earn, "How to earn more", 11, true);
        foreach (var (icon, what, gets) in Earn)
        {
            var r = Kit.Row(earn, 6);
            Kit.Text(r, icon, 11, true, color: T.Accent).CustomMinimumSize = new Vector2(Kit.Px(18), 0);
            var w = Kit.Text(r, what, 9, wrap: 200);
            w.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            Kit.Text(r, gets, 9, true, muted: true);
        }
        var nextLbl = Kit.Text(earn, "", 8, muted: true);
        Kit.Bar(earn, T.Accent2, () => (Settings.S["stats"]?["earn"]?.GetValue<double>() ?? 0) / 1800, 300, 8);
        refreshers.Add(() => nextLbl.Text = $"Next active-time snack in {Math.Max(1, (int)(30 - (Settings.S["stats"]?["earn"]?.GetValue<double>() ?? 0) / 60))} min");
        var favs = Kit.Card(right, 16);
        Kit.Text(favs, "Favourites", 11, true);
        var fg = new GridContainer { Columns = 2 };
        fg.AddThemeConstantOverride("h_separation", Kit.Px(16));
        favs.AddChild(fg);
        foreach (var kv in app.ItemMeta)
            foreach (var pidN in (kv.Value?["favourite_of"] as JsonArray) ?? new JsonArray())
            {
                string pid = pidN.GetValue<string>();
                if (!app.Available.Contains(pid)) continue;
                var st = app.PestState(pid);
                string nm = st.Nick.Length > 0 ? st.Nick : app.Names.GetValueOrDefault(pid, pid);
                Kit.Text(fg, $"{nm.Split(' ')[^1]} ♥ {app.ItemLabel(kv.Key).ToLowerInvariant()}", 9);
            }
        Kit.Text(favs, "The cat won't touch fruit or bread.", 8, muted: true);
        return pg;
    }

    void Tile(GridContainer grid, string item)
    {
        var T = Look.T;
        var f = app.ItemSprites.Get($"{item}_0", 'r');
        if (f == null) return;
        var tile = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(100), Kit.Px(126)), MouseDefaultCursorShape = Control.CursorShape.PointingHand };
        tile.AddThemeStyleboxOverride("panel", UiTheme.Box(T.Card2, Kit.Px(10), null, 0, Kit.Px(6)));
        grid.AddChild(tile);
        var col = Kit.Col(tile, 2);
        col.MouseFilter = Control.MouseFilterEnum.Ignore;
        float zoom = f.W < 40 ? 2 : f.W > 70 ? 0.5f : 1;
        var pic = Kit.Picture(col, f.Tex, f.Draw * zoom * App.Dpi / Math.Max(1, App.Dpi), smoothOr: Settings.Str("style") != "pixel");
        pic.MouseFilter = Control.MouseFilterEnum.Ignore;
        var lbl = Kit.Text(col, app.ItemLabel(item), 8, muted: true);
        lbl.HorizontalAlignment = HorizontalAlignment.Center;
        lbl.MouseFilter = Control.MouseFilterEnum.Ignore;
        var cnt = Kit.Text(col, "0", 11, true);
        cnt.HorizontalAlignment = HorizontalAlignment.Center;
        cnt.MouseFilter = Control.MouseFilterEnum.Ignore;
        tile.GuiInput += e => { if (e is InputEventMouseButton mb && mb.Pressed && mb.ButtonIndex == MouseButton.Left) DragStart(item); };
        refreshers.Add(() =>
        {
            int n = app.InvCount(item);
            cnt.Text = n.ToString();
            cnt.AddThemeColorOverride("font_color", n > 0 ? Look.T.Ink : Look.T.Muted);
        });
    }

    // dragging a snack out onto the desktop
    void DragStart(string item)
    {
        if (app.InvCount(item) <= 0) return;
        dragItem = item;
        var f = app.ItemSprites.Get($"{item}_0", 'r');
        ghost = new Window
        {
            Borderless = true, Transparent = true, TransparentBg = true, AlwaysOnTop = true, Unfocusable = true, Unresizable = true,
            Size = new Vector2I(f.W, f.H), Title = "snack",
        };
        var s = new Sprite2D { Texture = f.Tex, Centered = false, Scale = Vector2.One * f.Draw };
        ghost.AddChild(s);
        app.Root.AddChild(ghost);
        var h = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, ghost.GetWindowId());
        if (Win32.IsWindows && h != IntPtr.Zero)
        {
            Win32.SetExStyle(h, Win32.GetExStyle(h) | Win32.WS_EX_TRANSPARENT | Win32.WS_EX_LAYERED | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE);
            Win32.SetLayeredWindowAttributes(h, 0, 255, Win32.LWA_ALPHA);
        }
        DragMove();
    }

    void DragMove()
    {
        if (ghost == null) return;
        var c = app.Cursor;
        var h = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, ghost.GetWindowId());
        if (Win32.IsWindows && h != IntPtr.Zero)
        {
            var tl = Overlays.ScreenPoint(Overlays.GodotPoint(c) - ghost.Size / 2);
            Win32.PlaceWindow(h, Win32.HWND_TOPMOST, (int)tl.X, (int)tl.Y, 0, 0, Win32.SWP_NOSIZE | Win32.SWP_NOACTIVATE);
        }
        else ghost.Position = Overlays.GodotPos(c) - ghost.Size / 2;
    }

    void DragEnd()
    {
        var c = app.Cursor;
        ghost.QueueFree();
        ghost = null;
        bool inside = false;
        if (IsOpen)
        {
            var h = d.Hwnd;
            if (Win32.IsWindows && h != IntPtr.Zero && Win32.WindowRect(h, out var r)) inside = c.X >= r.Left && c.X <= r.Right && c.Y >= r.Top && c.Y <= r.Bottom;
        }
        if (bag != null && bag.Open && Win32.IsWindows && bag.Hwnd != IntPtr.Zero && Win32.WindowRect(bag.Hwnd, out var br))
            inside |= c.X >= br.Left && c.X <= br.Right && c.Y >= br.Top && c.Y <= br.Bottom;
        if (!inside) { app.DropSnack(dragItem, c.X, c.Y); Refresh(true); RefreshBag(); }
    }

    // ---------------------------------------------------------------- Tools
    Control PageTools()
    {
        var T = Look.T;
        var pg = Scroll(out var inner);
        TwoCols(inner, out var left, out var right);
        var todo = Kit.Card(left, 16);
        ((Control)todo.GetParent()).SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        TodoUi(todo, out todoList, out todoCount, true);
        ((Control)todoList.GetParent()).CustomMinimumSize = new Vector2(0, Kit.Px(460));
        FillTodo(todoList, todoCount);          // now: opening the Den straight onto Tools refreshes before it counts as open
        onceRefreshers.Add(RefreshTodo);
        // note
        var nc = Kit.Card(right, 16);
        var nh = Kit.Row(nc);
        Kit.Text(nh, "Sticky note", 13, true);
        Kit.Spacer(nh);
        Kit.Pill(nh, "Pop out", PopNote, "ghost", small: true);
        note = new TextEdit { Text = Settings.Str("notes"), WrapMode = TextEdit.LineWrappingMode.Boundary, CustomMinimumSize = new Vector2(0, Kit.Px(150)) };
        note.AddThemeFontSizeOverride("font_size", Look.Pt(10));
        note.TextChanged += () => SaveNote(note);
        nc.AddChild(note);
        NoteSwatches(nc);
        PaintNotes();
        // focus timer
        var tm = Kit.Card(right, 16);
        Kit.Text(tm, "Focus timer", 13, true);
        var big = Kit.Title(tm, "", 26);
        var subT = Kit.Text(tm, "", 9, muted: true);
        var btns = Kit.Row(tm, 6);
        string timerState = null;
        refreshers.Add(() =>
        {
            var P = app.Pomo;
            string state, bigT, sub;
            if (!Settings.Bool("pomodoro_enabled")) { bigT = "--:--"; sub = "The Pomodoro timer is off (Settings)."; state = "off"; }
            else if (P.Phase == "idle") { bigT = $"{P.Minutes("focus")}:00"; sub = P.Count > 0 ? $"{P.Count} done today" : "Ready when you are."; state = "idle"; }
            else
            {
                int secs = (int)P.Remaining();
                bigT = $"{secs / 60}:{secs % 60:00}";
                sub = ArtFiles.Cap(Pomodoro.Labels[P.Phase].ToLowerInvariant()) + (P.Paused ? " (paused)" : "");
                state = P.Paused ? "paused" : "running";
            }
            big.Text = bigT;
            big.AddThemeColorOverride("font_color", state == "running" ? Look.T.Accent : Look.T.Ink);
            subT.Text = sub;
            if (state == timerState) return;
            timerState = state;
            foreach (var ch in btns.GetChildren()) ch.QueueFree();
            if (state == "idle")
            {
                Kit.Pill(btns, "Start focus", () => P.Start("focus"), "primary");
                Kit.Pill(btns, "Short break", () => P.Start("short"), "ghost");
                Kit.Pill(btns, "Long break", () => P.Start("long"), "ghost");
            }
            else if (state is "running" or "paused")
            {
                Kit.Pill(btns, state == "paused" ? "Resume" : "Pause", P.Toggle, "primary");
                Kit.Pill(btns, "Skip", P.Skip, "ghost");
                Kit.Pill(btns, "Stop", P.Stop, "ghost");
            }
        });
        // the timer's settings, right under it
        {
            VBoxContainer ts;
            ts = Section(right, "Focus timer settings");
            Toggle(ts, "pomodoro_enabled", "Enabled");
            Num(ts, "pomo_work", "Focus for", " min");
            Num(ts, "pomo_short", "Short break", " min");
            Num(ts, "pomo_long", "Long break", " min");
            Num(ts, "pomo_long_every", "Long break after every", " pomodoros", 1, 12);
            Toggle(ts, "pomo_auto_breaks", "Start breaks automatically");
            Toggle(ts, "pomo_auto_focus", "Start the next focus automatically");
            Toggle(ts, "pomo_quiet", "Pests stay quiet while you focus");
            Toggle(ts, "pomo_badge", "Show the timer badge");
        }
        // countdowns
        var cdc = Kit.Card(right, 16);
        var cdh = Kit.Row(cdc);
        Kit.Text(cdh, "Countdown", 13, true);
        Kit.Spacer(cdh);
        Kit.Text(cdh, "a pest tells you when it's up", 9, muted: true);
        var cdr = Kit.Row(cdc, 6);
        var cdWhat = Kit.Entry(cdr, "", "Pizza in the oven...", 90);
        cdWhat.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var cdWhen = Kit.Entry(cdr, "", "12 or 5:40pm", 96);
        var cdHint = Kit.Text(cdc, "Minutes (12), hours and minutes (1h30) or a time (5:40pm).", 8, muted: true);
        void AddCd()
        {
            if (!app.Countdowns.Add(cdWhat.Text, cdWhen.Text)) { cdHint.Text = "That didn't make sense as a time. Try 12, 1h30 or 5:40pm."; return; }
            cdWhat.Text = ""; cdWhen.Text = ""; cdHint.Text = "Minutes (12), hours and minutes (1h30) or a time (5:40pm).";
        }
        cdWhat.TextSubmitted += _ => AddCd();
        cdWhen.TextSubmitted += _ => AddCd();
        Kit.Pill(cdr, "Start", AddCd, "primary");
        var quick = Kit.Row(cdc, 6);
        foreach (int mins in new[] { 5, 10, 25, 60 }) { int mm = mins; Kit.Pill(quick, mm < 60 ? $"{mm} min" : "1 hour", () => app.Countdowns.AddMinutes(cdWhat.Text.Trim().Length > 0 ? cdWhat.Text : $"{(mm < 60 ? mm + " minutes" : "An hour")}", mm), "ghost", small: true); }
        var cdList = Kit.Col(cdc, 4);
        var cdLabels = new List<(Countdowns.Item, Label)>();
        void FillCd()
        {
            if (!GodotObject.IsInstanceValid(cdList)) return;
            foreach (var ch in cdList.GetChildren()) ch.QueueFree();
            cdLabels.Clear();
            foreach (var it in app.Countdowns.Items)
            {
                var item = it;
                var r = Kit.Row(cdList, 8);
                var left = Kit.Text(r, "", 11, true);
                left.CustomMinimumSize = new Vector2(Kit.Px(76), 0);
                var l = Kit.Text(r, it.Label, 10, wrap: 170);
                l.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
                Kit.Text(r, it.End.ToString("h:mm tt"), 8, muted: true);
                Kit.Pill(r, "✕", () => app.Countdowns.Remove(item), "ghost", small: true);
                cdLabels.Add((it, left));
            }
            TickCd();
        }
        void TickCd()
        {
            foreach (var (it, l) in cdLabels) if (GodotObject.IsInstanceValid(l)) l.Text = Countdowns.Left(it.End - DateTime.Now);
        }
        FillCd();
        app.Countdowns.Changed = FillCd;
        var cdTimer = new Godot.Timer { WaitTime = 0.5, Autostart = true };
        cdTimer.Timeout += TickCd;
        cdc.AddChild(cdTimer);
        Toggle(cdc, "countdown_badge", "Show the soonest on a badge", "Drag the badge anywhere; click it for this tab.");
        // schedule
        var sch = Kit.Card(right, 16);
        var sh = Kit.Row(sch);
        Kit.Text(sh, "Schedule", 13, true);
        Kit.Spacer(sh);
        Kit.Text(sh, "a pest tells you when", 9, muted: true);
        var srow = Kit.Row(sch, 6);
        var timeIn = Kit.Entry(srow, "", "12:30", 64);
        var whatIn = Kit.Entry(srow, "", "Lunch, stand-up...", 90);
        whatIn.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var orow = Kit.Row(sch, 6);
        string rep = "once"; int lead = 5;
        Kit.Choice(orow, new[] { ("once", "Just once"), ("daily", "Every day"), ("weekdays", "Weekdays") }, rep, v => rep = v).TooltipText = "How often it repeats";
        Kit.Choice(orow, new[] { ("0", "On the time"), ("5", "5 min before"), ("10", "10 min before"), ("15", "15 min before") }, "5", v => lead = int.Parse(v)).TooltipText = "When a pest tells you about it";
        Kit.Spacer(orow);
        var hint = Kit.Text(sch, "", 8, muted: true);
        void AddIt()
        {
            if (Schedule.ParseTime(timeIn.Text) == null) { hint.Text = "That time didn't make sense. Try 12:30, 1:30pm or 9."; return; }
            if (whatIn.Text.Trim().Length == 0) { hint.Text = "What's happening then?"; return; }
            app.Schedule.Add(whatIn.Text, timeIn.Text, rep, lead);
            timeIn.Text = ""; whatIn.Text = ""; hint.Text = "";
        }
        timeIn.TextSubmitted += _ => AddIt();
        whatIn.TextSubmitted += _ => AddIt();
        Kit.Pill(orow, "Add", AddIt, "primary");
        schedList = Kit.Col(sch, 4);
        RefreshSchedule();
        app.Schedule.Changed = RefreshSchedule;
        VBoxContainer sec;
        sec = Section(right, "Reminders");
        Toggle(sec, "hydration_enabled", "Hydration reminder");
        Num(sec, "hydration_minutes", "Every", " min");
        Toggle(sec, "hydration_on_clock", "Line up with the clock", "60 = the top of every hour.");
        Toggle(sec, "movement_enabled", "Movement reminder");
        Num(sec, "movement_minutes", "Every", " min");
        Toggle(sec, "movement_on_clock", "Line up with the clock", "30 = on the hour and half hour.");
        Toggle(sec, "todo_enabled", "To-do list");
        Num(sec, "todo_nag_minutes", "Nudge me about open tasks every", " min (0 = never)", 0, 480);
        Num(sec, "urgent_minutes", "Pop up about urgent tasks (!) every", " min", 2, 240);
        return pg;
    }

    VBoxContainer schedList;

    public void RefreshSchedule()
    {
        if (schedList == null || !GodotObject.IsInstanceValid(schedList)) return;
        foreach (var ch in schedList.GetChildren()) ch.QueueFree();
        var now = DateTime.Now;
        foreach (var e in app.Schedule.Items)
        {
            var entry = e;
            var r = Kit.Row(schedList, 8);
            var t = Kit.Text(r, e.When, 10, true);
            t.CustomMinimumSize = new Vector2(Kit.Px(70), 0);
            var next = Schedule.Next(e, now);
            string when = e.Repeat == "once" ? (next?.Date == now.Date ? "today" : next != null ? "tomorrow" : "done") : e.RepeatLabel;
            var l = Kit.Text(r, e.Text, 10, wrap: 150);
            l.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            Kit.Text(r, when, 8, muted: true);
            Kit.Pill(r, "✕", () => app.Schedule.Delete(entry), "ghost", small: true);
        }
        if (app.Schedule.Items.Count == 0) Kit.Text(schedList, "Nothing scheduled. Add a meeting or lunch and a pest pops up to tell you.", 9, muted: true, wrap: 300);
    }

    /// <summary>The to-do list's parts: a header (with Pop out in the Den), the entry, the list and Clear done.
    /// Used by the Den's Tools page and by the popped-out window; both show the same list.</summary>
    void TodoUi(VBoxContainer into, out VBoxContainer list, out Label count, bool inDen)
    {
        var hdr = Kit.Row(into);
        Kit.Text(hdr, "To-do", 13, true);
        Kit.Spacer(hdr);
        count = Kit.Text(hdr, "", 9, muted: true);
        if (inDen) Kit.Pill(hdr, "Pop out", PopTodo, "ghost", small: true);
        var add = Kit.Row(into);
        var entry = Kit.Entry(add, "", "Something to do...", inDen ? 200 : 100);
        entry.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        void Add() { app.Todo.Add(entry.Text); entry.Text = ""; }
        entry.TextSubmitted += _ => Add();
        Kit.Pill(add, "Add", Add, "primary");
        var sc = Scroll(out list);
        sc.CustomMinimumSize = new Vector2(0, Kit.Px(inDen ? 220 : 120));
        into.AddChild(sc);
        list.AddThemeConstantOverride("separation", Kit.Px(4));
        var foot = Kit.Row(into);
        if (inDen) Kit.Text(foot, "Click a task to edit it.", 8, muted: true);
        Kit.Spacer(foot);
        Kit.Pill(foot, "Clear done", app.Todo.ClearDone, "ghost", small: true);
    }

    public void RefreshTodo()
    {
        if (todoList != null && GodotObject.IsInstanceValid(todoList)) FillTodo(todoList, todoCount);
        if (todoWin != null && todoWin.Open && GodotObject.IsInstanceValid(todoWinList)) FillTodo(todoWinList, todoWinCount);
    }

    void FillTodo(VBoxContainer list, Label count)
    {
        foreach (var ch in list.GetChildren()) ch.QueueFree();
        var items = app.Todo.Items;
        float wrap = list == todoWinList ? 0 : 300;          // the pop-out wraps to whatever width it's given
        for (int i = 0; i < items.Count; i++)
        {
            int idx = i;
            var it = items[i];
            var r = Kit.Row(list, 8);
            var box = new CheckBox { ButtonPressed = it.Done, FocusMode = Control.FocusModeEnum.None, SizeFlagsVertical = Control.SizeFlags.ShrinkBegin };
            box.Toggled += on => app.Todo.SetDone(idx, on);
            r.AddChild(box);
            if (todoEditing == idx && (todoEditIn == null || todoEditIn == list))
            {
                var ed = Kit.Entry(r, it.Text, "", 80);
                ed.TooltipText = "Edit the task, then press Enter";
                ed.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
                bool done = false;
                void Finish(bool keep)
                {
                    if (done || !GodotObject.IsInstanceValid(ed) || ed.IsQueuedForDeletion()) return;
                    done = true;
                    todoEditing = -1; todoEditIn = null;
                    if (keep) app.Todo.Edit(idx, ed.Text); else RefreshTodo();
                }
                ed.TextSubmitted += _ => Finish(true);
                ed.FocusExited += () => Callable.From(() => Finish(true)).CallDeferred();
                ed.GuiInput += e => { if (e is InputEventKey { Pressed: true, Keycode: Key.Escape }) Finish(false); };
                Callable.From(() => { if (GodotObject.IsInstanceValid(ed)) { ed.GrabFocus(); ed.CaretColumn = ed.Text.Length; } }).CallDeferred();
            }
            else
            {
                var l = Kit.Text(r, it.Done ? Strike(it.Text) : it.Text, 10, it.Urgent && !it.Done, muted: it.Done, wrap: wrap);
                l.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
                if (wrap == 0) { l.AutowrapMode = TextServer.AutowrapMode.WordSmart; l.CustomMinimumSize = new Vector2(Kit.Px(60), 0); }
                l.MouseFilter = Control.MouseFilterEnum.Stop;
                l.MouseDefaultCursorShape = Control.CursorShape.Ibeam;
                l.TooltipText = "Click to edit";
                l.GuiInput += e =>
                {
                    if (e is InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left })
                        Callable.From(() => { todoEditing = idx; todoEditIn = list; RefreshTodo(); }).CallDeferred();
                };
            }
            if (!it.Done)
            {
                var urg = Kit.Pill(r, "!", () => app.Todo.SetUrgent(idx, !it.Urgent), it.Urgent ? "primary" : "ghost", small: true);
                urg.TooltipText = it.Urgent ? "Urgent: a pest pops up about it every few minutes. Click to make it ordinary." : "Mark urgent: a pest pops up over your windows about it until it's done";
            }
            Kit.Pill(r, "✕", () => { todoEditing = -1; app.Todo.Delete(idx); }, "ghost", small: true);
        }
        if (items.Count == 0) Kit.Text(list, "Nothing yet. Add something above;\na pest celebrates when you tick it off.", 9, muted: true);
        int left = items.Count(i => !i.Done);
        if (count != null && GodotObject.IsInstanceValid(count)) count.Text = items.Count > 0 ? $"{left} left" : "";
    }

    public void EditTodoForTest(int idx) { todoEditing = idx; todoEditIn = todoWinList; RefreshTodo(); }

    /// <summary>The to-do list in its own small window that stays on top of your others.</summary>
    public void PopTodo()
    {
        if (todoWin != null && todoWin.Open) { todoWin.Focus(); return; }
        todoWin = new Dialog("To-do", resizable: true, pad: 14);
        todoWin.Win.WrapControls = false;
        todoWin.Win.AlwaysOnTop = true;
        todoWin.Body.SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        TodoUi(todoWin.Body, out todoWinList, out todoWinCount, false);
        ((Control)todoWinList.GetParent()).SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        FillTodo(todoWinList, todoWinCount);
        todoWin.Show();
        todoWin.Win.Size = new Vector2I(Kit.Px(340), Kit.Px(400));
    }

    // sticky note colours: paper, then ink
    public static readonly (string id, string label, Color paper, Color ink)[] NoteColours =
    {
        ("theme", "Plain", default, default),
        ("yellow", "Yellow", new Color("fff1a8"), new Color("3d3520")),
        ("pink", "Pink", new Color("ffd3e0"), new Color("432532")),
        ("blue", "Blue", new Color("cfe6ff"), new Color("1f3346")),
        ("green", "Green", new Color("d4f2c8"), new Color("233a1e")),
        ("lilac", "Lilac", new Color("e4d8ff"), new Color("31274a")),
        ("peach", "Peach", new Color("ffdcc2"), new Color("472d1c")),
    };

    void NoteSwatches(Node into)
    {
        var row = Kit.Row(into, 6);
        foreach (var (id, label, paper, _) in NoteColours)
        {
            string cid = id;
            bool on = Settings.Str("note_color", "theme") == id;
            var fill = id == "theme" ? Look.T.Card : paper;
            var b = new Button { CustomMinimumSize = new Vector2(Kit.Px(20), Kit.Px(20)), TooltipText = label, FocusMode = Control.FocusModeEnum.None,
                MouseDefaultCursorShape = Control.CursorShape.PointingHand };
            int rad = Kit.Px(10);
            foreach (var st in new[] { "normal", "hover", "pressed" })
                b.AddThemeStyleboxOverride(st, UiTheme.Box(fill, rad, on ? Look.T.Accent : st == "hover" ? Look.T.Ink : Look.T.Line, on ? 2 : 1, 0));
            b.Pressed += () => { Settings.Set("note_color", cid); Settings.Save(); PaintNotes(); RebuildSwatches(); };
            row.AddChild(b);
            swatchRows.Add(row);
        }
    }
    readonly List<HBoxContainer> swatchRows = new();

    void RebuildSwatches()
    {
        foreach (var row in swatchRows.Distinct().ToList())
        {
            if (!GodotObject.IsInstanceValid(row)) continue;
            var parent = row.GetParent();
            int at = row.GetIndex();
            row.QueueFree();
            parent.RemoveChild(row);
            NoteSwatches(parent);
            var made = swatchRows[^1];
            parent.MoveChild(made, at);
        }
        swatchRows.RemoveAll(r => !GodotObject.IsInstanceValid(r) || r.IsQueuedForDeletion());
    }

    void PaintNotes()
    {
        var c = NoteColours.FirstOrDefault(n => n.id == Settings.Str("note_color", "theme"));
        bool plain = c.id is null or "theme";
        var paper = plain ? Look.T.Soft : c.paper;
        foreach (var (ed, rad) in new[] { (note, Kit.Px(8)), (noteWinText, 0) })
        {
            if (ed == null || !GodotObject.IsInstanceValid(ed)) continue;
            ed.AddThemeStyleboxOverride("normal", UiTheme.Box(paper, rad, null, 0, Kit.Px(10)));
            ed.AddThemeStyleboxOverride("focus", UiTheme.Box(paper, rad, rad > 0 ? Look.T.Accent : null, rad > 0 ? 1 : 0, Kit.Px(10)));
            if (plain) { ed.RemoveThemeColorOverride("font_color"); ed.RemoveThemeColorOverride("caret_color"); }
            else { ed.AddThemeColorOverride("font_color", c.ink); ed.AddThemeColorOverride("caret_color", c.ink); }
        }
        if (noteWinBack != null && GodotObject.IsInstanceValid(noteWinBack))
            noteWinBack.AddThemeStyleboxOverride("panel", UiTheme.Box(paper, 0, null, 0, 0));
    }
    PanelContainer noteWinBack;

    static string Strike(string s) => string.Concat(s.Select(c => c + "̶"));

    void SaveNote(TextEdit from)
    {
        Settings.Set("notes", from.Text);
        foreach (var other in new[] { note, noteWinText })
            if (other != null && other != from && GodotObject.IsInstanceValid(other) && other.Text != from.Text) other.Text = from.Text;
        noteSaveAt = Clock.Now + 1.5;
    }

    /// <summary>A small sticky note that stays on top of your windows.</summary>
    public void PopNote()
    {
        if (noteWin != null && noteWin.Open) { noteWin.Focus(); return; }
        noteWin = new Dialog("Note", resizable: true, pad: 0);
        noteWin.Win.WrapControls = false;
        noteWin.Win.AlwaysOnTop = true;
        noteWin.Win.Size = new Vector2I(Kit.Px(280), Kit.Px(240));
        noteWinText = new TextEdit { Text = Settings.Str("notes"), WrapMode = TextEdit.LineWrappingMode.Boundary, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        noteWinText.TextChanged += () => SaveNote(noteWinText);
        noteWin.Body.SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        noteWin.Body.AddThemeConstantOverride("separation", 0);
        noteWin.Body.AddChild(noteWinText);
        noteWinBack = new PanelContainer();
        var pad = new MarginContainer();
        foreach (var side in new[] { "left", "right", "top", "bottom" }) pad.AddThemeConstantOverride("margin_" + side, Kit.Px(side == "top" ? 4 : 8));
        noteWinBack.AddChild(pad);
        noteWin.Body.AddChild(noteWinBack);
        NoteSwatches(pad);
        PaintNotes();
        noteWin.Show();
        noteWin.Win.Size = new Vector2I(Kit.Px(280), Kit.Px(240));
    }

    // ---------------------------------------------------------------- Stats
    Control PageStats()
    {
        var T = Look.T;
        var pg = Kit.Col(null, 14);
        var tiles = Kit.Row(pg, 12);
        var labels = new Dictionary<string, Label>();
        foreach (var (key, title) in new[] { ("active", "Active today"), ("typing", "Typing today"), ("keys", "Keystrokes (about)"), ("clicks", "Clicks") })
        {
            var c = Kit.Card(tiles, 14);
            ((Control)c.GetParent()).SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            Kit.Text(c, title, 9, muted: true);
            labels[key] = Kit.Title(c, "0", 22);
        }
        // the pests' side of the day: today big, the week small
        var tiles2 = Kit.Row(pg, 12);
        var subs = new Dictionary<string, Label>();
        foreach (var (key, title) in new[] { ("pets", "Pets given"), ("snacks", "Snacks shared"), ("todos", "To-dos done"), ("pomos", "Focus sessions"), ("water", "Glasses of water"), ("streak", "Day streak") })
        {
            var c = Kit.Card(tiles2, 12);
            ((Control)c.GetParent()).SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            Kit.Text(c, title, 8, muted: true);
            labels[key] = Kit.Title(c, "0", 18);
            subs[key] = Kit.Text(c, "", 8, muted: true);
        }
        var fav = Kit.Text(pg, "", 9, muted: true);
        var chart = Kit.Card(pg, 16);
        ((Control)chart.GetParent()).SizeFlagsVertical = Control.SizeFlags.ExpandFill;
        var hdr = Kit.Row(chart);
        Kit.Text(hdr, "This week", 13, true);
        Kit.Spacer(hdr);
        foreach (var (col, txt) in new[] { (T.Accent, "typing"), (T.Track, "active") })
        {
            var sw = new ColorRect { Color = col, CustomMinimumSize = new Vector2(Kit.Px(12), Kit.Px(12)), SizeFlagsVertical = Control.SizeFlags.ShrinkCenter };
            hdr.AddChild(sw);
            Kit.Text(hdr, txt, 9, muted: true);
        }
        var cv = new ChartControl { Stats = app.Stats, CustomMinimumSize = new Vector2(0, Kit.Px(260)), SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        chart.AddChild(cv);
        Kit.Text(chart, "Counts only. Desktop Pests notices that you type or click, never what: nothing about your keys, windows or files is read or stored.", 8, muted: true);
        refreshers.Add(() =>
        {
            var w = app.Stats.Week();
            var today = w[^1];
            labels["active"].Text = Mins(today.active);
            labels["typing"].Text = Mins(today.typing);
            labels["keys"].Text = today.keys.ToString("N0");
            labels["clicks"].Text = today.clicks.ToString("N0");
            var S = app.Stats;
            foreach (var key in new[] { "pets", "snacks", "todos", "pomos", "water" })
            {
                labels[key].Text = ((int)S.Get(key)).ToString("N0");
                subs[key].Text = $"{(int)S.WeekSum(key):N0} this week" + (key == "pomos" && S.WeekSum("focus_min") > 0 ? $" · {Mins(S.WeekSum("focus_min") )}" : "");
            }
            int streak = S.Streak();
            labels["streak"].Text = streak.ToString();
            subs["streak"].Text = streak == 1 ? "day active" : "days active in a row";
            var mp = S.MostPetted();
            fav.Text = mp != null ? $"Most petted this week: {app.Names.GetValueOrDefault(mp, ArtFiles.Cap(mp))}  ·  Special moves today: {(int)S.Get("specials")}" : $"Special moves today: {(int)S.Get("specials")}";
            cv.QueueRedraw();
        });
        return pg;
    }

    // ---------------------------------------------------------------- Weather
    static readonly string[] WeatherLookKeys = { "weather_rain_look", "weather_amount", "weather_speed", "weather_wind_mode", "weather_wind", "weather_depth",
        "weather_clouds", "weather_splashes", "weather_glass", "weather_pile", "mix_fog", "mix_wind", "mix_leaves", "mix_petals", "weather_frost", "weather_near", "weather_shelter" };

    void Set(string key, object v) { Settings.Set(key, v); app.SettingsChanged(); app.Sky.Rebuild(); }

    VBoxContainer Section(Control col, string title)
    {
        var c = Kit.Card(col, 14);
        Kit.Text(c, title, 12, true);
        return c;
    }

    /// <summary>A section whose title row has room on the right for a button (which keeps its room even while
    /// it's hidden, so the card never changes height).</summary>
    VBoxContainer Section(Control col, string title, out HBoxContainer head)
    {
        var c = Kit.Card(col, 14);
        head = Kit.Row(c, 8);
        Kit.Text(head, title, 12, true);
        Kit.Spacer(head);
        return c;
    }

    /// <summary>Shows or "hides" a button without moving anything around it: hidden, it's see-through and can't be clicked.</summary>
    static void Present(Button b, bool on)
    {
        b.Modulate = on ? Colors.White : new Color(1, 1, 1, 0);
        b.Disabled = !on;
        b.MouseFilter = on ? Control.MouseFilterEnum.Stop : Control.MouseFilterEnum.Ignore;
        b.FocusMode = Control.FocusModeEnum.None;
    }

    void Toggle(Control parent, string key, string text, string sub = null) =>
        Kit.Toggle(parent, text, Settings.Bool(key), on => Set(key, on), sub, 300);

    Dictionary<string, Button> Segmented(Control parent, string label, (string id, string label)[] items, string current, Action<string> set)
    {
        var buttons = new Dictionary<string, Button>();
        if (label != null) Kit.Text(parent, label, 9, muted: true);
        var row = Kit.Row(parent, 4);
        var group = new ButtonGroup();
        foreach (var (id, lab) in items)
        {
            var b = new Button { Text = lab, ToggleMode = true, ButtonGroup = group, ButtonPressed = id == current, FocusMode = Control.FocusModeEnum.None };
            b.AddThemeFontSizeOverride("font_size", Look.Pt(9));
            b.AddThemeStyleboxOverride("pressed", UiTheme.Chosen());
            b.AddThemeColorOverride("font_pressed_color", Look.T.AccentInk);
            b.AddThemeColorOverride("font_hover_pressed_color", Look.T.AccentInk);
            string i2 = id;
            b.Pressed += () => set(i2);
            row.AddChild(b);
            buttons[id] = b;
        }
        return buttons;
    }

    Control PageWeather()
    {
        var sc = Scroll(out var inner);
        TwoCols(inner, out var left, out var right);
        var sec = Section(left, "Weather");
        var choices = new List<(string id, string label)> { ("off", "Off"), ("local", "Live, for my location"), ("random", "Random") };
        choices.AddRange(Forecast.Modes);
        var row = Kit.Row(sec);
        OptionButton every = null;
        Kit.Choice(row, choices, Settings.Str("weather", "off"), v =>
        {
            if (v == "local" && Settings.IsNull("weather_lat")) { PlaceWindow.Open(app); return; }
            if (v == "random") app.Weather.Reroll();
            if (every != null) every.Visible = v == "random";
            if (v != Settings.Str("weather")) app.Weather.RefreshNow();
            Settings.Set("weather", v);
            if (v != "off") Settings.Set("weather_sky", true);
            app.SettingsChanged();
            app.Sky.Rebuild();
        });
        every = Kit.Choice(row, Forecast.RandomEvery, Settings.Str("weather_random_every", "30"), v =>
        {
            Settings.Set("weather_random_every", v);
            Settings.Save();
            app.Weather.Reroll();
        });
        every.TooltipText = "How often Random changes the weather";
        every.Visible = Settings.Str("weather", "off") == "random";
        Kit.Pill(row, "Set my location...", () => PlaceWindow.Open(app), "ghost", small: true);
        var place = Kit.Text(sec, "", 9, muted: true);
        var now = Kit.Text(sec, "", 10, true);
        Toggle(sec, "weather_sky", "Show weather effects", "Rain, snow and the rest, across the screen.");
        refreshers.Add(() =>
        {
            place.Text = $"Location: {(Settings.Str("weather_place") is { Length: > 0 } p ? p : "not set")}";
            var wx = app.Weather.Now();
            string m = Settings.Str("weather", "off");
            string text;
            if (m == "off") text = "Weather is off.";
            else if (wx == null) text = app.Weather.Status() ?? "Looking up the weather...";
            else
            {
                text = m == "local" ? app.Weather.Status() : m == "random" ? app.Weather.RandomStatus() : $"Now: {choices.FirstOrDefault(c => c.id == m).label}";
                if (wx.WindX is float wxw && m == "local" && Math.Abs(wxw) > 0.05f) text += $"  ·  wind {(wxw > 0 ? "→" : "←")}";
            }
            now.Text = text ?? "";
        });
        sec = Section(left, "How it looks");
        Segmented(sec, "Rain looks like", new[] { ("streaks", "Soft streaks"), ("drops", "Drops") }, Settings.Str("weather_rain_look"), v => Set("weather_rain_look", v));
        Kit.Slider(sec, "Amount", 0.25, 2, 0.05, Settings.Num("weather_amount", 1), v => Set("weather_amount", Math.Round(v, 2)), v => $"{v * 100:0}%");
        Kit.Slider(sec, "Falling speed", 0.5, 1.5, 0.05, Settings.Num("weather_speed", 1), v => Set("weather_speed", Math.Round(v, 2)), v => $"{v * 100:0}%");
        Segmented(sec, "Depth", new[] { ("flat", "Flat"), ("normal", "Normal"), ("deep", "Deep") }, Settings.Str("weather_depth"), v => Set("weather_depth", v));
        Kit.Text(sec, "Deep adds lots of small, far-away drops and flakes.", 8, muted: true);
        Kit.Pill(sec, SkyLayer.ShowLanding ? "Hide where the rain lands" : "Show where the rain lands",
            () => { SkyLayer.ShowLanding = !SkyLayer.ShowLanding; Main.Event("landing view " + SkyLayer.ShowLanding); Rebuild("weather"); }, "ghost", small: true);
        HSlider wind = null;
        Segmented(sec, "Wind", new[] { ("auto", "Follow the forecast"), ("manual", "My own") }, Settings.Str("weather_wind_mode"), v => { wind.Editable = v == "manual"; Set("weather_wind_mode", v); });
        wind = Kit.Slider(sec, "Direction and strength", -1, 1, 0.05, Settings.Num("weather_wind", 0.3), v => Set("weather_wind", Math.Round(v, 2)),
            v => Math.Abs(v) < 0.05 ? "still" : $"{Math.Abs(v) * 100:0}% {(v > 0 ? "right" : "left")}");
        wind.Editable = Settings.Str("weather_wind_mode") == "manual";
        sec = Section(left, "Mix in");
        Kit.Text(sec, "Add these to whatever the weather is doing.", 8, muted: true);
        var grid = new GridContainer { Columns = 2 };
        sec.AddChild(grid);
        foreach (var (key, text) in new[] { ("mix_fog", "Fog"), ("mix_wind", "Wind"), ("mix_leaves", "Blowing leaves"), ("mix_petals", "Blossom petals") }.Where(o => SkyLayer.CloudsAndFog || o.Item1 != "mix_fog"))
            Toggle(grid, key, text);
        sec = Section(right, "Effects");
        if (SkyLayer.CloudsAndFog) Toggle(sec, "weather_clouds", "Clouds", "A few, along the top of the screen.");
        Toggle(sec, "weather_splashes", "Splashes and spray", "Where rain and hail land.");
        Toggle(sec, "weather_glass", "Drops running down the screen");
        Toggle(sec, "weather_pile", "Snow piles up on the taskbar");
        if (Win32.IsWindows)
        {
            Toggle(sec, "weather_grip", "Water stays on windows you drag", "While you drag a window with the mouse, the rain and snow on it (and birds sitting on it) follow your pointer. Off: the weather fades while it moves and settles back when it stops.");
            Kit.Slider(sec, "Keep up with dragged windows", 0, 120, 1, Settings.Num("drag_lead_ms", 33), v => { Settings.Set("drag_lead_ms", Math.Round(v)); Settings.Save(); },
                v => v < 1 ? "off" : $"{v:0} ms ahead").TooltipText = "If the water or a perched bird trails behind a window you drag, move this right until it keeps up; if it runs ahead, move it left. Every computer's screen lags a little differently.";
        }
        Toggle(sec, "weather_windows", "Lands on my windows", "Rain drips, snow settles, leaves gather.");
        Toggle(sec, "weather_shelter", "Pests take shelter under open windows", "When it rains or snows, they go and stand under a window that hovers above the taskbar.");
        Toggle(sec, "weather_front", "Over my windows", "Only when pests live in front of everything.");
        Toggle(sec, "weather_frost", "Frost on freezing days", "Ice ferns creep in from the screen corners.");
        Toggle(sec, "weather_near", "Near-camera particles", "A few big drops, flakes or leaves drift past in front of your windows, never over a maximised or full-screen app.");
        sec = Section(right, "Performance");
        Toggle(sec, "weather_battery", "Lighter on battery or Energy Saver");
        Toggle(sec, "clear_of_icons", "Keep the weather off my desktop icons", "Rain and snow pass behind them.");
        if (Win32.IsWindows)
            Kit.Toggle(sec, "Sharp on every monitor", Settings.Str("overlay_dpi", "native") == "native", on =>
            {
                Settings.Set("overlay_dpi", on ? "native" : "stretched");
                Settings.Save();
            }, "Keeps the pests crisp on a monitor with different display scaling (a laptop screen beside a desktop monitor, say). Takes effect the next time the app starts. If the pests ever vanish from a monitor, turn this off.", 300);
        var embed = Kit.Text(sec, "", 8, muted: true, wrap: 360);
        refreshers.Add(() =>
        {
            var rects = app.IconRects;
            if (!Settings.Bool("clear_of_icons") || !app.Sky.Sky.HasStrips) embed.Text = "";
            else if (Settings.Bool("topmost") && Settings.Bool("weather_front")) embed.Text = "While the weather is over your windows, it can cover icons too.";
            else if (rects is { Count: > 0 }) embed.Text = $"Keeping clear of {rects.Count} desktop icon{(rects.Count != 1 ? "s" : "")}.";
            else if (rects is { Count: 0 }) embed.Text = "No desktop icons showing.";
            else embed.Text = "";
        });
        var foot = Kit.Row(right);
        Kit.Spacer(foot);
        Kit.Pill(foot, "Reset how the weather looks", () =>
        {
            var defs = JsonNode.Parse(DefaultsProbe())!.AsObject();
            foreach (var k in WeatherLookKeys) if (defs[k] != null) Settings.S[k] = defs[k].DeepClone();
            app.SettingsChanged();
            app.Sky.Rebuild();
            Rebuild("weather");
        }, "ghost");
        return sc;
    }

    static string DefaultsProbe() => """
        {"weather_rain_look": "streaks", "weather_amount": 1.0, "weather_speed": 1.0, "weather_wind_mode": "auto", "weather_wind": 0.3,
         "weather_depth": "normal", "weather_clouds": true, "weather_splashes": true, "weather_glass": true, "weather_pile": true,
         "mix_fog": false, "mix_wind": false, "mix_leaves": false, "mix_petals": false, "weather_frost": true, "weather_near": false, "weather_shelter": true}
        """;

    // ---------------------------------------------------------------- Music and sound effects
    /// <summary>A music setting: applied straight away, saved a moment later (sliders send many changes).</summary>
    void MusicSet(string key, object v)
    {
        Settings.Set(key, v);
        app.Music.Apply();
        noteSaveAt = Clock.Now + 1;
    }

    void MusicToggle(Control parent, string key, string text, string sub = null) =>
        Kit.Toggle(parent, text, Settings.Bool(key), on => MusicSet(key, on), sub, 300);

    // ---------------------------------------------------------------- Music
    // Now playing along the top (what's on, the transport, volume, the style), then four short pages instead of
    // one long one: Sound (parts, feel, harmony), Changes (transitions, shuffle, rules), Voices (composition, each
    // voice, presets) and Effects (sound effects).
    public static string musicPage = "sound";
    VBoxContainer musicBody;

    Control PageMusic()
    {
        var sc = Scroll(out var inner);
        // where the music comes from, and the way into AMELIA's own panel, first
        var credit = Kit.Card(inner, 12);
        var engine = Kit.Text(credit, "", 8, muted: true, wrap: 700);
        refreshers.Add(() => engine.Text = AmeliaLib.Available
            ? "Music by AMELIA's engine: the AmbientAMY firmware 0.7.9 (amelia.fuzzlab.net) on the AMY synthesizer by shorepine, both MIT licensed. It's made live on your PC, not recorded songs."
            : "AMELIA's engine couldn't load (amelia.dll is missing next to the app), so the older Ambient Machine engine plays instead.");
        StudioCard(credit, compact: true);
        NowPlayingCard(inner);
        Segmented(inner, null, new[] { ("sound", "Sound"), ("changes", "Changes"), ("voices", "Style & voices"), ("effects", "Sound effects") }, musicPage,
            v => { musicPage = v; BuildMusicPage(); });
        musicBody = new VBoxContainer();
        musicBody.AddThemeConstantOverride("separation", Kit.Px(10));
        inner.AddChild(musicBody);
        BuildMusicPage();
        return sc;
    }

    /// <summary>What's playing, the transport, the volume and the style, always in view.</summary>
    void NowPlayingCard(VBoxContainer inner)
    {
        var T = Look.T;
        var card = Kit.Card(inner, 14);
        var top = Kit.Row(card, 12);
        var titles = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        titles.AddThemeConstantOverride("separation", 0);
        top.AddChild(titles);
        Kit.Text(titles, "Currently playing", 8, muted: true);
        var title = Kit.Text(titles, "", 15, true);
        var sub = Kit.Text(titles, "", 9, muted: true);
        refreshers.Add(() =>
        {
            title.Text = app.Music.Playing ? (app.Music.Muted ? "Muted · " : "") + app.Music.ShortName() : "Music is off";
            sub.Text = app.Music.Playing ? app.Music.Details() : "AMELIA's generative music: it never repeats.";
        });
        Kit.Toggle(top, "Music", Settings.Bool("music"), on => { Set("music", on); }, null, 120);

        var tr = Kit.Row(card, 6);
        Kit.Pill(tr, "‹", () => { app.Music.StepStyle(-1); RebuildStyle(); }, "soft", small: true).TooltipText = "The previous palette";
        Kit.Pill(tr, "›", () => { app.Music.StepStyle(+1); RebuildStyle(); }, "soft", small: true).TooltipText = "The next palette";
        var shuffle = Kit.Pill(tr, "Shuffle", null, "ghost", small: true);
        shuffle.ToggleMode = true;
        shuffle.ButtonPressed = app.Music.Shuffling;
        shuffle.AddThemeStyleboxOverride("pressed", UiTheme.Chosen());
        shuffle.AddThemeColorOverride("font_pressed_color", Look.T.AccentInk);
        shuffle.AddThemeColorOverride("font_hover_pressed_color", Look.T.AccentInk);
        shuffle.TooltipText = "A new palette every so often. How often, and from which palettes, is under Changes.";
        string ShuffleText() => app.Music.Shuffling && int.TryParse(Settings.Str("music_shuffle", "off"), out var mins)
            ? (mins >= 60 ? $"Shuffle · {mins / 60} h" : $"Shuffle · {mins} min") : "Shuffle";
        shuffle.Text = ShuffleText();
        shuffle.Toggled += on => { app.Music.SetShuffle(on); shuffle.Text = ShuffleText(); RebuildStyle(); };
        refreshers.Add(() =>
        {
            if (!GodotObject.IsInstanceValid(shuffle)) return;
            if (shuffle.ButtonPressed != app.Music.Shuffling) shuffle.SetPressedNoSignal(app.Music.Shuffling);
            if (shuffle.Text != ShuffleText()) shuffle.Text = ShuffleText();
        });
        Kit.Pill(tr, "New piece", () => app.Music.NewPiece(), "primary", small: true);
        Button mute = null;
        mute = Kit.Pill(tr, app.Music.Muted ? "Unmute" : "Mute", () => { app.Music.SetMuted(!app.Music.Muted); mute.Text = app.Music.Muted ? "Unmute" : "Mute"; }, "ghost", small: true);
        Kit.Pill(tr, "Ring a bell", app.Music.Pet, "ghost", small: true);
        Kit.Slider(card, "Volume", 0, 1, 0.05, Settings.Num("music_volume", 0.5), v => MusicSet("music_volume", Math.Round(v, 2)), v => $"{v * 100:0}%");

    }

    /// <summary>The Style menu (which palette or preset) and Follow the weather: at the top of the Voices page,
    /// right above the composition, since the two together decide what you hear.</summary>
    void StyleSection(VBoxContainer body)
    {
        var card = Kit.Card(body, 14);
        var sr = Kit.Row(card, 12);
        var col = new VBoxContainer { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
        sr.AddChild(col);
        Kit.Text(col, "Style", 9, muted: true);
        styleBox = new VBoxContainer();
        col.AddChild(styleBox);
        RebuildStyle();
        var follow = Kit.Toggle(sr, "Follow the weather", app.Music.FollowsWeather, on => { app.Music.SetFollowWeather(on); RebuildStyle(); noteSaveAt = Clock.Now + 1; },
            "The sky picks the palette; warmth and damp shape the sound.", 260);
        refreshers.Add(() => { if (GodotObject.IsInstanceValid(follow) && follow.ButtonPressed != app.Music.FollowsWeather) follow.SetPressedNoSignal(app.Music.FollowsWeather); });
    }

    void BuildMusicPage()
    {
        if (musicBody == null || !GodotObject.IsInstanceValid(musicBody)) return;
        foreach (var c in musicBody.GetChildren()) c.QueueFree();
        rulesBox = null; voiceBox = null; presetRow = null; savedBox = null; styleBox = null;
        switch (musicPage)
        {
            case "changes": ChangesPage(musicBody); break;
            case "voices": VoicesPage(musicBody); break;
            case "effects": EffectsPage(musicBody); break;
            default: SoundPage(musicBody); break;
        }
    }

    static string Around(double v, string less, string more, double eps = 0.03) =>
        Math.Abs(v) < eps ? "as designed" : v < 0 ? $"{less} {Math.Abs(v) * 100:0}%" : $"{more} {v * 100:0}%";

    void SoundPage(VBoxContainer body)
    {
        TwoCols(body, out var left, out var right);
        var sec = Section(left, "Parts");
        MusicToggle(sec, "music_texture", "Texture", "The drone, the pad chords and the air.");
        MusicToggle(sec, "music_melody", "Melody", "The arpeggio and the bells.");
        MusicToggle(sec, "music_rhythm", "Rhythm", "Bass and drums, in the beat styles.");

        sec = Section(left, "Feel");
        Kit.Slider(sec, "Tempo", 0.5, 1.5, 0.05, Settings.Num("music_tempo", 1), v => MusicSet("music_tempo", Math.Round(v, 2)), v => Math.Abs(v - 1) < 0.01 ? "as designed" : $"{v * 100:0}%");
        Kit.Slider(sec, "Space", 0, 1, 0.05, Settings.Num("music_space", 0.5), v => MusicSet("music_space", Math.Round(v, 2)),
            v => v < 0.05 ? "dry" : v > 0.95 ? "a wash" : Math.Abs(v - 0.5) < 0.03 ? "as designed" : $"{v * 100:0}%");
        Kit.Slider(sec, "Brightness", -1, 1, 0.05, Settings.Num("music_bright", 0), v => MusicSet("music_bright", Math.Round(v, 2)), v => Around(v, "darker", "brighter"));
        Kit.Slider(sec, "Bass", -1, 1, 0.05, Settings.Num("music_bass", 0), v => MusicSet("music_bass", Math.Round(v, 2)), v => Around(v, "less", "more"));
        Kit.Slider(sec, "Notes", 0.25, 2, 0.05, Settings.Num("music_notes", 1), v => MusicSet("music_notes", Math.Round(v, 2)),
            v => Math.Abs(v - 1) < 0.03 ? "as designed" : v < 1 ? $"sparser ({v * 100:0}%)" : $"busier ({v * 100:0}%)");
        Kit.Text(sec, "Notes: how often the arpeggio and the bells play.", 8, muted: true, wrap: 340);

        sec = Section(right, "Harmony");
        var keys = new List<(string, string)> { ("auto", "Any key (autoplay moves it)") };
        for (int i = 0; i < 12; i++) keys.Add((i.ToString(), AmeliaLib.Keys[i]));
        Kit.Text(sec, "Key", 9, muted: true);
        Kit.Choice(sec, keys, Settings.Str("music_key", "auto"), v => MusicSet("music_key", v));
        var modes = new List<(string, string)> { ("auto", "Any scale (autoplay moves it)"), ("0", "Phrygian (darkest)"), ("1", "Aeolian (minor)"), ("2", "Dorian"),
            ("3", "Mixolydian"), ("4", "Ionian (major)"), ("5", "Lydian (brightest)") };
        Kit.Text(sec, "Scale", 9, muted: true);
        Kit.Choice(sec, modes, Settings.Str("music_mode", "auto"), v => MusicSet("music_mode", v));
        Kit.Text(sec, "Chord changes", 9, muted: true);
        Kit.Choice(sec, new List<(string, string)> { ("", "As the palette has them"), ("128", "Slow"), ("64", "Unhurried"), ("32", "Lively"), ("16", "Quick") },
            Settings.S["music_chords"] is JsonValue cv && cv.TryGetValue(out double cd) ? ((int)cd).ToString() : "",
            v => { if (v == "") Settings.Remove("music_chords"); else Settings.Set("music_chords", int.Parse(v)); MusicApplyLater(); });
        Kit.Text(sec, "Swing (the beat styles)", 9, muted: true);
        Kit.Choice(sec, new List<(string, string)> { ("", "As the palette has it"), ("0", "Straight"), ("0.1", "A little"), ("0.2", "Swung"), ("0.33", "Shuffle") },
            Settings.S["music_swing"] is JsonValue sv && sv.TryGetValue(out double sd) ? F2(sd) : "",
            v => { if (v == "") Settings.Remove("music_swing"); else Settings.Set("music_swing", double.Parse(v, System.Globalization.CultureInfo.InvariantCulture)); MusicApplyLater(); });
        MusicToggle(sec, "music_autoplay", "Let it change by itself", "Every minute or two: a new chord colour, a part resting, a sound swapped (and the key, unless you chose one).");
        MusicToggle(sec, "music_typing", "Busier while you type", "The beat styles pick up while you work and settle down when you stop.");

        sec = Section(right, "Listening");
        Kit.Text(sec, "Sleep timer", 9, muted: true);
        int left0 = app.Music.SleepMinutesLeft;
        Kit.Choice(sec, Music.SleepChoices, "0", v => app.Music.SetSleep(int.Parse(v)));
        Kit.Text(sec, "Fades out and stops the music. Just for now; it isn't saved.", 8, muted: true, wrap: 340);
        MusicToggle(sec, "music_widget", "Music controls by the trash can", "A small mixer: mute, volume and the vibe, without opening the Den. Right-click it for this tab.");
    }

    static string F2(double v) => v.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);
    void MusicApplyLater() { app.Music.Apply(); noteSaveAt = Clock.Now + 1; }

    void ChangesPage(VBoxContainer body)
    {
        TwoCols(body, out var left, out var right);
        var sec = Section(left, "Changing palettes");
        Kit.Choice(sec, Music.Transitions.ToList(), Settings.Str("music_transition", "crossfade"), v => { Settings.Set("music_transition", v); noteSaveAt = Clock.Now + 1; });
        Kit.Text(sec, "How one palette (or piece) turns into the next: a crossfade, a tape stop, a filter sweep that closes the old one and opens the new, or a fade out and in.", 8, muted: true, wrap: 340);
        sec = Section(left, "Change the vibe by itself");
        var sr = Kit.Row(sec, 6);
        var every = Kit.Choice(sr, Music.ShuffleEvery, Settings.Str("music_shuffle", "off"), v =>
        {
            if (v == "off") app.Music.SetShuffle(false);
            else { Settings.Set("music_shuffle_last", v); if (app.Music.Shuffling) Settings.Set("music_shuffle", v); else app.Music.SetShuffle(true); }
            RebuildStyle();
            noteSaveAt = Clock.Now + 1;
        });
        refreshers.Add(() =>
        {
            if (!GodotObject.IsInstanceValid(every)) return;
            int want = Array.FindIndex(Music.ShuffleEvery, x => x.id == (app.Music.Shuffling ? Settings.Str("music_shuffle", "off") : "off"));
            if (want >= 0 && every.Selected != want) every.Select(want);
        });
        Kit.Choice(sr, Music.ShufflePools, Settings.Str("music_shuffle_pool", "all"), v => { Settings.Set("music_shuffle_pool", v); noteSaveAt = Clock.Now + 1; });
        Kit.Text(sec, "A new palette or preset every so often (the Shuffle button up top turns it on and off). Turning it on stops following the weather.", 8, muted: true, wrap: 340);
        sec = Section(right, "Vibes for times and tasks");
        Kit.Text(sec, "The first rule that matches wins, over the weather and the shuffle. Picking a vibe yourself takes over until that rule is over.", 8, muted: true, wrap: 340);
        rulesBox = new VBoxContainer();
        rulesBox.AddThemeConstantOverride("separation", Kit.Px(8));
        sec.AddChild(rulesBox);
        BuildRules();
    }

    void EffectsPage(VBoxContainer body)
    {
        TwoCols(body, out var left, out var right);
        var sec = Section(left, "Sound effects");
        MusicToggle(sec, "sfx", "Play sound effects");
        Kit.Slider(sec, "Volume", 0, 1, 0.05, Settings.Num("sfx_volume", 0.5), v => { Settings.Set("sfx_volume", Math.Round(v, 2)); noteSaveAt = Clock.Now + 1; }, v => $"{v * 100:0}%");
        MusicToggle(sec, "sfx_pests", "Pests", "Petting, picking up and landing, the trash can, crunching snacks, crows.");
        MusicToggle(sec, "sfx_bubbles", "Speech bubbles", "A soft pop when a pest starts to talk.");
        MusicToggle(sec, "sfx_alerts", "Reminders and rewards", "A chime for reminders, a blip when you earn a snack.");
        var tr = Kit.Row(sec, 6);
        Kit.Pill(tr, "Try one", () => app.Sfx.Play(Rng.Pick(new[] { "pet", "squeak", "rattle", "chime", "caw", "crunch" })), "ghost", small: true);
        Kit.Text(sec, "Notes are in the music's key while it plays.", 8, muted: true);
        sec = Section(right, "Weather sounds");
        MusicToggle(sec, "sfx_weather", "Rain and wind", "Plays with the weather on screen: heavier rain is louder, and the wind swells with the gusts.");
        Kit.Slider(sec, "Volume", 0, 1, 0.05, Settings.Num("sfx_weather_volume", 0.5), v => { Settings.Set("sfx_weather_volume", Math.Round(v, 2)); noteSaveAt = Clock.Now + 1; }, v => $"{v * 100:0}%");
    }

    VBoxContainer styleBox, rulesBox;
    List<string> openApps;

    static readonly List<(string, string)> HalfHours = Enumerable.Range(0, 48).Select(i => { string t = $"{i / 2:00}:{(i % 2) * 30:00}"; return (t, t); }).ToList();

    /// <summary>The rules, each a small card: when, the details for that kind, and the vibe.</summary>
    void BuildRules()
    {
        if (rulesBox == null || !GodotObject.IsInstanceValid(rulesBox)) return;
        foreach (var c in rulesBox.GetChildren()) c.QueueFree();
        var rules = Music.Rules();
        var vibes = new List<(string, string)> { ("weather", "The weather's choice") };
        vibes.AddRange(app.Music.StyleChoices());
        for (int i = 0; i < rules.Count; i++)
        {
            if (rules[i] is not JsonObject r) continue;
            int idx = i;
            var card = Kit.Card(rulesBox, 8, Look.T.Soft);
            string kind = r["when"]?.GetValue<string>() ?? "time";
            var top = Kit.Row(card, 6);
            Kit.Choice(top, Music.RuleKinds, kind, v => { r["when"] = v; app.Music.RulesChanged(); BuildRules(); });
            var gap = new Control { SizeFlagsHorizontal = Control.SizeFlags.ExpandFill };
            top.AddChild(gap);
            Kit.Pill(top, "Remove", () => { rules.RemoveAt(idx); app.Music.RulesChanged(); BuildRules(); }, "ghost", small: true);
            if (kind == "time")
            {
                var tr = Kit.Row(card, 6);
                Kit.Text(tr, "From", 9, muted: true);
                Kit.Choice(tr, HalfHours, r["from"]?.GetValue<string>() ?? "09:00", v => { r["from"] = v; app.Music.RulesChanged(); });
                Kit.Text(tr, "to", 9, muted: true);
                Kit.Choice(tr, HalfHours, r["to"]?.GetValue<string>() ?? "17:00", v => { r["to"] = v; app.Music.RulesChanged(); });
                Kit.Choice(tr, Music.RuleDays, r["days"]?.GetValue<string>() ?? "all", v => { r["days"] = v; app.Music.RulesChanged(); });
            }
            else if (kind == "app")
            {
                var ar = Kit.Row(card, 6);
                Kit.Text(ar, "App", 9, muted: true);
                openApps ??= Win32.OpenAppNames(app.OwnPid);
                string cur = r["app"]?.GetValue<string>() ?? "";
                var names = openApps.Select(n => (n, n)).ToList();
                if (cur.Length > 0 && !openApps.Contains(cur, StringComparer.OrdinalIgnoreCase)) names.Insert(0, (cur, cur));
                if (names.Count == 0) names.Add(("", "(no apps open)"));
                if (cur.Length == 0) { cur = names[0].Item1; r["app"] = cur; app.Music.RulesChanged(); }
                Kit.Choice(ar, names, cur, v => { r["app"] = v; app.Music.RulesChanged(); });
                Kit.Pill(ar, "Refresh", () => { openApps = null; BuildRules(); }, "ghost", small: true);
            }
            var vr = Kit.Row(card, 6);
            Kit.Text(vr, "Play", 9, muted: true);
            Kit.Choice(vr, vibes, r["vibe"]?.GetValue<string>() ?? "weather", v => { r["vibe"] = v; app.Music.RulesChanged(); });
        }
        Kit.Pill(rulesBox, "Add a rule", () =>
        {
            rules.Add(new JsonObject { ["when"] = "time", ["from"] = "09:00", ["to"] = "12:00", ["days"] = "weekdays", ["vibe"] = "0" });
            app.Music.RulesChanged();
            BuildRules();
        }, "soft", small: true);
        Kit.Text(rulesBox, "For an app rule, only the program's name is read (like \"Code\" or \"chrome\"), never what's in its windows.", 8, muted: true, wrap: 340);
    }

    /// <summary>The Style menu (palettes, then your presets), rebuilt in place when a preset is added or removed.</summary>
    void RebuildStyle()
    {
        if (styleBox == null || !GodotObject.IsInstanceValid(styleBox)) return;
        foreach (var c in styleBox.GetChildren()) c.QueueFree();
        if (app.Music.FollowsWeather)
            Kit.Text(styleBox, "The weather is choosing for now (Follow the weather, beside this). Pick one to choose yourself.", 8, muted: true, wrap: 340);
        Kit.Choice(styleBox, app.Music.StyleChoices(), app.Music.StyleShown(), v =>
        {
            app.Music.SetStyle(v);
            noteSaveAt = Clock.Now + 1;
            Callable.From(() => ShowTab("music")).CallDeferred();      // the Follow the weather switch and the hint change too
            if (voiceBox != null && GodotObject.IsInstanceValid(voiceBox)) { BuildVoice(voiceBox); RebuildPresetRow(); }   // a preset brings its own voices
        });
    }

    // ---------------------------------------------------------------- Music: Advanced
    public static bool advOpen;
    static string advVoice = "pad";

    void VoicesPage(VBoxContainer body)
    {
        StyleSection(body);
        if (!AmeliaLib.Available) { Kit.Text(body, "The composition and voices need AMELIA's engine (amelia.dll next to the app).", 9, muted: true); return; }
        var card = Kit.Card(body, 14);
        TwoCols(card, out var l, out var r);
        Kit.Text(l, "Composition", 9, muted: true);
        var comps = new List<(string, string)> { ("palette", "Same as the palette") };
        for (int i = 0; i < Music.Compositions.Length; i++) comps.Add((i.ToString(), Music.Compositions[i]));
        Kit.Choice(l, comps, Settings.Str("music_compose", "palette"), v => MusicSet("music_compose", v));
        Kit.Text(r, "Like AMELIA's STYLE and PAL buttons: the Style above picks the sounds, this picks what they play. Groove on Glass, Lo-Fi on the Organ, Epic on Kalimba...", 8, muted: true, wrap: 340);

        Segmented(card, "Voice", Music.Voices.Select(v => (v.id, v.name)).ToArray(), advVoice, v => { advVoice = v; BuildVoice(voiceBox); });
        voiceBox = new VBoxContainer();
        voiceBox.AddThemeConstantOverride("separation", Kit.Px(6));
        card.AddChild(voiceBox);
        BuildVoice(voiceBox);
        var resets = Kit.Row(card, 6);
        Kit.Pill(resets, "Reset this voice", () => { app.Music.ResetVoices(advVoice); noteSaveAt = Clock.Now + 0.5; BuildVoice(voiceBox); }, "ghost", small: true);
        Kit.Pill(resets, "Reset all voices", () => { app.Music.ResetVoices(); noteSaveAt = Clock.Now + 0.5; BuildVoice(voiceBox); }, "ghost", small: true);

        // presets: remember what you've set up
        var pc = Kit.Card(body, 12);
        Kit.Text(pc, "Your presets", 10, true);
        Kit.Text(pc, "Keeps the palette (or Follow the weather), the composition, every voice's level, sound and shaping, the tempo and the space. Presets join the Style menu and the mixer by the can.", 8, muted: true, wrap: 700);
        presetRow = Kit.Row(pc, 8);
        RebuildPresetRow();

        var sv = Kit.Card(body, 12);
        Kit.Text(sv, "Saved sounds", 10, true);
        Kit.Text(sv, "Your presets, and palettes saved from the AMELIA panel. Play one, or delete it (click ✕, then Delete? to be sure). The palettes that come with the app stay; \"Go back to the built-in palettes\" up top resets them.", 8, muted: true, wrap: 700);
        savedBox = new VBoxContainer();
        savedBox.AddThemeConstantOverride("separation", Kit.Px(4));
        sv.AddChild(savedBox);
        RebuildSaved();
    }

    VBoxContainer savedBox;

    void RebuildSaved()
    {
        if (savedBox == null || !GodotObject.IsInstanceValid(savedBox)) return;
        foreach (var c in savedBox.GetChildren()) c.QueueFree();
        var rows = new List<(string name, string kind, string id, Action delete)>();
        var presets = Music.Presets();
        for (int i = 0; i < presets.Count; i++) { int k = i; rows.Add((presets[i].name, "preset", "u:" + i, () => app.Music.DeletePreset(k))); }
        var shipped = DeskPalettes.ShippedNames();
        var pals = DeskPalettes.All;
        if (DeskPalettes.UsingUserCopy)
            for (int i = 0; i < pals.Count; i++)
                if (!shipped.Contains(pals[i].Name)) { int k = i; rows.Add((pals[i].Name, "palette from the AMELIA panel", i.ToString(), () => app.Music.DeletePalette(k))); }
        if (rows.Count == 0) { Kit.Text(savedBox, "Nothing saved yet.", 9, muted: true); return; }
        string playing = Settings.Str("music_style", "weather");
        foreach (var (name, kind, id, delete) in rows)
        {
            var r = Kit.Row(savedBox, 8);
            var nm = Kit.Text(r, name, 9, id == playing);
            nm.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            Kit.Text(r, id == playing ? kind + " · playing" : kind, 8, muted: true);
            string sid = id;
            Kit.Pill(r, "Play", () => { app.Music.SetStyle(sid); noteSaveAt = Clock.Now + 1; RebuildStyle(); RebuildSaved(); }, "soft", small: true);
            Button x = null;
            bool armed = false;
            x = Kit.Pill(r, "✕", () =>
            {
                if (!armed) { armed = true; x.Text = "Delete?"; x.ThemeTypeVariation = "Primary"; return; }
                delete();
                app.Music.Apply();
                RebuildStyle();
                RebuildPresetRow();
                RebuildSaved();
            }, "ghost", small: true);
            x.TooltipText = "Delete " + name;
        }
    }

    /// <summary>Sound studio: the AMELIA panel connected to the app, for shaping the palettes by ear and saving
    /// them as the app's own.</summary>
    void StudioCard(VBoxContainer body, bool compact = false)
    {
        var sc = compact ? body : Kit.Card(body, 12);
        Kit.Text(sc, "AMELIA panel", 10, true);
        Kit.Text(sc, "Opens AMELIA's full control panel in your browser, playing through the app. Every setting and route is there; " +
            "name what you like and press Save to Desktop Pests, and it joins the Style menu as a palette. While the panel is connected, " +
            "the app's own changes (weather, shuffle, rules, the sliders here) wait.", 8, muted: true, wrap: 700);
        var row = Kit.Row(sc, 8);
        var sw = Kit.Toggle(row, "Connect the panel", app.Studio.Enabled, on => { app.Studio.SetEnabled(on); }, "Listens on this computer only, until you switch it off or quit", 300);
        var open = Kit.Pill(row, "Open the AMELIA panel", () =>
        {
            if (!app.Studio.Enabled) { app.Studio.SetEnabled(true); sw.SetPressedNoSignal(true); }
            Studio.OpenPanel();
        }, "primary", small: true);
        open.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        var state = Kit.Text(sc, "", 9, muted: true);
        void Show()
        {
            if (!GodotObject.IsInstanceValid(state)) return;
            state.Text = !app.Studio.Enabled ? "Off." : app.Studio.Connected ? "The panel is connected: you're hearing it." : "Waiting for the panel...";
        }
        Show();
        var t = new Godot.Timer { WaitTime = 0.5, Autostart = true };
        t.Timeout += Show;
        sc.AddChild(t);
        if (DeskPalettes.UsingUserCopy)
        {
            var r2 = Kit.Row(sc, 8);
            Kit.Text(r2, $"Playing your saved palettes ({DeskPalettes.All.Count}).", 9, muted: true);
            Kit.Pill(r2, "Go back to the built-in palettes", () =>
            {
                DeskPalettes.Revert();
                app.Music.PalettesChanged();
                RebuildStyle();
                RebuildSaved();
                r2.QueueFree();
            }, "ghost", small: true);
            Kit.Pill(r2, "Show the file", () => OS.ShellShowInFileManager(DeskPalettes.UserPath), "ghost", small: true);
        }
    }

    HBoxContainer presetRow;

    void RebuildPresetRow()
    {
        if (presetRow == null || !GodotObject.IsInstanceValid(presetRow)) return;
        foreach (var c in presetRow.GetChildren()) c.QueueFree();
        var name = Kit.Entry(presetRow, "", $"My preset {Music.Presets().Count + 1}", 220);
        Kit.Pill(presetRow, "Remember as new preset", () =>
        {
            app.Music.SavePreset(name.Text);
            RebuildStyle();
            RebuildPresetRow();
            RebuildSaved();
            Kit.Text(presetRow, $"Saved as \"{Music.Presets()[^1].name}\"", 9, true, color: Look.T.Accent);
        }, "primary", small: true);
    }

    VBoxContainer voiceBox;

    /// <summary>One voice's controls: level, sound, and (for the melodic ones) AMY's amp and filter envelopes.</summary>
    void BuildVoice(VBoxContainer box)
    {
        foreach (var c in box.GetChildren()) c.QueueFree();
        var v = Music.Voices.First(x => x.id == advVoice);
        TwoCols(box, out var l, out var r);
        double lvl = Music.VoiceValue(v.id, "lvl") ?? 1;
        Kit.Slider(l, "Level", 0, 1.5, 0.05, lvl, x => VoiceSet(v.id, "lvl", Math.Abs(x - 1) < 0.001 ? null : x),
            x => Math.Abs(x - 1) < 0.001 ? "as designed" : $"{x * 100:0}%");
        if (AmeliaLib.ParamInfo(v.snd) is { } info && info.labels.Length > 0)
        {
            Kit.Text(l, "Sound", 9, muted: true);
            var opts = new List<(string, string)> { ("", "The palette's") };
            for (int i = 0; i < info.labels.Length; i++) opts.Add((i.ToString(), info.labels[i]));
            var cur = Music.VoiceValue(v.id, "snd") is double sd ? ((int)sd).ToString() : "";
            Kit.Choice(l, opts, cur, x => VoiceSet(v.id, "snd", x == "" ? null : int.Parse(x)));
        }
        if (v.synth == 0)
        {
            Kit.Text(r, v.id == "air"
                ? "The air is filtered noise (wind, surf, rain, hum); in Follow the weather its sound comes from the sky. Its level still follows the damp."
                : "The drum kits are AMY's sampled drums; the kit and level are what there is to change.", 8, muted: true, wrap: 340);
            return;
        }
        Kit.Text(l, "Amp envelope", 10, true);
        foreach (var sh in Music.Shapes.Where(x => x.group == "amp")) ShapeSlider(l, v.id, sh.key, sh.name);
        Kit.Text(r, "Filter", 10, true);
        foreach (var sh in Music.Shapes.Where(x => x.group == "filter")) ShapeSlider(r, v.id, sh.key, sh.name);
        Kit.Text(r, "Filter envelope", 10, true);
        foreach (var sh in Music.Shapes.Where(x => x.group == "fenv")) ShapeSlider(r, v.id, sh.key, sh.name);
        Kit.Text(box, "Each control works on top of the sound's own design (1x = as designed), so it carries over when the palette or sound changes. A few sounds have no filter (the E-piano, Kalimba, the plain sines), so the filter does nothing for them.", 8, muted: true, wrap: 700);
    }

    void VoiceSet(string voice, string key, double? value)
    {
        app.Music.SetVoice(voice, key, value);
        noteSaveAt = Clock.Now + 1;
    }

    /// <summary>A shaping slider: times, cutoff and resonance as multipliers on a log scale, sustain as -100..+100 %.</summary>
    void ShapeSlider(Control parent, string voice, string key, string name)
    {
        double cur = Music.VoiceValue(voice, key) ?? Music.ShapeDefault(key);
        if (key is "sus" or "fsus")
        {
            Kit.Slider(parent, name, -1, 1, 0.05, cur, x => VoiceSet(voice, key, Math.Abs(x) < 0.001 ? null : x),
                x => Math.Abs(x) < 0.001 ? "as designed" : x > 0 ? $"+{x * 100:0}% (fuller)" : $"{x * 100:0}% (thinner)");
            return;
        }
        if (key == "env")
        {
            Kit.Slider(parent, name, 0, 3, 0.05, cur, x => VoiceSet(voice, key, Math.Abs(x - 1) < 0.001 ? null : x),
                x => Math.Abs(x - 1) < 0.001 ? "as designed" : $"x{x:0.##}");
            return;
        }
        double range = key == "res" ? 2.5 : 4;                          // 0.4..2.5x, or 0.25..4x
        double u = Math.Log(Math.Max(1e-3, cur)) / Math.Log(range);
        Kit.Slider(parent, name, -1, 1, 0.05, u, x =>
        {
            double m = Math.Pow(range, x);
            VoiceSet(voice, key, Math.Abs(x) < 0.001 ? null : m);
        }, x => Math.Abs(x) < 0.001 ? "as designed" : $"x{Math.Pow(range, x):0.##}");
    }

    // ---------------------------------------------------------------- Settings
    /// <summary>Streaming and sharing your screen: streamer mode, what captures leave out, calls, Twitch chat.</summary>
    void StreamingSection(Control col)
    {
        var sec = Section(col, "Streaming and screen sharing");
        Toggle(sec, "streamer_mode", "Streamer mode", "Your to-do list stays out of the speech bubbles, and the Den and other settings windows are left out of the stream (you still see them).");
        Kit.Text(sec, "Hide from screen sharing and recording", 9, muted: true);
        Kit.Choice(sec, new List<(string, string)> { ("none", "Nothing"), ("private", "The Den and settings windows"), ("all", "Everything (only you see the pests)") },
            Streaming.CapturePolicy, v => Set("capture_hide", v));          // streamer mode hides the private windows at least
        Kit.Text(sec, "Left out of OBS's display capture, Zoom, Teams and Meet screen sharing, and screenshots, while it stays on your screen. \"Everything\" is for sharing your screen at work.", 8, muted: true, wrap: 340);
        Kit.Text(sec, "During calls (camera or mic in use)", 9, muted: true);
        Kit.Choice(sec, new List<(string, string)> { ("off", "Carry on as usual"), ("sound", "Fade the music and sounds"), ("all", "Quiet everything (music, sounds, bubbles)") },
            Settings.Str("calls_calm", "sound"), v => Set("calls_calm", v));
        Kit.Text(sec, "Windows notes which apps are using the camera or mic; only \"in use now or not\" is read. OBS and other streaming apps don't count as a call.", 8, muted: true, wrap: 340);
        var status = Kit.Text(sec, "", 8, true, color: Look.T.Accent);
        refreshers.Add(() => status.Text = app.Stream.InCall ? "In a call now." : "");

        Kit.Text(sec, "Twitch chat", 10, true);
        var tr = Kit.Row(sec, 6);
        var ch = Kit.Entry(tr, Settings.Str("twitch_channel", ""), "your channel name", 200);
        ch.TextSubmitted += t => { Settings.Set("twitch_channel", t.Trim()); Settings.Save(); };
        ch.FocusExited += () => { if (ch.Text.Trim() != Settings.Str("twitch_channel", "")) { Settings.Set("twitch_channel", ch.Text.Trim()); Settings.Save(); } };
        Kit.Toggle(sec, "Let chat play", Settings.Bool("twitch_on"), on => { Settings.Set("twitch_channel", ch.Text.Trim()); Set("twitch_on", on); },
            "Viewers type a command and the pests react. Chat is only read (no sign-in, nothing is posted), with cooldowns so a busy chat can't take over.", 300);
        foreach (var (cmd, text) in new[] { ("pet", "Pets a pest."), ("feed", "Drops a snack (a gift, not from your stash)."), ("crows", "Calls a murder of crows, every 5 minutes at most."), ("vibe", "Moves the music on, once a minute at most.") })
        {
            var cmds = Settings.Obj("twitch_commands");
            Kit.Toggle(sec, "!" + cmd, cmds[cmd]?.GetValue<bool>() ?? true, on => { Settings.Obj("twitch_commands")[cmd] = on; Settings.Save(); }, text, 300);
        }
        var chat = Kit.Text(sec, "", 8, muted: true, wrap: 340);
        refreshers.Add(() => chat.Text = app.Stream.Chat is { } c ? $"#{c.Channel}: {c.State}" + (c.Seen > 0 ? $", {c.Seen} messages seen, {c.Commands} commands" : "") : "");
        Kit.Text(sec, "To put the pests on stream as their own layer: in OBS, add a Game Capture of \"Desktop Pests overlay\" with Allow Transparency on (and choose \"Everything\" above so the display capture doesn't show them twice). The music is made live on your PC, not recorded songs.", 8, muted: true, wrap: 340);
    }

    /// <summary>How it all looks: the appearance, art style and size, the trash can, the ground and the
    /// decorations along the taskbar.</summary>
    Control PageStyle()
    {
        var sc = Scroll(out var inner);
        TwoCols(inner, out var left, out var right);
        var sec = Section(left, "Look");
        Segmented(sec, "Appearance", new[] { ("auto", "Match Windows"), ("light", "Light"), ("dark", "Dark") }, Settings.Str("appearance"),
            v => Callable.From(() => app.SetAppearance(v)).CallDeferred());
        if (!ArtFiles.PixelHidden)
            Segmented(sec, "Art style (the whole app follows it)", ArtFiles.Styles, Settings.Str("style"), v => Callable.From(() => app.SetStyle(v)).CallDeferred());
        Segmented(sec, "Size", new[] { ("small", "Small"), ("medium", "Medium"), ("large", "Large") }, Settings.Str("size"), v => app.SetSize(v));
        sec = Section(left, "Trash can", out var canHead);
        var bins = new List<(string, string)> { ("none", "None") };
        foreach (var kv in app.Can.Containers()) bins.Add((kv.Key, kv.Value?["name"]?.GetValue<string>() ?? ArtFiles.Cap(kv.Key)));
        Button fire = null;
        void FireBtn()             // updated in place: the page is never rebuilt for these
        {
            if (fire == null || !GodotObject.IsInstanceValid(fire)) return;
            Present(fire, app.Can.CanBurn && Settings.Bool("show_can"));
            fire.Text = app.Can.Burning ? "Put out the fire" : "Start a dumpster fire";
            fire.TooltipText = app.Can.Burning ? "Put the dumpster fire out (everyone comes back out)" : "Set the dumpster on fire. Everyone runs; it burns out by itself in a while.";
        }
        var binButtons = Segmented(sec, null, bins.ToArray(), Settings.Bool("show_can") ? app.Can.Kind : "none", v => Callable.From(() =>
        {
            if (v == "none") { if (Settings.Bool("show_can")) app.ToggleCan(false); }
            else { if (!Settings.Bool("show_can")) app.ToggleCan(true); app.SetContainer(v); }
            FireBtn();
        }).CallDeferred());
        fire = Kit.Pill(canHead, "Start a dumpster fire", () => { if (app.Can.Burning) app.Can.PutOut(); else app.Can.StartFire(); FireBtn(); }, "ghost", small: true);
        FireBtn();
        refreshers.Add(FireBtn);
        sec = Section(left, "The ground");
        Kit.Text(sec, "A strip along the top of the taskbar for everyone to stand on. It changes with the weather, and each one brings its own trash: the dumpster with the street, the wheelie bin with the grass, the can with the moss.", 8, muted: true, wrap: 400);
        Segmented(sec, null, WeatherFx.Grounds, Settings.Bool("ground") ? Settings.Str("ground_kind", "moss") : "none", v => Callable.From(() =>
        {
            Settings.Set("ground", v != "none");
            if (v != "none")
            {
                Settings.Set("ground_kind", v);
                // each ground comes with its trash: the dumpster on the street, the wheelie bin on the grass, the can in the moss
                string pair = WeatherFx.CanFor(v);
                if (Settings.Bool("show_can") && app.Can.Kind != pair && app.Can.Containers().ContainsKey(pair))
                {
                    app.SetContainer(pair);
                    foreach (var (bid, bb) in binButtons) bb.SetPressedNoSignal(bid == pair);    // quietly, so the old one lets go too
                    FireBtn();
                }
            }
            Settings.Save();
        }).CallDeferred());
        sec = Section(right, "Decorations");
        Kit.Text(sec, "Click one to put it on your taskbar. Drag them along the ground; right-click to flip, remove or write on the sign.", 8, muted: true, wrap: 380);
        var dg = new GridContainer { Columns = 4 };
        dg.AddThemeConstantOverride("h_separation", Kit.Px(8));
        dg.AddThemeConstantOverride("v_separation", Kit.Px(8));
        sec.AddChild(dg);
        foreach (var kv in app.Decor.Kinds)
        {
            string kind = kv.Key;
            var f = app.Decor.S.Get($"{kind}_0", 'r');
            var tile = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(84), Kit.Px(96)), MouseDefaultCursorShape = Control.CursorShape.PointingHand, TooltipText = "Add " + app.Decor.Label(kind).ToLowerInvariant() };
            tile.AddThemeStyleboxOverride("panel", UiTheme.Box(Look.T.Card2, Kit.Px(10), null, 0, Kit.Px(4)));
            dg.AddChild(tile);
            var tc = Kit.Col(tile, 2);
            tc.MouseFilter = Control.MouseFilterEnum.Ignore;
            if (f != null)
            {
                var pic = Kit.Picture(tc, f.Tex, f.Draw * Kit.Px(58) / Math.Max(1, f.H), smoothOr: Settings.Str("style") != "pixel");
                pic.MouseFilter = Control.MouseFilterEnum.Ignore;
                pic.SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter;
            }
            var lb = Kit.Text(tc, app.Decor.Label(kind), 8, muted: true);
            lb.HorizontalAlignment = HorizontalAlignment.Center;
            lb.MouseFilter = Control.MouseFilterEnum.Ignore;
            tile.GuiInput += e => { if (e is InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left }) Callable.From(() => app.Decor.Add(kind)).CallDeferred(); };
        }
        var drow = Kit.Row(sec);
        var dcount = Kit.Text(drow, "", 9, muted: true);
        Kit.Spacer(drow);
        var dclear = Kit.Pill(drow, "Remove all", app.Decor.Clear, "ghost", small: true);
        void DecorCount()
        {
            if (!GodotObject.IsInstanceValid(dcount)) return;
            int n = app.Decor.Pieces.Count;
            dcount.Text = n >= Decorations.MaxPieces ? $"{n} out (that's the most)" : $"{n} out";
            dclear.Visible = n > 0;
        }
        DecorCount();
        app.Decor.Changed = DecorCount;
        sec = Section(right, "Spider webs");
        Toggle(sec, "spider_webs", "Let the spider climb and spin webs", "Up a screen edge and into a top corner. Clicks go straight through a web; right-click its middle to sweep it away.");
        var wrow = Kit.Row(sec);
        int webCount = app.Webs.All.Count(w => !w.Sweeping);
        Kit.Text(wrow, webCount == 0 ? "No webs up" : webCount == 1 ? "1 web up" : $"{webCount} webs up", 9, muted: true);
        Kit.Spacer(wrow);
        if (webCount > 0) Kit.Pill(wrow, "Sweep them away", () => { app.Webs.SweepAll(); Refresh(true); }, "ghost", small: true);
        return sc;
    }

    /// <summary>App-wide behaviour, startup, streaming and privacy. How things look is on the Style tab; the
    /// timers and reminders are with the tools.</summary>
    Control PageSettings()
    {
        var sc = Scroll(out var inner);
        TwoCols(inner, out var left, out var right);
        VBoxContainer sec;
        sec = Section(left, "Your pests");
        Toggle(sec, "chatty", "Speech bubbles");
        Toggle(sec, "calm", "Calm mode", "They move less and only talk when you poke them.");
        Toggle(sec, "needs", "Needs", "Hunger, thirst and energy. Feed them from the Snacks tab.");
        Toggle(sec, "birds_perch", "Birds perch on open windows", "The crow, magpie and seagull sit on the tops of your windows now and then. Only where windows are is read, never what's in them.");
        sec = Section(left, "Where they live");
        Segmented(sec, null, new[] { ("behind", "Behind my windows"), ("front", "In front of everything") }, Settings.Bool("topmost") ? "front" : "behind", v => Set("topmost", v == "front"));
        Toggle(sec, "clear_of_icons", "Keep the weather off my desktop icons", "Rain and snow pass behind them.");
        Segmented(sec, $"Monitors ({app.Monitors.Count} found)", new[] { ("primary", "Main monitor"), ("all", "All monitors") }, Settings.Str("monitors"), v => Set("monitors", v));
        sec = Section(left, "Startup");
        if (OperatingSystem.IsWindows() && App.Distribution == "msstore")       // Store apps start with Windows through Windows' own list
        {
            var srow = Kit.Row(sec, 8);
            Kit.Text(srow, "Start with Windows: turn it on in Windows Settings > Apps > Startup.", 9, wrap: 260);
            Kit.Spacer(srow);
            Kit.Pill(srow, "Open", () => OS.ShellOpen("ms-settings:startupapps"), "ghost", small: true);
        }
        else if (OperatingSystem.IsWindows()) Kit.Toggle(sec, "Start with Windows", App.StartupEnabled(), App.SetStartup);
        Toggle(sec, "hide_fullscreen", "Duck out of fullscreen apps", "Games, videos and slideshows.");
        Toggle(sec, "splash", "Splash screen at startup", "The logo, with Release the Pests, About and Cancel.");
        UpdatesSection(left);
        HelpSection(left);
        PrivacySection(right);
        StreamingSection(right);
        return sc;
    }

    /// <summary>Crash reports and the logs, for testers to send in (nothing is sent by the app).</summary>
    void HelpSection(Control col)
    {
        var sec = Section(col, "Help and crash reports");
        var reps = Crash.Reports();
        Kit.Text(sec, reps.Length == 0
            ? "No crash reports. If the app ever crashes, a report is saved here for you to send us; nothing is sent automatically."
            : $"{reps.Length} crash report{(reps.Length == 1 ? "" : "s")}, the newest from {System.IO.File.GetLastWriteTime(reps[0]):MMM d, h:mm tt}. Nothing is sent automatically: copy the newest and email it to xian@fuzzlab.net, or send the file.", 9, wrap: 380);
        var row = Kit.Row(sec, 8);
        if (reps.Length > 0)
        {
            var copy = Kit.Pill(row, "Copy the newest", () => { DisplayServer.ClipboardSet(System.IO.File.ReadAllText(reps[0])); }, "primary", small: true);
            copy.Pressed += () => copy.Text = "Copied";
        }
        Kit.Pill(row, "Open the folder", () => { System.IO.Directory.CreateDirectory(Crash.Dir); OS.ShellOpen(Crash.Dir); }, "ghost", small: true);
        Kit.Pill(row, "Error log", () => OS.ShellShowInFileManager(System.IO.Path.Combine(Settings.Dir, "error.log")), "ghost", small: true);
        var drow = Kit.Row(sec, 8);                  // its own line, so it's never pushed out of sight
        Button diag = null;
        diag = Kit.Pill(drow, "Copy diagnostics", () => { DisplayServer.ClipboardSet(Diag.Text(app)); diag.Text = "Copied"; }, "primary", small: true);
        diag.TooltipText = "Copy where your monitors are, how they're scaled, and where the pests' windows are, to paste into a bug report (no window titles, nothing personal)";
        Kit.Text(drow, "monitors and scaling, for bug reports", 8, muted: true);
    }

    void UpdatesSection(Control col)
    {
        var sec = Section(col, "Updates");
        Kit.Text(sec, $"Version {App.Version}" + (Updater.Build > 0 ? $" (build {Updater.Build})" : ""), 9, muted: true);
        if (Updater.Unavailable() is { } why) { Kit.Text(sec, why, 9, wrap: 380); return; }
        Toggle(sec, "auto_update", "Check for updates automatically", "Twice a day it downloads a small file from desktoppests.fuzzlab.net saying which version is newest. Nothing about you is sent. Updates are signed by FUZZLAB and checked before they go in.");
        var row = Kit.Row(sec, 8);
        var st = Kit.Text(row, "", 9, wrap: 240);
        Kit.Spacer(row);
        var now = Kit.Pill(row, "Check now", () => app.Updater.CheckNow(), "ghost", small: true);
        var go = Kit.Pill(row, "Restart and update", app.Updater.RestartAndUpdate, "primary", small: true);
        void Upd()
        {
            if (!GodotObject.IsInstanceValid(st)) return;
            st.Text = app.Updater.Status;
            go.Visible = app.Updater.Ready != null;
            now.Visible = app.Updater.Ready == null;
        }
        Upd();
        refreshers.Add(Upd);
    }

    void PrivacySection(Control right)
    {
        var sec = Section(right, "Privacy");
        Kit.Text(sec, "Desktop Pests keeps everything on this PC. Apart from live weather, update checks and Twitch chat if you connect it (each described in Settings), it sends nothing. It never records what you type, what's on your screen or what's in your windows: it notices that you type or click (as counts), where windows are (so the weather can land on them) and which apps are open full screen or using the camera or mic (only \"in use or not\").", 8, muted: true, wrap: 400);
        Toggle(sec, "react_input", "Notice typing and clicks", "Pests type along and glance at clicks; the Stats tab counts them. Never which keys or where.");
        if (OperatingSystem.IsWindows()) Toggle(sec, "real_trash", "Recycle Bin jokes", "Reads deleted file names only; nothing is opened.");
        string place = Settings.Str("weather_place");
        var row = Kit.Row(sec, 8);
        Kit.Text(row, place.Length > 0 ? $"Live weather location: {place}" : "No location saved. Live weather is off or not set up.", 9, wrap: 260);
        Kit.Spacer(row);
        if (place.Length > 0 || Settings.S["weather_lat"] != null)
            Kit.Pill(row, "Forget it", () =>
            {
                Settings.Set("weather_place", ""); Settings.S["weather_lat"] = null; Settings.S["weather_lon"] = null;
                if (Settings.Str("weather") == "local") Settings.Set("weather", "off");
                Settings.Save(); app.SettingsChanged(); app.Sky.Rebuild(); Rebuild("settings");
            }, "ghost", small: true);
        var row2 = Kit.Row(sec, 8);
        Kit.Text(row2, "Activity stats (the last 14 days of counts)", 9);
        Kit.Spacer(row2);
        Kit.Pill(row2, "Clear them", () => { app.Stats.Clear(); Settings.Save(); Rebuild("settings"); }, "ghost", small: true);
    }

    void Num(Control parent, string key, string before, string after, int lo = 1, int hi = 480) =>
        Kit.Number(parent, before, lo, hi, Settings.Int(key), v => { if (v != Settings.Int(key)) { Settings.Set(key, v); app.SettingsChanged(); } }, after);

    // ---------------------------------------------------------------- refresh
    public void Refresh() => Refresh(true);

    void Refresh(bool once)
    {
        if (!IsOpen) return;
        var outN = app.Critters.Values.Count(c => c.Departing == null);
        int snacks = app.ItemMeta.Sum(kv => app.InvCount(kv.Key));
        var today = app.Stats.Week()[^1];
        summary.Text = string.Join("  ·  ", new[] { app.Snoozed() ? "snoozing" : $"{outN} pest{(outN != 1 ? "s" : "")} out", $"{snacks} snacks", $"{Mins(today.active)} active today" });
        foreach (var r in refreshers.ToList()) { try { r(); } catch (Exception e) { Log.Error("den refresh: " + e.Message); } }
        if (once) foreach (var r in onceRefreshers) r();
    }

    /// <summary>Called a few times a second by the app.</summary>
    public void Tick()
    {
        if (noteSaveAt > 0 && Clock.Now > noteSaveAt) { noteSaveAt = 0; Settings.Save(); }
        if (ghost != null)
        {
            DragMove();
            if (!Win32.IsWindows || !Win32.MouseDown()) DragEnd();
        }
        if (Clock.Now > nextRefresh) { nextRefresh = Clock.Now + 1; if (IsOpen) Refresh(false); RefreshBag(); }
    }

    // ---------------------------------------------------------------- the snack bag
    Dialog bag;
    readonly List<Action> bagRefreshers = new();

    /// <summary>A little paper snack bag that stays on top of your windows: drag a treat out of it onto the
    /// desktop, without opening the Den.</summary>
    public void PopBag()
    {
        if (bag != null && bag.Open) { bag.Focus(); return; }
        bagRefreshers.Clear();
        bag = new Dialog("Snack bag", pad: 10);
        bag.Win.AlwaysOnTop = true;
        var kraft = new Color("c9a27a"); var kraftDark = new Color("a9825c"); var paper = new Color("e9d6bd"); var ink = new Color("4a3424");
        var sack = new PanelContainer();
        sack.AddThemeStyleboxOverride("panel", UiTheme.Box(kraft, Kit.Px(14), kraftDark, 2, Kit.Px(10)));
        bag.Body.AddChild(sack);
        var col = Kit.Col(sack, 8);
        var fold = new PanelContainer();                       // the folded-over top of the bag
        fold.AddThemeStyleboxOverride("panel", UiTheme.Box(kraftDark, Kit.Px(6), null, 0, Kit.Px(4)));
        col.AddChild(fold);
        var ft = Kit.Text(fold, "snacks  ·  drag one out", 9, true, color: new Color("f6ead8"));
        ft.HorizontalAlignment = HorizontalAlignment.Center;
        var grid = new GridContainer { Columns = 4 };
        grid.AddThemeConstantOverride("h_separation", Kit.Px(6));
        grid.AddThemeConstantOverride("v_separation", Kit.Px(6));
        col.AddChild(grid);
        foreach (var kv in app.ItemMeta)
        {
            string item = kv.Key;
            var f = app.ItemSprites.Get($"{item}_0", 'r');
            if (f == null) continue;
            var tile = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(62), Kit.Px(66)), MouseDefaultCursorShape = Control.CursorShape.PointingHand,
                TooltipText = app.ItemLabel(item) };
            tile.AddThemeStyleboxOverride("panel", UiTheme.Box(paper, Kit.Px(8), null, 0, Kit.Px(3)));
            grid.AddChild(tile);
            var tc = Kit.Col(tile, 0);
            tc.MouseFilter = Control.MouseFilterEnum.Ignore;
            float zoom = f.W < 40 ? 1.4f : f.W > 70 ? 0.38f : 0.7f;
            var pic = Kit.Picture(tc, f.Tex, f.Draw * zoom, smoothOr: Settings.Str("style") != "pixel");
            pic.MouseFilter = Control.MouseFilterEnum.Ignore;
            pic.SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter;
            var cnt = Kit.Text(tc, "0", 10, true, color: ink);
            cnt.HorizontalAlignment = HorizontalAlignment.Center;
            cnt.MouseFilter = Control.MouseFilterEnum.Ignore;
            tile.GuiInput += e => { if (e is InputEventMouseButton mb && mb.Pressed && mb.ButtonIndex == MouseButton.Left) DragStart(item); };
            bagRefreshers.Add(() =>
            {
                int n = app.InvCount(item);
                cnt.Text = n.ToString();
                tile.Modulate = new Color(1, 1, 1, n > 0 ? 1 : 0.45f);
            });
        }
        RefreshBag();
        bag.Show();
        var sz = bag.Win.Size;
        var a = app.Primary;
        bag.Win.Position = Overlays.GodotPos(new Vector2(a.R - sz.X - Kit.Px(24), a.B - sz.Y - Kit.Px(60)));
    }

    void RefreshBag()
    {
        if (bag == null || !bag.Open) return;
        foreach (var r in bagRefreshers) { try { r(); } catch (Exception e) { Log.Error("bag refresh: " + e.Message); } }
    }

    public void FrameTick() { if (ghost != null) DragMove(); }
}

/// <summary>The week's activity: active minutes (soft bars) with typing minutes in front (accent bars).</summary>
public partial class ChartControl : Control
{
    public ActivityStats Stats;

    public override void _Draw()
    {
        var T = Look.T;
        var week = Stats.Week();
        float W = Math.Max(Size.X, 300), H = Math.Max(Size.Y, 160);
        double topM = Math.Max(60, week.Max(w => w.active));
        int n = week.Count;
        float slot = W / n, bw = Math.Min(46 * App.Dpi, slot * 0.5f), bas = H - 26 * App.Dpi;
        var f = Look.UiFont;
        int fs = Look.Pt(8), fs9 = Look.Pt(9);
        foreach (var frac in new[] { 0.5f, 1f })
        {
            float y = bas - (bas - 18) * frac;
            for (float x = 0; x < W; x += 6) DrawLine(new Vector2(x, y), new Vector2(x + 2, y), T.Line);
            string lab = PestDen.Mins(topM * frac);
            var sz = f.GetStringSize(lab, HorizontalAlignment.Left, -1, fs);
            DrawString(f, new Vector2(W - sz.X, y - 4), lab, HorizontalAlignment.Left, -1, fs, T.Muted);
        }
        for (int i = 0; i < n; i++)
        {
            var (day, active, typing, _, _) = week[i];
            float x = slot * i + slot / 2;
            float ha = (float)((bas - 18) * active / topM), ht = (float)((bas - 18) * typing / topM);
            float r = Math.Min(10, bw / 2);
            if (ha > 1) DrawStyleBox(UiTheme.Box(T.Track, r), new Rect2(x - bw / 2, bas - ha, bw, ha));
            if (ht > 1) DrawStyleBox(UiTheme.Box(T.Accent, r), new Rect2(x - bw / 2, bas - ht, bw, ht));
            bool today = i == n - 1;
            string lab = today ? "Today" : day;
            var font = today ? Look.Bold : f;
            var sz = font.GetStringSize(lab, HorizontalAlignment.Left, -1, fs9);
            DrawString(font, new Vector2(x - sz.X / 2, bas + 18 * App.Dpi), lab, HorizontalAlignment.Left, -1, fs9, today ? T.Ink : T.Muted);
            if (active >= 1)
            {
                string m = PestDen.Mins(active);
                var ms = f.GetStringSize(m, HorizontalAlignment.Left, -1, fs);
                DrawString(f, new Vector2(x - ms.X / 2, bas - ha - 6), m, HorizontalAlignment.Left, -1, fs, T.Muted);
            }
        }
    }
}
