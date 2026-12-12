using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using Godot;

namespace DesktopPests;

/// <summary>The splash screen: the logo, "Release the Pests", "About" and "Cancel". Nothing else appears until you choose.</summary>
public sealed class Splash
{
    readonly Dialog d;
    readonly Action onRelease, onCancel;
    bool done, showNext;
    double fade = -1, fadeTo = 1;
    Action after;
    Vector2? grab;

    public Splash(App app, Action release, Action cancel)
    {
        onRelease = release; onCancel = cancel;
        showNext = Settings.Bool("splash");
        d = new Dialog(App.Name, borderless: true, pad: 24);
        var body = d.Body;
        body.AddThemeConstantOverride("separation", Kit.Px(4));
        string style = Look.Style, mode = Look.IsDark ? "dark" : "light";
        Texture2D img = null;
        foreach (var n in new[] { $"splash_{style}_{mode}.png", $"splash_{style}_light.png", "splash_pixel_light.png" })
            if ((img = ArtFiles.Tex($"res://art/_brand/{n}")) != null) break;
        if (img != null)
        {
            var pic = Kit.Picture(body, img, 1, smoothOr: style != "pixel");
            pic.SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter;
        }
        else Kit.Title(body, App.Name, 26).HorizontalAlignment = HorizontalAlignment.Center;
        var sub = Kit.Text(body, "Little critters that live on your taskbar. Cute, and a tiny bit useful.", 10, muted: true);
        sub.HorizontalAlignment = HorizontalAlignment.Center;
        Kit.Spacer(body, false, 12);
        var row = Kit.Row(body, 10);
        row.Alignment = BoxContainer.AlignmentMode.Center;
        var go = Kit.Pill(row, "Release the Pests", Release, "primary", big: true);
        go.CustomMinimumSize = new Vector2(Kit.Px(230), Kit.Px(42));
        var about = Kit.Pill(row, "About", () => AboutWindow.Open(app, onTop: true), "ghost", big: true);
        about.CustomMinimumSize = new Vector2(Kit.Px(100), Kit.Px(42));
        var no = Kit.Pill(row, "Cancel", Cancel, "ghost", big: true);
        no.CustomMinimumSize = new Vector2(Kit.Px(120), Kit.Px(42));
        Kit.Spacer(body, false, 14);
        var foot = Kit.Row(body);
        Kit.Toggle(foot, "Show this when Desktop Pests starts", showNext, v => showNext = v);
        Kit.Spacer(foot);
        Kit.Text(foot, $"v{App.Version}  ·  {App.Author}", 8, muted: true).SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        d.Win.WindowInput += OnInput;
        d.Win.CloseRequested += Cancel;
        d.Win.Transparent = true;
        d.Win.TransparentBg = true;
        d.Win.Unfocusable = false;
        d.Show();
        SetAlpha(0);
        fade = 0; fadeTo = 1;
        Main.Event("splash shown");
    }

    void OnInput(InputEvent e)
    {
        if (e is InputEventKey k && k.Pressed)
        {
            if (k.Keycode == Key.Enter || k.Keycode == Key.KpEnter) Release();
            else if (k.Keycode == Key.Escape) Cancel();
        }
        else if (e is InputEventMouseButton mb && mb.ButtonIndex == MouseButton.Left)     // drag the card anywhere
            grab = mb.Pressed ? Overlays.GodotPoint(Win32.Cursor()) - new Vector2(d.Win.Position.X, d.Win.Position.Y) : null;
        else if (e is InputEventMouseMotion && grab is { } g && Win32.MouseDown())
        {
            var p = Overlays.GodotPoint(Win32.Cursor()) - g;
            d.Win.Position = new Vector2I((int)p.X, (int)p.Y);
        }
    }

    void SetAlpha(double a)
    {
        var h = d.Hwnd;
        if (!Win32.IsWindows || h == IntPtr.Zero) return;
        long ex = Win32.GetExStyle(h);
        if ((ex & Win32.WS_EX_LAYERED) == 0) Win32.SetExStyle(h, ex | Win32.WS_EX_LAYERED);
        Win32.SetLayeredWindowAttributes(h, 0, (byte)(Math.Clamp(a, 0, 1) * 255), Win32.LWA_ALPHA);
    }

