using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>Hydration, movement and to-do nudges. Delivered by whichever pest is closest to your mouse.</summary>
public sealed class Reminders
{
    public static readonly string[] Water = { "hydration check! drink some water", "sip sip. water time.", "glug glug. your turn.", "water break! (raccoons wash their food in it. you can just drink it)" };
    public static readonly string[] Move = { "stretch break! stand up for a minute", "time to move! walk around a little", "get up and do a little waddle", "roll your shoulders. look at something far away." };
    public static readonly string[] Nag = { "psst. still need to: \"{task}\"", "have you done \"{task}\" yet?", "reminder: \"{task}\"", "\"{task}\" is waiting for you" };

    readonly App app;
    readonly List<(double created, string key, string[] lines, Func<string, string> fmt)> pending = new();
    double waterAt, moveAt, nagAt;

    public Reminders(App app) { this.app = app; Reschedule(); }

    public static double NextTime(int minutes, bool onClock, double now)
    {
        double step = Math.Max(1, minutes) * 60;
        if (onClock)                // e.g. 60 -> top of every hour, 30 -> :00 and :30
        {
            var lt = DateTimeOffset.FromUnixTimeMilliseconds((long)(now * 1000)).ToLocalTime();
            double midnight = now - (lt.Hour * 3600 + lt.Minute * 60 + lt.Second);
            return midnight + (Math.Floor((now - midnight) / step) + 1) * step;
        }
        return now + step;
    }

    public void Reschedule()
    {
        double now = Clock.Wall;
        waterAt = NextTime(Settings.Int("hydration_minutes", 60), Settings.Bool("hydration_on_clock"), now);
        moveAt = NextTime(Settings.Int("movement_minutes", 30), Settings.Bool("movement_on_clock"), now);
        nagAt = now + Math.Max(5, Settings.Int("todo_nag_minutes", 45) is int n && n > 0 ? n : 45) * 60;
    }

    void Queue(string key, string[] lines, Func<string, string> fmt = null)
    {
        pending.RemoveAll(p => p.key == key);        // never stack the same reminder
        pending.Add((Clock.Wall, key, lines, fmt));
    }

    public void Tick(double now)
    {
        if (Settings.Bool("hydration_enabled") && now >= waterAt)
        {
            waterAt = NextTime(Settings.Int("hydration_minutes", 60), Settings.Bool("hydration_on_clock"), now + 1);
            Queue("water", Water);
        }
        if (Settings.Bool("movement_enabled") && now >= moveAt)
        {
            moveAt = NextTime(Settings.Int("movement_minutes", 30), Settings.Bool("movement_on_clock"), now + 1);
            Queue("move", Move);
        }
        if (Settings.Bool("todo_enabled") && Settings.Int("todo_nag_minutes") > 0 && now >= nagAt)
        {
            nagAt = now + Settings.Int("todo_nag_minutes") * 60;
            var open = app.Todo.Items.Where(t => !t.Done).Select(t => t.Text).ToList();
            if (open.Count > 0 && !app.Pomo.Focusing())
            {
                string task = Todo.Short(Rng.Pick(open));
                Queue("todo_nag", Nag, s => s.Replace("{task}", Streaming.Task(task)));
            }
        }
        foreach (var item in pending.ToList())
        {
            if (now - item.created > 20 * 60) pending.Remove(item);          // stale (e.g. a long fullscreen game)
            else if (app.Announce(item.key, item.lines, 25, item.fmt)) pending.Remove(item);
        }
    }
}

/// <summary>A small pixel-style tag on the desktop: the focus timer badge and the snooze tag.</summary>
public sealed class Tag : Thing
{
    readonly TagNode n;
    public Tag(int z = 40) : base(0, 0)
    {
        Layer = "Ui";
        Z = z;
        n = new TagNode();
        Node = n;
        Node.Visible = false;
        Visible = false;
    }

