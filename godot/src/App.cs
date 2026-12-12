using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>The app: owns every pest, overlay, tool and the main loop.</summary>
public sealed class App
{
    public const string Name = "Desktop Pests";
    public const string Version = "0.2.0-godot";
    public const string Author = "FUZZLAB Interactive";
    public const string Credits = "Code, art and dialogue were created with AI assistance (Claude, by Anthropic).";
    public static readonly Dictionary<string, int> Sizes = new() { ["small"] = 2, ["medium"] = 3, ["large"] = 4 };
    public static App I;
    public static float Dpi = 1;
    public static bool StartupShow = true;      // pests arrive from the can at startup (tests skip it)

    public readonly Node Root;
    public readonly Overlays Ovs;
    public int Scale;
    public List<Area> Monitors = new();
    public Area Primary;
    public Vector2 Cursor;
    Vector2? ptr;
    public Area? FsMon;
    public readonly Dictionary<string, Critter> Critters = new();
    public readonly List<Critter> Flock = new();
    public readonly List<Snack> Snacks = new();
    public TrashCan Can;
    public Decorations Decor;
    public Webs Webs;
    public Ledges Ledges;
    public MusicDock Dock;
    public Streaming Stream;
    public Studio Studio;
    public Forecast Weather;
    public WeatherFx Sky;
    public readonly InputWatcher Watcher = new();
    public readonly ActivityStats Stats = new();
    public readonly TrashIntel Trash = new();
    public Tray Tray;
    public Sprites ItemSprites;
    public JsonObject ItemMeta = new();
    public List<string> Available;
    public readonly Dictionary<string, string> Names = new();
    public Pomodoro Pomo;
    public Reminders Reminders;
    public Schedule Schedule;
    public Updater Updater;
    public Countdowns Countdowns;
    public Todo Todo;
    public SnoozeTag SnoozeTag;
    public PestDen Den;
    public PestMenu Menu;
    public Music Music;
    public Sfx Sfx;
    public bool Quitting, Released, Snoozing, Away, ToldEmpty;
    public double SnoozeUntil;           // wall clock
    int murderId;
    int seenClicks;
    double clickSaid, statsAt, last, lastLayer, fsChecked, slowChecked, monChecked, lookChecked, iconZoneAt = -99;
    double? needsAt;
    public List<Area> IconRects;
    Bubble canBubble;
    public string LoadedStyle;
    readonly List<(double at, Action fn)> timers = new();
    public Splash Splash;
    public readonly uint OwnPid = (uint)System.Environment.ProcessId;

    public App(Node root)
    {
        I = this;
        Root = root;
        Settings.Load();
        Crash.SettingsLoaded();
        if (Overlay.NativeDpi) Win32.MakeThreadPerMonitor();          // "Sharp on every monitor": before any window of ours exists
        Look.Apply(Settings.Str("appearance", "auto"));
        Dpi = Math.Max(1f, DisplayServer.ScreenGetDpi(DisplayServer.GetPrimaryScreen()) / 96f);
        if (Dpi > 4) Dpi = 1;
        Scale = ScaleFor(Settings.Str("size", "medium"));
        Ovs = new Overlays(root);
        ReadMonitors();
        Ovs.Build(OverlayAreas());
        if (Settings.StrList("pests") is var had && had.Contains("frog"))      // the DJ frog (one preview only) became a stray dog
            Settings.SetStrList("pests", had.Select(p => p == "frog" ? "dog" : p).Distinct().ToList());
        if (Settings.Str("style") is not ("pixel" or "painted") || ArtFiles.PixelHidden && Settings.Str("style") == "pixel") Settings.Set("style", "painted");
        LoadedStyle = Settings.Str("style");
        Available = ArtFiles.AvailablePests();
        foreach (var pid in Available) Names[pid] = ArtFiles.Meta(pid)["name"]?.GetValue<string>() ?? ArtFiles.Cap(pid);
        Weather = new Forecast(this);
        LoadItems();
        Todo = new Todo(this);
        Pomo = new Pomodoro(this);
        Reminders = new Reminders(this);
        Schedule = new Schedule(this);
        Updater = new Updater(this);
        Countdowns = new Countdowns(this);
        Sky = new WeatherFx(this);
        Can = new TrashCan(this);
        Decor = new Decorations(this);
        Webs = new Webs(this);
        Ledges = new Ledges(this);
        Dock = new MusicDock(this);
        Stream = new Streaming(this);
        Studio = new Studio(this);
        Can.PlaceDefault(Settings.IsNull("can_x") ? null : Settings.Num("can_x"));
        SnoozeTag = new SnoozeTag(this);
        CatchUpNeeds();
        Den = new PestDen(this);
        Menu = new PestMenu(this);
        Tray = new Tray(this);
        Music = new Music(this);
        Sfx = new Sfx(this);
        last = statsAt = monChecked = lookChecked = Clock.Now;
        if (Settings.Bool("splash")) Splash = new Splash(this, Release, CancelStart);
        else Release();
    }

    // ---- small helpers
    public static int ScaleFor(string size) => Math.Max(1, (int)Math.Round((Sizes.TryGetValue(size, out var s) ? s : 3) * Dpi));
    public Critter AnyCritter() => Critters.Values.FirstOrDefault();
    public void After(double seconds, Action fn) => timers.Add((Clock.Now + seconds, fn));
    public bool Snoozed() => Clock.Wall < SnoozeUntil;
    /// <summary>The computer is locked: music and sounds stay silent until you're back in.</summary>
    public bool Locked;
    double lockCheckAt;
    bool lockPolled;
    double awakeFor;
    static readonly double lockTestFrom = Clock.Now;
    public bool EveryoneHome() => !Critters.Values.Any(c => c.Departing == null);
    public bool CanRunEmpty() => Tray.Ok || Settings.Bool("show_can");
    public string ItemLabel(string item) => ItemMeta[item]?["label"]?.GetValue<string>() ?? item;
    public bool Covered(float x, float y) => FsMon is { } m && m.Contains(x, y);
    public List<Critter> AvailableCritters() => Critters.Values.Where(c => c.ShySince == null && !c.Dragging && c.Departing == null).ToList();
    public Critter NearestToPointer(List<Critter> cands) => cands.OrderBy(c => c.Center().DistanceTo(ptr ?? Vector2.Zero)).First();

