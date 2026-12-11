using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;

namespace DesktopPests;

/// <summary>Tells keyboard input from mouse input without ever seeing a key.
///
/// Windows says *when* the last input happened (GetLastInputInfo). On top of that we listen to the mouse alone
/// (raw mouse input, which also catches movements too small to move the pointer, and the scroll wheel). Any
/// input the mouse didn't cause was the keyboard. No hooks are installed and no key is ever identified, so it
/// can't log what you type. Each input is classified a moment after it happens, once the mouse messages for
/// it have had time to arrive.</summary>
public sealed class InputWatcher
{
    const double TypingGap = 1.2, MouseSlack = 0.08;
    public Func<(uint tick, bool down)> Source = Win32.IsWindows ? WinSource : null;    // tests plug in their own
    uint? tick;
    Godot.Vector2? ptr;
    bool down;
    public int KeyEvents;             // each key press and release counts (so about two per keystroke)
    readonly List<double> keyTimes = new(), clickTimes = new();
    public int Clicks;
    public double LastKey = -1e9, LastClick = -1e9, LastAny = Clock.Now;
    double? typingSince;
    bool failed;
    public bool RawMouse;
    double mouseAt = -1e9;
    (double t, bool moved, bool button)? pending;

    static (uint, bool) WinSource()
    {
        bool d = Win32.MouseDown(0x01) || Win32.MouseDown(0x02) || Win32.MouseDown(0x04);
        return (Win32.LastInputTick(), d);
    }

    public void MouseEvent() => mouseAt = Clock.Now;

    void KeyEvent(double t)
    {
        if (t - LastKey > TypingGap) typingSince = t;
        KeyEvents++;
        LastKey = t;
        keyTimes.RemoveAll(k => t - k >= 2.0);
        keyTimes.Add(t);
    }

    public void Poll(double now, Godot.Vector2 p)
    {
        bool moved = ptr != null && p != ptr;
        ptr = p;
        if (moved) LastAny = now;
        if (Source == null || failed) return;
        uint tk; bool dn;
        try { (tk, dn) = Source(); }
        catch (Exception e) { failed = true; Log.Error("input watcher stopped: " + e.Message); return; }
        bool changedButton = dn != down;
        if (dn && !down)
        {
            Clicks++;
            LastClick = now;
            clickTimes.RemoveAll(t => now - t >= 2.0);
            clickTimes.Add(now);
        }
        down = dn;
        if (pending is { } pd && now - pd.t >= 0.06)          // classify the input we saw last time
        {
            pending = null;
            bool fromMouse = pd.moved || pd.button || down || (RawMouse && mouseAt >= pd.t - MouseSlack);
            if (!fromMouse) KeyEvent(pd.t);
        }
        if (tick != null && tk != tick)
        {
            LastAny = now;
            if (pending is { } pe) pending = (pe.t, pe.moved || moved, pe.button || changedButton);
            else pending = (now, moved, changedButton || dn);
        }
        tick = tk;
    }

    /// <summary>Really typing: a few keystrokes in the last two seconds, for at least a second, and one just now.</summary>
    public bool Typing(double now)
    {
        int recent = keyTimes.Count(k => now - k < 2.0);
        return now - LastKey < TypingGap && recent >= 4 && typingSince != null && now - typingSince > 0.8;
    }

    public bool ClickBurst(double now) => clickTimes.Count(t => now - t < 2.0) >= 6;
    public double Idle(double now) => now - LastAny;
}

/// <summary>Per-day totals kept in settings["stats"]: active minutes, typing minutes, about how many keystrokes,
/// and clicks. Only counts, nothing about what was typed or clicked.</summary>
public sealed class ActivityStats
{
    const int KeepDays = 14;
    int seenKeys, seenClicks;

    JsonObject Data()
    {
        if (Settings.S["stats"] is not JsonObject st || st["days"] is not JsonObject)
        {
            st = new JsonObject { ["days"] = new JsonObject(), ["earn"] = 0.0 };
            Settings.S["stats"] = st;
        }
        return st;
    }