    public void Render(string text, Color? dot, float fontPt = 11)
    {
        n.Text = text; n.Dot = dot; n.FontPt = fontPt;
        n.Layout();
        W = (int)n.Size.X; H = (int)n.Size.Y;
        n.QueueRedraw();
    }

    public void Restyle() => n.QueueRedraw();
    public void Show(bool on) { if (on) Unhide(); else Hide(); }
    public override bool Hit(Vector2 s) => Visible && s.X >= X && s.Y >= Y && s.X < X + W && s.Y < Y + H;
}

public partial class TagNode : Node2D
{
    public string Text = "";
    public Color? Dot;
    public float FontPt = 11;
    public Vector2 Size;
    int fs;

    public void Layout()
    {
        fs = Look.Pt(FontPt);
        var ts = Look.Bold.GetStringSize(Text, HorizontalAlignment.Left, -1, fs);
        float lead = Dot != null ? 28 : 12;
        Size = new Vector2(MathF.Ceiling(ts.X) + lead + (Dot != null ? 12 : 12), MathF.Ceiling(ts.Y) + 12);
    }

    public override void _Draw()
    {
        var (fill, edge, ink) = Look.Bubble;
        DrawRect(new Rect2(Vector2.Zero, Size), edge);
        DrawRect(new Rect2(2, 2, Size.X - 4, Size.Y - 4), fill);
        float lead = 12;
        if (Dot is { } d)
        {
            DrawRect(new Rect2(10, Size.Y / 2 - 5, 10, 10), edge);
            DrawRect(new Rect2(11, Size.Y / 2 - 4, 8, 8), d);
            lead = 28;
        }
        var f = Look.Bold;
        DrawString(f, new Vector2(lead, 6 + f.GetAscent(fs)), Text, HorizontalAlignment.Left, -1, fs, ink);
    }
}

/// <summary>While the pests are snoozing: a small "zzz" tag at the bottom of the main screen. Click it to wake
/// them up early (right-click for the menu).</summary>
public sealed class SnoozeTag
{
    readonly App app;
    readonly Tag tag;
    public bool Visible;
    string last;

    public SnoozeTag(App app)
    {
        this.app = app;
        tag = new Tag(60);
        tag.OnPress = _ => { };
        tag.OnRelease = _ => app.Unsnooze();
        tag.OnRight = p => app.OpenMenu(p, null);
    }

    public void Update()
    {
        if (!Visible) return;
        int left = Math.Max(0, (int)(app.SnoozeUntil - Clock.Wall));
        int mins = (left + 59) / 60;
        string text = $"zzz  snoozing, {mins} min left  ·  click to wake them";
        if (text != last)
        {
            last = text;
            tag.Render(text, null, 10);
        }
        var p = app.Primary;                     // bottom-right of the main screen, just above the taskbar
        tag.Move(p.R - tag.W - 24, p.B - tag.H - 12);
    }

    public void Show(bool on)
    {
        Visible = on;
        last = null;
        if (on) { Update(); tag.Show(true); }
        else tag.Show(false);
    }
}

public sealed class Pomodoro
{
    public static readonly Dictionary<string, string> Labels = new() { ["focus"] = "FOCUS", ["short"] = "BREAK", ["long"] = "LONG BREAK" };
    static readonly Dictionary<string, Color> Dots = new()
    {
        ["focus"] = new("#d9483b"), ["short"] = new("#5aa04a"), ["long"] = new("#3f8fd0"), ["idle"] = new("#8a8590"), ["paused"] = new("#e0a030"),
    };
    static readonly string[] FocusLines = { "focus time! {n} minutes. I'll guard the trash.", "ok, {n} minutes of focus. go go go", "focus mode: on. we'll be quiet. mostly." };
    static readonly string[] BreakLines = { "pomodoro done! take a {n} minute break", "break time! {n} minutes. go touch grass", "nice work. {n} minute break -- stretch, drink water" };
    static readonly string[] LongBreakLines = { "{c} pomodoros! you earned a {n} minute break", "big break time: {n} minutes. go wander" };
    static readonly string[] BreakOverLines = { "break's over. ready for another? (click the timer)", "back to it? click the timer to start" };