    public bool Quiet() => Settings.Bool("calm") || (Stream?.CallQuietAll ?? false) || (Settings.Bool("pomodoro_enabled") && Settings.Bool("pomo_quiet") && Pomo.Focusing());

    // ---- monitors
    void ReadMonitors()
    {
        var mons = Win32.Monitors();
        if (mons.Count > 0)
        {
            Monitors = mons.Select(m => Area.Of(m.work)).OrderBy(a => a.L).ThenBy(a => a.T).ToList();
            var pm = mons.FindIndex(m => m.primary);
            Primary = Area.Of(mons[pm >= 0 ? pm : 0].work);
        }
        else
        {
            var r = DisplayServer.ScreenGetUsableRect(DisplayServer.GetPrimaryScreen());
            if (r.Size.X <= 0) r = new Rect2I(0, 0, 1600, 900);
            Primary = new Area(r.Position.X, r.Position.Y, r.End.X, r.End.Y);
            Monitors = new List<Area> { Primary };
        }
    }

    List<Area> OverlayAreas() => Settings.Str("monitors") == "primary" ? new List<Area> { Primary } : Monitors;

    public bool MultiMonitor() => Settings.Str("monitors") == "all" && Monitors.Count > 1;
    public Area SpawnArea() => MultiMonitor() ? Rng.Pick(Monitors) : Primary;

    /// <summary>The work area of the monitor at (x, y), or the nearest one.</summary>
    public Area AreaAt(float x, float y)
    {
        var list = MultiMonitor() ? Monitors : new List<Area> { Primary };
        foreach (var a in list) if (a.Contains(x, y)) return a;
        return list.OrderBy(a =>
        {
            float dx = Math.Max(Math.Max(a.L - x, x - a.R), 0), dy = Math.Max(Math.Max(a.T - y, y - a.B), 0);
            return dx * dx + dy * dy;
        }).First();
    }

    public void ApplyMonitorMode()
    {
        Ovs.Build(OverlayAreas());
        if (Settings.Str("monitors") != "primary") return;
        var p = Primary;
        foreach (var c in Critters.Values)
            if (c.Area != p && !c.Dragging)
            {
                c.Recall();
                c.Area = p;
                c.X = Rng.U(p.L + 40, Math.Max(p.L + 41, p.R - c.W - 40));
                c.Y = c.GroundY();
                c.Win.Unhide();
                c.Land();
            }
        if (Can.Area != p && Can.Occupant == null && Can.Percher == null)
        {
            Can.X = p.R - Can.Win.W - 160;
            Can.Y = p.B - Can.Win.H;
            Can.Ground();
        }
    }

    // ---- start-up
    void Release()
    {
        Released = true;
        Splash = null;
        if (Crash.LastUnclean != null)          // say so once, kindly, where it can be found
            After(12, () => Announce("crashed", new[] { "oof. i think we crashed last time. a report is in Settings > Help, if you want to send it", "last time ended badly. there's a crash report in Settings > Help" }, 14));
        if (Settings.Bool("setup_done")) SpawnInitial(true);
        else new SetupWindow(this, () => { SpawnInitial(true); Tour(); });
    }

    void CancelStart()
    {
        Quitting = true;
        Tray.Remove();
        Root.GetTree().Quit();
    }

    /// <summary>The first-run tour: a few things worth knowing, said by the pests a little apart once they've
    /// arrived. Each bubble goes when clicked (which is one of the things it teaches).</summary>
    void Tour()
    {
        var steps = new (double at, string line)[]
        {
            (7, "hi! right-click any of us for the menu. the Pest Den has everything else"),
            (21, "you can pick us up and drop us. gently please"),
            (35, "snacks live in the Den (or the snack bag). drag one out and watch us run"),
            (49, "click a speech bubble and it goes away. like this one. bye!"),
        };
        for (int i = 0; i < steps.Length; i++)
        {
            var (at, line) = steps[i];
            string k = "tour" + i;
            After(at, () => Announce(k, new[] { line }, 13));
        }
        Main.Event("tour started");
    }

    public void SpawnInitial(bool intro)
    {
        After(0.8, ApplyLayer);
        var saved = Settings.StrList("pests");
        var wanted = saved.Where(Available.Contains).ToList();
        if (wanted.Count == 0 && saved.Count > 0) wanted = Available.Take(1).ToList();     // saved names that no longer exist
        if (wanted.Count == 0 && !CanRunEmpty()) wanted = Available.Take(1).ToList();     // there'd be no way back
        foreach (var pid in wanted) AddCritter(pid, greet: !(intro && StartupShow));
        if (intro && StartupShow) Intro(wanted.Where(Critters.ContainsKey).Select(p => Critters[p]).ToList());
        if (wanted.Count == 0) After(1.5, AllGoneNotice);
        if (Settings.Bool("real_trash")) Trash.Refresh(true);
        Reminders.Reschedule();
        ApplyMonitorMode();
    }

    /// <summary>The startup show: the can rattles and the ground pests hop out of it one by one; birds fly in from
    /// the top corners. (Without the can on show, ground pests walk in from the sides.)</summary>
    void Intro(List<Critter> list)
    {
        bool useCan = Settings.Bool("show_can") && Can.Visible;
        double t = 0.35;
        foreach (var c in list)
        {
            c.Hidden = true;
            c.Win.Hide();
            c.Go("intro", 999);
            var cc = c;
            After(t, () => IntroOne(cc, useCan));
            t += 0.75;
        }
    }

    void IntroOne(Critter c, bool useCan)
    {
        if (!Critters.ContainsValue(c) || c.Departing != null || Snoozed()) return;
        var a = c.Area;
        if (c.IsBird)
        {
            bool left = Rng.Chance(0.5);
            c.X = left ? a.L - c.W : a.R;
            c.Y = a.T + a.H * Rng.U(0.05, 0.25);
            c.Hidden = false;
            c.Win.Unhide();
            c.FlyTo(Rng.U(a.L + 60, a.R - c.W - 60), c.GroundY());
        }
        else if (useCan && Can.Free())
        {
            c.Area = Can.Area;
            c.EnterCan("hide");
            c.Dur = 0.5;                   // pops straight back out, with a rattle
        }
        else
        {
            bool left = Rng.Chance(0.5);
            c.Hidden = false;
            c.X = left ? a.L - c.W / 2f : a.R - c.W / 2f;
            c.Y = c.GroundY();
            c.Win.Unhide();
            c.WalkTo(left ? a.L + Rng.U(60, 300) : a.R - c.W - Rng.U(60, 300));
        }
        After(1.4, () => { if (Critters.ContainsValue(c)) c.Say(c.Line("hello", "hi"), 2.5); });
    }

