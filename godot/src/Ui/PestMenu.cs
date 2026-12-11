using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace DesktopPests;

/// <summary>A themed popup menu, built the way the Tk menus were: commands, checks, radios, labels, submenus.</summary>
public sealed class MenuBuilder
{
    public readonly PopupMenu P;
    readonly Dictionary<int, Action> acts = new();
    readonly Dictionary<int, bool> checkable = new();
    int next = 1;
    public readonly List<MenuBuilder> Subs = new();

    public MenuBuilder()
    {
        P = new PopupMenu { Theme = UiTheme.Get(), HideOnCheckableItemSelection = true, Transparent = true, TransparentBg = true };
        P.IdPressed += id =>
        {
            if (!acts.TryGetValue((int)id, out var a)) return;
            int idx = P.GetItemIndex((int)id);
            if (checkable.ContainsKey((int)id)) P.SetItemChecked(idx, !P.IsItemChecked(idx));
            Callable.From(() => { try { a(); } catch (Exception e) { Log.Error("menu: " + e); } }).CallDeferred();
        };
    }

    public void Header(string title, string sub)
    {
        P.AddSeparator(title);
        if (!string.IsNullOrEmpty(sub)) { P.AddItem(sub); P.SetItemDisabled(P.ItemCount - 1, true); }
    }
    public void Label(string text) => P.AddSeparator(text);
    public void Sep() { if (P.ItemCount > 0 && !P.IsItemSeparator(P.ItemCount - 1)) P.AddSeparator(); }

    public void Cmd(string label, Action a)
    {
        int id = next++;
        P.AddItem(label, id);
        acts[id] = a;
    }

    public void Check(string label, bool on, Action<bool> a)
    {
        int id = next++;
        P.AddCheckItem(label, id);
        P.SetItemChecked(P.ItemCount - 1, on);
        checkable[id] = true;
        acts[id] = () => a(!on);
    }

    public void Radio(string label, bool on, Action a)
    {
        int id = next++;
        P.AddRadioCheckItem(label, id);
        P.SetItemChecked(P.ItemCount - 1, on);
        acts[id] = a;
    }

    public MenuBuilder Sub(string label)
    {
        var m = new MenuBuilder();
        Subs.Add(m);
        P.AddSubmenuNodeItem(label, m.P);
        return m;
    }
}

/// <summary>The right-click (and tray) menu: what you can ask of this pest first, then everything else grouped
/// into a few submenus. Everything here is also in the Pest Den.</summary>
public sealed class PestMenu
{
    readonly App app;
    MenuBuilder cur;
    public bool IsOpen => cur != null && GodotObject.IsInstanceValid(cur.P) && cur.P.Visible;
    public Rect2I? OpenRect => IsOpen ? new Rect2I(cur.P.Position, cur.P.Size) : null;

    public PestMenu(App app) { this.app = app; }

    public void Close()
    {
        if (cur != null && GodotObject.IsInstanceValid(cur.P)) { cur.P.Hide(); cur.P.QueueFree(); }
        cur = null;
    }

