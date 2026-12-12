using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>One picture: a texture and how much it is zoomed when drawn. Keeps its pixels for hit tests.</summary>
public sealed class Frame
{
    public Texture2D Tex;
    public float Draw = 1;            // drawn size = texture size * Draw
    Image img;
    public Frame(Texture2D t, float draw) { Tex = t; Draw = draw; }
    public int W => (int)Math.Round(Tex.GetWidth() * Draw);
    public int H => (int)Math.Round(Tex.GetHeight() * Draw);
    public Image Img => img ??= Tex.GetImage();
    float? midTop;

    /// <summary>The highest visible pixel in the middle half of the frame (drawn pixels from its top): where
    /// something sitting on this pest's back or head rests. Tails and ears at the sides don't count.</summary>
    public float MidTop()
    {
        if (midTop is { } t) return t;
        var im = Img;
        float found = 0;
        if (im != null)
        {
            int iw = im.GetWidth(), ih = im.GetHeight();
            for (int y = 0; y < ih && found == 0; y++)
                for (int x = iw / 4; x < iw * 3 / 4; x++)
                    if (im.GetPixel(x, y).A > 0.5f) { found = y * Draw; break; }
        }
        midTop = found;
        return found;
    }

    /// <summary>Is (lx, ly), in drawn pixels from the top-left, on a visible pixel (with a little forgiveness)?</summary>
    public bool Hit(float lx, float ly, float forgive = 3)
    {
        var im = Img;
        if (im == null) return lx >= 0 && ly >= 0 && lx < W && ly < H;
        int f = (int)Math.Ceiling(forgive / Draw);
        int cx = (int)(lx / Draw), cy = (int)(ly / Draw);
        int iw = im.GetWidth(), ih = im.GetHeight();
        for (int dy = -f; dy <= f; dy += Math.Max(1, f))
            for (int dx = -f; dx <= f; dx += Math.Max(1, f))
            {
                int x = cx + dx, y = cy + dy;
                if (x >= 0 && y >= 0 && x < iw && y < ih && im.GetPixel(x, y).A > 0.1f) return true;
            }
        return false;
    }
}

/// <summary>Where art comes from: the built-in folders in the game (res://art/&lt;id&gt;), or pets you made from a
/// picture (%APPDATA%\DesktopPests\pets\&lt;id&gt;, read straight from disk).</summary>
public static class ArtFiles
{
    public static readonly string[] Order = { "jimothy", "raccoon", "possum", "rat", "cat", "crow", "magpie", "seagull", "bear", "spider", "dog" };
    static readonly Dictionary<string, Texture2D> texCache = new();

    public static string UserDir(string id) => Path.Combine(Settings.UserPetsDir, id);
    public static bool IsUser(string id) => File.Exists(Path.Combine(UserDir(id), "pet.json"));

    public static JsonObject Meta(string id)
    {
        try
        {
            string text = IsUser(id) ? File.ReadAllText(Path.Combine(UserDir(id), "pet.json"))
                                     : Godot.FileAccess.GetFileAsString($"res://art/{id}/pet.json");
            return JsonNode.Parse(text)?.AsObject() ?? new JsonObject();
        }
        catch (Exception e) { Log.Error($"pet.json {id}: {e.Message}"); return new JsonObject(); }
    }

    public static string SpeciesName(string id) => Meta(id)["name"]?.GetValue<string>() ?? Cap(id);
    public static string Cap(string s) => string.IsNullOrEmpty(s) ? s : char.ToUpper(s[0]) + s[1..];

    /// <summary>The built-in pests in their usual order, then yours.</summary>
    public static List<string> AvailablePests()
    {
        var builtIn = new List<string>();
        foreach (var d in DirAccess.GetDirectoriesAt("res://art"))
            if (!d.StartsWith("_") && Godot.FileAccess.FileExists($"res://art/{d}/pet.json")) builtIn.Add(d);
        builtIn = builtIn.OrderBy(d => Array.IndexOf(Order, d) is int i && i >= 0 ? i : 99).ThenBy(d => d).ToList();
        var mine = new List<string>();
        try
        {
            foreach (var p in Directory.GetDirectories(Settings.UserPetsDir))
            {
                var d = Path.GetFileName(p);
                if (!d.StartsWith("_") && !d.StartsWith(".") && !builtIn.Contains(d) && File.Exists(Path.Combine(p, "pet.json")))
                    mine.Add(d);
            }
        }
        catch { }
        mine.Sort(StringComparer.Ordinal);
        return builtIn.Concat(mine).ToList();
    }

