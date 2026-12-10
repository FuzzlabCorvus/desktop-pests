using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

/// <summary>Ambient music: the Ambient Machine engine, playing softly. Its "room" is your desktop: the key follows
/// the temperature, the mode and filter follow daylight and the sky, tempo and density follow how busy you
/// are, and the reverb opens up in rain and fog. Off unless you turn it on (Look &amp; feel, or the Den).</summary>
public sealed class Music
{
    public static readonly string[] Palettes = Array.ConvertAll(AmbientEngine.PALETTES, p => $"{p.name}: {p.blurb}");
    readonly App app;
    AmbientEngine eng;
    AudioStreamPlayer player;
    AudioStreamGeneratorPlayback pb;
    float[] l = new float[4096], r = new float[4096];
    Vector2[] buf = new Vector2[4096];
    int palette = -1;
    string lastKey;

    public Music(App app) { this.app = app; Apply(); }

    bool Wanted => Settings.Bool("music") && !app.Quitting;

    /// <summary>Settings changed: start, stop, or adjust.</summary>
    public void Apply()
    {
        if (Wanted && eng == null) Start();
        else if (!Wanted && eng != null) Stop();
        if (eng == null) return;
        eng.P["vol"] = Math.Clamp(Settings.Num("music_volume", 0.5), 0, 1);
        int want = WantedPalette();
        if (want != palette) { palette = want; eng.Palette(want); }
    }

    int WantedPalette()
    {
        if (!Settings.Bool("music_follows")) return Math.Clamp(Settings.Int("music_palette"), 0, AmbientEngine.PALETTES.Length - 1);
        var wx = app.Weather.Now();
        int hour = DateTime.Now.Hour;
        bool night = wx?.Night ?? (hour >= 20 || hour < 6);
        if (wx == null) return night ? 3 : 0;                   // Choir at night, Glass by day
        if (wx.Wet) return 1;                                     // Warm: plucks and bells in the rain
        if (wx.Kind is "fog" or "cloudy") return 3;               // Choir
        if (wx.Kind == "snow") return 0;                          // Glass
        if (wx.Hot) return 4;                                     // Organ
        if (wx.Windy) return 5;                                   // Analog
        return night ? 3 : 0;
    }

    void Start()
    {
        eng = new AmbientEngine(Rng.R.Next(1, 99999)) { Drive = DriveRoom };
        var gen = new AudioStreamGenerator { MixRate = AmbientEngine.SR, BufferLength = 0.5f };
        player = new AudioStreamPlayer { Stream = gen, Name = "AmbientMusic" };
        app.Root.AddChild(player);
        player.Play();
        pb = (AudioStreamGeneratorPlayback)player.GetStreamPlayback();
        palette = -1;
        eng.P["vol"] = Math.Clamp(Settings.Num("music_volume", 0.5), 0, 1);
        int want = WantedPalette();
        palette = want;
        eng.Palette(want);
        Main.Event("music started " + eng.Describe());
    }

    public void Stop()
    {
        player?.Stop();
        player?.QueueFree();
        player = null; pb = null; eng = null;
    }

    /// <summary>The engine's room readings, from the desktop.</summary>
    void DriveRoom(AmbientEngine.Env e)
    {
        var wx = app.Weather.Now();
        bool follows = Settings.Bool("music_follows");
        var now = DateTime.Now;
        double hour = now.Hour + now.Minute / 60.0;
        // daylight: dark at night, brightest early afternoon
        double day = Math.Clamp(Math.Sin((hour - 6) / 14 * Math.PI), 0, 1);
        if (wx?.Night == true) day = Math.Min(day, 0.15);
        double cloud = wx == null ? 0 : wx.Wet ? 0.55 : wx.Kind is "cloudy" or "fog" ? 0.4 : wx.Kind == "snow" ? 0.3 : 0;
        if (!follows) { day = 0.55; cloud = 0.2; }
        e.Light = Math.Clamp(0.08 + 0.85 * day * (1 - cloud), 0, 1);
        e.Cool = Math.Clamp(follows ? (wx == null ? 0.5 : wx.Hot ? 0.15 : wx.Kind is "snow" or "fog" ? 0.85 : wx.Wet ? 0.7 : wx.Night ? 0.75 : 0.4) : 0.5, 0, 1);
        double temp = wx?.Temp ?? (wx == null ? 21 : wx.Kind == "snow" ? -2 : wx.Hot ? 32 : wx.Wet ? 14 : 20);
        e.TempC = follows ? temp : 23;
        e.Hum = follows && wx != null ? (wx.Wet ? 85 : wx.Kind == "fog" ? 92 : wx.Kind == "snow" ? 70 : wx.Kind == "cloudy" ? 60 : 40) : 48;
        e.Air = follows && wx != null ? (wx.Wet || wx.Kind == "fog" ? 0.75 : wx.Windy ? 0.6 : 0.35) : 0.45;
        // how busy you are: typing and clicking speed things up; away, it drifts
        var w = app.Watcher;
        double t = Clock.Now, idle = w.Idle(t);
        double motion = w.Typing(t) ? 0.85 : idle < 5 ? 0.55 : idle < 60 ? 0.35 : 0.12;
        e.Motion = follows ? motion : 0.3;
        // rain falls (arp runs down), wind bounces, otherwise it rises
        e.Orient = follows && wx != null ? (wx.Wet || wx.Kind == "snow" ? 1 : wx.Windy ? 2 : 0) : 0;
    }

    public void WeatherChanged()
    {
        if (eng == null) return;
        int want = WantedPalette();
        if (want != palette) { palette = want; eng.Palette(want); }
        eng.Bell();
    }

    /// <summary>Every frame: keep the audio buffer topped up (and fade out while snoozing).</summary>
    public void Tick(double dt)
    {
        if (eng == null || pb == null) return;
        eng.Muted = app.Snoozed();
        int n = pb.GetFramesAvailable();
        if (n <= 0) return;
        if (n > l.Length) { l = new float[n]; r = new float[n]; buf = new Vector2[n]; }
        eng.Render(l, r, n);
        if (buf.Length != n) buf = new Vector2[n];
        for (int i = 0; i < n; i++) buf[i] = new Vector2(l[i], r[i]);
        pb.PushBuffer(buf);
        string key = app.Weather.Now()?.Key();
        if (key != lastKey) { lastKey = key; WeatherChanged(); }
    }

    public object Status() => eng == null ? null : new Dictionary<string, object> { ["playing"] = player?.Playing ?? false, ["piece"] = eng.Describe(), ["palette"] = palette };
}