    public void Tick()
    {
        if (fade < 0) return;
        fade = Math.Min(1, fade + 1 / 8.0);
        double a = fadeTo > 0.5 ? fade : 1 - fade;
        SetAlpha(a);
        if (fade >= 1)
        {
            fade = -1;
            if (fadeTo > 0.5) d.Focus();
            else { d.Close(); after?.Invoke(); }
        }
    }

    public void Lift() { if (d.Open) { d.Win.Show(); d.Focus(); } }

    void Finish(Action fn)
    {
        if (done) return;
        done = true;
        if (showNext != Settings.Bool("splash")) { Settings.Set("splash", showNext); Settings.Save(); }
        after = fn;
        fade = 0; fadeTo = 0;
        Main.Event("splash closed");
    }

    public void Release() => Finish(onRelease);
    void Cancel() => Finish(onCancel);
}

/// <summary>First-run welcome: pick the art style and pests (by picture), the helpers, and opt in (or not) to the
/// Recycle Bin jokes. When it closes, the pests give a short tour (App.Tour).</summary>
public sealed class SetupWindow
{
    readonly Dialog d;
    readonly Action done;
    readonly Dictionary<string, bool> pests = new(), v = new();
    readonly Dictionary<string, (PanelContainer tile, TextureRect pic)> tiles = new();
    readonly Dictionary<string, Texture2D> cache = new();
    string style;
    bool start;

    /// <summary>Each pest's tile in the chosen art style, outlined in the accent colour when it's moving in.</summary>
    void Paint()
    {
        foreach (var (pid, (tile, pic)) in tiles)
        {
            string ck = pid + "/" + style;
            if (!cache.TryGetValue(ck, out var tex))
            {
                try { tex = new Sprites(pid, 3, style).Get("idle_0", 'r')?.Tex; } catch { tex = null; }
                cache[ck] = tex;
            }
            pic.Texture = tex;
            pic.TextureFilter = style == "pixel" ? CanvasItem.TextureFilterEnum.Nearest : CanvasItem.TextureFilterEnum.Linear;
            bool on = pests[pid];
            tile.AddThemeStyleboxOverride("panel", UiTheme.Box(on ? Look.T.Soft : Look.T.Card2, Kit.Px(12), on ? Look.T.Accent : null, on ? 2 : 0, Kit.Px(4)));
            pic.Modulate = new Color(1, 1, 1, on ? 1 : 0.55f);
        }
    }

