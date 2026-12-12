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

/// <summary>The right-click (and tray) menu: what you can ask of this pest first, then a few quick picks, then the
/// way into the Pest Den, which has everything else. Submenus go one level deep at most.</summary>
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
            if (Climbing.Can(critter)) m.Cmd(app.Webs.On(critter.Area) != null ? "Go sit in your web" : "Spin a web", () => app.Order(critter, () => Climbing.Start(app, critter, asked: true)));
            if (critter.S.Meta["murder"] != null && critter.S.MBool("murder", true))
            {
                if (app.Flock.Count > 0) m.Cmd("Disperse the murder", () => app.DisperseMurder());
                else m.Cmd("Commit Murder", () => app.CommitMurder(critter));
            }
            m.Sep();
        }
        else m.Header(App.Name, $"{app.Critters.Values.Count(c => c.Departing == null)} pests out");

        if (app.Updater.Ready != null) m.Cmd($"Restart and update to {(string)app.Updater.Ready["version"]}", app.Updater.RestartAndUpdate);
        m.Cmd("Open the Pest Den", () => app.Den.Open());
        if (Settings.Bool("todo_enabled"))
        {
            int left = app.Todo.OpenCount;
            m.Cmd(left > 0 ? $"To-do list ({left} open)" : "To-do list", app.Todo.Open);
        }
        m.Cmd("Snack bag", app.Den.PopBag);
        if (Settings.Bool("pomodoro_enabled"))
        {
            var P = app.Pomo;
            if (P.Phase == "idle") m.Cmd($"Start focusing ({P.Minutes("focus")} min)", () => P.Start("focus"));
            else
            {
                int secs = (int)P.Remaining();
                m.Cmd($"{(P.Paused ? "Resume" : "Pause")} the timer ({Pomodoro.Labels[P.Phase].ToLowerInvariant()}, {secs / 60}:{secs % 60:00} left)", P.Toggle);
                m.Cmd("Stop the timer", P.Stop);
            }
        }
        m.Sep();

        // quick picks only, one submenu deep (nested submenus misbehave on the transparent overlays);
        // everything else lives in the Pest Den
        if (!app.EveryoneOut()) m.Cmd("Bring everyone out", app.BringEveryoneOut);
        if (!app.EveryoneHome()) m.Cmd("Send everyone home", app.SendAllHome);

        var wm = m.Sub("Weather");
        string mode = Settings.Str("weather", "off");
        if ((app.Weather.Status() ?? app.Weather.RandomStatus()) is { } status) wm.Label(status);
        wm.Radio("Off", mode == "off", () => app.SetWeather("off"));
        string place = Settings.Str("weather_place");
        wm.Radio(place.Length > 0 ? $"Live: {place}" : "Live, where I am...", mode == "local", () => app.SetWeather("local"));
        wm.Radio("Random", mode == "random", () => { app.Weather.Reroll(); app.SetWeather("random"); });
        var quick = new[] { "rain", "snow", "storm", "petals" };
        foreach (var (val, label) in Forecast.Modes)
            if (quick.Contains(val) || val == mode) { string v = val; wm.Radio(label, mode == val, () => app.SetWeather(v)); }
        wm.Sep();
        wm.Cmd("More weather in the Den...", () => app.Den.Open("weather"));

        if (app.Can.CanBurn && Settings.Bool("show_can"))
            m.Cmd(app.Can.Burning ? "Put out the fire" : "Start a dumpster fire", () => { if (app.Can.Burning) app.Can.PutOut(); else app.Can.StartFire(); });

        if (!app.Snoozed())
        {
            var snz = m.Sub("Snooze");
            foreach (var (mins, label) in new[] { (15, "15 minutes"), (60, "1 hour"), (240, "4 hours") }) { int mm = mins; snz.Cmd(label, () => app.Snooze(mm)); }
        }

        m.Label("More in the Pest Den");
        m.Cmd("Pests and snacks...", () => app.Den.Open("pests"));
        m.Cmd("Music and sounds...", () => app.Den.Open("music"));
        m.Cmd("Settings...", () => app.Den.Open("settings"));
        m.Sep();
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
