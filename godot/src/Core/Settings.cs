using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace DesktopPests;

/// <summary>Everything the app remembers, in the same settings.json the Python version uses
/// (%APPDATA%\DesktopPests), so pests, snacks, notes and preferences carry straight over.</summary>
public static class Settings
{
    public static JsonObject S = new();
    static readonly JsonObject Defaults = JsonNode.Parse(DefaultsJson)!.AsObject();

    const string DefaultsJson = """
    {
      "pests": ["jimothy"], "size": "medium", "show_can": true, "real_trash": false, "chatty": true,
      "appearance": "auto", "splash": true, "calm": false, "setup_done": false, "style": "painted",
      "container": "can", "ground": false, "ground_kind": "moss",
      "weather": "off", "weather_place": "", "weather_lat": null, "weather_lon": null, "weather_sky": true,
      "weather_front": true, "weather_windows": true, "weather_frost": true, "weather_near": false,
      "weather_rain_look": "streaks", "weather_shelter": true, "weather_amount": 1.0, "weather_speed": 1.0,
      "weather_wind_mode": "auto", "weather_wind": 0.3, "weather_depth": "normal", "weather_clouds": true,
      "weather_splashes": true, "weather_glass": true, "weather_pile": true,
      "mix_fog": false, "mix_wind": false, "mix_leaves": false, "mix_petals": false,
      "react_input": true, "stats": {}, "notes": "",
      "needs": true, "pest_state": {}, "inventory": null, "needs_saved_at": 0.0, "snack_trickle_at": 0.0,
      "weather_battery": true, "can_x": null, "topmost": false, "hide_fullscreen": true, "clear_of_icons": true,
      "monitors": "all",
      "todo_enabled": true, "todo_nag_minutes": 45, "todo": [],
      "pomodoro_enabled": true, "pomo_work": 25, "pomo_short": 5, "pomo_long": 15, "pomo_long_every": 4,
      "pomo_auto_breaks": true, "pomo_auto_focus": false, "pomo_quiet": true, "pomo_badge": true,
      "badge_x": null, "badge_y": null,
      "hydration_enabled": true, "hydration_minutes": 60, "schedule_popup": true, "countdown_badge": true, "urgent_minutes": 20, "auto_update": true, "weather_lead": true, "weather_grip": true, "weather_random_every": "30", "spider_webs": true, "birds_perch": true, "note_color": "theme", "hydration_on_clock": true,
      "movement_enabled": true, "movement_minutes": 30, "movement_on_clock": false,
      "music": false, "music_volume": 0.5, "music_palette": 0, "music_follows": true, "music_style": "weather",
      "music_texture": true, "music_melody": true, "music_rhythm": true, "music_tempo": 1.0, "music_space": 0.5,
      "music_autoplay": true, "sfx": true, "sfx_volume": 0.5, "sfx_pests": true, "sfx_bubbles": true, "sfx_alerts": true, "sfx_weather": true, "sfx_weather_volume": 0.5, "touch": "auto", "music_transition": "crossfade", "music_compose": "palette",
      "music_widget": true, "music_muted": false, "music_dock_voice": 0, "music_typing": true, "music_last_style": "4", "music_shuffle": "off", "music_shuffle_pool": "all",
      "streamer_mode": false, "capture_hide": "none", "calls_calm": "sound", "twitch_on": false, "twitch_channel": "", "twitch_commands": {}
    }
    """;

    public static string Dir
    {
        get
        {
            string b = Environment.GetEnvironmentVariable("APPDATA");
            if (string.IsNullOrEmpty(b)) b = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config");
            string d = Path.Combine(b, "DesktopPests");
            Directory.CreateDirectory(d);
            return d;
        }
    }

    public static string FilePath => Path.Combine(Dir, "settings.json");
    public static string UserPetsDir { get { var d = Path.Combine(Dir, "pets"); Directory.CreateDirectory(d); return d; } }

    public static void Load()
    {
        S = Defaults.DeepClone().AsObject();
        try
        {
            if (File.Exists(FilePath))
            {
                var saved = JsonNode.Parse(File.ReadAllText(FilePath))?.AsObject();
                if (saved != null)
                    foreach (var kv in saved) S[kv.Key] = kv.Value?.DeepClone();
            }
        }
        catch (Exception e) { Log.Error("settings: " + e.Message); }
    }