    public void AddCritter(string pid, bool greet = true)
    {
        if (Critters.ContainsKey(pid)) return;
        var c = new Critter(this, pid);
        Critters[pid] = c;
        lastLayer = 0;
        if (greet) c.Say(c.Line("hello", "hi"), 3);
    }

    public void RemoveCritter(string pid)
    {
        if (Critters.Remove(pid, out var c)) c.Destroy();
    }

    // ---- snooze: everyone disappears for a while (reminders pause too)
    public void Snooze(double minutes = 60)
    {
        DisperseMurder(true);
        SnoozeUntil = Clock.Wall + minutes * 60;
        Snoozing = true;
        string until = DateTimeOffset.FromUnixTimeMilliseconds((long)(SnoozeUntil * 1000)).ToLocalTime().ToString("h:mm tt");
        Tray.SetTip($"{Name} -- snoozing until {until}. Click to wake them.");
        Tray.Balloon(Name, $"The pests are snoozing until {until}. To wake them early, click here, the little zzz tag on your desktop, or the Desktop Pests tray icon.", "wake");
        SnoozeTag.Show(true);
        ApplyTopmost();
        Den.Refresh();
        foreach (var c in Critters.Values) { c.Recall(); c.Land(); c.Win.Hide(); c.Bubble.Hush(); }
        Can.Win.Hide();
        Sky.Clear();
    }

    public void Unsnooze()
    {
        SnoozeUntil = 0;
        Snoozing = false;
        SnoozeTag.Show(false);
        ApplyTopmost();
        Tray.SetTip(null);
        Den.Refresh();
        foreach (var c in Critters.Values) if (!c.Hidden) c.Win.Unhide();
        Reminders.Reschedule();
        AnyCritter()?.Say(Rng.Pick(new[] { "we're back!", "did you miss us?", "*yawn* ok we're up" }), 2.5, reply: true);
    }

    /// <summary>Started again, or the tray icon / a notification was clicked: end a snooze, bring everyone back
    /// if they'd all gone home, and open the Pest Den.</summary>
    public void WakeFromOutside()
    {
        if (Snoozed() || Snoozing) Unsnooze();
        else if (EveryoneHome()) BringAllBack();
        Den.Open("pests");
    }

    public void SendAllHome()
    {
        var outNow = Critters.Where(kv => kv.Value.Departing == null).Select(kv => kv.Key).ToList();
        if (outNow.Count == 0) return;
        Settings.SetStrList("lineup", Available.Where(outNow.Contains));
        foreach (var pid in outNow) TogglePest(pid, false);
        Den.Refresh();
    }

    public void BringAllBack()
    {
        var lineup = Settings.StrList("lineup");
        if (lineup.Count == 0) lineup = new List<string> { "jimothy" };
        var list = lineup.Where(Available.Contains).ToList();
        if (list.Count == 0) list = Available.Take(1).ToList();
        foreach (var pid in list)
            if (!Critters.TryGetValue(pid, out var c) || c.Departing != null) TogglePest(pid, true);
        ToldEmpty = false;
        Den.Refresh();
    }

    /// <summary>Every pest there is, out on the desktop at once.</summary>
    public void BringEveryoneOut()
    {
        foreach (var pid in Available)
            if (!Critters.TryGetValue(pid, out var c) || c.Departing != null) TogglePest(pid, true);
        ToldEmpty = false;
        Den.Refresh();
    }

    public bool EveryoneOut() => Available.All(pid => Critters.TryGetValue(pid, out var c) && c.Departing == null);

    public void TogglePest(string pid, bool on)
    {
        if (on)
        {
            if (Critters.TryGetValue(pid, out var c) && c.Departing != null) c.CancelDepart();
            else AddCritter(pid);
        }
        else
        {
            var stayingNow = Critters.Where(kv => kv.Value.Departing == null).Select(kv => kv.Key).ToList();
            if (stayingNow.Count == 1 && stayingNow[0] == pid && !CanRunEmpty())
            {
                Critters[pid].Say("I'm the last one (and there's no tray icon). use Quit to close.", 3, force: true);
                return;
            }
            if (Critters.TryGetValue(pid, out var c) && c.Departing == null)
            {
                if (Flock.Any(f => f.Id == pid)) DisperseMurder();
                string p = pid;
                c.Depart(() => RemoveCritter(p));
                c.Say(c.Line("bye", "bye!"), 2.0, reply: true);
            }
        }
        var staying = Critters.Where(kv => kv.Value.Departing == null).Select(kv => kv.Key).ToHashSet();
        Settings.SetStrList("pests", Available.Where(staying.Contains));
        Settings.Save();
        if (staying.Count == 0) After(2.5, AllGoneNotice);
    }

    /// <summary>A new pest folder appeared (made from a picture): list it, bring it out, show it in the Den.</summary>
    public void PestAdded(string pid)
    {
        Available = ArtFiles.AvailablePests();
        Names[pid] = ArtFiles.Meta(pid)["name"]?.GetValue<string>() ?? pid;
        TogglePest(pid, true);
        Den.Rebuild("pests");
        if (Critters.TryGetValue(pid, out var c))
            After(1.2, () => c.Say(c.HasLines("hello") ? c.Line("hello") : "hi!", 3, force: true));
    }

    public void PestRemoved(string pid)
    {
        if (Critters.Remove(pid, out var c)) c.Destroy();
        Settings.Obj("pest_state").Remove(pid);
        Settings.SetStrList("pests", Settings.StrList("pests").Where(p => p != pid));
        Available.Remove(pid);
        Names.Remove(pid);
        Settings.Save();
        Den.Rebuild("pests");
    }

    void AllGoneNotice()
    {
        if (ToldEmpty || Quitting || Critters.Values.Any(c => c.Departing == null)) return;
        ToldEmpty = true;
        const string msg = "All the pests have gone home, but Desktop Pests is still running. Click here (or the tray icon) to bring them back.";
        if (!Tray.Balloon(Name, msg, "back") && Settings.Bool("show_can")) CanSay("everyone went home. right-click me to call them back.");
    }