    readonly App app;
    public string Phase = "idle";
    public bool Paused;
    double ends, left;
    public int Count;
    public readonly Badge Badge;

    public Pomodoro(App app) { this.app = app; Badge = new Badge(app); }

    public int Minutes(string phase) => Math.Max(1, phase switch { "focus" => Settings.Int("pomo_work", 25), "short" => Settings.Int("pomo_short", 5), _ => Settings.Int("pomo_long", 15) });
    public bool Focusing() => Phase == "focus" && !Paused;

    public void Start(string phase) => Start(phase, true);
    public void Start(string phase, bool announce)
    {
        Phase = phase; Paused = false;
        ends = Clock.Wall + Minutes(phase) * 60;
        if (!announce) return;
        int n = Minutes(phase);
        if (phase == "focus") app.Announce("focus_start", FocusLines, 6, s => s.Replace("{n}", n.ToString()));
        else if (phase == "long") app.Announce("break_start", LongBreakLines, 25, s => s.Replace("{n}", n.ToString()).Replace("{c}", Count.ToString()));
        else app.Announce("break_start", BreakLines, 25, s => s.Replace("{n}", n.ToString()));
    }

    public void Toggle()
    {
        if (Phase == "idle") Start("focus");
        else if (Paused) { ends = Clock.Wall + left; Paused = false; }
        else { left = Math.Max(0, ends - Clock.Wall); Paused = true; }
    }

    public void Skip() => Finish(true);
    public void Stop() { Phase = "idle"; Paused = false; }
    public double Remaining() => Phase == "idle" ? Minutes("focus") * 60 : Paused ? left : Math.Max(0, ends - Clock.Wall);

    void Finish(bool skipped = false)
    {
        if (Phase == "focus")
        {
            if (!skipped) { Count++; app.EarnSnack(reason: "focus", n: 2); app.Stats.Count("pomos"); app.Stats.Count("focus_min", Minutes("focus")); }
            string nxt = Count > 0 && Count % Math.Max(1, Settings.Int("pomo_long_every", 4)) == 0 && !skipped ? "long" : "short";
            if (Settings.Bool("pomo_auto_breaks")) Start(nxt);
            else { Phase = "idle"; app.Announce("break_start", new[] { "pomodoro done! take a break, then click the timer" }); }
        }
        else
        {
            if (Settings.Bool("pomo_auto_focus")) Start("focus");
            else { Phase = "idle"; if (!skipped) app.Announce("break_over", BreakOverLines); }
        }
    }

    public void Tick(double now)
    {
        if (!Settings.Bool("pomodoro_enabled") || app.Quitting) { Badge.Show(false); return; }
        if (Phase != "idle" && !Paused && now >= ends) Finish();
        bool show = Settings.Bool("pomo_badge") && !app.Covered(Badge.X + 5, Badge.Y + 5);
        Badge.Show(show);
        if (!show) return;
        int secs = (int)Math.Ceiling(Remaining());
        string clock = $"{secs / 60:00}:{secs % 60:00}";
        if (Phase == "idle") Badge.Render($"▶ focus {clock}", Dots["idle"]);
        else if (Paused) Badge.Render($"{Labels[Phase]} {clock}  (paused)", Dots["paused"]);
        else Badge.Render($"{Labels[Phase]} {clock}", Dots[Phase]);
    }
}

/// <summary>Small draggable timer badge. Click: start / pause. Right-click: menu.</summary>
public sealed class Badge
{
    readonly App app;
    readonly Tag tag;
    public float X, Y;
    (Vector2 at, float ox, float oy, bool moved)? drag;
    string last;

