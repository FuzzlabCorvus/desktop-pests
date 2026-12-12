using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>Ambient music, played by AMELIA's engine (the AmbientAMY firmware on the AMY synthesizer): a drone,
/// pad chords, an arpeggio, bells and an "air" texture, plus bass and drums in the beat styles. Your desktop is
/// AMELIA's room: the weather's temperature and humidity stand in for its sensor (warmer is brighter and a little
/// quicker, damper means more reverb and more rain or wind in the air), a change in the weather brings out the
/// bells, and the beat styles get busier while you type. With "Follow the weather" the palette changes with the
/// sky. Palette changes cross over smoothly (crossfade, tape stop, filter sweep or fade). As on the hardware,
/// the composition (STYLE) and the sounds (palette) can be picked separately, and each voice can be shaped.
/// If the engine can't load, the older Ambient Machine engine plays instead.</summary>
public sealed class Music
{
    readonly App app;
    AudioStreamPlayer player;
    long pushed; float level;
    AudioStreamGeneratorPlayback pb;
    float lead = 0.12f;           // seconds of music queued ahead
    const float BufferSeconds = 1.0f;
    float worstFrame;             // the slowest recent frame, easing back down: the lead never drops below a few of these
    double startedAt;
    long lastSkips;
    bool amelia;                      // which engine is running
    AmbientEngine classic;
    short[] pcm = new short[8192];
    Vector2[] buf = new Vector2[4096];
    float[] l = new float[4096], r = new float[4096];
    string appliedStyle, appliedCompose;
    double nextRoom, nextState, weatherSettled, shapeFlushAt;
    float energy = 0.5f;
    string lastKey;
    bool muted, sleeping;
    bool wasLocked;                   // fading back in after the computer was unlocked
    float gain = 1;                   // for muting from the can: a short fade, the music keeps going underneath
    (int key, int mode, int style, int palette, float bpm, string name) state;
    public string EngineName => player == null ? "off" : amelia ? "AMELIA" : "Ambient Machine";
    int Rate => amelia ? AmeliaLib.amelia_sample_rate() : AmbientEngine.SR;

    public static Music I;
    public Music(App app) { this.app = app; I = this; Apply(); }

    // ---- borrowing the music for a moment (DJ Scruffy's Drop the beat): another composition, then back
    public string ComposeOverride { get; private set; }
    double borrowUntil;

    /// <summary>Plays one of the Compositions for a while without touching your settings; it goes back to what
    /// was playing when Unborrow is called or the time runs out, whichever comes first. False if it can't.</summary>
    public bool Borrow(string composition, double seconds)
    {
        int i = Array.IndexOf(Compositions, composition);
        if (player == null || Muted || !amelia || StudioMode || i < 0) return false;
        ComposeOverride = i.ToString();
        borrowUntil = Clock.Now + seconds;
        nextKind = "crossfade"; nextSeconds = 1.2f;            // straight into the set, whatever palettes usually do
        ApplyAmelia(force: false);
        Main.Event("music borrowed: " + composition);
        return true;
    }

    public void Unborrow()
    {
        if (ComposeOverride == null) return;
        ComposeOverride = null;
        borrowUntil = 0;
        nextKind = "tape"; nextSeconds = 3.0f;                 // the record winds down, then the old music fades back in
        if (player != null && amelia) ApplyAmelia(force: false);
        nextKind = null;
        Main.Event("music given back");
    }

    bool Wanted => Settings.Bool("music") && !app.Quitting;
    public bool Playing => player != null;
    /// <summary>The tempo now, for pests that move to it (0 when the music is off or muted).</summary>
    public float Bpm => player == null || Muted ? 0 : amelia ? Math.Clamp(state.bpm, 50, 180) : 84;
    public bool Muted => Settings.Bool("music_muted");
    public float Level => level;                      // the output's recent peak
    public float Peak { get; private set; }           // the last block's peak (the mixer's meter)

    /// <summary>The choices for the Style menu: follow the weather, or one of AMELIA's palettes.</summary>
    public List<(string id, string label)> StyleChoices()
    {
        var o = new List<(string, string)>();              // "Follow the weather" is its own switch (Feel), not a style
        if (AmeliaLib.Available)
            for (int i = 0; i < DeskPalettes.All.Count; i++) o.Add((i.ToString(), DeskPalettes.All[i].Name));
        else
            for (int i = 0; i < AmbientEngine.PALETTES.Length; i++) o.Add((i.ToString(), AmbientEngine.PALETTES[i].name));
        var ps = Presets();
        for (int i = 0; i < ps.Count; i++) o.Add(("u:" + i, "★ " + ps[i].name));
        return o;
    }

    // ---------------------------------------------------------------- your presets
    // "Remember as new preset" keeps the sounds you've set up: the palette (or Follow the weather), the composition,
    // every voice's level, sound and shaping, the tempo and the space. They join the Style menu (and the can's mixer)
    // as "★ name"; choosing one puts all of that back.
    public static List<(string name, JsonObject p)> Presets()
    {
        var o = new List<(string, JsonObject)>();
        if (Settings.S["music_presets"] is JsonArray a)
            foreach (var n in a)
                if (n is JsonObject p) o.Add((p["name"]?.GetValue<string>() ?? "Preset", p));
        return o;
    }

    /// <summary>The palette (or "weather") under the chosen style; a preset's settings are put back the first time it's chosen.</summary>
    string BaseStyle()
    {
        string style = EffectiveStyle();
        if (!style.StartsWith("u:")) { LeavePreset(); return style; }
        var ps = Presets();
        if (!int.TryParse(style[2..], out var i) || i < 0 || i >= ps.Count) { LeavePreset(); return "weather"; }
        var p = ps[i].p;
        if (appliedPreset != style)
        {
            if (appliedPreset == null) presetBackup = Snapshot();   // keep what you had, for when the preset is done
            appliedPreset = style;
            Restore(PresetSettings(p));
            shapeFlushAt = 0;
        }
        return p["style"]?.GetValue<string>() ?? "weather";
    }

    string appliedPreset;
    JsonObject presetBackup;

    /// <summary>What a preset keeps (besides the palette): the setting names, as saved.</summary>
    static readonly string[] PresetKeys = { "music_compose", "music_voice", "music_tempo", "music_space", "music_bright", "music_bass",
        "music_notes", "music_key", "music_mode", "music_swing", "music_chords" };

    static JsonObject Snapshot()
    {
        var o = new JsonObject();
        foreach (var k in PresetKeys) if (Settings.S[k] is { } n) o[k] = n.DeepClone();
        return o;
    }

    /// <summary>Puts a snapshot back: what it has is set, what it lacks goes back to the default.</summary>
    static void Restore(JsonObject o)
    {
        foreach (var k in PresetKeys)
        {
            if (o[k] is { } n) Settings.SetNode(k, n.DeepClone());
            else Settings.Remove(k);
        }
    }

    /// <summary>Old presets (before the snapshot format) used short names.</summary>
    static JsonObject PresetSettings(JsonObject p)
    {
        if (p["settings"] is JsonObject s) return s;
        var o = new JsonObject();
        if (p["compose"] is { } c) o["music_compose"] = c.DeepClone();
        if (p["voice"] is { } v) o["music_voice"] = v.DeepClone();
        if (p["tempo"] is { } t) o["music_tempo"] = t.DeepClone();
        if (p["space"] is { } sp) o["music_space"] = sp.DeepClone();
        return o;
    }