    /// <summary>The trash can itself says something (when no pest is around and there's no tray icon).</summary>
    public void CanSay(string text, double seconds = 8)
    {
        if (!Settings.Bool("show_can")) return;
        canBubble ??= new Bubble();
        canBubble.Say(text, seconds);
    }

    public bool Announce(string key, string[] lines, double seconds = 25, Func<string, string> fmt = null)
    {
        fmt ??= s => s;
        var cands = AvailableCritters().Where(c => c.State != "announce").ToList();
        if (cands.Count == 0)
        {
            // nobody out at all (every pest sent home): the reminder comes from the tray icon instead
            if (EveryoneHome() && !Snoozed()) return Tray.Balloon(Name, fmt(Rng.Pick(lines)));
            return false;
        }
        var c = NearestToPointer(cands);
        string text = fmt(c.HasLines(key) ? c.Line(key) : Rng.Pick(lines));
        c.Announce(text, seconds);
        if (key == "water")             // clicking the reminder ("I drank it") earns a bottle of water
        {
            var done = c.Bubble.OnDismiss;
            c.Bubble.OnDismiss = () => { EarnSnack("water", "water"); Stats.Count("water"); done?.Invoke(); };
        }
        return true;
    }

    public void Cheer(string text)
    {
        var cands = AvailableCritters();
        if (cands.Count > 0) NearestToPointer(cands).Cheer(text);
    }

    // ---- needs and snacks
    public void LoadItems()
    {
        ItemSprites = new Sprites("_items", Scale, Settings.Str("style", "painted"));
        ItemMeta = ItemSprites.Meta["items"] as JsonObject ?? new JsonObject();
    }

    public PestState PestState(string pid)
    {
        var all = Settings.Obj("pest_state");
        if (all[pid] is not JsonObject st) { st = new JsonObject(); all[pid] = st; }
        if (st["hunger"] == null) st["hunger"] = 0.25;
        if (st["thirst"] == null) st["thirst"] = 0.2;
        if (st["energy"] == null) st["energy"] = 0.85;
        if (st["fond"] == null) st["fond"] = 0.2;
        if (st["nick"] == null) st["nick"] = "";
        if (!(st["pers"] is JsonValue pv && pv.TryGetValue(out string ps) && Needs.IsPersonality(ps)))
            st["pers"] = Needs.DefaultPersonality.TryGetValue(pid, out var dp) ? dp : "easygoing";
        return new PestState(st);
    }

    public JsonObject Inventory()
    {
        if (Settings.S["inventory"] is not JsonObject inv)
        {
            inv = new JsonObject();
            foreach (var kv in Needs.StarterSnacks) if (ItemMeta.ContainsKey(kv.Key)) inv[kv.Key] = kv.Value;
            Settings.S["inventory"] = inv;
        }
        foreach (var kv in Needs.NewSnacks)            // snacks added since this stash began: a couple to try, once
            if (ItemMeta.ContainsKey(kv.Key) && inv[kv.Key] == null) inv[kv.Key] = kv.Value;
        return inv;
    }
    public int InvCount(string item) => Inventory()[item] is JsonValue v && v.TryGetValue(out int n) ? n : (Inventory()[item] is JsonValue v2 && v2.TryGetValue(out double d) ? (int)d : 0);

    /// <summary>A reward: adds snacks to the Den (capped). Returns the item, or null if full.</summary>
    public string EarnSnack(string item = null, string reason = "", int n = 1)
    {
        var inv = Inventory();
        string got = null;
        var keys = ItemMeta.Select(kv => kv.Key).ToList();
        for (int i = 0; i < n; i++)
        {
            int total = keys.Sum(InvCount);
            if (total >= Needs.SnackCap * keys.Count / 4) break;
            string it = item;
            if (it == null)
            {
                var w = keys.Select(k => k is "pizza" or "cookie" or "fries" or "bread" ? 3.0 : 2.0).ToList();
                double r = Rng.R.NextDouble() * w.Sum();
                it = keys[^1];
                for (int j = 0; j < keys.Count; j++) { r -= w[j]; if (r <= 0) { it = keys[j]; break; } }
            }
            if (InvCount(it) >= Needs.SnackCap) continue;
            inv[it] = InvCount(it) + 1;
            got = it;
        }
        if (got != null) { Settings.Save(); Den.Refresh(); Sfx.Play("earn"); }
        return got;
    }

    public Snack DropSnack(string item, float x, float y, bool gift = false)
    {
        if (!gift) Stats.Count("snacks");
        if (!gift)                                   // a viewer's gift doesn't come out of your stash
        {
            if (InvCount(item) <= 0) return null;
            Inventory()[item] = InvCount(item) - 1;
        }
        Settings.Save();
        var sn = new Snack(this, item, x, y);
        Snacks.Add(sn);
        Sfx.Play("plop", x);
        lastLayer = 0;
        After(0.9, () => CallToSnack(sn));
        return sn;
    }

    /// <summary>Whoever wants it most (favourite first, then hungriest, then nearest) comes running.</summary>
    void CallToSnack(Snack sn)
    {
        if (sn.Gone || sn.Claimed != null) return;
        Critter best = null;
        double score = -1e9;
        foreach (var c in Critters.Values)
        {
            if (c.Departing != null || c.Hidden || c.Dragging || c.Area != sn.Area) continue;
            if (c.State is "announce" or "dead" or "dangle" or "fall" or "fly" or "eat" or "offscreen" || !c.Wants(sn.Item)) continue;
            var st = c.St;
            double sc = (c.IsFavourite(sn.Item) ? 3 : 0) + st.Hunger * 2 + st.Thirst - Math.Abs(sn.Cx - c.X) / 2000;
            if (sc > score) { best = c; score = sc; }
        }
        if (best != null)
        {
            if (best.State == "sleep") best.Say("*sniff* ...!", 1.2);
            best.Recall();
            best.GoEat(sn, shout: true);
        }
        else if (!sn.Gone) After(8, () => CallToSnack(sn));
    }

