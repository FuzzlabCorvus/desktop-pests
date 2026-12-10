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
            if (!skipped) { Count++; app.EarnSnack(reason: "focus", n: 2); }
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
    public sealed class Item { public string Text = ""; public bool Done; }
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
                        Items.Add(new Item { Text = s, Done = o["done"] is JsonValue d && d.TryGetValue(out bool b) && b });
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
            foreach (var i in Items) a.Add(new JsonObject { ["text"] = i.Text, ["done"] = i.Done });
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
            string task = Short(Items[idx].Text);
            app.Cheer(Rng.Pick(DoneLines).Replace("{task}", Streaming.Task(task)));
        }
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