    public SetupWindow(App app, Action done)
    {
        this.done = done;
        d = new Dialog($"Welcome to {App.Name}");
        var b = d.Body;
        Kit.Title(b, "Welcome to Desktop Pests!", 18);
        Kit.Text(b, "A few quick choices. Everything can be changed later in the Pest Den (right-click any pest).", 9, muted: true, wrap: 560);
        var c = Kit.Card(b);
        var sh = Kit.Row(c);
        Kit.Text(sh, "Who's moving in?", 11, true);
        Kit.Spacer(sh);
        style = Settings.Str("style", "painted");
        var styles = new List<(string, string)> { ("pixel", "Pixel"), ("painted", "Painted") };
        if (!ArtFiles.PixelHidden) Kit.Choice(sh, styles.ToArray(), style, val => { style = val; Paint(); });
        Kit.Text(c, "Click to choose. You can have them all.", 8, muted: true);
        var grid = new GridContainer { Columns = 5 };
        grid.AddThemeConstantOverride("h_separation", Kit.Px(8));
        grid.AddThemeConstantOverride("v_separation", Kit.Px(8));
        c.AddChild(grid);
        var saved = Settings.StrList("pests");
        foreach (var pid in app.Available)
        {
            pests[pid] = saved.Contains(pid);
            string p = pid;
            var tile = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(100), Kit.Px(100)), MouseDefaultCursorShape = Control.CursorShape.PointingHand,
                TooltipText = app.Names[pid] };
            grid.AddChild(tile);
            var col = Kit.Col(tile, 2);
            col.MouseFilter = Control.MouseFilterEnum.Ignore;
            var pic = new TextureRect { StretchMode = TextureRect.StretchModeEnum.KeepAspectCentered, ExpandMode = TextureRect.ExpandModeEnum.IgnoreSize,
                CustomMinimumSize = new Vector2(Kit.Px(84), Kit.Px(64)), MouseFilter = Control.MouseFilterEnum.Ignore };
            col.AddChild(pic);
            var name = Kit.Text(col, app.Names[pid], 8, true);
            name.HorizontalAlignment = HorizontalAlignment.Center;
            name.MouseFilter = Control.MouseFilterEnum.Ignore;
            tiles[pid] = (tile, pic);
            tile.GuiInput += e => { if (e is InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left }) { pests[p] = !pests[p]; Paint(); } };
        }
        Paint();
        c = Kit.Card(b);
        Kit.Text(c, "Helpers", 11, true);
        foreach (var (key, text, sub) in new[] {
            ("todo_enabled", "To-do list", "Pests nudge you about open tasks."), ("pomodoro_enabled", "Pomodoro focus timer", null),
            ("hydration_enabled", "Hydration reminder", "At the top of every hour."), ("movement_enabled", "Movement reminder", "Every 30 minutes."),
            ("react_input", "Type along with me", "They notice that you type, never what."),
            ("calm", "Calm mode", "They move less and stay quiet unless you talk to them.") })
        {
            v[key] = Settings.Bool(key);
            string k = key;
            Kit.Toggle(c, text, v[key], on => v[k] = on, sub);
        }
        v["real_trash"] = false;
        if (OperatingSystem.IsWindows())
        {
            c = Kit.Card(b);
            Kit.Text(c, "Optional", 11, true);
            Kit.Toggle(c, "Recycle Bin jokes", false, on => v["real_trash"] = on,
                "Pests read the names of files in your Recycle Bin and joke about them. Names only: nothing is opened, changed or sent. Maybe leave it off on a work computer.");
            Kit.Toggle(c, "Start Desktop Pests when I log in", false, on => start = on);
        }
        var foot = Kit.Row(b);
        Kit.Text(foot, "They'll show you around when they arrive.", 9, muted: true).SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        Kit.Spacer(foot);
        Kit.Pill(foot, "Let them loose!", Finish, "primary");
        d.Win.CloseRequested += Finish;
        d.Show(0.3f);
        Main.Event("setup shown");
    }

    bool finished;
    void Finish()
    {
        if (finished) return;
        finished = true;
        var chosen = pests.Where(kv => kv.Value).Select(kv => kv.Key).ToList();
        if (chosen.Count == 0) chosen = App.I.Available.Take(1).ToList();
        Settings.SetStrList("pests", chosen);
        foreach (var (k, val) in v) Settings.Set(k, val);
        if (style != Settings.Str("style", "painted")) App.I.SetStyle(style);
        Settings.Set("setup_done", true);
        if (start) App.SetStartup(true);
        Settings.Save();
        d.Close();
        done();
    }
}

public static class AboutWindow
{
    static Dialog cur;

    public static void Open(App app, bool onTop = false)
    {
        if (cur != null && cur.Open) { cur.Focus(); return; }
        var d = cur = new Dialog($"About {App.Name}");
        d.Win.AlwaysOnTop = onTop;                // from the splash, which sits on top itself
        var b = d.Body;
        var head = Kit.Row(b, 14);
        var art = app.Critters.TryGetValue("jimothy", out var j) ? j.S.Get("idle_0", 'r') : new Sprites("jimothy", 3, Settings.Str("style")).Get("idle_0", 'r');
        if (art != null) Kit.Picture(head, art.Tex, art.Draw * 3f / Math.Max(1, app.Scale) * App.Dpi);
        var names = Kit.Col(head, 2);
        names.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        Kit.Title(names, App.Name, 18);
        Kit.Text(names, $"version {App.Version}  ·  by {App.Author}", 9, muted: true);
        var c = Kit.Card(b);
        Kit.Text(c, "Little critters that live on your taskbar, dig through your trash, type along with you, and remind you to drink water.\n\n" +
            "Jimothy is an unofficial fan tribute to the real short-spined raccoon of Ballard, Seattle. This app isn't affiliated with him, his fans' pages, or any licensed merchandise. " +
            "If you ever see him (or any wildlife): admire from afar, and don't feed him.\n\n" + App.Credits, 10, wrap: 440);
        c = Kit.Card(b);
        Kit.Text(c, "Privacy", 11, true);
        Kit.Text(c, "Desktop Pests collects nothing and sends nothing, with one exception: if you turn on weather for your location, it asks open-meteo.com for that town's weather about every 30 minutes. " +
            "It notices that you're typing or clicking (to type along and count active time) but never which keys. For weather on your windows it looks at where windows are, never their titles or contents. " +
            "Settings, notes, to-dos and stats stay on this computer.\n\nWeather data by Open-Meteo.com (CC BY 4.0).", 9, muted: true, wrap: 440);
        c = Kit.Card(b);
        Kit.Text(c, "Uninstalling", 11, true);
        Kit.Text(c, "1. Turn off \"Start with Windows\" (Settings) if you turned it on.\n2. Quit, then delete the Desktop Pests folder.\n3. Delete your settings folder (button below).", 9, muted: true);
        var btns = d.Buttons();
        Kit.Pill(btns, "Open settings folder", () => OS.ShellOpen(Settings.Dir), "ghost");
        Kit.Pill(btns, "Close", d.Close, "primary");
        d.Show(0.25f);
    }
}