    /// <summary>Clicks: nearby pests glance over; a flurry of clicks gets a comment. Coming back after a while
    /// away gets a hello.</summary>
    void InputReactions(double now, float px, float py)
    {
        if (!Settings.Bool("react_input")) return;
        var w = Watcher;
        double idle = w.Idle(now);
        if (idle > 600) Away = true;
        else if (Away && idle < 1)
        {
            Away = false;
            var cands = AvailableCritters();
            if (cands.Count > 0 && !Quiet())
            {
                var c = NearestToPointer(cands);
                c.Cheer(c.HasLines("welcome") ? c.Line("welcome") : Rng.Pick(Critter.WelcomeLines));
            }
        }
        if (w.Clicks != seenClicks)
        {
            seenClicks = w.Clicks;
            foreach (var c in Critters.Values)
                if (!c.Hidden && c.Departing == null && Math.Abs(c.X + c.W / 2f - px) < 420 && Math.Abs(c.Y - py) < 500) c.GlanceAt(px);
            if (w.ClickBurst(now) && now - clickSaid > 90 && Settings.Bool("chatty") && !Quiet())
            {
                var cands = AvailableCritters().Where(c => c.State is "idle" or "look" or "walk" or "typing").ToList();
                if (cands.Count > 0)
                {
                    clickSaid = now;
                    var c = NearestToPointer(cands);
                    c.Say(c.HasLines("clicks") ? c.Line("clicks") : Rng.Pick(Critter.ClickLines), 2.5);
                }
            }
        }
    }

    public string PestMood(string pid, Critter c = null)
    {
        var st = PestState(pid);
        if (c == null || c.Departing != null) return "at home";
        if (c.State == "eat") return "eating";
        if (c.State == "sleep") return "asleep";
        if (!Settings.Bool("needs")) return st.Fond > 0.5 ? "happy" : "content";
        if (st.Hunger > 0.85) return "starving!";
        if (st.Hunger > 0.6) return "hungry";
        if (st.Thirst > 0.6) return "thirsty";
        if (st.Energy < 0.2) return "exhausted";
        if (st.Energy < 0.35) return "sleepy";
        return st.Fond > 0.5 ? "happy" : "content";
    }

    void NeedsTick(double wall)
    {
        var lastAt = needsAt;
        needsAt = wall;
        if (lastAt == null) return;
        double dt = Math.Clamp(wall - lastAt.Value, 0, 60);
        if (dt <= 0) return;
        if (Settings.Bool("needs"))
        {
            var wx = Weather.Now();
            foreach (var (pid, c) in Critters)
            {
                if (c.Departing != null) continue;
                Decay(pid, dt, c.State == "sleep" || (c.State == "in_can" && Can.Mode == "hide"), wx != null && wx.Wet && !c.Hidden, wx != null && wx.Hot);
            }
            foreach (var pid in Available)            // pests at home rest up and get fed (slowly)
                if (!Critters.ContainsKey(pid))
                {
                    var st = PestState(pid);
                    st.Energy = Math.Min(1, st.Energy + Needs.RestRate * dt * 0.5);
                    st.Hunger = Math.Max(0.15, st.Hunger - Needs.HungerRate * dt);
                    st.Thirst = Math.Max(0.15, st.Thirst - Needs.ThirstRate * dt);
                }
        }
        if (wall - Settings.Num("needs_saved_at") > 120) { Settings.Set("needs_saved_at", wall); Settings.Save(); }
    }

    void Decay(string pid, double dt, bool asleep, bool wet, bool hot)
    {
        var st = PestState(pid);
        Needs.PersMult.TryGetValue(st.Pers, out var m);
        double M(string k) => m != null && m.TryGetValue(k, out var v) ? v : 1.0;
        st.Hunger = Math.Min(1, st.Hunger + Needs.HungerRate * dt * M("hunger") * (asleep ? 0.5 : 1));
        double thirst = Needs.ThirstRate * dt * (hot ? 1.6 : 1) * (asleep ? 0.5 : 1);
        st.Thirst = Math.Clamp(st.Thirst + thirst - (wet ? Needs.ThirstRate * 6 * dt : 0), 0, 1);
        if (asleep) st.Energy = Math.Min(1, st.Energy + Needs.RestRate * dt);
        else st.Energy = Math.Max(0, st.Energy - Needs.TireRate * dt * M("energy"));
        st.Fond = Math.Max(0.1, st.Fond - dt / (14 * 86400));     // fades only very slowly
    }

    /// <summary>Time away: needs move on a little, but never into the red (a cozy app, not a guilt trip).</summary>
    void CatchUpNeeds()
    {
        double saved = Settings.Num("needs_saved_at");
        if (saved <= 0 || !Settings.Bool("needs")) return;
        double away = Math.Min(Math.Max(0, Clock.Wall - saved), 8 * 3600);
        foreach (var pid in ArtFiles.AvailablePests())
        {
            var st = PestState(pid);
            st.Hunger = Math.Min(Math.Max(st.Hunger, 0) + Needs.HungerRate * away * 0.5, Math.Max(st.Hunger, 0.65));
            st.Thirst = Math.Min(st.Thirst + Needs.ThirstRate * away * 0.5, Math.Max(st.Thirst, 0.6));
            st.Energy = Math.Min(1, st.Energy + Needs.RestRate * away);
        }
    }

    /// <summary>The Den changed some settings: apply whatever needs applying.</summary>
    public void SettingsChanged()
    {
        Settings.Save();
        ApplyTopmost();
        iconZoneAt = -99;
        ApplyLayer();
        if (Settings.Bool("real_trash")) Trash.Refresh(true);
        Reminders.Reschedule();
        if (!Settings.Bool("pomodoro_enabled")) Pomo.Stop();
        if (Settings.Str("style") != LoadedStyle) SetStyle(Settings.Str("style"));
        ApplyMonitorMode();
        Music.Apply();
    }

    // ---- Commit Murder: a flock of crows floods the screen, lands, wanders, and drifts away
    public void CommitMurder(Critter crow)
    {
        if (!Critters.ContainsValue(crow)) return;
        if (Flock.Count > 0) DisperseMurder(true);
        crow.Recall();
        crow.Anim.Play("alert");
        crow.Go("idle", 2.0);
        crow.Say(crow.Line("murder", "CAW CAW CAW!!"), 2.5, reply: true);
        Sfx.Play("caw", crow.Center().X);
        var a = crow.Area;
        int n = Math.Clamp((int)(a.W / (crow.W * 0.9f)), 10, 26);
        int mid = ++murderId;
        double t = 0;
        for (int i = 0; i < n; i++) { t += Rng.U(0.07, 0.15); After(t, () => SpawnFlockCrow(crow, mid)); }
    }