    public Badge(App app)
    {
        this.app = app;
        tag = new Tag(40);
        var p = app.Primary;
        X = Settings.IsNull("badge_x") ? p.R - 210 : Settings.F("badge_x");
        Y = Settings.IsNull("badge_y") ? p.T + 14 : Settings.F("badge_y");
        tag.OnPress = at => drag = (at, X, Y, false);
        tag.OnMotion = at =>
        {
            if (drag is not { } d) return;
            if (d.moved || Math.Abs(at.X - d.at.X) + Math.Abs(at.Y - d.at.Y) > 4)
            {
                drag = (d.at, d.ox, d.oy, true);
                X = d.ox + at.X - d.at.X; Y = d.oy + at.Y - d.at.Y;
                tag.Move(X, Y);
            }
        };
        tag.OnRelease = at =>
        {
            if (drag is not { } d) return;
            drag = null;
            if (d.moved) { Settings.Set("badge_x", (int)X); Settings.Set("badge_y", (int)Y); Settings.Save(); }
            else app.Pomo.Toggle();
        };
        tag.OnRight = at => app.OpenMenu(at, null);
    }

    public bool Visible => tag.Visible;

    public void Render(string text, Color dot)
    {
        string key = text + dot;
        if (key != last) { last = key; tag.Render(text, dot); }
        tag.Move(X, Y);
    }

    public void Show(bool on) => tag.Show(on);
    public void Restyle() { last = null; tag.Restyle(); }
}

/// <summary>The to-do list, kept in todo.json next to the settings (shared with the Python version).</summary>
public sealed class Todo
{
    public sealed class Item { public string Text = ""; public bool Done, Urgent; public double NextNag; }
    static readonly string[] DoneLines = { "nice! \"{task}\" done ♥", "yesss \"{task}\" -- crossed off!", "\"{task}\": DONE. proud of you" };
    readonly App app;
    readonly string path;
    public List<Item> Items = new();

    public Todo(App app)
    {
        this.app = app;
        path = Path.Combine(Settings.Dir, "todo.json");
        try
        {
            if (File.Exists(path) && JsonNode.Parse(File.ReadAllText(path)) is JsonArray a)
                foreach (var n in a)
                    if (n is JsonObject o && o["text"] is JsonValue t && t.TryGetValue(out string s))
                        Items.Add(new Item { Text = s, Done = o["done"] is JsonValue d && d.TryGetValue(out bool b) && b,
                                             Urgent = o["urgent"] is JsonValue u && u.TryGetValue(out bool ub) && ub, NextNag = 120 });
        }
        catch { }
    }

    public static string Short(string task) => task.Length <= 40 ? task : task[..37] + "...";
    public int OpenCount => Items.Count(i => !i.Done);

    public void Save()
    {
        try
        {
            var a = new JsonArray();
            foreach (var i in Items) a.Add(new JsonObject { ["text"] = i.Text, ["done"] = i.Done, ["urgent"] = i.Urgent });
            File.WriteAllText(path, a.ToJsonString(new JsonSerializerOptions { WriteIndented = true, TypeInfoResolver = new System.Text.Json.Serialization.Metadata.DefaultJsonTypeInfoResolver() }));
        }
        catch (Exception e) { Log.Error("todo save: " + e.Message); }
    }

    public void Open() => app.Den.Open("tools");
    void Refresh() => app.Den.RefreshTodo();

    public void Add(string text)
    {
        text = text.Trim();
        if (text.Length == 0) return;
        Items.Add(new Item { Text = text });
        Save();
        Refresh();
    }

    public void SetDone(int idx, bool done)
    {
        if (idx < 0 || idx >= Items.Count) return;
        Items[idx].Done = done;
        Save();
        Refresh();
        if (done)
        {
            app.EarnSnack(reason: "todo");
            app.Stats.Count("todos");
            string task = Short(Items[idx].Text);
            app.Cheer(Rng.Pick(DoneLines).Replace("{task}", Streaming.Task(task)));
        }
    }

    /// <summary>Urgent: a pest pops up over your windows about it every few minutes (Tools > the timer's
    /// reminders) until it's done.</summary>
    public void SetUrgent(int idx, bool on)
    {
        if (idx < 0 || idx >= Items.Count) return;
        Items[idx].Urgent = on;
        Items[idx].NextNag = Clock.Now + 90;
        Save();
        Refresh();
    }