    JsonObject Today()
    {
        string day = DateTime.Now.ToString("yyyy-MM-dd");
        var days = Data()["days"].AsObject();
        if (days[day] is not JsonObject d)
        {
            d = new JsonObject { ["active"] = 0.0, ["typing"] = 0.0, ["keys"] = 0.0, ["clicks"] = 0 };
            days[day] = d;
            foreach (var old in days.Select(kv => kv.Key).OrderBy(k => k).SkipLast(KeepDays).ToList()) days.Remove(old);
        }
        return d;
    }

    static double N(JsonNode n) => n is JsonValue v && v.TryGetValue(out double d) ? d : 0;

    /// <summary>Called a few times a second. Returns true when another active half hour has earned a snack.</summary>
    public bool Tick(double now, double dt, InputWatcher w)
    {
        var d = Today();
        int keys = w.KeyEvents - seenKeys, clicks = w.Clicks - seenClicks;
        seenKeys = w.KeyEvents; seenClicks = w.Clicks;
        d["keys"] = N(d["keys"]) + keys / 2.0;
        d["clicks"] = N(d["clicks"]) + clicks;
        bool earned = false;
        if (w.Idle(now) < 60)
        {
            d["active"] = N(d["active"]) + dt;
            var st = Data();
            double e = N(st["earn"]) + dt;
            if (e >= 1800) { e -= 1800; earned = true; }
            st["earn"] = e;
        }
        if (w.Typing(now)) d["typing"] = N(d["typing"]) + dt;
        return earned;
    }

    /// <summary>Forget every day's counts (Settings > Privacy).</summary>
    public void Clear()
    {
        Data()["days"] = new JsonObject();
        seenKeys = seenClicks = 0;
    }

    /// <summary>One more of something today (pets given, snacks shared, to-dos done, focus sessions...).</summary>
    public void Count(string key, double n = 1)
    {
        var d = Today();
        d[key] = N(d[key]) + n;
    }

    public double Get(string key, int back = 0) => N(Data()["days"].AsObject()[DateTime.Now.AddDays(-back).ToString("yyyy-MM-dd")]?[key]);
    public double WeekSum(string key) { double t = 0; for (int b = 0; b < 7; b++) t += Get(key, b); return t; }

    /// <summary>Days in a row (ending today, or yesterday if today has only just begun) with 10+ active minutes.</summary>
    public int Streak()
    {
        int n = 0;
        for (int b = Get("active") >= 600 ? 0 : 1; b < KeepDays; b++) { if (Get("active", b) >= 600) n++; else break; }
        return n;
    }

    /// <summary>Who got petted most these seven days (a pest id), or null.</summary>
    public string MostPetted()
    {
        var days = Data()["days"].AsObject();
        var tally = new Dictionary<string, double>();
        for (int b = 0; b < 7; b++)
            if (days[DateTime.Now.AddDays(-b).ToString("yyyy-MM-dd")] is JsonObject d)
                foreach (var kv in d.Where(kv => kv.Key.StartsWith("pet_"))) tally[kv.Key[4..]] = tally.GetValueOrDefault(kv.Key[4..]) + N(kv.Value);
        return tally.Count == 0 ? null : tally.OrderByDescending(kv => kv.Value).First().Key;
    }

    /// <summary>The last seven days, oldest first: (label, active minutes, typing minutes, keys, clicks).</summary>
    public List<(string label, double active, double typing, int keys, int clicks)> Week()
    {
        var days = Data()["days"].AsObject();
        var o = new List<(string, double, double, int, int)>();
        for (int back = 6; back >= 0; back--)
        {
            var t = DateTime.Now.AddDays(-back);
            var d = days[t.ToString("yyyy-MM-dd")];
            o.Add((t.ToString("ddd"), N(d?["active"]) / 60, N(d?["typing"]) / 60, (int)N(d?["keys"]), (int)N(d?["clicks"])));
        }
        return o;
    }
}