    void SpawnFlockCrow(Critter crow, int mid)
    {
        if (!Critters.ContainsValue(crow) || Snoozed() || mid != murderId) return;
        var c = new Critter(this, crow.Id, crow.S, temp: true);
        var a = c.Area = crow.Area;
        var side = Rng.Pick(new[] { 'l', 'r', 't', 't' });
        if (side == 'l') { c.X = a.L - c.W - Rng.U(0, 160); c.Y = Rng.U(a.T, a.T + a.H * 0.6); }
        else if (side == 'r') { c.X = a.R + Rng.U(0, 160); c.Y = Rng.U(a.T, a.T + a.H * 0.6); }
        else { c.X = Rng.U(a.L, a.R - c.W); c.Y = a.T - c.H - Rng.U(0, 120); }
        float sx = Rng.U(a.L, a.R - c.W), sy = Rng.U(a.T + 40, Math.Max(a.T + 41, a.B - c.H * 2.5f));
        float landX = Rng.U(a.L, a.R - c.W);
        c.FlyTo(sx, sy, () => c.FlyTo(landX, c.GroundY()), fast: true);
        c.LeaveAt = Clock.Now + Rng.U(15, 80);
        c.SpookCooldown = Clock.Now + 3;
        if (Rng.Chance(0.3)) { c.Say(Rng.Pick(new[] { "CAW!", "caw caw", "CAW CAW", "*flap flap*" }), 1.5); Sfx.Play("caw", c.X); }
        Flock.Add(c);
        lastLayer = 0;
    }

    public void DisperseMurder(bool instant = false)
    {
        murderId++;             // crows still on their way in stay away
        foreach (var c in Flock.ToList())
        {
            if (instant) { Flock.Remove(c); c.Destroy(); }
            else if (c.State == "fly") c.LeaveAt = Clock.Now;     // leaves as soon as it lands
            else if (c.State != "offscreen") { c.Recall(); c.LeaveAt = null; if (c.IsBird) c.FlyAway(); else c.Hide(); }
        }
    }

    public void FireAlarm()
    {
        foreach (var c in Critters.Values.Concat(Flock).ToList()) c.FleeFire();
    }

    public void SetContainer(string kind)
    {
        Settings.Set("container", kind);
        Can.SetKind(kind);
        Settings.Save();
    }

    public void WeatherChanged(WeatherNow wx)
    {
        var list = AvailableCritters();
        if (list.Count == 0) return;
        var c = Rng.Pick(list);
        if (!c.Hidden && c.State is not ("announce" or "dead" or "cower")) c.Say(c.WeatherLine(), 3);
    }

    // ---- toggles (from the menu and the Den)
    public void SetWeather(string val)
    {
        if (val == "local" && Settings.IsNull("weather_lat")) { PlaceWindow.Open(this); return; }   // stays as it was until a place is chosen
        Settings.Set("weather", val);
        Settings.Save();
        Weather.RefreshNow();
        Sky.Rebuild();
    }

    public void ToggleCan(bool on)
    {
        Settings.Set("show_can", on);
        if (!on)
        {
            Can.PutOut(true);
            foreach (var c in Critters.Values)
            {
                if (c.State is "perch" or "perch_loot") c.LeavePerch();
                else if (c.State == "in_can") c.Emerge();
            }
        }
        Settings.Save();
    }

    public void ToggleChat(bool on)
    {
        Settings.Set("chatty", on);
        if (!on) foreach (var c in Critters.Values) c.Bubble.Hush();
        Settings.Save();
    }

    public void SetTopmost(bool on)
    {
        Settings.Set("topmost", on);
        Settings.Save();
        ApplyTopmost();
    }

    bool appliedTop;
    public void ApplyTopmost()
    {
        bool on = Settings.Bool("topmost") || Snoozed();
        if (on == appliedTop && lastLayer > 0) return;
        appliedTop = on;
        foreach (var o in Ovs.List) o.SetTopmost(on);
        Sky.Restack();
        ApplyLayer();
    }

    public void SetSize(string name)
    {
        Settings.Set("size", name);
        Settings.Save();
        Scale = ScaleFor(name);
        Rescale();
    }

    public void SetStyle(string name)
    {
        Settings.Set("style", name);
        LoadedStyle = name;
        Settings.Save();
        Rescale();
        Sky.Rebuild();
        Restyle();
    }

    void Rescale()
    {
        DisperseMurder(true);
        Can.Rescale();
        Decor.Rescale();
        foreach (var c in Critters.Values) c.Rescale();
        LoadItems();
        foreach (var sn in Snacks) sn.Rescale();
        Pomo.Badge.Restyle();
        Countdowns.Restyle();
    }

    public void SetAppearance(string mode)
    {
        Settings.Set("appearance", mode);
        Settings.Save();
        Look.Apply(mode);
        Restyle();
    }

    /// <summary>Light/dark or the art style changed: repaint the bubbles, badges and any open windows.</summary>
    public void Restyle()
    {
        foreach (var c in Critters.Values) c.Bubble.Restyle();
        canBubble?.Restyle();
        Pomo.Badge.Restyle();
        Countdowns.Restyle();
        Look.Restyle();
    }

    public void SetFeature(string key, bool on)
    {
        Settings.Set(key, on);
        SettingsChanged();
    }

    public void SetMonitors(string mode)
    {
        Settings.Set("monitors", mode);
        SettingsChanged();
    }

    // ---- layering
    public void ApplyLayer() => lastLayer = 0;

    /// <summary>Behind-windows mode: every so often, tuck the overlays back down just above the desktop (in case
    /// anything raised one). Also notes where the desktop icons are, for the weather to leave them clear.</summary>
    void LayerUpkeep(double now)
    {
        if (now - lastLayer < 1.5) return;
        lastLayer = now;
        if (now - iconZoneAt > 15)
        {
            iconZoneAt = now;
            bool want = Settings.Bool("clear_of_icons") && Settings.Str("weather") != "off" && Settings.Bool("weather_sky");
            IconRects = want ? DesktopIcons.Rects() : null;
        }
        if (Settings.Bool("topmost") || Snoozed())      // (the snooze tag stays easy to find, even over your windows)
        {
            Sky.Lift();                                  // the weather first, so the pests stand in front
            foreach (var o in Ovs.List) if (Win32.IsWindows) Win32.SetWindowPos(o.Hwnd, Win32.HWND_TOPMOST, 0, 0, 0, 0, Win32.SWP_QUIET);
            return;
        }
        var wins = new List<IntPtr>();
        wins.AddRange(Ovs.List.Select(o => o.Hwnd));
        wins.AddRange(Sky.BackWindows());
        Win32.StackOnDesktop(wins);
    }