    public static readonly (string id, string label)[] Styles = { ("pixel", "Pixel art"), ("painted", "Painted") };
    /// <summary>Pixel art is hidden for now: one style until there are artists for both. Its files and code stay,
    /// so turning this off brings the choice back.</summary>
    public const bool PixelHidden = true;

    /// <summary>A texture from res:// (imported) or from disk (a picture pet). Null if it doesn't exist.</summary>
    public static Texture2D Tex(string path)
    {
        if (texCache.TryGetValue(path, out var t)) return t;
        if (path.StartsWith("res://"))
            t = ResourceLoader.Exists(path) ? GD.Load<Texture2D>(path) : null;
        else if (File.Exists(path))
        {
            var im = Image.LoadFromFile(path);
            t = im != null ? ImageTexture.CreateFromImage(im) : null;
        }
        texCache[path] = t;
        return t;
    }

    public static bool Exists(string path) => path.StartsWith("res://") ? ResourceLoader.Exists(path) : File.Exists(path);
}

/// <summary>Frames for one pest (or the trash can, snacks, weather...) in the chosen art style.
/// Pixel art is one small picture per frame, drawn zoomed with crisp edges. Painted art is pre-rendered at a few
/// sizes and the nearest is used (or a smaller one zoomed 2x). Frames a style lacks fall back to pixel art.</summary>
public sealed class Sprites
{
    public readonly string Id;
    public JsonObject Meta;
    public readonly Dictionary<string, (float fps, string[] frames)> Anims = new();
    public string Style;
    public int Scale;
    public int W, H;
    public readonly Dictionary<(string, char), Frame> Images = new();
    readonly bool user;

    public Sprites(string id, int scale, string style = "pixel")
    {
        Id = id;
        user = ArtFiles.IsUser(id);
        Meta = ArtFiles.Meta(id);
        if (Meta["animations"] is JsonObject an)
            foreach (var kv in an)
            {
                var o = kv.Value.AsObject();
                Anims[kv.Key] = ((float)(o["fps"]?.GetValue<double>() ?? 4), o["frames"].AsArray().Select(f => f.GetValue<string>()).ToArray());
            }
        Style = style;
        Load(scale);
    }

    string Base => user ? ArtFiles.UserDir(Id) : $"res://art/{Id}";
    string PixelPath(string name, char d) => user ? Path.Combine(Base, "frames", $"{name}_{d}.png") : $"{Base}/pixel/{name}_{d}.png";

    int detail = 1;               // the style's pictures have this many times the pixels (drawn that much smaller)

    (string dir, int[] scales) StyleDir()
    {
        var tries = new List<string>();
        if (Style != "pixel") tries.Add(Style);
        tries.Add("_all");
        foreach (var st in tries)
        {
            string meta = user ? Path.Combine(Base, "styles", st, "style.json") : $"{Base}/{st}/style.json";
            try
            {
                string text = user ? (File.Exists(meta) ? File.ReadAllText(meta) : null)
                                   : (Godot.FileAccess.FileExists(meta) ? Godot.FileAccess.GetFileAsString(meta) : null);
                if (text == null) continue;
                var js = JsonNode.Parse(text);
                var arr = js?["scales"]?.AsArray();
                if (arr == null || arr.Count == 0) continue;
                detail = js["detail"] is JsonValue dv && dv.TryGetValue(out int dd) && dd > 0 ? dd : 1;
                string dir = user ? Path.Combine(Base, "styles", st, "frames") : $"{Base}/{st}";
                return (dir, arr.Select(v => v.GetValue<int>()).ToArray());
            }
            catch { }
        }
        return (null, null);
    }