    static readonly JsonSerializerOptions Pretty = new() { WriteIndented = true, TypeInfoResolver = new System.Text.Json.Serialization.Metadata.DefaultJsonTypeInfoResolver() };
    static double lastSave;

    public static void Save()
    {
        try
        {
            string tmp = FilePath + ".tmp";
            File.WriteAllText(tmp, S.ToJsonString(Pretty));
            File.Move(tmp, FilePath, true);
            lastSave = Clock.Wall;
        }
        catch (Exception e) { Log.Error("save settings: " + e.Message); }
    }

    public static bool Bool(string k) => S[k] is JsonValue v && (v.TryGetValue(out bool b) ? b : v.TryGetValue(out double d) && d != 0);
    public static double Num(string k, double def = 0)
    {
        if (S[k] is JsonValue v)
        {
            if (v.TryGetValue(out double d)) return d;
            if (v.TryGetValue(out long l)) return l;
            if (v.TryGetValue(out bool b)) return b ? 1 : 0;
        }
        return def;
    }
    public static int Int(string k, int def = 0) => (int)Math.Round(Num(k, def));
    public static float F(string k, float def = 0) => (float)Num(k, def);
    public static string Str(string k, string def = "") => S[k] is JsonValue v && v.TryGetValue(out string s) ? s : def;
    public static bool IsNull(string k) => S[k] == null;
    public static void Set(string k, object v) { S[k] = v == null ? null : JsonValue.Create(v); }
    public static void SetNode(string k, JsonNode v) => S[k] = v;
    public static void Remove(string k) => S.Remove(k);

    public static List<string> StrList(string k)
    {
        var o = new List<string>();
        if (S[k] is JsonArray a) foreach (var n in a) if (n is JsonValue v && v.TryGetValue(out string s)) o.Add(s);
        return o;
    }
    public static void SetStrList(string k, IEnumerable<string> v)
    {
        var a = new JsonArray();
        foreach (var s in v) a.Add(s);
        S[k] = a;
    }

    public static JsonObject Obj(string k)
    {
        if (S[k] is not JsonObject o) { o = new JsonObject(); S[k] = o; }
        return o;
    }
}

/// <summary>Monotonic and wall clocks in seconds.</summary>
public static class Clock
{
    static readonly System.Diagnostics.Stopwatch sw = System.Diagnostics.Stopwatch.StartNew();
    public static double Now => Film ?? sw.Elapsed.TotalSeconds;
    /// <summary>Tests (filming): time advances by exactly one frame per frame, however long a frame takes.</summary>
    public static double? Film;
    public static double Wall => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;
}

public static class Log
{
    static readonly Dictionary<string, (DateTime at, int skipped)> recent = new();

    public static void Error(string msg)
    {
        // an error that repeats every frame is written once a minute, with a count of how many were skipped
        string key = msg.Length > 300 ? msg[..300] : msg;
        var now = DateTime.Now;
        if (recent.TryGetValue(key, out var r) && (now - r.at).TotalSeconds < 60) { recent[key] = (r.at, r.skipped + 1); return; }
        if (r.skipped > 0) msg += $"\n   (repeated {r.skipped} more times in the last minute)";
        recent[key] = (now, 0);
        if (recent.Count > 200) recent.Clear();
        Godot.GD.PrintErr(msg);
        try
        {
            string path = Path.Combine(Settings.Dir, "error.log");
            var fi = new FileInfo(path);
            if (fi.Exists && fi.Length > 512 * 1024) File.Move(path, Path.Combine(Settings.Dir, "error.old.log"), true);
            File.AppendAllText(path, now.ToString("yyyy-MM-dd HH:mm:ss ") + msg + "\n");
        }
        catch { }
    }
    public static void Info(string msg) => Godot.GD.Print(msg);
}

/// <summary>Random helpers matching the Python code's random.uniform / choice.</summary>
public static class Rng
{
    public static readonly Random R = new();
    public static float U(double a, double b) => (float)(a + (b - a) * R.NextDouble());
    public static float F() => (float)R.NextDouble();
    public static bool Chance(double p) => R.NextDouble() < p;
    public static T Pick<T>(IList<T> list) => list.Count == 0 ? default : list[R.Next(list.Count)];
    public static int Sign() => R.Next(2) == 0 ? -1 : 1;
}