    public void Open(Vector2 at, Critter critter, bool fromTray = false)
    {
        Close();
        var m = cur = new MenuBuilder();
        if (critter != null && critter.Departing != null) critter = null;
        if (critter != null && critter.Temp)          // one of a visiting flock (crows) or mischief (rats)
        {
            string kind = critter.IsBird ? "crow" : "rat", group = critter.IsBird ? "murder" : "mischief";
            m.Header($"A visiting {kind}", $"part of the {group}");
            m.Cmd($"Pet this {kind}", critter.Petted);
            m.Cmd("Shoo", () => { critter.Recall(); if (critter.IsBird) critter.FlyAway(); else critter.Hide(); });
            m.Cmd($"Disperse the {group}", () => app.DisperseMurder());
            Show(m, at);
            return;
        }
        if (app.Snoozed())                     // the way back from a snooze comes first
        {
            int left = (int)((app.SnoozeUntil - Clock.Wall) / 60) + 1;
            m.Cmd($"Wake the pests up ({left} min left)", app.Unsnooze);
            m.Sep();
        }
        if (critter != null)
        {
            string n = critter.Name;
            var st = app.PestState(critter.Id);
            string trait = Needs.Personalities.FirstOrDefault(p => p.id == st.Pers).label ?? "";
            m.Header(n, string.Join(" · ", new[] { trait, app.PestMood(critter.Id, critter) }.Where(x => !string.IsNullOrEmpty(x))));
            m.Cmd($"Pet {n}", critter.Petted);
            m.Cmd("Come here", () => app.Order(critter, critter.ComeHere));
            m.Cmd(critter.IsBird ? "Go raid the trash" : "Go dig in the trash", () => app.Order(critter, critter.GoDig));
            string hideLabel = critter.SpookStyle switch { "fly_away" => "Fly away", "play_dead" when Specials.Label(critter) == null => "Play dead", _ => "Go hide" };
            m.Cmd(hideLabel, () => app.Order(critter, critter.SpookStyle == "play_dead" && Specials.Label(critter) == null ? critter.PlayDeadNow : critter.Hide));
            m.Cmd("Nap time", () => app.Order(critter, critter.Nap));
            if (Specials.Label(critter) is { } special) m.Cmd(special, () => Specials.Do(app, critter));       // its special move
            if (critter.S.Meta["murder"] != null && critter.S.MBool("murder", true))
            {
                if (app.Flock.Count > 0) m.Cmd("Disperse the murder", () => app.DisperseMurder());
                else m.Cmd("Commit Murder", () => app.CommitMurder(critter));
            }
            m.Sep();
        }
        else m.Header(App.Name, $"{app.Critters.Values.Count(c => c.Departing == null)} pests out");

        m.Cmd("Open the Pest Den", () => app.Den.Open());
        if (Settings.Bool("todo_enabled"))
        {
            int left = app.Todo.OpenCount;
            m.Cmd(left > 0 ? $"To-do list ({left} open)" : "To-do list", app.Todo.Open);
        }
        if (Settings.Bool("pomodoro_enabled"))
        {
            var P = app.Pomo;
            var pm = m.Sub("Focus timer");
            if (P.Phase == "idle")
            {
                pm.Cmd($"Start focus ({P.Minutes("focus")} min)", () => P.Start("focus"));
                pm.Cmd($"Short break ({P.Minutes("short")} min)", () => P.Start("short"));
                pm.Cmd($"Long break ({P.Minutes("long")} min)", () => P.Start("long"));
            }
            else
            {
                int secs = (int)P.Remaining();
                pm.Label($"{Pomodoro.Labels[P.Phase]}: {secs / 60}:{secs % 60:00} left");
                pm.Cmd(P.Paused ? "Resume" : "Pause", P.Toggle);
                pm.Cmd(P.Phase == "focus" ? "Skip to break" : "Skip break", P.Skip);
                pm.Cmd("Stop", P.Stop);
            }
            pm.Sep();
            pm.Check("Show timer badge", Settings.Bool("pomo_badge"), on => app.SetFeature("pomo_badge", on));
        }
        m.Sep();

        // -- the pests
        var pests = m.Sub("Pests");
        if (app.EveryoneHome()) pests.Cmd("Bring everyone back", app.BringAllBack);
        else pests.Cmd("Send everyone home", app.SendAllHome);
        pests.Label("Who's out");
        foreach (var pid in app.Available)
        {
            bool on = app.Critters.TryGetValue(pid, out var c) && c.Departing == null;
            string p = pid;
            pests.Check(app.Names.GetValueOrDefault(pid, pid), on, v => app.TogglePest(p, v));
        }
        if (critter != null && app.Critters.Count > 1)
        {
            pests.Sep();
            pests.Cmd($"Send {critter.Name} home", () => app.TogglePest(critter.Id, false));
        }

        // -- weather
        var wm = m.Sub("Weather");
        string mode = Settings.Str("weather", "off");
        var status = app.Weather.Status();
        if (status != null) wm.Label(status);
        wm.Radio("Off", mode == "off", () => app.SetWeather("off"));
        string place = Settings.Str("weather_place");
        wm.Radio(place.Length > 0 ? $"Live: {place}" : "Live, where I am...", mode == "local", () => app.SetWeather("local"));
        var moods = wm.Sub("Always...");
        foreach (var (val, label) in Forecast.Modes) { string v = val; moods.Radio(label, mode == val, () => app.SetWeather(v)); }
        wm.Sep();
        wm.Check("Show weather effects", Settings.Bool("weather_sky"), on => { Settings.Set("weather_sky", on); Settings.Save(); app.Sky.Rebuild(); });
        wm.Cmd("Set my location...", () => PlaceWindow.Open(app));
        wm.Cmd("More weather options...", () => app.Den.Open("weather"));
        wm.Check("Show where the rain lands", SkyLayer.ShowLanding, on => { SkyLayer.ShowLanding = on; Main.Event("landing view " + on); });

        // -- the trash can and the taskbar
        var tm = m.Sub("Trash & taskbar");
        tm.Check("Show the trash can", Settings.Bool("show_can"), app.ToggleCan);
        tm.Label("Container");
        foreach (var kv in app.Can.Containers())
        {
            string k = kv.Key;
            tm.Radio(kv.Value?["name"]?.GetValue<string>() ?? ArtFiles.Cap(k), app.Can.Kind == k, () => app.SetContainer(k));
        }
        if (app.Can.CanBurn && Settings.Bool("show_can"))
        {
            tm.Sep();
            if (app.Can.Burning) tm.Cmd("Put out the fire", () => app.Can.PutOut());
            else tm.Cmd("Start a dumpster fire", () => app.Can.StartFire());
        }
        tm.Sep();
        tm.Check("Mossy taskbar", Settings.Bool("ground"), on => { Settings.Set("ground", on); Settings.Save(); app.Sky.Rebuild(); });
        if (OperatingSystem.IsWindows())
            tm.Check("Recycle Bin jokes (file names only)", Settings.Bool("real_trash"), on => { Settings.Set("real_trash", on); if (on) app.Trash.Refresh(true); Settings.Save(); });

        // -- look and feel
        var lf = m.Sub("Look & feel");
        lf.Label("Appearance");
        foreach (var (val, label) in new[] { ("auto", "Match Windows"), ("light", "Light"), ("dark", "Dark") })
        { string v = val; lf.Radio(label, Settings.Str("appearance") == val, () => app.SetAppearance(v)); }
        lf.Label("Art style");
        foreach (var (sid, label) in ArtFiles.Styles) { string s = sid; lf.Radio(label, Settings.Str("style") == sid, () => app.SetStyle(s)); }
        lf.Label("Size");
        foreach (var name in new[] { "small", "medium", "large" }) { string nm = name; lf.Radio(ArtFiles.Cap(name), Settings.Str("size") == name, () => app.SetSize(nm)); }
        lf.Sep();
        lf.Check("Speech bubbles", Settings.Bool("chatty"), app.ToggleChat);
        lf.Check("Calm mode (less moving and talking)", Settings.Bool("calm"), on => app.SetFeature("calm", on));
        lf.Check("Ambient music", Settings.Bool("music"), on => app.SetFeature("music", on));
        lf.Check("Sound effects", Settings.Bool("sfx"), on => app.SetFeature("sfx", on));
        lf.Check("Streamer mode", Settings.Bool("streamer_mode"), on => app.SetFeature("streamer_mode", on));
        lf.Check("Hide everything from screen sharing", Settings.Str("capture_hide", "none") == "all", on => { Settings.Set("capture_hide", on ? "all" : "none"); app.SettingsChanged(); });
        lf.Cmd("Music and sounds...", () => app.Den.Open("music"));

        // -- where they live
        var lm = m.Sub("Where they live");
        lm.Radio("Behind my windows", !Settings.Bool("topmost"), () => app.SetTopmost(false));
        lm.Radio("In front of everything", Settings.Bool("topmost"), () => app.SetTopmost(true));
        lm.Sep();
        lm.Radio("My main monitor", Settings.Str("monitors") == "primary", () => app.SetMonitors("primary"));
        lm.Radio($"All monitors ({app.Monitors.Count})", Settings.Str("monitors") == "all", () => app.SetMonitors("all"));
        lm.Sep();
        lm.Check("Keep the weather off my icons", Settings.Bool("clear_of_icons"), on => { Settings.Set("clear_of_icons", on); Settings.Save(); app.ApplyLayer(); });
        if (OperatingSystem.IsWindows())
            lm.Check("Duck out of fullscreen apps", Settings.Bool("hide_fullscreen"), on => { Settings.Set("hide_fullscreen", on); if (!on) app.FsMon = null; Settings.Save(); });

        // -- helpers
        var feats = m.Sub("Helpers");
        foreach (var (key, label) in new[] { ("todo_enabled", "To-do list"), ("pomodoro_enabled", "Focus timer"),
            ("hydration_enabled", $"Drink water (every {Settings.Int("hydration_minutes")} min)"),
            ("movement_enabled", $"Stretch (every {Settings.Int("movement_minutes")} min)") })
        { string k = key; feats.Check(label, Settings.Bool(key), on => app.SetFeature(k, on)); }
        m.Sep();

        if (app.Snoozed())
        {
            int left = (int)((app.SnoozeUntil - Clock.Wall) / 60) + 1;
            m.Cmd($"Wake the pests up ({left} min left)", app.Unsnooze);
        }
        else
        {
            var snz = m.Sub("Snooze");
            foreach (var (mins, label) in new[] { (15, "15 minutes"), (60, "1 hour"), (240, "4 hours") }) { int mm = mins; snz.Cmd(label, () => app.Snooze(mm)); }
        }
        m.Cmd("Settings", () => app.Den.Open("settings"));
        m.Cmd($"About {App.Name}", () => AboutWindow.Open(app));
        m.Cmd("Quit", app.Quit);
        Show(m, at);
    }