    public void OpenMenu(Vector2 at, Critter c) => Menu.Open(at, c);
    public void OpenTrayMenu() => Menu.Open(Cursor, null, fromTray: true);

    public void Order(Critter c, Action fn) { c.Recall(); fn(); }

    // ---- quitting
    /// <summary>Everyone heads off screen, then the app closes. Quitting a second time closes immediately.</summary>
    public void Quit()
    {
        Guard("quit: snacks", () =>
        {
            var inv = Inventory();
            foreach (var sn in Snacks.ToList())        // anything still lying around goes back in the stash
            {
                if (sn.Bites == 0) inv[sn.Item] = InvCount(sn.Item) + 1;
                sn.Remove();
            }
        });
        Settings.Set("needs_saved_at", Clock.Wall);
        Settings.Save();
        var tree = Root.GetTree();
        if (Quitting || Snoozed()) { Shutdown(); return; }
        Quitting = true;
        After(6, Shutdown);            // first, so nothing below can leave the app half-quit
        Guard("quit: weather", Sky.Clear);
        Guard("quit: tray", Tray.Remove);
        Guard("quit: badge", () => Pomo.Badge.Show(false));
        Guard("quit: music", Music.Stop);
        Guard("quit: sounds", Sfx.Stop);
        Guard("quit: chat", Stream.Stop);
        Guard("quit: studio", () => Studio.SetEnabled(false));
        Guard("quit: crows", () => DisperseMurder());
        var leaving = Critters.Values.Where(c => !(c.Hidden && c.State == "offscreen") && c.ShySince == null).ToList();
        int left = leaving.Count;
        foreach (var c in leaving)
            Guard("quit: " + c.Id, () =>
            {
                c.Departing = null;
                c.Depart(() => { if (--left <= 0) After(0.3, Shutdown); }, fast: true);
                c.Say(c.Line("bye", "bye!"), 2.5, force: true);
            });
        if (leaving.Count == 0) After(0.2, Shutdown);
    }

    bool shut;
    public void Shutdown()
    {
        if (shut) return;
        shut = true;
        Crash.Stop();
        Guard("shutdown: tray", Tray.Remove);
        Guard("shutdown: settings", Settings.Save);
        Guard("shutdown: update", () => Updater.InstallOnExit(Updater.restartWanted));
        Root.GetTree().Quit();
    }

    // ---- the main loop
    /// <summary>Run one part of the frame; if it fails, log it and carry on with the rest (so a bug in, say, the
    /// weather can't also stop the music, the pests and every setting from applying).</summary>
    static void Guard(string what, Action a)
    {
        Crash.Phase = what;                     // for the watchdog: which part a freeze happened in
        try { a(); }
        catch (Exception e) { Log.Error(what + ": " + e); }
    }

