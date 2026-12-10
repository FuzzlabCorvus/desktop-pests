using System;
using Godot;

namespace DesktopPests;

/// <summary>Rain drawn on the GPU as instanced streaks with real transparency: three depths (far drops short,
/// faint and slow; near ones long and brighter), slanted by the wind, stopping on window tops and the ground
/// with a small splash. The simulation runs in C# (cheap: ~10k drops in well under a millisecond) and the
/// whole layer is handed to the GPU in one buffer per frame.</summary>
public partial class Rain : Node2D
{
    public Roofs Roofs;
    public float Amount = 1f;        // 0 = off, 1 = steady rain, 2 = downpour
    public float Wind = 0.18f;       // sideways pixels per pixel of fall
    public int Seed = 1;

    const int MaxDrops = 9000, MaxSplash = 1800;
    static readonly float[] LayerSpeed = { 650, 1000, 1500 };         // px/s
    static readonly float[] LayerLen = { 14, 26, 46 };
    static readonly float[] LayerAlpha = { 0.34f, 0.50f, 0.70f };
    static readonly float[] LayerWidth = { 1.0f, 1.3f, 1.7f };
    static readonly float[] LayerShare = { 0.45f, 0.35f, 0.20f };

    struct Drop { public float X, Y, Vy, Len, A, W; public byte Layer; public bool Live; }
    struct Bit { public float X, Y, Vx, Vy, Life, Max, Size; }

    Drop[] drops = new Drop[MaxDrops];
    Bit[] bits = new Bit[MaxSplash];
    int bitHead;
    float[] dropBuf, bitBuf;
    MultiMesh dropMesh, bitMesh;
    Random rnd;
    public int LiveDrops, Landed;

    public override void _Ready()
    {
        rnd = new Random(Seed);
        dropMesh = MakeMultiMesh(MaxDrops, MakeQuad(), out var dropInst, StreakTexture());
        bitMesh = MakeMultiMesh(MaxSplash, MakeQuad(), out var bitInst, DotTexture());
        AddChild(dropInst);
        AddChild(bitInst);
        dropBuf = new float[MaxDrops * 12];
        bitBuf = new float[MaxSplash * 12];
        for (int i = 0; i < MaxDrops; i++) Spawn(ref drops[i], true);
    }