    /// <summary>Out of a preset (to a palette, the weather's choice, a rule's or the shuffle's): what you had before comes back.</summary>
    void LeavePreset()
    {
        if (appliedPreset == null) return;
        appliedPreset = null;
        if (presetBackup is not { } b) return;
        presetBackup = null;
        Restore(b);
        shapeFlushAt = 0;
    }

    // ---------------------------------------------------------------- vibes that change by themselves
    // What plays, in order: a rule that matches now (a time of day, a Pomodoro focus or break, an app in front),
    // then Follow the weather, then the shuffle (a new palette or preset every so often), then your Style pick.
    // Choosing a vibe yourself takes over from a rule until that rule stops matching.
    string shuffleStyle;
    double shuffleNext, rulesAt;
    (string key, string vibe, string why)? ruleNow;
    string ruleSuspended;
    public string Reason { get; private set; } = "";

    public static readonly (string id, string label)[] ShuffleEvery = { ("off", "Off"), ("10", "Every 10 minutes"), ("20", "Every 20 minutes"), ("30", "Every 30 minutes"), ("60", "Every hour") };
    public static readonly (string id, string label)[] ShufflePools = { ("all", "All palettes"), ("ambient", "The ambient palettes"), ("beats", "The beat styles"), ("presets", "My presets"), ("everything", "Palettes and my presets") };

    string EffectiveStyle()
    {
        string st = Settings.Str("music_style", "weather");
        if (ruleNow is { } r && r.key != ruleSuspended) { Reason = r.why; return r.vibe; }
        if (st == "weather") { Reason = ""; return "weather"; }
        if (Settings.Str("music_shuffle", "off") != "off" && shuffleStyle != null) { Reason = "shuffle"; return shuffleStyle; }
        Reason = "";
        return st;
    }

    List<string> ShufflePool()
    {
        int n = AmeliaLib.Available ? DeskPalettes.All.Count : AmbientEngine.PALETTES.Length;
        var pal = Enumerable.Range(0, n).Select(i => i.ToString()).ToList();
        var pre = Enumerable.Range(0, Presets().Count).Select(i => "u:" + i).ToList();
        bool Beat(int i) => AmeliaLib.Available ? DeskPalettes.All[i].Base >= 5 : i >= 5;
        var pool = Settings.Str("music_shuffle_pool", "all") switch
        {
            "ambient" => Enumerable.Range(0, n).Where(i => !Beat(i)).Select(i => i.ToString()).ToList(),
            "beats" => Enumerable.Range(0, n).Where(Beat).Select(i => i.ToString()).ToList(),
            "presets" => pre,
            "everything" => pal.Concat(pre).ToList(),
            _ => pal,
        };
        return pool.Count > 0 ? pool : pal;
    }

    /// <summary>Every frame (cheaply): the rules every two seconds, the shuffle when it's due.</summary>
    void Drift(double now)
    {
        if (StudioMode) return;
        if (now >= rulesAt)
        {
            rulesAt = now + 2;
            var was = ruleNow;
            ruleNow = MatchRule();
            if (ruleSuspended != null && ruleNow?.key != ruleSuspended) ruleSuspended = null;   // that rule is over: rules apply again
            if (was?.key != ruleNow?.key) { Main.Event("music rule: " + (ruleNow?.why ?? "none")); Apply(); }
        }
        string every = Settings.Str("music_shuffle", "off");
        if (every == "off" || Settings.Str("music_style", "weather") == "weather" || (ruleNow != null && ruleNow?.key != ruleSuspended))
        {
            if (every == "off") shuffleStyle = null;
            return;
        }
        double mins = double.TryParse(every, out var m) ? m : 20;
        if (Main.Args.TryGetValue("shuffle-seconds", out var ss)) mins = double.Parse(ss, System.Globalization.CultureInfo.InvariantCulture) / 60;   // tests
        if (shuffleStyle == null) { shuffleStyle = Settings.Str("music_style", "0"); shuffleNext = now + mins * 60; return; }
        if (now < shuffleNext) return;
        shuffleNext = now + mins * 60;
        var pool = ShufflePool().Where(id => id != shuffleStyle).ToList();
        if (pool.Count == 0) return;
        shuffleStyle = pool[Rng.R.Next(pool.Count)];
        Main.Event("music shuffle: " + shuffleStyle);
        Apply();
    }

    /// <summary>Your rules (vibes for times of day and tasks), in order; the first that matches now wins.</summary>
    public static JsonArray Rules()
    {
        if (Settings.S["music_rules"] is not JsonArray a) { a = new JsonArray(); Settings.SetNode("music_rules", a); }
        return a;
    }

    public void RulesChanged() { Settings.Save(); rulesAt = 0; ruleSuspended = null; }

    public static readonly (string id, string label)[] RuleKinds = { ("time", "At a time of day"), ("focus", "During a Pomodoro focus"), ("break", "On a Pomodoro break"), ("app", "While an app is in front") };
    public static readonly (string id, string label)[] RuleDays = { ("all", "Every day"), ("weekdays", "Weekdays"), ("weekends", "Weekends") };

    (string key, string vibe, string why)? MatchRule()
    {
        var a = Settings.S["music_rules"] as JsonArray;
        if (a == null || a.Count == 0) return null;
        string fgApp = null;
        var now = DateTime.Now;
        for (int i = 0; i < a.Count; i++)
        {
            if (a[i] is not JsonObject r) continue;
            string kind = r["when"]?.GetValue<string>() ?? "time", vibe = r["vibe"]?.GetValue<string>() ?? "weather";
            bool hit = false; string why = "";
            switch (kind)
            {
                case "focus": hit = app.Pomo.Focusing(); why = "Pomodoro focus"; break;
                case "break": hit = app.Pomo.Phase is "short" or "long"; why = "Pomodoro break"; break;
                case "app":
                    string want = (r["app"]?.GetValue<string>() ?? "").Trim();
                    if (want.Length == 0) break;
                    fgApp ??= Win32.ForegroundProcessName(app.OwnPid) ?? "";
                    hit = string.Equals(fgApp, want, StringComparison.OrdinalIgnoreCase);
                    why = want;
                    break;
                default:
                {
                    string days = r["days"]?.GetValue<string>() ?? "all";
                    bool weekend = now.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday;
                    if ((days == "weekdays" && weekend) || (days == "weekends" && !weekend)) break;
                    int from = Mins(r["from"]?.GetValue<string>() ?? "09:00"), to = Mins(r["to"]?.GetValue<string>() ?? "17:00"), t = now.Hour * 60 + now.Minute;
                    hit = from <= to ? t >= from && t < to : t >= from || t < to;      // past midnight too
                    why = $"{r["from"]}–{r["to"]}";
                    break;
                }
            }
            if (hit) return ($"{i}|{r.ToJsonString()}", vibe, why);
        }
        return null;
    }

    static int Mins(string hhmm) => hhmm.Split(':') is var p && p.Length == 2 && int.TryParse(p[0], out var h) && int.TryParse(p[1], out var m) ? h * 60 + m : 0;

    /// <summary>Remembers the current sound settings as a new preset, and switches to it. Returns its Style id.</summary>
    public string SavePreset(string name)
    {
        string baseStyle = BaseStyle();
        if (!(Settings.S["music_presets"] is JsonArray a)) { a = new JsonArray(); Settings.SetNode("music_presets", a); }
        name = string.IsNullOrWhiteSpace(name) ? $"My preset {a.Count + 1}" : name.Trim();
        a.Add(new JsonObject { ["name"] = name, ["style"] = baseStyle, ["settings"] = Snapshot() });
        string id = "u:" + (a.Count - 1);
        Settings.Set("music_style", id);
        appliedPreset = id;                                     // it's what's playing already: nothing to put back
        Settings.Save();
        Main.Event("music preset saved: " + name);
        return id;
    }