/// <summary>Type a town, pick it from the matches. Only its rough coordinates are kept.</summary>
public static class PlaceWindow
{
    static Dialog cur;

    static string LabelOf(JsonNode r) => string.Join(", ", new[] { r["name"], r["admin1"], r["country"] }.Select(n => n?.GetValue<string>()).Where(s => !string.IsNullOrEmpty(s)));

    public static void Open(App app)
    {
        if (cur != null && cur.Open) { cur.Focus(); return; }
        var d = cur = new Dialog("Weather location");
        var b = d.Body;
        Kit.Text(b, "Where are you?", 14, true);
        Kit.Text(b, "Your town or city. Add a country or state if there are several, e.g. \"Portland, Oregon\".", 9, muted: true, wrap: 400);
        var row = Kit.Row(b);
        var entry = Kit.Entry(row, Settings.Str("weather_place").Split(',')[0], "Town or city", 300);
        entry.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        var list = new ItemList { CustomMinimumSize = new Vector2(Kit.Px(400), Kit.Px(150)), SelectMode = ItemList.SelectModeEnum.Single };
        var status = Kit.Text(null, "", 9, color: Look.T.Accent);
        var results = new List<JsonNode>();
        var q = new ConcurrentQueue<(bool ok, string payload)>();
        Button use = null;
        void Search()
        {
            string name = entry.Text.Trim();
            if (name.Length == 0) return;
            status.Text = "Searching...";
            string url = $"{Forecast.Geo}?name={Uri.EscapeDataString(name)}&count=8&language=en&format=json";
            Task.Run(async () =>
            {
                try { q.Enqueue((true, await Forecast.Http.GetStringAsync(url))); }
                catch (Exception e) { q.Enqueue((false, e.Message)); }
            });
        }
        void Use()
        {
            var sel = list.GetSelectedItems();
            if (sel.Length == 0) return;
            var r = results[sel[0]];
            Settings.Set("weather_lat", Math.Round(r["latitude"].GetValue<double>(), 2));
            Settings.Set("weather_lon", Math.Round(r["longitude"].GetValue<double>(), 2));
            Settings.Set("weather_place", LabelOf(r));
            Settings.Set("weather", "local");
            Settings.Save();
            app.Weather.RefreshNow();
            app.Sky.Rebuild();
            app.Den.Refresh();
            d.Close();
        }
        entry.TextSubmitted += _ => Search();
        Kit.Pill(row, "Search", Search, "primary");
        b.AddChild(list);
        list.ItemSelected += _ => use.Disabled = false;
        list.ItemActivated += _ => Use();
        b.AddChild(status);
        Kit.Text(b, "Desktop Pests checks the weather for this place at open-meteo.com about every 30 minutes. Only the town's rough coordinates are sent. Weather data by Open-Meteo.com (CC BY 4.0).", 8, muted: true, wrap: 400);
        var btns = d.Buttons();
        Kit.Pill(btns, "Cancel", d.Close, "ghost");
        use = Kit.Pill(btns, "Use this place", Use, "primary");
        use.Disabled = true;
        var poll = new Timer { WaitTime = 0.1, Autostart = true };
        poll.Timeout += () =>
        {
            while (q.TryDequeue(out var item))
            {
                list.Clear();
                if (!item.ok) { status.Text = "Couldn't reach the weather service. Check your connection and try again."; continue; }
                results = (JsonNode.Parse(item.payload)?["results"] as JsonArray)?.Select(n => n).ToList() ?? new();
                foreach (var r in results) list.AddItem(LabelOf(r));
                status.Text = results.Count > 0 ? "" : "No matches -- try adding the country.";
                use.Disabled = true;
            }
        };
        d.Win.AddChild(poll);
        d.Show();
        entry.GrabFocus();
    }
}