    static MultiMesh MakeMultiMesh(int n, Mesh mesh, out MultiMeshInstance2D inst, Texture2D tex)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform2D,
            UseColors = true,
            Mesh = mesh,
            InstanceCount = n,
            VisibleInstanceCount = 0,
        };
        inst = new MultiMeshInstance2D { Multimesh = mm, Texture = tex, TextureFilter = TextureFilterEnum.Linear };
        return mm;
    }

    /// <summary>A unit quad, centred, top edge at -0.5, with UVs that run top to bottom.</summary>
    static ArrayMesh MakeQuad()
    {
        var a = new Godot.Collections.Array();
        a.Resize((int)Mesh.ArrayType.Max);
        a[(int)Mesh.ArrayType.Vertex] = new Vector2[] { new(-0.5f, -0.5f), new(0.5f, -0.5f), new(0.5f, 0.5f), new(-0.5f, 0.5f) };
        a[(int)Mesh.ArrayType.TexUV] = new Vector2[] { new(0, 0), new(1, 0), new(1, 1), new(0, 1) };
        a[(int)Mesh.ArrayType.Index] = new int[] { 0, 1, 2, 0, 2, 3 };
        var m = new ArrayMesh();
        m.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, a);
        return m;
    }

    /// <summary>A thin streak: faint tail at the top, brightest just above the head at the bottom.</summary>
    static ImageTexture StreakTexture()
    {
        const int w = 4, h = 64;
        var img = Image.CreateEmpty(w, h, false, Image.Format.Rgba8);
        for (int y = 0; y < h; y++)
        {
            float t = y / (float)(h - 1);
            float a = Mathf.Pow(t, 1.6f) * (t > 0.92f ? (1 - t) / 0.08f : 1f);
            for (int x = 0; x < w; x++)
            {
                float edge = x == 0 || x == w - 1 ? 0.35f : 1f;
                img.SetPixel(x, y, new Color(0.84f, 0.90f, 1f, Mathf.Clamp(a * edge, 0, 1)));
            }
        }
        return ImageTexture.CreateFromImage(img);
    }

    static ImageTexture DotTexture()
    {
        const int s = 8;
        var img = Image.CreateEmpty(s, s, false, Image.Format.Rgba8);
        for (int y = 0; y < s; y++)
            for (int x = 0; x < s; x++)
            {
                float d = new Vector2(x - 3.5f, y - 3.5f).Length() / 3.5f;
                img.SetPixel(x, y, new Color(0.88f, 0.93f, 1f, Mathf.Clamp(1 - d * d, 0, 1)));
            }
        return ImageTexture.CreateFromImage(img);
    }

    float R() => (float)rnd.NextDouble();

    void Spawn(ref Drop d, bool anywhere)
    {
        float r = R();
        byte layer = (byte)(r < LayerShare[0] ? 0 : r < LayerShare[0] + LayerShare[1] ? 1 : 2);
        float w = Roofs?.Width ?? 1920, g = Roofs?.Ground ?? 1080;
        float slack = Mathf.Abs(Wind) * g;                                        // so slanted rain still covers the far side
        d.Layer = layer;
        d.Vy = LayerSpeed[layer] * (0.85f + 0.3f * R());
        d.Len = LayerLen[layer] * (0.7f + 0.6f * R());
        d.A = LayerAlpha[layer] * (0.6f + 0.4f * R());
        d.W = LayerWidth[layer];
        d.X = Wind > 0 ? R() * (w + slack) - slack : R() * (w + slack);
        d.Y = anywhere ? R() * g : -d.Len - R() * 200;
        d.Live = true;
    }

    public override void _Process(double delta)
    {
        float dt = (float)Math.Min(delta, 0.05);
        if (Roofs == null) return;
        int want = (int)(Mathf.Clamp(Amount, 0, 2) * 3500);
        int n = Math.Min(MaxDrops, want);
        int k = 0;
        LiveDrops = 0;
        for (int i = 0; i < MaxDrops; i++)
        {
            ref Drop d = ref drops[i];
            if (i >= n) { if (d.Live && d.Y > 0) d.Live = false; continue; }
            if (!d.Live) Spawn(ref d, false);
            float dy = d.Vy * dt;
            float nx = d.X + Wind * dy, ny = d.Y + dy;
            float roof = Roofs.At(nx);
            if (ny >= roof && d.Y < roof + 2 && roof > 0)
            {
                Splash(nx, roof, d.Layer);
                Landed++;
                Spawn(ref d, false);
                continue;
            }
            if (ny > Roofs.Ground + 40 || Roofs.Sheltered(nx, ny - d.Len * 0.3f))
            {
                Spawn(ref d, false);                       // started under a window (it moved over it): just respawn
                continue;
            }
            d.X = nx; d.Y = ny;
            if (d.Y + 0 < -d.Len) continue;                // still above the top edge
            Write(dropBuf, k++, d.X, d.Y - d.Len * 0.5f, d.W, d.Len, Mathf.Atan2(-Wind, 1), d.A);
            LiveDrops++;
        }
        dropMesh.Buffer = dropBuf;
        dropMesh.VisibleInstanceCount = k;

        int b = 0;
        for (int i = 0; i < MaxSplash; i++)
        {
            ref Bit s = ref bits[i];
            if (s.Life <= 0) continue;
            s.Life -= dt;
            s.Vy += 1400 * dt;
            s.X += s.Vx * dt; s.Y += s.Vy * dt;
            float a = Mathf.Clamp(s.Life / s.Max, 0, 1) * 0.55f;
            Write(bitBuf, b++, s.X, s.Y, s.Size, s.Size, 0, a);
        }
        bitMesh.Buffer = bitBuf;
        bitMesh.VisibleInstanceCount = b;
    }

    void Splash(float x, float y, int layer)
    {
        int n = layer == 2 ? 3 : layer == 1 ? 2 : 1;
        for (int j = 0; j < n; j++)
        {
            ref Bit s = ref bits[bitHead];
            bitHead = (bitHead + 1) % MaxSplash;
            s.X = x; s.Y = y - 1;
            s.Vx = (R() - 0.5f) * 160 + Wind * 120;
            s.Vy = -(90 + R() * 160) * (0.6f + 0.25f * layer);
            s.Max = s.Life = 0.18f + R() * 0.2f;
            s.Size = 1.6f + layer * 0.7f + R();
        }
    }

    /// <summary>One instance: a quad scaled to (w, h), turned by angle, centred on (x, y).</summary>
    static void Write(float[] buf, int i, float x, float y, float w, float h, float angle, float alpha)
    {
        float c = Mathf.Cos(angle), s = Mathf.Sin(angle);
        int o = i * 12;
        // Transform2D rows: [x.x, y.x, pad, origin.x], [x.y, y.y, pad, origin.y]
        buf[o + 0] = c * w; buf[o + 1] = -s * h; buf[o + 2] = 0; buf[o + 3] = x;
        buf[o + 4] = s * w; buf[o + 5] = c * h; buf[o + 6] = 0; buf[o + 7] = y;
        buf[o + 8] = 1; buf[o + 9] = 1; buf[o + 10] = 1; buf[o + 11] = alpha;
    }
}