    static readonly string[] UrgentLines = { "this one's urgent: {task}", "hey. {task}. it's the urgent one", "not to nag, but: {task}!" };

    public void TickUrgent()
    {
        if (!Settings.Bool("todo_enabled") || app.Snoozed() || app.Quitting) return;
        double now = Clock.Now;
        var due = Items.FirstOrDefault(i => i.Urgent && !i.Done && now >= i.NextNag);
        if (due == null) return;
        double every = Math.Max(2, Settings.F("urgent_minutes")) * 60;
        foreach (var i in Items.Where(i => i.Urgent && !i.Done)) i.NextNag = Math.Max(i.NextNag, now + every);
        string task = Short(due.Text);
        string said = Rng.Pick(UrgentLines).Replace("{task}", task);
        var c = app.AvailableCritters().ToList() is { Count: > 0 } cs ? app.NearestToPointer(cs) : null;
        c?.Announce(said, 30);
        app.Sfx.Play("chime");
        var item = due;
        ScheduleCard.ShowCard(app, due.Text, "urgent, on your to-do list", said, c?.Id, new (string, Action, string)[]
        {
            ("Ask again in 15 min", () => item.NextNag = Clock.Now + 15 * 60, "ghost"),
            ("Done!", () => { int k = Items.IndexOf(item); if (k >= 0) SetDone(k, true); }, "primary"),
        });
    }

    public void Edit(int idx, string text)
    {
        if (idx < 0 || idx >= Items.Count) return;
        text = text.Trim();
        if (text.Length == 0) { Delete(idx); return; }
        Items[idx].Text = text;
        Save();
        Refresh();
    }

    public void Delete(int idx)
    {
        if (idx < 0 || idx >= Items.Count) return;
        Items.RemoveAt(idx);
        Save();
        Refresh();
    }

    public void ClearDone()
    {
        Items = Items.Where(i => !i.Done).ToList();
        Save();
        Refresh();
    }
}

/// <summary>Things at a time of day (a meeting, lunch): a pest calls it out a few minutes before and again on
/// the time, and a small card pops up over your windows. Kept in schedule.json next to the settings.</summary>
public sealed class Schedule
{
    public sealed class Entry
    {
        public string Text = "";
        public int Hour, Minute;
        public string Repeat = "once";          // once (on Date), daily, weekdays
        public string Date = "";                // yyyy-MM-dd, for once
        public int Lead = 5;                    // minutes of warning first (0: just on the time)
        public string Fired = "";               // "yyyy-MM-dd lead|at" already shown, so nothing repeats
        public string When => $"{(Hour % 12 == 0 ? 12 : Hour % 12)}:{Minute:00} {(Hour < 12 ? "AM" : "PM")}";
        public string RepeatLabel => Repeat switch { "daily" => "every day", "weekdays" => "weekdays", _ => "today" };
    }

    static readonly string[] Soon = { "heads up! {what} in {n} min", "psst. {what} in {n} minutes", "{n} min until {what}. just saying." };
    static readonly string[] Now = { "it's time: {what}!", "{what}! now! go go go", "hey! {what} is starting" };

    readonly App app;
    readonly string path;
    public List<Entry> Items = new();
    public Action Changed;

    public Schedule(App app)
    {
        this.app = app;
        path = Path.Combine(Settings.Dir, "schedule.json");
        try
        {
            if (File.Exists(path) && JsonNode.Parse(File.ReadAllText(path)) is JsonArray a)
                foreach (var n in a.OfType<JsonObject>())
                    Items.Add(new Entry
                    {
                        Text = (string)n["text"] ?? "", Hour = (int?)n["hour"] ?? 12, Minute = (int?)n["minute"] ?? 0,
                        Repeat = (string)n["repeat"] ?? "once", Date = (string)n["date"] ?? "", Lead = (int?)n["lead"] ?? 5, Fired = (string)n["fired"] ?? "",
                    });
        }
        catch (Exception e) { Log.Error("schedule load: " + e.Message); }
        Sort();
    }

