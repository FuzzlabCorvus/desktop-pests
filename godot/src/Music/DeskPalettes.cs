using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>Desktop Pests' own music palettes: each is one of AMELIA's palettes (its "base") with settings on top.
/// They live in a file, not in code, so they can be designed by ear in the Sound studio (the AMELIA panel connected
/// to the app). The app ships music/palettes.json; saving from the studio writes a copy to
/// %APPDATA%\DesktopPests\palettes.json, which then wins (copy it into the repo to ship it).</summary>
public static class DeskPalettes
{
    public sealed class Entry
    {
        public string Name = "";
        public int Base;                          // AMELIA's palette 0 Glass .. 10 Lo-Fi
        public string Set = "";                   // "name value;name value"
        public List<(string name, string value)> Settings() =>
            Set.Split(';', StringSplitOptions.RemoveEmptyEntries).Select(p => p.Trim().Split(' ', 2))
               .Where(kv => kv.Length == 2).Select(kv => (kv[0], kv[1].Trim())).ToList();
        public int Count => Settings().Count;
    }

    static List<Entry> list;
    public static string UserPath => Path.Combine(DesktopPests.Settings.Dir, "palettes.json");
    public const string ShippedPath = "res://music/palettes.json";
    public static bool UsingUserCopy => File.Exists(UserPath);

    public static List<Entry> All
    {
        get
        {
            if (list == null) Load();
            return list;
        }
    }

    public static void Load()
    {
        list = null;
        try
        {
            string text = File.Exists(UserPath) ? File.ReadAllText(UserPath) : ReadRes(ShippedPath);
            if (text != null) list = Parse(text);
        }
        catch (Exception e) { Log.Error("palettes: " + e.Message); }
        if (list == null || list.Count == 0)                   // AMELIA's own, as they are
        {
            list = new List<Entry>();
            int n = AmeliaLib.Available ? AmeliaLib.amelia_palette_count() : 0;
            for (int i = 0; i < n; i++) list.Add(new Entry { Name = AmeliaLib.PaletteName(i), Base = i });
        }
    }

    static string ReadRes(string path)
    {
        using var f = Godot.FileAccess.Open(path, Godot.FileAccess.ModeFlags.Read);
        return f?.GetAsText();
    }

    static List<Entry> Parse(string text)
    {
        var doc = JsonNode.Parse(text) as JsonObject;
        var o = new List<Entry>();
        if (doc?["palettes"] is JsonArray a)
            foreach (var n in a)
                if (n is JsonObject p && p["name"]?.GetValue<string>() is { Length: > 0 } name)
                    o.Add(new Entry { Name = name, Base = p["base"]?.GetValue<int>() ?? 0, Set = p["set"]?.GetValue<string>() ?? "" });
        return o;
    }

    public static string Save()
    {
        var doc = JsonNode.Parse(ReadRes(ShippedPath) ?? "{}") as JsonObject ?? new JsonObject();
        doc["version"] = 1;
        doc["palettes"] = new JsonArray(All.Select(e => (JsonNode)new JsonObject { ["name"] = e.Name, ["base"] = e.Base, ["set"] = e.Set }).ToArray());
        Directory.CreateDirectory(DesktopPests.Settings.Dir);
        File.WriteAllText(UserPath, doc.ToJsonString(new JsonSerializerOptions { WriteIndented = true }) + "\n");
        return UserPath;
    }

    /// <summary>Back to the palettes that ship with the app (your saved copy is kept as palettes.old.json).</summary>
    public static void Revert()
    {
        if (File.Exists(UserPath)) File.Move(UserPath, Path.Combine(DesktopPests.Settings.Dir, "palettes.old.json"), true);
        Load();
    }

    static HashSet<string> shipped;
    /// <summary>The names of the palettes the app ships, to tell them from ones saved from the AMELIA panel.</summary>
    public static HashSet<string> ShippedNames()
    {
        if (shipped != null) return shipped;
        shipped = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        try { var t = ReadRes(ShippedPath); if (t != null) foreach (var e in Parse(t)) shipped.Add(e.Name); } catch { }
        return shipped;
    }

    public static int IndexOf(string name)
    {
        var a = All;
        for (int i = 0; i < a.Count; i++) if (string.Equals(a[i].Name, name, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    /// <summary>Everything an entry sets: its AMELIA palette's settings, then its own on top.</summary>
    public static List<(string name, string value)> Combined(int i)
    {
        var a = All;
        if (i < 0 || i >= a.Count) return new();
        var d = new Dictionary<string, string>();
        foreach (var (k, v) in AmeliaLib.PaletteSettings(a[i].Base)) d[k] = v;
        foreach (var (k, v) in a[i].Settings()) d[k] = v;
        return d.Select(kv => (kv.Key, kv.Value)).ToList();
    }

    public static double? Value(int i, string name) =>
        Combined(i).Where(kv => kv.name == name).Select(kv => double.TryParse(kv.value, NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : (double?)null).FirstOrDefault();
}
