using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace DesktopPests;

/// <summary>Ambient music, played by AMELIA's engine (the AmbientAMY firmware on the AMY synthesizer): a drone,
/// pad chords, an arpeggio, bells and an "air" texture, plus bass and drums in the beat styles. Your desktop is
/// AMELIA's room: the weather's temperature and humidity stand in for its sensor (warmer is brighter and a little
/// quicker, damper means more reverb and more rain or wind in the air), a change in the weather brings out the
/// bells, and the beat styles get busier while you type. With "Follow the weather" the palette changes with the
/// sky. If the engine can't load, the older Ambient Machine engine plays instead.</summary>
public sealed class Music
{
    readonly App app;
    AudioStreamPlayer player;
    long pushed; float level;
    AudioStreamGeneratorPlayback pb;
    bool amelia;                      // which engine is running
    AmbientEngine classic;
    short[] pcm = new short[8192];
    Vector2[] buf = new Vector2[4096];
    float[] l = new float[4096], r = new float[4096];
    string appliedStyle;
    double nextRoom, nextState, weatherSettled;
    float energy = 0.5f;
    string lastKey;
    bool muted;
    (int key, int mode, int style, int palette, float bpm, string name) state;
    public string EngineName => player == null ? "off" : amelia ? "AMELIA" : "Ambient Machine";

    public Music(App app) { this.app = app; Apply(); }

    bool Wanted => Settings.Bool("music") && !app.Quitting;

    /// <summary>The choices for the Style menu: follow the weather, or one of AMELIA's palettes.</summary>
    public List<(string id, string label)> StyleChoices()
    {
        var o = new List<(string, string)> { ("weather", "Follow the weather") };
        if (AmeliaLib.Available)
            for (int i = 0; i < AmeliaLib.amelia_palette_count(); i++) o.Add((i.ToString(), AmeliaLib.PaletteName(i)));
        else
            for (int i = 0; i < AmbientEngine.PALETTES.Length; i++) o.Add((i.ToString(), AmbientEngine.PALETTES[i].name));
        return o;
    }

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