    void Sort() => Items = Items.OrderBy(e => e.Hour * 60 + e.Minute).ToList();

    public void Save()
    {
        try
        {
            var a = new JsonArray();
            foreach (var e in Items)
                a.Add(new JsonObject { ["text"] = e.Text, ["hour"] = e.Hour, ["minute"] = e.Minute, ["repeat"] = e.Repeat, ["date"] = e.Date, ["lead"] = e.Lead, ["fired"] = e.Fired });
            File.WriteAllText(path, a.ToJsonString(new JsonSerializerOptions { WriteIndented = true, TypeInfoResolver = new System.Text.Json.Serialization.Metadata.DefaultJsonTypeInfoResolver() }));
        }
        catch (Exception e) { Log.Error("schedule save: " + e.Message); }
        Changed?.Invoke();
    }

    /// <summary>"12:30", "1:30pm", "9", "13:05", "noon". Null if it isn't a time.</summary>
    public static (int h, int m)? ParseTime(string s)
    {
        s = s.Trim().ToLowerInvariant().Replace(".", ":");
        if (s == "noon") return (12, 0);
        if (s == "midnight") return (0, 0);
        var m = System.Text.RegularExpressions.Regex.Match(s, @"^(\d{1,2})(?::?(\d{2}))?\s*(a|am|p|pm)?$");
        if (!m.Success) return null;
        int h = int.Parse(m.Groups[1].Value), mi = m.Groups[2].Success ? int.Parse(m.Groups[2].Value) : 0;
        string ap = m.Groups[3].Value;
        if (mi > 59 || h > 23 || (ap != "" && (h < 1 || h > 12))) return null;
        if (ap.StartsWith("p") && h < 12) h += 12;
        if (ap.StartsWith("a") && h == 12) h = 0;
        return (h, mi);
    }

    public bool Add(string text, string time, string repeat, int lead)
    {
        if (ParseTime(time) is not { } t || text.Trim().Length == 0) return false;
        var now = DateTime.Now;
        var e = new Entry { Text = text.Trim(), Hour = t.h, Minute = t.m, Repeat = repeat, Lead = lead };
        if (repeat == "once")                 // a time already gone today means tomorrow
            e.Date = (new DateTime(now.Year, now.Month, now.Day, t.h, t.m, 0) <= now ? now.AddDays(1) : now).ToString("yyyy-MM-dd");
        Items.Add(e);
        Sort();
        Save();
        return true;
    }

    public void Delete(Entry e) { Items.Remove(e); Save(); }

    static bool OnDay(Entry e, DateTime d) => e.Repeat switch
    {
        "daily" => true,
        "weekdays" => d.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday),
        _ => e.Date == d.ToString("yyyy-MM-dd"),
    };

    /// <summary>The next time it happens (for the list), or null for a one-off that's been and gone.</summary>
    public static DateTime? Next(Entry e, DateTime now)
    {
        for (int i = 0; i < 8; i++)
        {
            var d = now.Date.AddDays(i);
            var at = d.AddHours(e.Hour).AddMinutes(e.Minute);
            if (at >= now.AddMinutes(-1) && OnDay(e, d)) return at;
        }
        return null;
    }

    public void Tick()
    {
        var now = DateTime.Now;
        bool dirty = false;
        foreach (var e in Items.ToList())
        {
            if (!OnDay(e, now.Date)) continue;
            var at = now.Date.AddHours(e.Hour).AddMinutes(e.Minute);
            string day = now.ToString("yyyy-MM-dd");
            // the warning, if it's due and the meeting itself hasn't started yet
            if (e.Lead > 0 && now >= at.AddMinutes(-e.Lead) && now < at && !e.Fired.Contains(day + " lead"))
            {
                e.Fired = day + " lead"; dirty = true;
                int n = Math.Max(1, (int)Math.Ceiling((at - now).TotalMinutes));
                Alert(e, Rng.Pick(Soon).Replace("{n}", n.ToString()), $"in {n} min");
            }
            // on the time (up to 10 minutes late, e.g. after the PC was asleep)
            if (now >= at && now < at.AddMinutes(10) && !e.Fired.Contains(day + " at"))
            {
                e.Fired = day + " at"; dirty = true;
                Alert(e, Rng.Pick(Now), "now");
            }
            if (e.Repeat == "once" && now >= at.AddMinutes(30)) { Items.Remove(e); dirty = true; }
        }
        if (dirty) Save();
    }

    public void Alert(Entry e, string line, string when)
    {
        string what = e.Text.Length <= 40 ? e.Text : e.Text[..37] + "...";
        string said = line.Replace("{what}", what);
        var c = app.AvailableCritters().Where(x => x.State != "announce").ToList() is { Count: > 0 } cands ? app.NearestToPointer(cands) : null;
        c?.Announce(said, 40);
        if (Settings.Bool("schedule_popup")) ScheduleCard.Show(app, e, said, when, c?.Id);
        else if (c == null) app.Tray.Balloon(App.Name, said);
        app.Sfx.Play("chime");
    }
}