    public void Show(MenuBuilder m, Vector2 at)
    {
        if (cur != m) { Close(); cur = m; }                  // one menu at a time (the mixer's too)
        var ov = app.Ovs.At(at.X, at.Y) ?? app.Ovs.List.FirstOrDefault();
        Node parent = ov != null ? ov.Win : app.Root;
        parent.AddChild(m.P);
        m.P.PopupHide += () => Callable.From(() => { if (GodotObject.IsInstanceValid(m.P) && !m.P.Visible) { m.P.QueueFree(); if (cur == m) cur = null; } }).CallDeferred();
        var size = m.P.GetContentsMinimumSize();
        var pos = Overlays.GodotPos(at);
        if (ov != null)                 // keep it on the monitor: open upwards / leftwards near the edges
        {
            var a = ov.Area;
            if (at.Y + size.Y > a.B) pos.Y -= (int)size.Y;
            if (at.X + size.X > a.R) pos.X -= (int)size.X;
            pos.Y = Math.Max(pos.Y, Overlays.GodotPos(new Vector2(a.L, a.T)).Y);
        }
        m.P.Popup(new Rect2I(pos, Vector2I.Zero));
        // our windows never take focus; the menu must, so Esc and clicking elsewhere close it
        var hwnd = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, m.P.GetWindowId());
        if (Win32.IsWindows && hwnd != IntPtr.Zero) Win32.SetForegroundWindow(hwnd);
        m.P.GrabFocus();
    }
}