    public void Tick(double frameDt)
    {
        double now = Clock.Now;
        double gap = now - last, dt = Math.Min(0.1, gap);
        Crash.Beat((float)Engine.GetFramesPerSecond());
        Crash.Phase = "frame";
        last = now;
        // While the computer is locked or asleep (lid closed, or opened but not signed back in), stay quiet. Windows
        // tells us when it locks, unlocks, sleeps and wakes; until it has said anything, check (at start-up, say).
        if (Win32.SessionLockNote == null && (now >= lockCheckAt || gap > 1))
        {
            lockCheckAt = now + 0.25;
            lockPolled = Win32.SessionLocked();
        }
        if (Main.Args.TryGetValue("lock-test", out var lt))          // tests: "from,to" seconds, as if Windows said locked / unlocked
        {
            var ab = lt.Split(',');
            double t = Clock.Now - lockTestFrom;
            Win32.SessionLockNote = t >= double.Parse(ab[0], System.Globalization.CultureInfo.InvariantCulture) && t < double.Parse(ab[1], System.Globalization.CultureInfo.InvariantCulture);
        }
        if (Win32.Asleep)                   // in case the "woke up" message never came: running steadily means awake
        {
            awakeFor = gap < 0.5 ? awakeFor + gap : 0;
            if (awakeFor > 5) { Win32.Asleep = false; awakeFor = 0; }
        }
        {
            bool l = Win32.Asleep || (Win32.SessionLockNote ?? lockPolled);
            if (l != Locked)
            {
                Locked = l; Main.Event(l ? "locked: quiet" : "unlocked");
                if (l) { Guard("music", () => Music?.Hush()); Guard("sfx", () => Sfx?.Hush()); }
            }
        }
        for (int i = 0; i < timers.Count; i++)
            if (timers[i].at <= now)
            {
                var fn = timers[i].fn;
                timers.RemoveAt(i--);
                try { fn(); } catch (Exception e) { Log.Error("timer: " + e); }
            }
        Cursor = Win32.Cursor();
        Tray.Drain();
        Ovs.Update(Cursor, Menu.IsOpen);
        if (!Released) { Splash?.Tick(); return; }       // the splash is up: nothing else moves yet
        if (Settings.Str("appearance") == "auto" && now - lookChecked > 5)
        {
            lookChecked = now;
            if (Look.Apply("auto")) Restyle();          // Windows switched between light and dark
        }
        if (now - fsChecked > 0.5)
        {
            fsChecked = now;
            FsMon = Settings.Bool("hide_fullscreen") && Win32.FullscreenMonitor(OwnPid) is { } r ? Area.Of(r) : null;
        }
        float px = Cursor.X, py = Cursor.Y;
        float speed = ptr == null ? 0 : Cursor.DistanceTo(ptr.Value) / (float)Math.Max(dt, 1e-3);
        ptr = Cursor;
        Watcher.Poll(now, Cursor);
        if (Snoozed())
        {
            Snoozing = true;
            if (now - slowChecked > 0.25) { slowChecked = now; Guard("pomodoro", () => Pomo.Tick(Clock.Wall)); Guard("countdowns", Countdowns.Tick); Guard("snooze", SnoozeTag.Update); Guard("weather sync", Sky.Sync); }
            Guard("layers", () => LayerUpkeep(now));
            Guard("music", () => Music.Tick(dt));
            Guard("sounds", Sfx.Tick);
            Guard("music dock", Dock.Update);
            Guard("streaming", () => Stream.Tick(now));
            Guard("sound studio", Studio.Tick);
            return;
        }
        if (Snoozing) Unsnooze();
        foreach (var c in Flock.Where(c => c.Expired).ToList()) { Flock.Remove(c); c.Destroy(); }
        foreach (var c in Critters.Values.Concat(Flock).ToList())
        {
            var ctr = c.Center();
            if (c.Dragging || !Covered(ctr.X, ctr.Y))
            {
                if (c.ShySince != null)          // the fullscreen app is gone: come back
                {
                    double away = now - c.ShySince.Value;
                    c.ShySince = null;
                    if (!c.Hidden)
                    {
                        c.Win.Unhide();
                        if (away > 5) c.Say(c.Line("back"), 2.5);
                    }
                }
                Guard("pest " + c.Id, () =>
                {
                    c.WatchPointer(px, py, speed);
                    c.Update(dt);
                    var (bx, btop, barea) = c.BubbleAnchor();
                    c.Bubble.Follow(bx, btop, barea);
                });
            }
            else if (c.ShySince == null)        // duck out and freeze until it's gone
            {
                c.ShySince = now;
                c.Win.Hide();
                c.Bubble.Hush();
            }
        }
        Guard("input", () => InputReactions(now, px, py));
        Guard("can", () => Can.Update(dt));
        Guard("decor", () => Decor.Update(dt));
        Guard("webs", () => Webs.Update(dt));
        Guard("ledges", Ledges.Update);
        Guard("music dock", Dock.Update);
        Guard("streaming", () => Stream.Tick(now));
        Guard("sound studio", Studio.Tick);
        Guard("snacks", () => { foreach (var sn in Snacks.ToList()) sn.Update(dt); });
        Guard("layers", () => LayerUpkeep(now));
        if (canBubble != null && canBubble.Until > 0) canBubble.Follow(Can.Cx, Can.Y + 4 * Can.S.Scale, Can.Area);
        Guard("weather", () => Sky.Step(dt));
        Guard("den", Den.FrameTick);
        Guard("music", () => Music.Tick(dt));
        Guard("sounds", Sfx.Tick);
        if (now - slowChecked > 0.25)
        {
            slowChecked = now;
            double wall = Clock.Wall;
            Guard("pomodoro", () => Pomo.Tick(wall));
            Guard("countdowns", Countdowns.Tick);
            Guard("reminders", () => Reminders.Tick(wall));
            Guard("schedule", Schedule.Tick);
            Guard("updates", Updater.Tick);
            Guard("urgent", Todo.TickUrgent);
            Guard("forecast", Weather.Tick);
            Guard("needs", () => NeedsTick(wall));
            if (Stats.Tick(now, now - statsAt, Watcher) && Critters.Values.Any(c => c.Departing == null)) EarnSnack(reason: "active");
            statsAt = now;
            Guard("weather sync", Sky.Sync);
            Guard("den", Den.Tick);
        }
        if (now - monChecked > 1.5)       // monitors plugged in / unplugged / switched (Win+P) / taskbar moved
        {
            monChecked = now;
            var oldM = Monitors; var oldP = Primary;
            ReadMonitors();
            if (!oldM.SequenceEqual(Monitors) || oldP != Primary)
            {
                Ovs.Build(OverlayAreas());
                foreach (var c in Critters.Values.Concat(Flock))          // everyone on a screen that changed or went away
                    if (!Monitors.Contains(c.Area) && !c.Dragging)
                    {
                        var ctr = c.Center();
                        var na = AreaAt(ctr.X, ctr.Y);
                        c.Area = na;
                        if (c.Hidden) continue;                        // tucked away (in the can, out for a while): placed when they come back
                        c.X = Math.Clamp(c.X, na.L, Math.Max(na.L, na.R - c.W));
                        c.Y = Math.Min(c.Y, c.GroundY());
                        if (c.State is "walk" or "idle" or "sleep" or "sit" || c.Y > c.GroundY() - 2) { c.Y = c.GroundY(); c.Land(); }
                    }
                Can.Ground();
                Decor?.Reground();
                ApplyMonitorMode();
                Sky.Rebuild();
            }
        }
        if (Settings.Bool("real_trash")) Guard("trash", () => Trash.Refresh());
    }

    // ---- start with Windows (HKCU\...\Run; per-user, no admin rights needed)
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run", RunName = "DesktopPests";

    /// <summary>Where this copy came from, which decides who updates it: "msstore" (an MSIX package - the Store
    /// updates it), "steam" (Steam does), "itch" (the itch app does), or "direct" (a download from our site - the
    /// app updates itself). Builds write distribution.txt next to the program; no file means "direct".</summary>
    public static string Distribution => distribution ??= FindDistribution();
    static string distribution;

    static string FindDistribution()
    {
        if (Win32.IsPackaged()) return "msstore";
        try
        {
            var f = System.IO.Path.Combine(System.IO.Path.GetDirectoryName(OS.GetExecutablePath()) ?? "", "distribution.txt");
            if (System.IO.File.Exists(f)) { var d = System.IO.File.ReadAllText(f).Trim().ToLowerInvariant(); if (d is "steam" or "itch" or "direct" or "msstore") return d; }
        }
        catch { }
        return "direct";
    }

    public static bool StartupEnabled()
    {
        if (!OperatingSystem.IsWindows()) return false;
        try { using var k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(RunKey); return k?.GetValue(RunName) != null; }
        catch { return false; }
    }

    public static void SetStartup(bool on)
    {
        if (!OperatingSystem.IsWindows()) return;
        try
        {
            using var k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(RunKey, true);
            if (on) k?.SetValue(RunName, $"\"{OS.GetExecutablePath().Replace('/', '\\')}\"");
            else k?.DeleteValue(RunName, false);
        }
        catch (Exception e) { Log.Error("startup: " + e.Message); }
    }
}