    public void Load(int scale, string style = null)
    {
        if (style != null) Style = style;
        detail = 1;
        var (sdir, scales) = StyleDir();
        int zoom = 1;
        if (sdir != null)
        {
            var divisors = scales.Where(v => scale % v == 0 && scale / v <= 3).ToList();
            if (!scales.Contains(scale) && divisors.Count > 0)
                zoom = scale / divisors.Max();
            else
                scale = scales.OrderBy(v => Math.Abs(v - scale)).ThenBy(v => -v).First();
        }
        Scale = scale;
        var fs = Meta["frame_size"]?.AsArray();
        int fw = fs != null ? fs[0].GetValue<int>() : 40, fh = fs != null ? fs[1].GetValue<int>() : 32;
        W = fw * scale; H = fh * scale;
        Images.Clear();
        foreach (var a in Anims.Values)
            foreach (var name in a.frames)
                foreach (char d in "rl")
                {
                    if (Images.ContainsKey((name, d))) continue;
                    Frame f = null;
                    if (sdir != null)
                    {
                        string sp = user ? Path.Combine(sdir, (scale / zoom).ToString(), $"{name}_{d}.png") : $"{sdir}/{scale / zoom}/{name}_{d}.png";
                        var t = ArtFiles.Tex(sp);
                        if (t != null) f = new Frame(t, zoom / (float)detail);
                        else if (d == 'l' && Images.TryGetValue((name, 'r'), out var rf) && Math.Abs(rf.Draw - zoom / (float)detail) < 0.001f &&
                                 ArtFiles.Exists(sp[..^6] + "_r.png"))
                            f = rf;                    // one-way frames (containers)
                    }
                    if (f == null)
                    {
                        var t = ArtFiles.Tex(PixelPath(name, d));
                        if (t == null && d == 'l') t = ArtFiles.Tex(PixelPath(name, 'r'));
                        if (t != null) f = new Frame(t, scale);
                    }
                    if (f != null) Images[(name, d)] = f;
                }
    }

    public Frame Get(string name, char facing)
    {
        if (Images.TryGetValue((name, facing), out var f)) return f;
        if (Images.TryGetValue((name, facing == 'r' ? 'l' : 'r'), out f)) return f;
        return Images.Values.FirstOrDefault();
    }

    public bool Has(string name) => Images.ContainsKey((name, 'r')) || Images.ContainsKey((name, 'l'));

    public JsonNode M(string key) => Meta[key];
    public string MStr(string key, string def) => Meta[key] is JsonValue v && v.TryGetValue(out string s) ? s : def;
    public bool MBool(string key, bool def) => Meta[key] is JsonValue v && v.TryGetValue(out bool b) ? b : def;
    public double MNum(string key, double def) => Meta[key] is JsonValue v && v.TryGetValue(out double d) ? d : def;
    public float Speed(string key, float def = 100) => Meta["speeds"]?[key] is JsonValue v && v.TryGetValue(out double d) ? (float)d : def;
}

public sealed class Anim
{
    readonly Sprites s;
    public string Name;
    public int I;
    public double T;
    public double Rate = 1;               // speeds an animation up or down (the DJ dog bobbing to the music's tempo)
    public Anim(Sprites s) { this.s = s; }

    public void Play(string name, bool restart = false)
    {
        if (!s.Anims.ContainsKey(name))
        {
            if (name == "dangle" || name == "alert" || name == "happy" || name == "stand" || name == "hold" || name == "peck" ||
                name == "fly" || name == "run" || name == "sleep" || name == "dead")
                name = s.Anims.ContainsKey("idle") ? "idle" : s.Anims.Keys.First();
            else if (!s.Anims.ContainsKey(name)) name = s.Anims.Keys.First();
        }
        if (name != Name || restart) { Name = name; I = 0; T = 0; Rate = 1; }
    }

    public void Step(double dt)
    {
        var a = s.Anims[Name];
        T += dt;
        double per = 1.0 / Math.Max(0.001, a.fps * Rate);
        while (T >= per) { T -= per; I = (I + 1) % a.frames.Length; }
    }

    public Frame Image(char facing)
    {
        var a = s.Anims[Name];
        return s.Get(a.frames[I % a.frames.Length], facing);
    }
}
