using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

/// <summary>Draws thousands of small sprites cheaply: one MultiMesh per texture, refilled every frame.</summary>
public sealed class Batcher
{
    sealed class Run
    {
        public MultiMeshInstance2D Inst;
        public MultiMesh Mm;
        public float[] Buf = new float[12 * 64];
        public int N;
    }

    readonly Node2D parent;
    readonly Dictionary<Texture2D, Run> runs = new();
    static ArrayMesh quad;

    public Batcher(Node2D parent) { this.parent = parent; }

    static ArrayMesh Quad()
    {
        if (quad != null) return quad;
        var a = new Godot.Collections.Array();
        a.Resize((int)Mesh.ArrayType.Max);
        a[(int)Mesh.ArrayType.Vertex] = new Vector2[] { new(-0.5f, -0.5f), new(0.5f, -0.5f), new(0.5f, 0.5f), new(-0.5f, 0.5f) };
        a[(int)Mesh.ArrayType.TexUV] = new Vector2[] { new(0, 0), new(1, 0), new(1, 1), new(0, 1) };
        a[(int)Mesh.ArrayType.Index] = new int[] { 0, 1, 2, 0, 2, 3 };
        quad = new ArrayMesh();
        quad.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, a);
        return quad;
    }

    Run Get(Texture2D t)
    {
        if (runs.TryGetValue(t, out var r)) return r;
        r = new Run();
        r.Mm = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform2D, UseColors = true, Mesh = Quad(), InstanceCount = 0 };
        r.Inst = new MultiMeshInstance2D { Multimesh = r.Mm, Texture = t };
        parent.AddChild(r.Inst);
        runs[t] = r;
        return r;
    }

    /// <summary>Queue a sprite: (cx, cy) is its centre, (w, h) its drawn size, a its opacity.</summary>
    public void Add(Texture2D t, float cx, float cy, float w, float h, float a = 1f, float rot = 0f)
    {
        if (t == null) return;
        var r = Get(t);
        if (r.N * 12 + 12 > r.Buf.Length) Array.Resize(ref r.Buf, r.Buf.Length * 2);
        int i = r.N++ * 12;
        float c = 1, s = 0;
        if (rot != 0) { c = MathF.Cos(rot); s = MathF.Sin(rot); }
        var b = r.Buf;
        b[i] = c * w; b[i + 1] = -s * h; b[i + 2] = 0; b[i + 3] = cx;
        b[i + 4] = s * w; b[i + 5] = c * h; b[i + 6] = 0; b[i + 7] = cy;
        b[i + 8] = 1; b[i + 9] = 1; b[i + 10] = 1; b[i + 11] = a;
    }

    /// <summary>A frame anchored like Tk: "nw", "n", "ne", "w", "center", "e", "sw", "s", "se".</summary>
    public void Add(Frame f, float x, float y, string anchor = "center", float a = 1f)
    {
        if (f == null) return;
        float w = f.W, h = f.H;
        float cx = anchor.Contains('w') ? x + w / 2 : anchor.Contains('e') ? x - w / 2 : x;
        float cy = anchor.StartsWith('n') ? y + h / 2 : anchor.StartsWith('s') ? y - h / 2 : y;
        Add(f.Tex, MathF.Round(cx - w / 2) + w / 2, MathF.Round(cy - h / 2) + h / 2, w, h, a);
    }

    public void Begin() { foreach (var r in runs.Values) r.N = 0; }

    public void End()
    {
        foreach (var r in runs.Values)
        {
            int cap = r.Buf.Length / 12;
            if (r.Mm.InstanceCount != cap) r.Mm.InstanceCount = cap;
            if (r.N > 0) RenderingServer.MultimeshSetBuffer(r.Mm.GetRid(), r.Buf);
            r.Mm.VisibleInstanceCount = r.N;
        }
    }

    public int Count { get { int n = 0; foreach (var r in runs.Values) n += r.N; return n; } }

    public void Free()
    {
        foreach (var r in runs.Values) r.Inst.QueueFree();
        runs.Clear();
    }
}

/// <summary>The weather's sprites in the current art style: crisp pixel art zoomed up like the pests, or painted
/// sprites at the nearest painted scale. Big see-through ones (clouds, fog) only come at painted scales 2 and 3
/// and are zoomed for larger sizes.</summary>
public sealed class WeatherArt
{
    string key;
    readonly Dictionary<string, Frame> cache = new();
    public string Style = "pixel";
    public float[] Slants = { 0f, 0.15f, 0.3f, 0.45f, 0.6f };
    HashSet<string> big = new();
    int scale;
    int[] smallScales = { 2, 3, 4, 6 }, bigScales = { 2, 3 };

    public void Load(string style, int sc)
    {
        if (key == style + sc) return;
        key = style + sc;
        cache.Clear();
        var meta = ArtFiles.Meta("_weather");
        if (meta["slants"] is System.Text.Json.Nodes.JsonArray sa) Slants = System.Linq.Enumerable.ToArray(System.Linq.Enumerable.Select(sa, v => (float)v.GetValue<double>()));
        big = meta["big"] is System.Text.Json.Nodes.JsonArray ba ? new HashSet<string>(System.Linq.Enumerable.Select(ba, v => v.GetValue<string>())) : new();
        scale = sc;
        Style = style == "pixel" ? "pixel" : "painted";
        if (Style != "pixel")
        {
            try
            {
                var sj = System.Text.Json.Nodes.JsonNode.Parse(Godot.FileAccess.GetFileAsString("res://art/_weather/painted/style.json"));
                if (sj?["scales"] is System.Text.Json.Nodes.JsonArray s1) smallScales = System.Linq.Enumerable.ToArray(System.Linq.Enumerable.Select(s1, v => v.GetValue<int>()));
                if (sj?["big_scales"] is System.Text.Json.Nodes.JsonArray s2) bigScales = System.Linq.Enumerable.ToArray(System.Linq.Enumerable.Select(s2, v => v.GetValue<int>()));
            }
            catch { }
        }
    }

    (int ps, int zoom) Pick(int[] scales)
    {
        (int, int) best = (scales[0], 1);
        int bd = int.MaxValue;
        foreach (var ps in scales)
            for (int z = 1; z <= 3; z++)
            {
                int d = Math.Abs(ps * z - scale) * 10 + z;
                if (d < bd) { bd = d; best = (ps, z); }
            }
        return best;
    }

    public Frame Get(string name)
    {
        if (cache.TryGetValue(name, out var f)) return f;
        Texture2D t;
        float zoom;
        if (Style == "pixel") { t = ArtFiles.Tex($"res://art/_weather/pixel/{name}.png"); zoom = scale; }
        else
        {
            var (ps, z) = Pick(big.Contains(name) ? bigScales : smallScales);
            t = ArtFiles.Tex($"res://art/_weather/painted/{ps}/{name}.png");
            zoom = z;
        }
        f = t != null ? new Frame(t, zoom) : null;
        cache[name] = f;
        return f;
    }
}