    void Start()
    {
        amelia = AmeliaLib.Available;
        int rate = amelia ? AmeliaLib.amelia_sample_rate() : AmbientEngine.SR;
        var gen = new AudioStreamGenerator { MixRate = rate, BufferLength = 0.5f };
        player = new AudioStreamPlayer { Stream = gen, Name = "Music", VolumeDb = Volume() };
        app.Root.AddChild(player);
        player.Play();
        pb = (AudioStreamGeneratorPlayback)player.GetStreamPlayback();
        appliedStyle = null;
        muted = false;
        if (amelia)
        {
            // desktop speakers: keep the bass (AMELIA's small speaker can't play it) and a gentler limiter; the
            // weather's temperatures and humidities span wider than a room's, so the ranges are fixed and wide
            const string desk = "set eq.lo 0\nset limit -1\nset vol 0.8\nset room.follow 0\nset room.t 16\nset room.tspan 24\n" +
                                "set room.h 55\nset room.hspan 60\nset room.react 20\n";
            AmeliaLib.amelia_start((uint)Rng.R.Next(1, int.MaxValue), desk);
            AmeliaLib.Output();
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
        player = null; pb = null; classic = null;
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

    static int PaletteIndex(string name)
    {
        for (int i = 0; i < AmeliaLib.amelia_palette_count(); i++) if (AmeliaLib.PaletteName(i) == name) return i;
        return 0;
    }

    static void Exec(string line) => AmeliaLib.amelia_exec(line);
    static string F(double v) => v.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);

    void ApplyAmelia(bool force)
    {
        string style = Settings.Str("music_style", "weather");
        int air = -1;
        string want = style;
        if (style == "weather") { var (p, a) = WeatherPick(); want = "w:" + p; air = a; }
        if (force || want != appliedStyle)
        {
            appliedStyle = want;
            int idx = style == "weather" ? PaletteIndex(want[2..]) : int.TryParse(style, out var n) ? n : 0;
            Exec($"palette {idx}");
            if (air >= 0) Exec($"set air.snd {air}");
        }
        // what the palette leaves alone, the Music tab sets
        Exec($"set texture.lvl {(Settings.Bool("music_texture") ? 1 : 0)}");
        Exec($"set melody.lvl {(Settings.Bool("music_melody") ? 1 : 0)}");
        Exec($"set rhythm.lvl {(Settings.Bool("music_rhythm") ? 1 : 0)}");
        Exec($"set tempo.all {F(Math.Clamp(Settings.Num("music_tempo", 1), 0.5, 1.5))}");
        Exec($"set auto.on {(Settings.Bool("music_autoplay") ? 1 : 0)}");
        double k = Math.Clamp(Settings.Num("music_space", 0.5), 0, 1) * 2;      // 0 dry .. 1 as designed .. 2 a wash
        Exec($"route 4 in2 rev.lvl {F(Math.Min(1, 0.25 * k))} {F(Math.Min(1, 0.9 * k))}");
        Exec($"set echo.lvl {F(Math.Min(1, 0.45 * k))}");
        Exec($"set chorus.lvl {F(Math.Min(1, 0.35 * k))}");
        // the beat styles get busier while you work (instead of drifting by themselves)
        if (Settings.Bool("music_follows")) Exec("route 8 in4 energy 0.2 0.9");
        else Exec("route 8 driftB energy 0.25 0.85");
        AmeliaLib.Output();
        nextRoom = 0;
    }

    /// <summary>Every couple of seconds: the room readings (from the weather) and how busy you are.</summary>
    void DriveAmelia(double now)
    {
        if (now < nextRoom) return;
        nextRoom = now + 2;
        float t = 20, rh = 50;
        var wx = app.Weather.Now();
        if (Settings.Bool("music_follows") && wx != null)
        {
            t = (float)(wx.Temp ?? (wx.Kind == "snow" ? -2 : wx.Hot ? 32 : wx.Wet ? 13 : wx.Kind == "fog" ? 10 : 20));
            rh = wx.Wet ? 90 : wx.Kind == "fog" ? 95 : wx.Kind == "snow" ? 80 : wx.Kind == "cloudy" ? 65 : wx.Hot ? 30 : 45;
            if (wx.Night) t -= 2;
        }
        AmeliaLib.amelia_room(t, rh);
        if (Settings.Bool("music_follows"))
        {
            var w = app.Watcher;
            double idle = w.Idle(now);
            float target = w.Typing(now) ? 0.9f : idle < 5 ? 0.6f : idle < 60 ? 0.4f : 0.15f;
            energy += (target - energy) * 0.25f;
            AmeliaLib.amelia_input(4, energy);
        }
        if (Settings.Str("music_style", "weather") == "weather")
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
        string style = Settings.Str("music_style", "weather");
        int idx = style == "weather" ? ClassicWeatherPalette() : int.TryParse(style, out var n) ? Math.Clamp(n, 0, AmbientEngine.PALETTES.Length - 1) : 0;
        if (appliedStyle != "c" + idx) { appliedStyle = "c" + idx; classic.Palette(idx); }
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
        bool follows = Settings.Bool("music_follows");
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
        e.Motion = follows ? (w.Typing(t) ? 0.85 : idle < 5 ? 0.55 : idle < 60 ? 0.35 : 0.12) : 0.3;
        e.Orient = follows && wx != null ? (wx.Wet || wx.Kind == "snow" ? 1 : wx.Windy ? 2 : 0) : 0;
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
        if (amelia) { Exec("newpiece"); ApplyAmelia(force: true); }
        else { classic.Restart(Rng.R.Next(1, 99999)); appliedStyle = null; ApplyClassic(); }
    }

    /// <summary>The key and scale playing now, for sound effects that fit the music (C major when it's off).</summary>
    public (int root, int[] scale) KeyNow()
    {
        if (player == null) return (0, AmeliaLib.Modes[4]);
        if (amelia) return (state.key, AmeliaLib.Modes[Math.Clamp(state.mode, 0, 5)]);
        return (classic.RootPc, AmeliaLib.Modes[Math.Clamp(classic.ModeIdx, 0, 5)]);
    }

    public string NowPlaying()
    {
        if (player == null) return "Music is off.";
        if (!amelia) return $"Ambient Machine: {classic.Describe()}";
        var s = state;
        string pal = s.palette >= 0 && s.name.Length > 0 ? s.name : AmeliaLib.StyleNames[Math.Clamp(s.style, 0, 6)] + " (changed by autoplay)";
        return $"{pal}  ·  {AmeliaLib.Keys[Math.Clamp(s.key, 0, 11)]} {AmeliaLib.ModeNames[Math.Clamp(s.mode, 0, 5)]}  ·  {s.bpm:0} BPM";
    }

    /// <summary>Every frame: keep the audio buffer topped up (and fade out while snoozing).</summary>
    public void Tick(double dt)
    {
        if (player == null || pb == null) return;
        double now = Clock.Now;
        int n = pb.GetFramesAvailable();
        if (amelia)
        {
            if (now > nextState)
            {
                nextState = now + 0.5;
                state = AmeliaLib.State();
                bool mute = app.Snoozed();
                if (mute != muted) { muted = mute; Exec($"set mute {(mute ? 1 : 0)}"); }
                AmeliaLib.Output();                    // don't let replies pile up
            }
            DriveAmelia(now);
            int block = AmeliaLib.amelia_block_size();
            n = n / block * block;
            if (n <= 0) return;
            if (pcm.Length < n * 2) pcm = new short[n * 2];
            int got = AmeliaLib.amelia_render(pcm, n);
            if (buf.Length != got) buf = new Vector2[got];
            for (int i = 0; i < got; i++) buf[i] = new Vector2(pcm[2 * i] / 32768f, pcm[2 * i + 1] / 32768f);
            pb.PushBuffer(buf);
            pushed += got;
            float pk = 0; for (int i = 0; i < got; i++) pk = Math.Max(pk, Math.Abs(buf[i].X));
            level = level * 0.9f + pk * 0.1f;
        }
        else
        {
            if (n <= 0) return;
            classic.Muted = app.Snoozed();
            if (n > l.Length) { l = new float[n]; r = new float[n]; }
            classic.Render(l, r, n);
            if (buf.Length != n) buf = new Vector2[n];
            for (int i = 0; i < n; i++) buf[i] = new Vector2(l[i], r[i]);
            pb.PushBuffer(buf);
        }
        string key = app.Weather.Now()?.Key();
        if (key != lastKey) { if (lastKey != null) WeatherChanged(); lastKey = key; }
    }

    public object Status() => player == null ? null : new Dictionary<string, object>
    {
        ["playing"] = player.Playing, ["engine"] = EngineName, ["piece"] = NowPlaying(), ["style"] = appliedStyle,
        ["error"] = AmeliaLib.LoadError, ["pushed"] = pushed, ["level"] = Math.Round(level, 4), ["available"] = pb?.GetFramesAvailable() ?? -1,
    };
}