    /// <summary>Deletes one of the desk palettes (one saved from the AMELIA panel). Everything that points at a
    /// palette by its place in the list (what's playing, presets, rules) is moved along so it still means the same
    /// one; anything that pointed at the deleted one goes back to the first palette.</summary>
    public bool DeletePalette(int i)
    {
        var all = DeskPalettes.All;
        if (i < 0 || i >= all.Count || all.Count <= 1) return false;
        string Fix(string id) => int.TryParse(id, out var n) ? (n == i ? "0" : n > i ? (n - 1).ToString() : id) : id;
        string name = all[i].Name;
        all.RemoveAt(i);
        DeskPalettes.Save();
        Settings.Set("music_style", Fix(Settings.Str("music_style", "weather")));
        Settings.Set("music_last_style", Fix(Settings.Str("music_last_style", "4")));
        if (Settings.S["music_presets"] is JsonArray pa)
            foreach (var p in pa.OfType<JsonObject>()) if (p["style"]?.GetValue<string>() is { } ps) p["style"] = Fix(ps);
        if (Rules() is JsonArray ra)
            foreach (var r in ra.OfType<JsonObject>()) if (r["vibe"]?.GetValue<string>() is { } rv) r["vibe"] = Fix(rv);
        if (shuffleStyle != null) shuffleStyle = Fix(shuffleStyle);
        Settings.Save();
        Main.Event("deleted palette " + name);
        PalettesChanged();
        return true;
    }

    public void DeletePreset(int i)
    {
        if (Settings.S["music_presets"] is not JsonArray a || i < 0 || i >= a.Count) return;
        string baseStyle = a[i]?["style"]?.GetValue<string>() ?? "weather";
        a.RemoveAt(i);
        string st = Settings.Str("music_style", "weather");
        if (st.StartsWith("u:") && int.TryParse(st[2..], out var cur))
        {
            if (cur == i) { Settings.Set("music_style", baseStyle); appliedPreset = null; }       // keep playing the same sounds
            else if (cur > i) { Settings.Set("music_style", "u:" + (cur - 1)); appliedPreset = "u:" + (cur - 1); }
        }
        Settings.Save();
    }

    /// <summary>Is the weather choosing the palette (and shaping the sound)? The one "Follow the weather" switch.</summary>
    public bool FollowsWeather => BaseStyle() == "weather";

    /// <summary>The "Follow the weather" switch: on hands the palette to the sky; off goes back to the last palette
    /// you picked yourself.</summary>
    /// <summary>Shuffle (a new palette or preset every so often) on or off, keeping how often it was set to.
    /// Turning it on stops following the weather (the two don't mix) and changes the vibe right away.</summary>
    public bool Shuffling => Settings.Str("music_shuffle", "off") != "off" && !FollowsWeather;

    public void SetShuffle(bool on)
    {
        string now = Settings.Str("music_shuffle", "off");
        if (now != "off") Settings.Set("music_shuffle_last", now);
        if (on)
        {
            Settings.Set("music_shuffle", Settings.Str("music_shuffle_last", "20") is var l && l != "off" ? l : "20");
            if (FollowsWeather) SetFollowWeather(false);
            shuffleStyle = Settings.Str("music_style", "0");
            shuffleNext = Clock.Now;                                   // a fresh vibe now, then every so often
        }
        else { Settings.Set("music_shuffle", "off"); shuffleStyle = null; }
        Main.Event("music shuffle " + (on ? "on" : "off"));
        Settings.Save();
        Apply();
    }

    public void SetFollowWeather(bool on)
    {
        if (ruleNow is { } r) ruleSuspended = r.key;
        if (on)
        {
            Settings.Set("music_style", "weather");
            string sh = Settings.Str("music_shuffle", "off");          // the weather picks now: shuffle goes off (and remembers how often)
            if (sh != "off") { Settings.Set("music_shuffle_last", sh); Settings.Set("music_shuffle", "off"); shuffleStyle = null; }
        }
        else Settings.Set("music_style", Settings.Str("music_last_style", "4") is var s && s != "weather" ? s : "4");
        Settings.Save();
        Apply();
    }

    /// <summary>A palette or preset chosen from the Style menu (this stops following the weather).</summary>
    public void SetStyle(string id)
    {
        Settings.Set("music_style", id);
        if (id != "weather") Settings.Set("music_last_style", id);
        if (ruleNow is { } r) ruleSuspended = r.key;            // your pick wins until that rule is over
        shuffleStyle = id == "weather" ? null : id;
        shuffleNext = Clock.Now + (double.TryParse(Settings.Str("music_shuffle", "off"), out var m) ? m : 20) * 60;
        Settings.Save();
        Apply();
    }

    /// <summary>What the Style menu should show as chosen: the style, or while following the weather, its pick.</summary>
    public string StyleShown()
    {
        string st = Settings.Str("music_style", "weather");
        if (st != "weather") return st;
        if (appliedStyle is { } a && a.StartsWith("w:") && AmeliaLib.Available) return PaletteIndex(a[2..]).ToString();
        return "";
    }

    /// <summary>The compositions (AMELIA's STYLE button), to play over any palette's sounds.</summary>
    public static readonly string[] Compositions = { "Ambient", "Groove", "Adventure", "Industrial", "Epic", "Glitch Hop", "Lo-Fi" };

    /// <summary>Settings changed: start, stop, or adjust.</summary>
    public void Apply()
    {
        if (Wanted && player == null) Start();
        else if (!Wanted && player != null) Stop();
        if (player == null) return;
        player.VolumeDb = Volume();
        if (amelia) ApplyAmelia(force: false);
        else ApplyClassic();
    }

    static float Volume() => Mathf.LinearToDb(Mathf.Pow(Math.Max(0.001f, Settings.F("music_volume", 0.5f)), 1.5f));

    // ---------------------------------------------------------------- sleep timer
    double sleepAt;
    public static readonly (string id, string label)[] SleepChoices = { ("0", "Off"), ("15", "15 minutes"), ("30", "30 minutes"), ("60", "1 hour"), ("90", "1½ hours"), ("120", "2 hours") };

    /// <summary>Stop the music after this many minutes (0: no timer). Not saved: it's for this sitting.</summary>
    public void SetSleep(int minutes) { sleepAt = minutes > 0 ? Clock.Now + minutes * 60 : 0; Main.Event("music sleep timer " + minutes); }
    public int SleepMinutesLeft => sleepAt > 0 ? (int)Math.Ceiling((sleepAt - Clock.Now) / 60) : 0;

    /// <summary>The computer was locked: silent now, including the bit already queued to play (it would otherwise
    /// sound when the lid opens, before the lock screen check). Fades back in after you sign in.</summary>
    public void Hush()
    {
        gain = 0; wasLocked = true;
        pb?.ClearBuffer();
    }

    public void SetMuted(bool on)
    {
        Settings.Set("music_muted", on);
        Settings.Save();
        Main.Event(on ? "music muted" : "music unmuted");
    }