/// <summary>Countdowns ("pizza out of the oven" in 12 minutes, "leave for the bus" at 5:40): the soonest shows on
/// a little badge (drag it anywhere; click for the Tools tab), and when one runs out a pest says so and a card
/// pops up over your windows. Kept in settings ("countdowns"), so they survive a restart.</summary>
public sealed class Countdowns
{
    public sealed class Item { public string Label = ""; public DateTime End; }
    static readonly string[] Up = { "time's up: {what}!", "ding! {what}", "{what}! the countdown's done" };
    readonly App app;
    readonly Tag tag = new(40);
    float X, Y;
    (Vector2 at, float ox, float oy, bool moved)? drag;
    string last;
    public List<Item> Items = new();
    public Action Changed;

    public Countdowns(App app)
    {
        this.app = app;
        if (Settings.S["countdowns"] is JsonArray a)
            foreach (var n in a.OfType<JsonObject>())
                if (DateTime.TryParse((string)n["end"], null, System.Globalization.DateTimeStyles.RoundtripKind, out var end))
                    Items.Add(new Item { Label = (string)n["label"] ?? "", End = end.ToLocalTime() });
        var p = app.Primary;
        X = Settings.IsNull("cd_badge_x") ? p.R - 210 : Settings.F("cd_badge_x");
        Y = Settings.IsNull("cd_badge_y") ? p.T + 52 : Settings.F("cd_badge_y");
        tag.OnPress = at => drag = (at, X, Y, false);
        tag.OnMotion = at =>
        {
            if (drag is not { } d) return;
            if (d.moved || Math.Abs(at.X - d.at.X) + Math.Abs(at.Y - d.at.Y) > 4) { drag = (d.at, d.ox, d.oy, true); X = d.ox + at.X - d.at.X; Y = d.oy + at.Y - d.at.Y; tag.Move(X, Y); }
        };
        tag.OnRelease = at =>
        {
            if (drag is not { } d) return;
            drag = null;
            if (d.moved) { Settings.Set("cd_badge_x", (int)X); Settings.Set("cd_badge_y", (int)Y); Settings.Save(); }
            else app.Den.Open("tools");
        };
        tag.OnRight = at => app.OpenMenu(at, null);
    }

    void Save()
    {
        var a = new JsonArray();
        foreach (var i in Items) a.Add(new JsonObject { ["label"] = i.Label, ["end"] = i.End.ToUniversalTime().ToString("o") });
        Settings.S["countdowns"] = a;
        Settings.Save();
        Changed?.Invoke();
    }