    void Start()
    {
        amelia = AmeliaLib.Available;
        startedAt = Clock.Now;
        var gen = new AudioStreamGenerator { MixRate = Rate, BufferLength = BufferSeconds };
        player = new AudioStreamPlayer { Stream = gen, Name = "Music", VolumeDb = Volume() };
        app.Root.AddChild(player);
        player.Play();
        pb = (AudioStreamGeneratorPlayback)player.GetStreamPlayback();
        appliedStyle = appliedCompose = null;
        muted = false;
        tail = null;
        gain = Muted ? 0 : 1;
        if (amelia)
        {
            // desktop speakers: keep the bass (AMELIA's small speaker can't play it) and a gentler limiter; the
            // weather's temperatures and humidities span wider than a room's, so the ranges are fixed and wide
            AmeliaLib.amelia_start((uint)Rng.R.Next(1, int.MaxValue), Desk);
            AmeliaLib.Output();
            shapesSent.Clear();
            ApplyAmelia(force: true);
        }
        else
        {
            classic = new AmbientEngine(Rng.R.Next(1, 99999)) { Drive = DriveClassic };
            ApplyClassic();
        }
        Main.Event($"music started ({EngineName})");
    }

    public void Stop()
    {
        player?.Stop();
        player?.QueueFree();
        player = null; pb = null; classic = null; tail = null; sleeping = false; sleepAt = 0;
        if (amelia) { AmeliaLib.amelia_stop(); amelia = false; }
    }

    // ---------------------------------------------------------------- AMELIA
    /// <summary>The palette for "Follow the weather", and the air texture to go with it (-1 = the palette's own).</summary>
    (string palette, int air) WeatherPick()
    {
        var wx = app.Weather.Now();
        int hour = DateTime.Now.Hour;
        bool night = wx?.Night ?? (hour >= 20 || hour < 6);
        if (wx == null) return (night ? "Dusk" : "Kalimba", -1);
        if (wx.Kind == "storm" || wx.Hail) return ("Dusk", 2);         // rain in the air
        if (wx.Wet) return ("Warm", 2);
        if (wx.Kind == "snow") return ("Glass", 0);                     // wind
        if (wx.Kind == "fog") return ("Glass", 3);                      // hum
        if (wx.Hot) return ("Lo-Fi", -1);                               // lazy beats in the heat
        if (wx.Windy) return ("Dusk", 0);
        if (wx.Kind == "cloudy") return ("Organ", -1);
        return (night ? "Dusk" : "Kalimba", -1);
    }

    /// <summary>A Desktop Pests palette by name (the weather's picks), else one based on AMELIA's palette of that name.</summary>
    static int PaletteIndex(string name)
    {
        int i = DeskPalettes.IndexOf(name);
        if (i >= 0) return i;
        int fw = FirmwareIndex(name);
        i = DeskPalettes.All.FindIndex(e => e.Base == fw);
        return i >= 0 ? i : 0;
    }

    /// <summary>AMELIA's own palette by name (for the compositions).</summary>
    static int FirmwareIndex(string name)
    {
        for (int i = 0; i < AmeliaLib.amelia_palette_count(); i++) if (AmeliaLib.PaletteName(i) == name) return i;
        return 0;
    }

    static void Exec(string line) => AmeliaLib.amelia_exec(line);
    static string F(double v) => v.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);

    // what a composition is made of (the rest of a palette is its sounds)
    static readonly HashSet<string> ComposeKeys = new() { "style", "beat.tempo", "beat.swing", "pad.four", "arp.rate", "arp.len",
        "echo.steps", "echo.parts", "bass.on", "drums.on", "drone.on", "air.on" };

    /// <summary>The commands that put composition c (0 Ambient .. 6 Lo-Fi) over whatever sounds are playing: the
    /// matching beat palette's arrangement and timing, everything it doesn't mention at its default.</summary>
    static List<string> ComposeLines(int c)
    {
        var set = new Dictionary<string, string>();
        foreach (var k in ComposeKeys)
            if (AmeliaLib.ParamInfo(k) is { } info) set[k] = F(info.def);
        set["style"] = c.ToString();
        if (c > 0)
            foreach (var (k, v) in AmeliaLib.PaletteSettings(FirmwareIndex(Compositions[c]))) if (ComposeKeys.Contains(k)) set[k] = v;
        return set.Select(kv => $"set {kv.Key} {kv.Value}").ToList();
    }

    readonly Dictionary<int, (double echo, double chorus)> paletteSpace = new();

    /// <summary>A palette's own echo and chorus amounts (AMELIA's defaults where it doesn't say).</summary>
    (double echo, double chorus) PaletteSpace(int idx)
    {
        if (paletteSpace.TryGetValue(idx, out var v)) return v;
        double e = AmeliaLib.ParamInfo("echo.lvl")?.def ?? 0.45, c = AmeliaLib.ParamInfo("chorus.lvl")?.def ?? 0.35;
        foreach (var (k, val) in DeskPalettes.Combined(idx))
        {
            if (k == "echo.lvl") e = double.Parse(val, System.Globalization.CultureInfo.InvariantCulture);
            if (k == "chorus.lvl") c = double.Parse(val, System.Globalization.CultureInfo.InvariantCulture);
        }
        return paletteSpace[idx] = (e, c);
    }

    string appliedName;

    /// <summary>Plays one of Desktop Pests' palettes: its AMELIA palette, then its own settings on top.</summary>
    void ApplyDeskPalette(int i)
    {
        var all = DeskPalettes.All;
        if (all.Count == 0) return;
        i = Math.Clamp(i, 0, all.Count - 1);
        Exec($"palette {all[i].Base}");
        foreach (var (k, v) in all[i].Settings()) Exec($"set {k} {v}");
        appliedName = all[i].Name;
    }

    /// <summary>The palettes file changed (saved from the studio, or reverted): play from it again.</summary>
    public void PalettesChanged()
    {
        paletteSpace.Clear();
        appliedStyle = null;
        if (!StudioMode) Apply();
    }

    int CurrentPaletteIndex(string style) =>
        style == "weather" ? PaletteIndex((appliedStyle ?? "w:Kalimba")[2..]) : int.TryParse(style, out var n) ? n : 0;

    // ---------------------------------------------------------------- the Sound studio
    // While the AMELIA panel is connected (Studio.cs), it's in charge: the app stops setting things (palettes,
    // the Sound page's extras, the weather's room readings, the shuffle and rules, the voices' shaping) and you hear
    // the palettes plain. When it disconnects, the app puts its own settings back.
    public bool StudioMode { get; private set; }

    // desktop speakers: keep the bass (AMELIA's small speaker can't play it) and a gentler limiter; the weather's
    // temperatures and humidities span wider than a room's, so the ranges are fixed and wide
    const string Desk = "set eq.lo 0\nset limit -1\nset vol 0.8\nset mute 0\nset room.follow 0\nset room.t 16\nset room.tspan 24\n" +
                        "set room.h 55\nset room.hspan 60\nset room.react 20\n";

    public void StudioBegin()
    {
        if (player == null) { Settings.Set("music", true); Settings.Set("music_muted", false); Apply(); }
        if (!amelia) return;
        StudioMode = true;
        tail = null;
        AmeliaLib.amelia_set_stream(1);
        AmeliaLib.amelia_shape_reset();
        shapesSent.Clear();
        ApplyDeskPalette(CurrentPaletteIndex(BaseStyle()));          // the palette as it is, re-sent unshaped
        Main.Event("sound studio connected");
    }

    public void StudioEnd()
    {
        if (!StudioMode) return;
        StudioMode = false;
        AmeliaLib.amelia_set_stream(0);
        // whatever the panel changed (settings, routes, volume, mute) goes back to how the app starts it; the
        // palette and the Den's settings go back on top in Apply()
        Exec("defaults");
        foreach (var line in Desk.Split('\n', StringSplitOptions.RemoveEmptyEntries)) Exec(line);
        AmeliaLib.OutputAll();
        appliedStyle = appliedCompose = null;
        shapesSent.Clear();
        paletteSpace.Clear();
        Apply();
        Main.Event("sound studio disconnected");
    }

    /// <summary>For the studio: which of AMELIA's palettes is underneath what's playing now.</summary>
    public int FirmwarePaletteNow => Math.Max(0, AmeliaLib.State().palette);

    void ApplyAmelia(bool force)
    {
        if (StudioMode) return;
        string style = BaseStyle();
        string compose = ComposeOverride ?? Settings.Str("music_compose", "palette");
        int air = -1;
        string want = style;
        if (style == "weather") { var (p, a) = WeatherPick(); want = "w:" + p; air = a; }
        bool newPalette = force || want != appliedStyle;
        if (newPalette || compose != appliedCompose)
        {
            if (!force) BeginTransition();
            if (newPalette)
            {
                appliedStyle = want;
                ApplyDeskPalette(CurrentPaletteIndex(style));
                if (air >= 0) Exec($"set air.snd {air}");
            }
            appliedCompose = compose;
            if (compose != "palette" && int.TryParse(compose, out var c))
                foreach (var line in ComposeLines(Math.Clamp(c, 0, 6))) Exec(line);
            else if (!newPalette)                                       // back to the palette's own composition
            {
                foreach (var line in ComposeLines(0)) Exec(line);
                foreach (var (pk, pv) in DeskPalettes.Combined(CurrentPaletteIndex(style))) if (ComposeKeys.Contains(pk)) Exec($"set {pk} {pv}");
            }
            ApplyVoices(afterPalette: true);
        }
        // what the palette leaves alone, the Music tab sets
        Exec($"set texture.lvl {(Settings.Bool("music_texture") ? 1 : 0)}");
        Exec($"set melody.lvl {(Settings.Bool("music_melody") ? 1 : 0)}");
        Exec($"set rhythm.lvl {(Settings.Bool("music_rhythm") ? 1 : 0)}");
        Exec($"set tempo.all {F(Math.Clamp(Settings.Num("music_tempo", 1), 0.5, 1.5))}");
        Exec($"set auto.on {(Settings.Bool("music_autoplay") ? 1 : 0)}");
        double k = Math.Clamp(Settings.Num("music_space", 0.5), 0, 1) * 2;      // 0 dry .. 1 as designed .. 2 a wash
        Exec($"route 4 in2 rev.lvl {F(Math.Min(1, 0.25 * k))} {F(Math.Min(1, 0.9 * k))}");
        // echo and chorus: the palette's own amounts (Industrial has no chorus, Adventure little echo), scaled by Space
        var (echo, chorus) = PaletteSpace(CurrentPaletteIndex(style));
        Exec($"set echo.lvl {F(Math.Min(1, echo * k))}");
        Exec($"set chorus.lvl {F(Math.Min(1, chorus * k))}");
        // the Sound page's extras: brightness and bass (EQ), how many notes, swing, how often chords change, key and scale
        double bright = Math.Clamp(Settings.Num("music_bright", 0), -1, 1), bass = Math.Clamp(Settings.Num("music_bass", 0), -1, 1);
        int pidx = CurrentPaletteIndex(style);
        Exec($"set eq.hi {F(Math.Clamp((DeskPalettes.Value(pidx, "eq.hi") ?? 0) + 8 * bright, -15, 15))}");
        Exec($"set eq.mid {F(Math.Clamp((DeskPalettes.Value(pidx, "eq.mid") ?? 0) + 2 * bright, -15, 15))}");
        Exec($"set eq.lo {F(Math.Clamp((DeskPalettes.Value(pidx, "eq.lo") ?? 0) + 8 * bass, -15, 6))}");
        double notes = Math.Clamp(Settings.Num("music_notes", 1), 0.25, 2);
        Exec($"route 3 driftB arp.dens {F(Math.Min(1, 0.35 * notes))} {F(Math.Min(1, 0.9 * notes))}");
        Exec($"route 5 in3 bell.dens {F(Math.Min(0.3, 0.015 * notes))} {F(Math.Min(0.3, 0.16 * notes))}");
        if (Settings.S["music_swing"] is JsonValue sw && sw.TryGetValue(out double swing)) Exec($"set beat.swing {F(Math.Clamp(swing, 0, 0.5))}");
        if (Settings.S["music_chords"] is JsonValue cl && cl.TryGetValue(out double chordLen)) Exec($"set chord.len {(int)Math.Clamp(chordLen, 16, 256)}");
        string key = Settings.Str("music_key", "auto"), mode = Settings.Str("music_mode", "auto");
        if (key != "auto") Exec($"set key {key}");
        if (mode != "auto") Exec($"set mode {mode}");
        Exec($"set auto.keys {(key == "auto" && mode == "auto" ? 1 : 0)}");      // a key you chose stays put

        // the beat styles get busier while you work (instead of drifting by themselves)
        if (Settings.Bool("music_typing")) Exec("route 8 in4 energy 0.2 0.9");
        else Exec("route 8 driftB energy 0.25 0.85");
        ApplyVoices(afterPalette: false);
        AmeliaLib.Output();
        nextRoom = 0;
    }

    // ---------------------------------------------------------------- the voices (Advanced)
    /// <summary>The parts, as the Advanced section shows them: id, name, AMY synth (for shaping; 0 = none), the
    /// level and sound settings.</summary>
    public static readonly (string id, string name, int synth, string lvl, string snd)[] Voices =
    {
        ("pad", "Pad", 2, "pad.lvl", "pad.snd"), ("arp", "Arpeggio", 3, "arp.lvl", "arp.snd"), ("bell", "Bells", 4, "bell.lvl", "bell.snd"),
        ("drone", "Drone", 1, "drone.lvl", "drone.snd"), ("bass", "Bass", 6, "bass.lvl", "bass.snd"),
        ("air", "Air", 0, "air.lvl", "air.snd"), ("drums", "Drums", 0, "drums.lvl", "drums.kit"),
    };

    /// <summary>The shaping controls (AMY's envelopes and filter, as multipliers on each sound's own design).</summary>
    public static readonly (string key, int what, string name, string group)[] Shapes =
    {
        ("atk", 0, "Attack", "amp"), ("dec", 1, "Decay", "amp"), ("sus", 2, "Sustain", "amp"), ("rel", 3, "Release", "amp"),
        ("cut", 4, "Cutoff", "filter"), ("res", 5, "Resonance", "filter"), ("env", 6, "Envelope amount", "filter"),
        ("fatk", 7, "Attack", "fenv"), ("fdec", 8, "Decay", "fenv"), ("fsus", 9, "Sustain", "fenv"), ("frel", 10, "Release", "fenv"),
    };

    public static float ShapeDefault(string key) => key is "sus" or "fsus" ? 0 : 1;

    public static double? VoiceValue(string voice, string key) =>
        Settings.Obj("music_voice")[voice] is JsonObject o && o[key] is JsonValue v && v.TryGetValue(out double d) ? d : null;

    /// <summary>The Advanced section changed one voice's setting (null = back to the palette's).</summary>
    public void SetVoice(string voice, string key, double? value)
    {
        var all = Settings.Obj("music_voice");
        if (all[voice] is not JsonObject o) { o = new JsonObject(); all[voice] = o; }
        if (value == null) o.Remove(key); else o[key] = Math.Round(value.Value, 3);
        if (player == null || !amelia) return;
        if (key == "snd" && value == null) { appliedStyle = null; ApplyAmelia(false); }   // the palette's own sound again
        else ApplyVoices(afterPalette: key == "snd");
    }

    public void ResetVoices(string voice = null)
    {
        if (voice == null) Settings.SetNode("music_voice", new JsonObject());
        else Settings.Obj("music_voice").Remove(voice);
        if (player == null || !amelia) return;
        appliedStyle = null;                                    // the palette again, then the shaping back to as designed
        ApplyAmelia(false);
    }

    readonly Dictionary<(int synth, int what), float> shapesSent = new(), shapesWanted = new();

    /// <summary>The voices' own settings on top of the palette: sounds (after a palette sets its own), levels,
    /// and the shaping (sent at most ten times a second: each one re-sends that part's patch).</summary>
    void ApplyVoices(bool afterPalette)
    {
        bool anySound = false;
        foreach (var (id, _, synth, lvl, snd) in Voices)
        {
            if (VoiceValue(id, "snd") is double s) { anySound = true; if (afterPalette) Exec($"set {snd} {(int)s}"); }
            double lv = VoiceValue(id, "lvl") ?? 1;
            if (id == "air") Exec($"route 7 in2 air.lvl {F(0.3 * lv)} {F(1.2 * lv)}");     // air's level follows the damp: scale that
            else Exec($"set {lvl} {F(lv)}");
            if (synth == 0) continue;
            foreach (var (key, what, _, _) in Shapes)
                shapesWanted[(synth, what)] = (float)(VoiceValue(id, key) ?? ShapeDefault(key));
        }
        Exec($"set auto.sounds {(anySound ? 0 : 1)}");          // autoplay leaves the sounds you picked alone
        shapeFlushAt = 0;
    }

    void FlushShapes(double now)
    {
        if (StudioMode) return;
        if (now < shapeFlushAt) return;
        foreach (var (k, v) in shapesWanted)
        {
            float was = shapesSent.TryGetValue(k, out var w) ? w : (k.what is 2 or 9 ? 0 : 1);
            if (Math.Abs(was - v) < 1e-4f) continue;
            AmeliaLib.amelia_shape(k.synth, k.what, v);
            shapesSent[k] = v;
            shapeFlushAt = now + 0.1;
            return;                                             // one patch re-send per tick
        }
    }

    /// <summary>Every couple of seconds: the room readings (from the weather) and how busy you are.</summary>
    void DriveAmelia(double now)
    {
        if (StudioMode) return;
        if (now < nextRoom) return;
        nextRoom = now + 2;
        float t = 20, rh = 50;
        var wx = app.Weather.Now();
        if (FollowsWeather && wx != null)
        {
            t = (float)(wx.Temp ?? (wx.Kind == "snow" ? -2 : wx.Hot ? 32 : wx.Wet ? 13 : wx.Kind == "fog" ? 10 : 20));
            rh = wx.Wet ? 90 : wx.Kind == "fog" ? 95 : wx.Kind == "snow" ? 80 : wx.Kind == "cloudy" ? 65 : wx.Hot ? 30 : 45;
            if (wx.Night) t -= 2;
        }
        AmeliaLib.amelia_room(t, rh);
        if (Settings.Bool("music_typing"))
        {
            var w = app.Watcher;
            double idle = w.Idle(now);
            float target = w.Typing(now) ? 0.9f : idle < 5 ? 0.6f : idle < 60 ? 0.4f : 0.15f;
            energy += (target - energy) * 0.25f;
            AmeliaLib.amelia_input(4, energy);
        }
        if (BaseStyle() == "weather")
        {
            var (p, _) = WeatherPick();
            if ("w:" + p != appliedStyle && now > weatherSettled) { weatherSettled = now + 20; ApplyAmelia(false); }
        }
    }

    // ---------------------------------------------------------------- the older engine (fallback)
    void ApplyClassic()
    {
        if (classic == null) return;
        classic.P["vol"] = 0.8;
        string style = BaseStyle();
        int idx = style == "weather" ? ClassicWeatherPalette() : int.TryParse(style, out var n) ? Math.Clamp(n, 0, AmbientEngine.PALETTES.Length - 1) : 0;
        if (appliedStyle != "c" + idx)
        {
            if (appliedStyle != null) BeginTransition();
            appliedStyle = "c" + idx;
            classic.Palette(idx);
        }
        classic.P["arp.on"] = classic.P["spk.on"] = Settings.Bool("music_melody") ? 1 : 0;
        classic.P["pad.on"] = classic.P["drn.on"] = classic.P["sub.on"] = Settings.Bool("music_texture") ? 1 : 0;
        classic.P["tempoTrim"] = Math.Clamp(Settings.Num("music_tempo", 1), 0.7, 1.3);
        classic.P["rv.lvl"] = classic.P["ec.lvl"] = Math.Clamp(Settings.Num("music_space", 0.5), 0, 1) * 2;
    }

    int ClassicWeatherPalette()
    {
        var wx = app.Weather.Now();
        if (wx == null) return 0;
        if (wx.Wet) return 1;
        if (wx.Kind is "fog" or "cloudy") return 3;
        if (wx.Hot) return 4;
        if (wx.Windy) return 5;
        return wx.Night ? 3 : 0;
    }

    void DriveClassic(AmbientEngine.Env e)
    {
        var wx = app.Weather.Now();
        bool follows = FollowsWeather;
        var now = DateTime.Now;
        double hour = now.Hour + now.Minute / 60.0;
        double day = follows ? Math.Clamp(Math.Sin((hour - 6) / 14 * Math.PI), 0, 1) : 0.55;
        double cloud = !follows || wx == null ? 0.2 : wx.Wet ? 0.55 : wx.Kind is "cloudy" or "fog" ? 0.4 : 0;
        e.Light = Math.Clamp(0.08 + 0.85 * day * (1 - cloud), 0, 1);
        e.Cool = follows && wx != null ? (wx.Hot ? 0.15 : wx.Kind is "snow" or "fog" ? 0.85 : wx.Wet ? 0.7 : wx.Night ? 0.75 : 0.4) : 0.5;
        e.TempC = follows ? wx?.Temp ?? 21 : 23;
        e.Hum = follows && wx != null ? (wx.Wet ? 85 : wx.Kind == "fog" ? 92 : 45) : 48;
        e.Air = follows && wx != null && (wx.Wet || wx.Kind == "fog") ? 0.75 : 0.4;
        var w = app.Watcher;
        double t = Clock.Now, idle = w.Idle(t);
        e.Motion = Settings.Bool("music_typing") ? (w.Typing(t) ? 0.85 : idle < 5 ? 0.55 : idle < 60 ? 0.35 : 0.12) : 0.3;
        e.Orient = follows && wx != null ? (wx.Wet || wx.Kind == "snow" ? 1 : wx.Windy ? 2 : 0) : 0;
    }

    // ---------------------------------------------------------------- smooth changes
    // When the palette (or the piece, or the composition) changes, the next few seconds of the old one are rendered
    // ahead into memory first (AMELIA renders well over a hundred times faster than it plays), then the change is
    // made, and the two are mixed: a crossfade, a tape stop (the old one slows to a halt), a filter sweep (the old
    // one closes, the new one opens) or a fade out and in. One engine, no second copy needed.
    Vector2[] tail;
    int tailLen, transT;
    string transKind;
    double tapePos;
    Vector2 lpOld, lpNew;

    public static readonly (string id, string label)[] Transitions =
        { ("crossfade", "Crossfade"), ("tape", "Tape stop"), ("filter", "Filter sweep"), ("fade", "Fade out and in"), ("cut", "Straight cut") };

    static float Seconds(string kind) => kind switch { "tape" => 2.6f, "fade" => 3.2f, _ => 4f };

    // the next transition's kind and length, when something other than the "Changing palettes" setting picks
    // (the DJ dog: a quick crossfade into his set, a tape stop out of it)
    string nextKind;
    float nextSeconds;

    void BeginTransition()
    {
        string kind = nextKind ?? Settings.Str("music_transition", "crossfade");
        float secs = nextKind != null && nextSeconds > 0 ? nextSeconds : Seconds(kind);
        nextKind = null;
        if (player == null || kind == "cut") { tail = null; return; }
        int len = (int)(secs * Rate);
        if (amelia) { int b = AmeliaLib.amelia_block_size(); len = (len + b - 1) / b * b; }
        var next = new Vector2[len];
        int got = RenderEngine(next, len);
        if (got <= 0) return;
        if (tail != null) MixTransition(next, got);            // already crossing over: carry the rest of that along
        tail = next; tailLen = got; transT = 0; transKind = kind; tapePos = 0;
        lpOld = lpNew = Vector2.Zero;
        Main.Event("music transition " + kind);
    }

    static float Soft(float x) { float a = Math.Abs(x); return a < 0.8f ? x : MathF.CopySign(0.8f + 0.19f * MathF.Tanh((a - 0.8f) / 0.19f), x); }
    static Vector2 SoftLimit(Vector2 v) => new(Soft(v.X), Soft(v.Y));

    static float Smooth(float a, float b, float x) { float t = Math.Clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); }

    /// <summary>Mixes the old tail into freshly rendered new music, in place.</summary>
    void MixTransition(Vector2[] dst, int n)
    {
        if (tail == null) return;
        float total = tailLen, sr = Rate;
        var t = tail;
        for (int i = 0; i < n; i++)
        {
            float p = transT / total;
            Vector2 old, nw = dst[i];
            float go, gn;
            switch (transKind)
            {
                case "tape":
                {
                    float speed = MathF.Pow(Math.Max(0, 1 - p / 0.55f), 1.6f);
                    tapePos += speed;
                    int j = (int)tapePos; float fr = (float)(tapePos - j);
                    old = j + 1 < tailLen ? t[j].Lerp(t[j + 1], fr) : Vector2.Zero;
                    float a = 1 - MathF.Exp(-MathF.Tau * (300 + 15000 * speed) / sr);   // duller as it slows
                    lpOld += (old - lpOld) * a; old = lpOld;
                    go = Math.Min(1, speed * 4);
                    gn = Smooth(0.2f, 0.8f, p);
                    break;
                }
                case "filter":
                {
                    old = t[transT];
                    float fo = 120 + 17000 * MathF.Pow(1 - Math.Min(1, p / 0.75f), 3);
                    lpOld += (old - lpOld) * (1 - MathF.Exp(-MathF.Tau * fo / sr)); old = lpOld;
                    float fn = Math.Min(18000, 150 + 17000 * MathF.Pow(p, 2.5f));
                    lpNew += (nw - lpNew) * (1 - MathF.Exp(-MathF.Tau * fn / sr)); nw = lpNew;
                    go = 1 - Smooth(0.25f, 0.85f, p);
                    gn = Smooth(0.05f, 0.55f, p);
                    break;
                }
                case "fade":
                    old = t[transT];
                    go = MathF.Pow(Math.Max(0, 1 - p / 0.4f), 2);
                    gn = Smooth(0.35f, 1f, p);
                    break;
                default:                                        // crossfade, equal power
                    old = t[transT];
                    go = MathF.Cos(p * MathF.PI / 2);
                    gn = MathF.Sin(p * MathF.PI / 2);
                    break;
            }
            dst[i] = SoftLimit(old * go + nw * gn);           // two pieces at once can add up past full scale
            if (++transT >= tailLen) { tail = null; return; }
        }
    }

    int RenderEngine(Vector2[] dst, int n)
    {
        if (amelia)
        {
            int block = AmeliaLib.amelia_block_size();
            n = n / block * block;
            if (n <= 0) return 0;
            if (pcm.Length < n * 2) pcm = new short[n * 2];
            int got = AmeliaLib.amelia_render(pcm, n);
            for (int i = 0; i < got; i++) dst[i] = new Vector2(pcm[2 * i] / 32768f, pcm[2 * i + 1] / 32768f);
            return got;
        }
        if (classic == null || n <= 0) return 0;
        if (n > l.Length) { l = new float[n]; r = new float[n]; }
        classic.Render(l, r, n);
        for (int i = 0; i < n; i++) dst[i] = new Vector2(l[i], r[i]);
        return n;
    }

    // ---------------------------------------------------------------- events from the pests
    public void WeatherChanged()
    {
        if (player == null) return;
        if (amelia) { nextRoom = 0; weatherSettled = 0; Exec("bell"); }
        else { ApplyClassic(); classic?.Bell(); }
    }

    /// <summary>Petting a pest rings a bell in the music (when it's playing).</summary>
    public void Pet()
    {
        if (player == null) return;
        if (amelia) Exec("bell"); else classic?.Bell();
    }

    public void NewPiece()
    {
        if (player == null) return;
        BeginTransition();
        if (amelia) { Exec("newpiece"); ApplyAmelia(force: true); }
        else { classic.Restart(Rng.R.Next(1, 99999)); appliedStyle = null; ApplyClassic(); }
    }

    /// <summary>The next or previous choice in the Style menu (the can's music controls).</summary>
    public string StepStyle(int dir)
    {
        var ch = StyleChoices();
        string playing = EffectiveStyle();
        if (playing == "weather") playing = StyleShown();
        int i = ch.FindIndex(c => c.id == playing);
        i = i < 0 ? (dir > 0 ? 0 : ch.Count - 1) : (i + dir + ch.Count) % ch.Count;
        SetStyle(ch[i].id);
        return ch[i].label;
    }

    /// <summary>The key and scale playing now, for sound effects that fit the music (C major when it's off).</summary>
    public (int root, int[] scale) KeyNow()
    {
        if (player == null) return (0, AmeliaLib.Modes[4]);
        if (amelia) return (state.key, AmeliaLib.Modes[Math.Clamp(state.mode, 0, 5)]);
        return (classic.RootPc, AmeliaLib.Modes[Math.Clamp(classic.ModeIdx, 0, 5)]);
    }

    static string ComposeSuffix(string sep) =>
        (I?.ComposeOverride ?? Settings.Str("music_compose", "palette")) is var c && c != "palette" && int.TryParse(c, out var ci) ? sep + Compositions[Math.Clamp(ci, 0, 6)] : "";

    public string NowPlaying()
    {
        if (player == null) return "Music is off.";
        if (!amelia) return $"Ambient Machine: {classic.Describe()}";
        var s = state;
        string pal = appliedName ?? (s.name.Length > 0 ? s.name : AmeliaLib.StyleNames[Math.Clamp(s.style, 0, 6)]);
        string comp = ComposeSuffix("");
        if (comp.Length > 0) pal += " sounds, " + comp;
        if (Reason.Length > 0) pal += $" ({Reason})";
        return $"{pal}  ·  {AmeliaLib.Keys[Math.Clamp(s.key, 0, 11)]} {AmeliaLib.ModeNames[Math.Clamp(s.mode, 0, 5)]}  ·  {s.bpm:0} BPM";
    }

    /// <summary>Key, scale and tempo (and the sleep timer), for under the name.</summary>
    public string Details()
    {
        if (player == null) return "";
        string d = amelia ? $"{AmeliaLib.Keys[Math.Clamp(state.key, 0, 11)]} {AmeliaLib.ModeNames[Math.Clamp(state.mode, 0, 5)]}  ·  {state.bpm:0} BPM"
                          : classic.Describe();
        if (Reason.Length > 0) d += $"  ·  {Reason}";
        if (SleepMinutesLeft > 0) d += $"  ·  stops in {SleepMinutesLeft} min";
        return d;
    }

    /// <summary>A short name for what's playing (the can's music controls).</summary>
    public string ShortName()
    {
        if (player == null) return "Music off";
        string st = Settings.Str("music_style", "weather");
        string eff = EffectiveStyle();
        if (eff != st && eff != "weather")
        {
            string nm = eff.StartsWith("u:") && int.TryParse(eff[2..], out var ei) && ei < Presets().Count ? "★ " + Presets()[ei].name
                : StyleChoices().FirstOrDefault(c => c.id == eff).label ?? eff;
            return nm + (Reason.Length > 0 ? $" ({Reason})" : "");
        }
        if (st.StartsWith("u:") && int.TryParse(st[2..], out var pi) && pi < Presets().Count) return "★ " + Presets()[pi].name;
        string name = st == "weather" ? (appliedStyle is { } a && a.StartsWith("w:") ? a[2..] + " (weather)" : "Weather")
            : StyleChoices().FirstOrDefault(c => c.id == st).label ?? st;
        return name + ComposeSuffix(" · ");
    }

    /// <summary>Every frame: keep the audio buffer topped up (and fade out while snoozing or muted).</summary>
    public void Tick(double dt)
    {
        if (player == null || pb == null) return;
        double now = Clock.Now;
        if (ComposeOverride != null && now > borrowUntil) Unborrow();
        if (amelia)
        {
            if (now > nextState)
            {
                nextState = now + 0.5;
                state = AmeliaLib.State();
                bool mute = app.Snoozed();
                if (mute != muted) { muted = mute; Exec($"set mute {(mute ? 1 : 0)}"); }
                if (!StudioMode) AmeliaLib.Output();   // don't let replies pile up (the studio reads them itself)
            }
            DriveAmelia(now);
            FlushShapes(now);
        }
        else classic.Muted = app.Snoozed();
        Drift(now);
        if (sleepAt > 0 && now >= sleepAt)                      // the sleep timer: fade out, then off
        {
            if (gain <= 0.001f) { sleepAt = 0; Settings.Set("music", false); Settings.Save(); app.SettingsChanged(); Main.Event("music slept"); }
            else if (!sleeping) { sleeping = true; }
        }
        // Keep only a short lead queued (not the whole half-second buffer), so Mute, Ring a bell and the sliders are
        // heard straight away. The lead grows if the audio ever runs dry (the app stalled for a moment), then eases back.
        long skips = pb.GetSkips();
        if (Clock.Now < startedAt + 2.5) lastSkips = skips;            // the stream starting up empty doesn't count
        // With every pest out and heavy weather, frames can run long: keep at least three of the slowest recent frames
        // queued, so the music never runs dry between them (and only a short lead when the app is running light).
        worstFrame = Math.Max((float)dt, worstFrame - (float)dt * 0.01f);
        float floor = Math.Clamp(worstFrame * 3f, 0.09f, 0.6f);
        if (skips > lastSkips) lead = Math.Min(0.6f, lead + 0.08f);
        else lead = Math.Max(floor, lead - (float)dt * 0.002f);
        lead = Math.Max(lead, floor);
        lastSkips = skips;
        int queued = (int)(Rate * BufferSeconds) - pb.GetFramesAvailable();
        int n = Math.Min(pb.GetFramesAvailable(), Math.Max(0, (int)(Rate * lead) - queued));
        if (n > 0)
        {
            if (buf.Length < n) buf = new Vector2[n];
            int got = RenderEngine(buf, n);
            if (got > 0)
            {
                MixTransition(buf, got);
                bool call = app.Stream?.CallQuietSound ?? false, locked = app.Locked;
                bool slow = call || sleeping || (!locked && wasLocked);
                // Locked: silent at once. Back in after a lock, a call, the sleep timer: slower fades.
                float target = Muted || call || sleeping || locked ? 0 : 1, step = locked ? 1 : 1f / ((sleeping ? 8f : slow ? 1.5f : 0.25f) * Rate);
                if (locked) wasLocked = true; else if (gain >= 0.999f) wasLocked = false;
                float pk = 0;
                for (int i = 0; i < got; i++)
                {
                    if (gain != target) gain = gain < target ? Math.Min(target, gain + step) : Math.Max(target, gain - step);
                    buf[i] *= gain;
                    pk = Math.Max(pk, Math.Abs(buf[i].X));
                }
                pb.PushBuffer(got == buf.Length ? buf : buf[..got]);
                Peak = pk;
                pushed += got;
                level = level * 0.9f + pk * 0.1f;
                if (Main.Args.ContainsKey("music-wav")) recorded.AddRange(got == buf.Length ? buf : buf[..got]);
            }
        }
        string key = app.Weather.Now()?.Key();
        if (key != lastKey) { if (lastKey != null) WeatherChanged(); lastKey = key; }
    }

    readonly List<Vector2> recorded = new();

    /// <summary>Tests: write what the music played to a WAV file (16-bit stereo).</summary>
    public void SaveRecording(string path)
    {
        using var f = System.IO.File.Create(path);
        using var w = new System.IO.BinaryWriter(f);
        int bytes = recorded.Count * 4, sr = Rate;
        w.Write("RIFF"u8.ToArray()); w.Write(36 + bytes); w.Write("WAVEfmt "u8.ToArray()); w.Write(16); w.Write((short)1); w.Write((short)2);
        w.Write(sr); w.Write(sr * 4); w.Write((short)4); w.Write((short)16); w.Write("data"u8.ToArray()); w.Write(bytes);
        foreach (var v in recorded) { w.Write((short)Math.Clamp(v.X * 32767, -32768, 32767)); w.Write((short)Math.Clamp(v.Y * 32767, -32768, 32767)); }
    }

    public object Status() => player == null ? null : new Dictionary<string, object>
    {
        ["playing"] = player.Playing, ["engine"] = EngineName, ["piece"] = NowPlaying(), ["style"] = appliedStyle,
        ["compose"] = appliedCompose, ["muted"] = Muted, ["reason"] = Reason, ["sleep_left"] = SleepMinutesLeft,
        ["eq"] = new[] { AmeliaLib.Available && amelia ? AmeliaLib.amelia_param("eq.lo") : 0, AmeliaLib.Available && amelia ? AmeliaLib.amelia_param("eq.hi") : 0 },
        ["key"] = state.key, ["mode"] = state.mode,
        ["echo_chorus"] = amelia ? new[] { AmeliaLib.amelia_param("echo.lvl"), AmeliaLib.amelia_param("chorus.lvl") } : null, ["transition"] = tail != null ? transKind : null,
        ["error"] = AmeliaLib.LoadError, ["pushed"] = pushed, ["skips"] = lastSkips, ["lead"] = Math.Round(lead, 3), ["level"] = Math.Round(level, 4), ["available"] = pb?.GetFramesAvailable() ?? -1,
    };
}