    /// <summary>"12" or "12m" (minutes), "1h30", "1:30" (hours:minutes), or a clock time like "5:40pm" / "17:40".
    /// Returns when it ends, or null.</summary>
    public static DateTime? Parse(string s, DateTime now)
    {
        s = s.Trim().ToLowerInvariant().Replace(" ", "");
        if (s.Length == 0) return null;
        var m = System.Text.RegularExpressions.Regex.Match(s, @"^(\d{1,4})(m|min|mins)?$");
        if (m.Success) { int n = int.Parse(m.Groups[1].Value); return n is > 0 and <= 24 * 60 ? now.AddMinutes(n) : null; }
        m = System.Text.RegularExpressions.Regex.Match(s, @"^(\d{1,2})h(\d{1,2})?m?$");
        if (m.Success) { int h = int.Parse(m.Groups[1].Value), mi = m.Groups[2].Success ? int.Parse(m.Groups[2].Value) : 0; return h * 60 + mi is > 0 and <= 24 * 60 ? now.AddMinutes(h * 60 + mi) : null; }
        if (s.EndsWith("am") || s.EndsWith("pm") || s.EndsWith("a") || s.EndsWith("p") || (s.Contains(':') && int.TryParse(s.Split(':')[0], out int hh) && hh >= 13))
        {
            if (Schedule.ParseTime(s) is not { } t) return null;
            var at = now.Date.AddHours(t.h).AddMinutes(t.m);
            return at > now ? at : at.AddDays(1);
        }
        m = System.Text.RegularExpressions.Regex.Match(s, @"^(\d{1,2}):(\d{2})$");          // 1:30 = an hour and a half
        if (m.Success) { int mins = int.Parse(m.Groups[1].Value) * 60 + int.Parse(m.Groups[2].Value); return mins is > 0 and <= 24 * 60 ? now.AddMinutes(mins) : null; }
        return null;
    }

    public bool Add(string label, string when)
    {
        if (Parse(when, DateTime.Now) is not { } end) return false;
        Items.Add(new Item { Label = label.Trim().Length > 0 ? label.Trim() : "Countdown", End = end });
        Items = Items.OrderBy(i => i.End).ToList();
        Save();
        return true;
    }

    public void AddMinutes(string label, int mins) => Add(label, mins.ToString());
    public void Remove(Item i) { Items.Remove(i); Save(); }

    public static string Left(TimeSpan t)
    {
        int s = Math.Max(0, (int)Math.Ceiling(t.TotalSeconds));
        return s >= 3600 ? $"{s / 3600}:{s / 60 % 60:00}:{s % 60:00}" : $"{s / 60}:{s % 60:00}";
    }

    public void Tick()
    {
        var now = DateTime.Now;
        foreach (var i in Items.Where(i => i.End <= now).ToList())
        {
            Items.Remove(i);
            Save();
            Ring(i);
        }
        bool show = Items.Count > 0 && Settings.Bool("countdown_badge") && !app.Quitting && !app.Covered(X + 5, Y + 5);
        tag.Show(show);
        if (!show) return;
        var next = Items[0];
        string label = next.Label.Length > 22 ? next.Label[..20] + "..." : next.Label;
        string text = $"{label}  {Left(next.End - now)}" + (Items.Count > 1 ? $"  +{Items.Count - 1}" : "");
        if (text != last) { last = text; tag.Render(text, Look.T.Accent); }
        tag.Move(X, Y);
    }

    void Ring(Item i)
    {
        string said = Rng.Pick(Up).Replace("{what}", i.Label.ToLowerInvariant());
        var c = app.AvailableCritters().ToList() is { Count: > 0 } cs ? app.NearestToPointer(cs) : null;
        c?.Announce(said, 30);
        app.Sfx.Play("chime");
        ScheduleCard.ShowCard(app, i.Label, $"countdown finished at {i.End:h:mm tt}", said, c?.Id, new (string, Action, string)[]
        {
            ("5 more minutes", () => AddMinutes(i.Label, 5), "ghost"),
            ("Done", null, "primary"),
        });
    }

    public void Restyle() { last = null; tag.Restyle(); }
}
