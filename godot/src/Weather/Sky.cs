using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using Godot;

namespace DesktopPests;

/// <summary>Draws a Node2D's contents with a callback (shapes: settled snow, water sheets, ripples).</summary>
public partial class ShapeNode : Node2D
{
    public Action<ShapeNode> DrawFn;
    public override void _Draw() => DrawFn?.Invoke(this);
}

/// <summary>Weather effects over the whole screen (each monitor's work area), click-through, in a window of
/// their own: behind the pests, and either over your windows too (with "In front of everything" and the
/// weather in front) or only on the desktop.
///
/// Rain falls in up to four depths (far drops short, dim and slow; near ones long and bright), in curtains that
/// drift across the screen, slanted by the real wind (or yours), with crown splashes and spray where it lands
/// and drops running down the glass. Snow falls in four depths too, carried by gusts with a bit of inertia, big
/// flakes tumbling, and piles up on the taskbar and window tops. Hail bounces. Leaves and petals blow past and
/// settle on window ledges. (Fog and clouds are switched off for now: CloudsAndFog.) Frost creeps in from the corners. Never any lightning.
/// Calm mode halves everything. Only window positions are ever read, never their titles or contents.</summary>
public sealed partial class SkyLayer
{
    enum K { Rain, Snow, Hail, Glass, Drift, Frost, Leaf, Petal }

    sealed class P
    {
        public K T;
        public int Layer, V, Fr, Bounced, Stage;
        public float X, Y, Vx, Vy, R, Ph, Ph2, F, Amp, Spin, Spins, Wait, Run, Ran, Trail, Base, Pw, Phh;
        public bool Tumble, Fall, HasY;
        public string Name, BaseName, Corner;
    }

    sealed class Pool
    {
        public double Until, Start;
        public float X, Y, Vx, Vy, Floor, Bottom, Top, Size, Wait, Side;
        public Rill Rill;
        public int Fr;
        public string Img, Phase;
        public IntPtr Hw;
    }

    /// <summary>The wet trail a drip leaves down a window's side (relative to the window, so it moves with it).</summary>
    sealed class Rill { public IntPtr Hw; public bool Right; public float Y0, Y1, W; public double Dry; public int Seed; }

    sealed class Settled { public IntPtr Hw; public float Dx, Dy; public string Name; public double Until; }
    sealed class Clump { public float X, Y, Vy, R; }

    sealed class Strip
    {
        public readonly Dictionary<IntPtr, ShapeNode> WinNodes = new();     // each window's water on a layer of its own
        public Overlay Ov;
        public bool OwnWindow = true;
        public Area Area;
        public float W, H, Gx, Gy;
        public readonly List<P> Parts = new();
        public readonly Dictionary<string, List<Pool>> Pools = new();
        public double T;
        public Random R;
        public float Kf, Amount, Speed, Wind, Gust;
        public Dictionary<int, List<(float t, float b, float l, float r, IntPtr hw)>> Cols = new();
        public readonly List<Clump> Extra = new();
        public readonly List<Settled> SettledItems = new();
        public (float[] bumps, float max, float grow, double next, Vector2[] pts)? Pile;
        public int RainBin = -1;
        public float[] Curtain;
        public bool Drizzle, Shown = true;
        public List<Area> Holes;
        public Node2D Root;
        public Batcher BFrost, BDrift, BParts, BPools, BWin;
        public ShapeNode SPile, SPools, SWin;
        public LandingView Landing;
        public readonly List<Rill> Rills = new();
    }

    /// <summary>"Show where the rain lands": every window the weather knows about (outlined) and the parts of
    /// their top edges it lands on (bright). For checking the weather lines up with the windows, on any monitor.</summary>
    public static bool ShowLanding;

    public sealed partial class LandingView : Node2D
    {
        public readonly List<Rect2> Boxes = new();
        public readonly List<(Vector2 a, Vector2 b)> Edges = new();
        public override void _Draw()
        {
            foreach (var r in Boxes) DrawRect(r, new Color(1f, 0.55f, 0.2f, 0.9f), false, 2);
            foreach (var (a, b) in Edges) DrawLine(a, b, new Color(0.3f, 0.9f, 1f, 1f), 4);
        }
    }

    void Landing(Strip st)
    {
        if (Near) return;
        if (!ShowLanding)
        {
            if (st.Landing != null) { st.Landing.QueueFree(); st.Landing = null; }
            return;
        }
        if (st.Landing == null || !GodotObject.IsInstanceValid(st.Landing))
        {
            st.Landing = new LandingView { Name = "Landing", ZIndex = 100 };
            st.Root.AddChild(st.Landing);
        }
        var v = st.Landing;
        v.Boxes.Clear(); v.Edges.Clear();
        foreach (var (hw, l, t, r, b) in Wins)
        {
            if (r < st.Gx || l > st.Gx + st.W || b < st.Gy || t > st.Gy + st.H) continue;
            v.Boxes.Add(new Rect2(l - st.Gx, t - st.Gy, r - l, b - t));
            if (exposed.TryGetValue(hw, out var segs))
                foreach (var (x0, x1) in segs) v.Edges.Add((new Vector2(x0 - st.Gx, t - st.Gy), new Vector2(x1 - st.Gx, t - st.Gy)));
        }
        v.QueueRedraw();
    }

    const int ColW = 24;
    const float Headroom = 2f;      // Godot draws far more particles than Tk could: twice the rain and snow
    static readonly Dictionary<string, float[]> RainShares = new() { ["flat"] = new[] { 0f, 0f, 0.7f, 0.3f }, ["normal"] = new[] { 0.38f, 0.3f, 0.22f, 0.1f }, ["deep"] = new[] { 0.5f, 0.27f, 0.15f, 0.08f } };
    static readonly Dictionary<string, float> DepthTotal = new() { ["flat"] = 0.55f, ["normal"] = 1f, ["deep"] = 1.35f };
    static readonly float[] RainSpeed = { 0.72f, 0.92f, 1.18f, 1.45f };
    static readonly Dictionary<string, float[]> SnowShares = new() { ["flat"] = new[] { 0f, 0.25f, 0.5f, 0.25f }, ["normal"] = new[] { 0.4f, 0.3f, 0.2f, 0.1f }, ["deep"] = new[] { 0.5f, 0.27f, 0.15f, 0.08f } };
    static readonly float[] SnowSpeed = { 0.042f, 0.06f, 0.085f, 0.115f };
    static readonly string[] LookKeys = { "weather_frost", "weather_rain_look", "weather_amount", "weather_speed", "weather_wind_mode", "weather_wind", "weather_depth",
        "weather_clouds", "weather_splashes", "weather_glass", "weather_pile", "mix_fog", "mix_wind", "mix_leaves", "mix_petals", "style", "weather_windows", "topmost", "weather_front" };

    readonly App app;
    public readonly bool Near;
    readonly List<Strip> strips = new();
    string sig;
    public bool Battery;
    double nextPower, nextPoll, nextDecay, nextCover;
    readonly WeatherArt art = new();
    // window-aware weather (positions only)
    public List<(IntPtr hw, float l, float t, float r, float b)> Wins = new();
    readonly Dictionary<IntPtr, (float l, float t, float r, float b)> rects = new();
    readonly Dictionary<IntPtr, List<(float x0, float x1)>> exposed = new();
    readonly Dictionary<IntPtr, float[]> piles = new();
    readonly Dictionary<IntPtr, float> wet = new();
    readonly Dictionary<IntPtr, Film> films = new();
    readonly Dictionary<IntPtr, float> cornerR = new();

    /// <summary>The window's top-corner rounding (the water wraps round it), looked up once per window read.</summary>
    float CornerR(IntPtr hw)
    {
        if (cornerR.TryGetValue(hw, out var r)) return r;
        r = Win32.IsWindows && FakeWindows == null ? Win32.CornerRadius(hw) : 8 * FilmK;
        cornerR[hw] = r;
        return r;
    }

    /// <summary>The water lying along a window's top edge: a row of little columns of water (heights in screen
    /// pixels) that flows like shallow water. Drops landing make mounds that spread in ripples and merge; thin water
    /// won't creep onto a dry edge until enough has gathered, so it sits in beads and puddles; a window dragged
    /// sideways sloshes it; it runs off the corners (the drips) and dries when the rain stops.</summary>
    sealed class Film
    {
        public float[] H, F;          // water height per column; flow between column i and i+1
        public float D;               // column width (px)
        public float LastL, Vx;       // for sloshing when the window moves
        public Film(int n, float d) { H = new float[n]; F = new float[Math.Max(0, n - 1)]; D = d; }
    }
    public static List<(IntPtr, float, float, float, float)> FakeWindows;      // tests: windows on a machine without any

    public SkyLayer(App app, bool near) { this.app = app; Near = near; }

    int Sc => app.Scale;
    public bool HasStrips => strips.Count > 0;
    /// <summary>For the weather sounds: whether any weather is on screen, how much rain or snow there is (the
    /// amount setting), the wind's strength (0..1) and the gust right now (about 0.4..1.6, the same gusts that push
    /// the rain and snow on screen). Null when nothing is showing.</summary>
    public (float amount, float wind, float gust)? Air()
    {
        var st = strips.FirstOrDefault(s => s.Shown);
        if (st == null) return null;
        float tf = (float)st.T;
        float gust = 1f + st.Gust * (0.5f + 0.5f * MathF.Sin(tf * 0.35f)) * MathF.Sin(tf * 0.9f + 1.3f);
        return (st.Amount, Math.Min(1, Math.Abs(st.Wind) / 0.6f), gust);
    }

    public IEnumerable<IntPtr> Hwnds => strips.Where(s => s.OwnWindow).Select(s => s.Ov.Hwnd);

    List<Area> Areas() => app.MultiMonitor() ? app.Monitors.ToList() : new List<Area> { app.Primary };

    bool Wanted()
    {
        if (app.Snoozed() || app.Quitting) return false;
        var wx = app.Weather.Now();
        if (wx == null || !Settings.Bool("weather_sky")) return false;
        if (Near) return Settings.Bool("weather_near");
        return true;
    }

    /// <summary>Clouds and fog are off for now (their look is being redone); the code stays for when they return.
    /// Foggy and cloudy weather still change what the pests say and the music.</summary>
    public const bool CloudsAndFog = false;

    public bool OnTop => Near || (Settings.Bool("topmost") && Settings.Bool("weather_front"));
    /// <summary>Draw into the pests' own overlay (behind the pests) instead of a window of its own.</summary>
    public bool SharedOverlay => Main.Args.ContainsKey("sky-in-overlay") && !Near;

    string Signature()
    {
        var wx = app.Weather.Now();
        string w = wx == null ? "none" : $"{wx.Kind},{wx.Windy},{Math.Round(wx.Intensity, 1)},{wx.Night},{wx.Hot},{wx.Hail},{wx.Petals},{wx.Cold},{wx.Temp},{wx.WindX:0.0}";
        string look = string.Join(",", LookKeys.Select(k => Settings.S[k]?.ToJsonString() ?? "null"));
        return string.Join("|", Areas().Select(a => a.ToString())) + $"|{Sc}|{w}|{Settings.Bool("calm")}|{Battery}|{look}";
    }

    public void Rebuild() => sig = null;

    /// <summary>Build, rebuild or remove the windows to match the settings, monitors, size and art style.</summary>
    public void Sync()
    {
        if (!Wanted()) { Clear(); return; }
        string s = Signature();
        if (s == sig) return;
        Clear();
        sig = s;
        int i = 0;
        bool shared = SharedOverlay;
        foreach (var a in Areas())
        {
            Overlay ov;
            if (shared) ov = app.Ovs.ForArea(a);
            else
            {
                ov = new Overlay(app.Root, a, 100 + i++ + (Near ? 50 : 0), Near ? "Desktop Pests weather (near)" : "Desktop Pests weather");
            }
            if (ov == null) continue;
            var st = Build(ov, a, shared);
            strips.Add(st);
        }
        Restack();
        nextPoll = 0;
    }

    public void Restack()
    {
        foreach (var st in strips)
        {
            if (!st.OwnWindow) continue;
            st.Ov.SetTopmost(OnTop);
            if (!OnTop && Win32.IsWindows) Win32.SetWindowPos(st.Ov.Hwnd, Win32.HWND_BOTTOM, 0, 0, 0, 0, Win32.SWP_QUIET);
        }
        app.ApplyLayer();
    }

    public void Lift()
    {
        if (!OnTop || !Win32.IsWindows) return;
        foreach (var st in strips) if (st.Shown && st.OwnWindow) Win32.SetWindowPos(st.Ov.Hwnd, Win32.HWND_TOPMOST, 0, 0, 0, 0, Win32.SWP_QUIET);
    }

    public void Clear()
    {
        foreach (var st in strips)
        {
            if (st.OwnWindow) st.Ov.Free();
            else st.Root.QueueFree();
        }
        strips.Clear();
        sig = null;
    }

    // ------------------------------------------------------------ building

    Frame Img(string name) => art.Get(name);
    int N(Strip st, float baseN, float intensity = 1f) => Math.Max(2, (int)(baseN * st.Kf * Math.Max(0.3f, intensity)));
    static float U(Random r, double a, double b) => (float)(a + (b - a) * r.NextDouble());
    string Depth() { var d = Settings.Str("weather_depth", "normal"); return RainShares.ContainsKey(d) ? d : "normal"; }

    Batcher NewBatch(Strip st, string name, int z)
    {
        var n = new Node2D { Name = name, ZIndex = z };
        st.Root.AddChild(n);
        return new Batcher(n);
    }

    ShapeNode NewShape(Strip st, string name, int z, Action<ShapeNode> fn)
    {
        var n = new ShapeNode { Name = name, ZIndex = z, DrawFn = fn };
        st.Root.AddChild(n);
        return n;
    }

    Strip Build(Overlay ov, Area area, bool shared = false)
    {
        var st = new Strip
        {
            Ov = ov, OwnWindow = !shared, Area = area, W = area.W, H = area.H, Gx = area.L, Gy = area.T,
            R = new Random((int)(area.L * 7 + area.T + 11) ^ System.Environment.TickCount),
        };
        st.Root = new Node2D { Name = "Weather", ZIndex = shared ? -8 : 0 };
        (shared ? ov.Sky : ov.World).AddChild(st.Root);
        st.BFrost = NewBatch(st, "Frost", 0);
        st.BDrift = NewBatch(st, "Drift", 1);
        st.BParts = NewBatch(st, "Parts", 2);
        st.SPile = NewShape(st, "Pile", 3, n => DrawPile(st, n));
        st.BPools = NewBatch(st, "Pools", 4);
        st.SPools = NewShape(st, "Ripples", 4, n => DrawRipples(st, n));
        st.SWin = NewShape(st, "OnWindows", 5, n => DrawWindows(st, n));
        st.BWin = NewBatch(st, "OnWindowsSprites", 6);
        var wx = app.Weather.Now();
        st.Kf = st.W * st.H / (1920f * 1032f) * (Settings.Bool("calm") ? 0.5f : 1f) * (Battery ? 0.5f : 1f);
        art.Load(Settings.Str("style", "painted"), Sc);
        if (wx.Wet && Img("drip") != null) MakePool(st, "drip", 16);
        st.Amount = (float)Math.Clamp(Settings.Num("weather_amount", 1), 0.25, 2.0);
        st.Speed = (float)Math.Clamp(Settings.Num("weather_speed", 1), 0.5, 1.5);
        bool windy = wx.Windy || Settings.Bool("mix_wind");
        float baseW;
        if (Settings.Str("weather_wind_mode") == "manual") baseW = (float)Math.Clamp(Settings.Num("weather_wind", 0.3), -1, 1);
        else if (wx.WindX is float wxw) baseW = !Settings.Bool("mix_wind") ? wxw : MathF.CopySign(Math.Max(0.7f, Math.Abs(wxw)), wxw == 0 ? 1 : wxw);
        else baseW = windy ? 0.7f : 0.12f;
        st.Wind = baseW * 0.6f;                       // in "slant" units: sideways pixels per pixel of fall
        st.Gust = 0.15f + 0.45f * Math.Abs(baseW);
        if (Near)
        {
            if (wx.Wet) AddRain(st, wx);
            if (wx.Kind == "snow") AddSnow(st, wx);
            if ((windy && wx.Kind is "clear" or "cloudy") || Settings.Bool("mix_leaves")) AddLitter(st);
            if (wx.Petals || Settings.Bool("mix_petals")) AddPetals(st, wx);
            return st;
        }
        if (Settings.Bool("weather_frost") && (wx.Cold || wx.Kind == "snow" || wx.Temp <= 0)) AddFrost(st);
        if (CloudsAndFog && Settings.Bool("weather_clouds") && (wx.Kind is "cloudy" or "rain" or "storm" or "snow" || wx.Hail)) AddClouds(st, wx);
        if (CloudsAndFog && (wx.Kind == "fog" || Settings.Bool("mix_fog"))) AddFog(st, wx, wx.Kind == "fog" ? 1f : 0.55f);
        if (wx.Wet) AddRain(st, wx);
        if (wx.Hail) AddHail(st, wx);
        if (wx.Kind == "snow") AddSnow(st, wx);
        if ((windy && wx.Kind is "clear" or "cloudy") || Settings.Bool("mix_leaves")) AddLitter(st);
        if (wx.Petals || Settings.Bool("mix_petals")) AddPetals(st, wx);
        if (Settings.Bool("weather_splashes") && (wx.Wet || wx.Hail)) MakePool(st, "spray", 60);
        if (Settings.Bool("weather_glass") && wx.Wet && Img("spray") != null) MakePool(st, "trail", 60);
        IndexStrip(st);
        return st;
    }

    static void MakePool(Strip st, string name, int n)
    {
        var l = new List<Pool>(n);
        for (int i = 0; i < n; i++) l.Add(new Pool());
        st.Pools[name] = l;
    }

    int SlantBin(float wind, int current = -1)
    {
        var s = art.Slants;
        int k = 0;
        for (int i = 1; i < s.Length; i++) if (Math.Abs(s[i] - wind) < Math.Abs(s[k] - wind)) k = i;
        if (current >= 0 && k != current && Math.Abs(s[current] - wind) < 0.1f) return current;   // hysteresis
        return k;
    }

    string SlantAnchor(int k) => art.Slants[k] >= 0 ? "se" : "sw";

    /// <summary>How heavy the rain is at x right now: bands of heavier and lighter rain drift across the screen.</summary>
    static float CurtainAt(Strip st, float x, double t)
    {
        var c = st.Curtain;
        return Math.Max(0.12f, 0.6f + c[6] * MathF.Sin(x * c[0] + c[2] - (float)t * c[4]) * MathF.Cos(x * c[1] + c[3] + (float)t * c[5]));
    }

    static float SpawnX(Strip st, double t, float drift)
    {
        var R = st.R;
        float lo = drift > 0 ? -drift : 0, hi = drift > 0 ? st.W : st.W - drift;
        float x = U(R, lo, hi);
        if (st.Curtain != null)
            for (int i = 0; i < 3; i++)
            {
                if (R.NextDouble() < CurtainAt(st, x + drift * 0.5f, t)) break;
                x = U(R, lo, hi);
            }
        return x;
    }

    string RainName(int layer, int k, int v)
    {
        string kind = Settings.Str("weather_rain_look", "streaks") == "streaks" ? "streak" : "rain";
        string n = $"{kind}_{layer}_{k}_{v}";
        return Img(n) != null ? n : $"rain_{layer}_{k}_{v}";
    }

    void AddRain(Strip st, WeatherNow wx)
    {
        var R = st.R;
        bool storm = wx.Kind == "storm";
        bool drizzle = wx.Intensity < 0.4f && !storm;
        string depth = Depth();
        var shares = drizzle && depth != "flat" ? new[] { 0.45f, 0.35f, 0.2f, 0f } : RainShares[depth];
        float total = N(st, storm ? 960 : 760, wx.Intensity) * st.Amount * DepthTotal[depth] * Headroom;
        if (Near) { shares = new[] { 0f, 0f, 0f, 1f }; total = N(st, 36, wx.Intensity) * st.Amount; }
        st.RainBin = SlantBin(st.Wind);
        st.Curtain = new[] { U(R, 0.002, 0.005), U(R, 0.0007, 0.0016), U(R, 0, 6.3), U(R, 0, 6.3), U(R, 0.15, 0.4), U(R, 0.05, 0.15), storm ? 0.5f : 0.38f };
        st.Drizzle = drizzle;
        float drift = st.Wind * st.H;
        for (int layer = 0; layer < 4; layer++)
        {
            if (Img(RainName(layer, st.RainBin, 0)) == null) continue;
            for (int i = 0; i < (int)(total * shares[layer]); i++)
            {
                int v = drizzle ? 0 : (R.NextDouble() < 0.45 ? 1 : 0);
                float spd = RainSpeed[layer] * (storm ? 1.2f : drizzle ? 0.6f : 1f) * st.Speed;
                st.Parts.Add(new P { T = K.Rain, Layer = layer, V = v, X = SpawnX(st, 0, drift), Y = U(R, -st.H * 0.2, st.H), Vy = st.H * spd * U(R, 0.9, 1.1) });
            }
        }
        if (Near) return;
        if (Settings.Bool("weather_splashes"))
        {
            if (Img("splash_0") != null) MakePool(st, "splash", 36);
            MakePool(st, "ripple", 18);
        }
        if (Settings.Bool("weather_glass"))       // drops on the glass: sit for a moment, then run down, leaving beads
            for (int i = 0; i < N(st, 18, wx.Intensity); i++)
            {
                string name = R.NextDouble() < 0.5 ? "glass_s" : "glass_m";
                if (Img(name) == null) break;
                st.Parts.Add(new P { T = K.Glass, Name = name, X = U(R, 0, st.W), Y = U(R, 0, st.H * 0.85), Wait = U(R, 0.5, 5), Run = U(R, 60, 300) * Sc / 3f });
            }
    }

    void AddHail(Strip st, WeatherNow wx)
    {
        var R = st.R;
        for (int i = 0; i < (int)(N(st, 140, wx.Intensity) * st.Amount); i++)
        {
            string name = R.NextDouble() < 0.33 ? "hail_s" : "hail_m";
            var im = Img(name);
            if (im == null) return;
            st.Parts.Add(new P { T = K.Hail, Name = name, X = U(R, 0, st.W), Y = U(R, -st.H, st.H), Vy = st.H * U(R, 1.1, 1.5) * st.Speed, R = im.H / 2f });
        }
    }

    void AddSnow(Strip st, WeatherNow wx)
    {
        var R = st.R;
        string depth = Depth();
        bool blizzard = wx.Windy || Settings.Bool("mix_wind");
        float total = N(st, blizzard ? 1400 : 1000, wx.Intensity) * st.Amount * DepthTotal[depth] * Headroom;
        var shares = SnowShares[depth];
        if (Near) { shares = new[] { 0f, 0f, 0f, 1f }; total = N(st, 30, wx.Intensity) * st.Amount; }
        for (int layer = 0; layer < 4; layer++)
            for (int i = 0; i < (int)(total * shares[layer]); i++)
            {
                bool tumble = layer == 3 && R.NextDouble() < 0.4;
                string name = tumble ? "flake_0" : (layer == 3 ? "snow_4" : $"snow_{layer}");
                var im = Img(name);
                if (im == null) continue;
                float vy = st.H * SnowSpeed[layer] * U(R, 0.85, 1.15) * (blizzard ? 1.7f : 1f) * st.Speed;
                st.Parts.Add(new P
                {
                    T = K.Snow, Layer = layer, Name = name, X = U(R, 0, st.W), Y = U(R, -st.H, st.H), Vy = vy, R = im.W / 2f,
                    Ph = U(R, 0, 6.3), Ph2 = U(R, 0, 6.3), F = U(R, 0.5, 1.3), Amp = U(R, 8, 26) * Sc / 3f * (0.5f + 0.5f * layer / 3f),
                    Tumble = tumble, Spin = U(R, 1.5, 4),
                });
            }
        if (Settings.Bool("weather_pile") && !Near)         // snow building up along the taskbar
        {
            int cols = Math.Max(8, (int)st.W / 6);
            var seeds = Enumerable.Range(0, 3).Select(_ => (f: U(R, 0.004, 0.02), ph: U(R, 0, 6.3))).ToArray();
            var bumps = Enumerable.Range(0, cols + 1).Select(i => seeds.Sum(s => MathF.Sin(i * 6 * s.f + s.ph)) / 3).ToArray();
            st.Pile = (bumps, 9 * Sc / 3f * (0.6f + wx.Intensity), 150f, 0, null);
        }
    }

    bool PixelStyle => art.Style == "pixel";
    (Color fill, Color outline, float width) SnowStyle() => PixelStyle ? (new Color("#f2f5fc"), new Color("#8fa3c8"), Math.Max(1, Sc / 2)) : (new Color("#f4f7fd"), new Color("#c3d0ea"), 1f);
    float Snap(float v) => PixelStyle ? MathF.Round(v / Sc) * Sc : v;

    void AddFog(Strip st, WeatherNow wx, float strength)
    {
        var R = st.R;
        for (int i = 0; i < N(st, 16 * strength, wx.Kind == "fog" ? wx.Intensity : 0.6f); i++)
        {
            string name = $"fog_{R.Next(3)}";
            var im = Img(name);
            if (im == null) return;
            float y = st.H * (0.12f + 0.88f * MathF.Pow((float)R.NextDouble(), 0.6f)) - im.H * 0.5f;    // thicker towards the bottom
            st.Parts.Add(new P { T = K.Drift, Name = name, X = U(R, -im.W, st.W), Y = y, Pw = im.W, Phh = im.H, Vx = U(R, 8, 26) * (R.Next(2) == 0 ? -1 : 1) });
        }
    }

    void AddClouds(Strip st, WeatherNow wx)
    {
        var R = st.R;
        string shade = wx.Wet || wx.Hail ? "dark" : "light";
        // a few, hugging the top of the screen (mostly above it), so they don't sit over your icons
        for (int i = 0; i < N(st, wx.Kind == "cloudy" ? 7 : 4, Math.Max(0.5f, wx.Intensity)); i++)
        {
            string name = $"cloud_{shade}_{R.Next(3)}";
            var im = Img(name);
            if (im == null) return;
            st.Parts.Add(new P { T = K.Drift, Name = name, X = U(R, -im.W, st.W), Y = -im.H * U(R, 0.35, 0.65), Pw = im.W, Phh = im.H, Vx = U(R, 5, 14) * (wx.Windy ? 2.5f : 1f) * (st.Wind >= 0 ? 1 : -1) });
        }
    }

    /// <summary>Ice ferns creep in from the corners over a minute or two.</summary>
    void AddFrost(Strip st)
    {
        if (Img("frost_tl_0") == null) return;
        foreach (var c in new[] { "tl", "tr", "bl", "br" }) st.Parts.Add(new P { T = K.Frost, Corner = c });
    }

    void AddLitter(Strip st)
    {
        var R = st.R;
        for (int i = 0; i < N(st, Near ? 6 : 35); i++)
        {
            string b = R.NextDouble() < 0.75 ? $"leaf_{R.Next(4)}_" : $"paper_{R.Next(2)}_";
            st.Parts.Add(new P
            {
                T = K.Leaf, BaseName = b, Fall = R.NextDouble() < 0.35, Vy = st.H * U(R, 0.04, 0.08), X = U(R, -st.W * 0.3, st.W), Base = U(R, 0.1, 0.95) * st.H,
                Vx = U(R, 180, 420) * Sc / 3f, Ph = U(R, 0, 6.3), F = U(R, 1, 2.6), Amp = U(R, 10, 50) * Sc / 3f, Spin = U(R, 0, 6.3), Spins = U(R, 3, 8),
            });
        }
    }

    void AddPetals(Strip st, WeatherNow wx)
    {
        var R = st.R;
        for (int i = 0; i < (int)(N(st, Near ? 10 : 170) * (wx.Petals ? 1f : 0.5f)); i++)
            st.Parts.Add(new P
            {
                T = K.Petal, BaseName = $"petal_{R.Next(2)}_", X = U(R, -st.W * 0.2, st.W), Y = U(R, -st.H, st.H), HasY = true, Vy = st.H * U(R, 0.05, 0.1),
                Vx = U(R, 25, 70) * Sc / 3f, Ph = U(R, 0, 6.3), F = U(R, 0.8, 2), Amp = U(R, 10, 30) * Sc / 3f, Spin = U(R, 0, 6.3), Spins = U(R, 1.5, 4),
            });
    }

    // ------------------------------------------------------------ windows: what the weather lands on

    void PollWindows()
    {
        List<(IntPtr, float, float, float, float)> list;
        if (Near || !Settings.Bool("weather_windows")) list = new();
        else if (FakeWindows != null) list = FakeWindows;
        else list = Win32.VisibleWindows(app.OwnPid).Select(w => { var p = Predict(w.h, w.r); return (w.h, p.Item1, p.Item2, p.Item3, p.Item4); }).ToList();
        foreach (var hw in seen.Keys.Where(h => !list.Any(w => w.Item1 == h)).ToList()) seen.Remove(hw);
        var prev = new Dictionary<IntPtr, (float l, float t, float r, float b)>(rects);
        cornerR.Clear();
        Wins = list;
        rects.Clear();
        foreach (var w in list) rects[w.Item1] = (w.Item2, w.Item3, w.Item4, w.Item5);
        exposed.Clear();
        // Where a window's top edge is open to the weather. In front of the windows: wherever no window in front of
        // it covers the edge. Behind the windows the weather is under every window, and what lies on an edge is
        // drawn just above it, so the strip above the edge must be open desktop: any window there hides it, even
        // one further back (the Den behind Notepad hid Notepad's water).
        bool behind = !OnTop;
        for (int i = 0; i < list.Count; i++)
        {
            var (hw, l, t, r, b) = list[i];
            var segs = new List<(float, float)> { (l, r) };
            for (int j = 0; j < list.Count; j++)
            {
                if (j == i) continue;
                var (_, l2, t2, r2, b2) = list[j];
                bool coversEdge = j < i && t2 <= t && t < b2;                      // a window in front, over the edge
                bool coversAbove = behind && t2 <= t - 2 && t - 2 < b2;            // any window over the strip above it
                if (!coversEdge && !coversAbove) continue;
                var cut = new List<(float, float)>();
                foreach (var (x0, x1) in segs)
                {
                    if (r2 <= x0 || l2 >= x1) cut.Add((x0, x1));
                    else
                    {
                        if (l2 > x0) cut.Add((x0, l2));
                        if (r2 < x1) cut.Add((r2, x1));
                    }
                }
                segs = cut;
            }
            exposed[hw] = segs.Where(s => s.Item2 - s.Item1 >= 12).ToList();
        }
        var moved = new Dictionary<IntPtr, (float dx, float dy)>();
        foreach (var (hw, rr) in rects)
        {
            if (!prev.TryGetValue(hw, out var p)) continue;
            if (rr.l != p.l || rr.t != p.t) moved[hw] = (rr.l - p.l, rr.t - p.t);
            if (rr.r - rr.l != p.r - p.l && piles.TryGetValue(hw, out var old))      // resized: keep the snow that still fits
            {
                int n = (int)((rr.r - rr.l) / 8) + 1;
                var nw = new float[n];
                Array.Copy(old, nw, Math.Min(n, old.Length));
                piles[hw] = nw;
            }
        }
        foreach (var hw in piles.Keys.Where(h => !rects.ContainsKey(h)).ToList()) piles.Remove(hw);
        foreach (var hw in wet.Keys.Where(h => !rects.ContainsKey(h)).ToList()) wet.Remove(hw);
        foreach (var hw in films.Keys.Where(h => !rects.ContainsKey(h)).ToList()) films.Remove(hw);
        foreach (var st in strips)
        {
            IndexStrip(st);
            st.SettledItems.RemoveAll(it => it.Hw != IntPtr.Zero && !rects.ContainsKey(it.Hw));
        }
        foreach (var st in strips)                        // drips on a window that moved since the last look go with it
            if (st.Pools.TryGetValue("drip", out var dps))
                foreach (var it in dps)
                    if (it.Until > 0 && it.Phase != "fall" && moved.TryGetValue(it.Hw, out var dd)) { it.X += dd.Item1; it.Y += dd.Item2; it.Top += dd.Item2; it.Bottom += dd.Item2; }
        foreach (var (hw, (dx, dy)) in moved)            // a big shove knocks some snow off
            if (Math.Abs(dx) + Math.Abs(dy) > 120 && piles.TryGetValue(hw, out var pl) && pl.Max() > 1) ShakeOff(hw);
    }

    /// <summary>Per 24-px column of this monitor: the windows there, top edge first, in strip coordinates.</summary>
    void IndexStrip(Strip st)
    {
        var cols = new Dictionary<int, List<(float, float, float, float, IntPtr)>>();
        foreach (var (hw, l0, t0, r0, b0) in Wins)
        {
            float l = l0 - st.Gx, t = t0 - st.Gy, r = r0 - st.Gx, b = b0 - st.Gy;
            if (r < 0 || l > st.W || b < 0 || t > st.H) continue;
            for (int col = Math.Max(0, (int)l) / ColW; col <= (int)Math.Min(st.W, r) / ColW; col++)
            {
                if (!cols.TryGetValue(col, out var lst)) cols[col] = lst = new();
                lst.Add((t, b, l, r, hw));
            }
        }
        foreach (var v in cols.Values) v.Sort((a, b) => a.Item1.CompareTo(b.Item1));
        st.Cols = cols;
    }

    /// <summary>Did something falling from y0 to y1 at x land on a window top ('L'), or is it inside one ('I')?</summary>
    static (char kind, float top, IntPtr hw)? Hit(Strip st, float x, float y0, float y1)
    {
        if (st.Cols.Count == 0 || !st.Cols.TryGetValue((int)x / ColW, out var lst) || x < 0) return null;
        foreach (var (t, b, l, r, hw) in lst)
        {
            if (l <= x && x <= r)
            {
                if (y0 < t && t <= y1) return ('L', t, hw);
                if (t < y1 && y1 < b) return ('I', t, hw);
            }
        }
        return null;
    }

    void AddSnowTo(IntPtr hw, float xScreen, float amount)
    {
        if (!rects.TryGetValue(hw, out var rc)) return;
        int n = (int)((rc.r - rc.l) / 8) + 1;
        if (!piles.TryGetValue(hw, out var pile)) piles[hw] = pile = new float[n];
        int i = (int)((xScreen - rc.l) / 8);
        float cap = 18 * Sc / 3f;
        foreach (var (j, f) in new[] { (i, 1f), (i - 1, 0.5f), (i + 1, 0.5f) })
            if (j >= 0 && j < pile.Length) pile[j] = Math.Min(cap, pile[j] + amount * f);
    }

    void ShakeOff(IntPtr hw)
    {
        var pile = piles[hw];
        var (l, t, r, b) = rects[hw];
        foreach (var st in strips)
            for (int i = 0; i < Math.Min(14, (int)(pile.Sum() / 6) + 3); i++)
            {
                float x = U(st.R, l, r) - st.Gx;
                if (x < 0 || x > st.W) continue;
                float rr = U(st.R, 1.5, 2.6) * Sc / 3f * 1.4f;
                st.Extra.Add(new Clump { X = x, Y = t - st.Gy - rr, R = rr });
            }
        for (int i = 0; i < pile.Length; i++) pile[i] *= 0.35f;
    }

    /// <summary>A leaf or petal comes to rest on a window ledge (it moves with the window) or on the taskbar.</summary>
    void Settle(Strip st, P p, float x, float y, IntPtr hw)
    {
        float dx = x, dy = y + Sc;
        if (hw != IntPtr.Zero && rects.TryGetValue(hw, out var rc)) { dx = x + st.Gx - rc.l; dy = y + st.Gy + Sc - rc.t; }
        st.SettledItems.Add(new Settled { Hw = hw, Dx = dx, Dy = dy, Name = p.BaseName + "0", Until = st.T + U(st.R, 30, 90) });
        var mine = st.SettledItems.Where(it => it.Hw == hw).ToList();
        if (mine.Count > (hw == IntPtr.Zero ? 60 : 28)) st.SettledItems.Remove(mine[0]);
    }

    // Where a window is drawn lags where it really is by the frames between reading it and the picture reaching
    // the screen (Godot's queue plus the compositor's), so water on a window being dragged trailed behind it and
    // caught up when it stopped. So: track each window's speed and draw everything on it where it will be by the
    // time this frame shows. Standing still, that's exactly where it is.
    readonly Dictionary<IntPtr, (Win32.RECT r, double t, float vx, float vy)> seen = new();
    double frameDt = 1 / 60.0;

    // Dragging with the mouse: the window keeps a fixed offset from the pointer, and the pointer is the newest thing
    // Windows knows (the window's own position comes after it). So while a window is held and moving with the
    // pointer, what's on it is placed from the pointer, read as late as possible, instead of from a guessed speed;
    // the water then stays on the window through the drag instead of fading out. Only the pointer and the mouse
    // button are read (as the pests already do), never keys.
    readonly Dictionary<IntPtr, (float ox, float oy, int n)> grip = new();
    readonly Dictionary<IntPtr, double> gripped = new();
    Godot.Vector2 cursorWas; double cursorAt; Godot.Vector2 cursorV;

    bool Gripped(IntPtr hw) => Clock.Now < gripped.GetValueOrDefault(hw, -9);

    (float, float, float, float)? FromPointer(IntPtr hw, Win32.RECT r, bool moved, bool resized)
    {
        if (!Settings.Bool("weather_grip") || resized || !Win32.MouseDown()) { grip.Remove(hw); return null; }
        double now = Clock.Now;
        var cur = Win32.Cursor();
        if (now - cursorAt > 1e-4)
        {
            var v = (cur - cursorWas) / (float)Math.Max(now - cursorAt, 0.004);
            cursorV = cursorV * 0.4f + v * 0.6f;
            cursorWas = cur; cursorAt = now;
        }
        float ox = r.Left - cur.X, oy = r.Top - cur.Y;
        if (!grip.TryGetValue(hw, out var g)) g = (ox, oy, 0);
        if (moved)
        {
            // the window trails the pointer by the move it hasn't made yet, so allow for the pointer's own step
            float slack = 3 + cursorV.Length() * 0.03f;
            g = Math.Abs(ox - g.ox) <= slack && Math.Abs(oy - g.oy) <= slack ? (g.ox * 0.7f + ox * 0.3f, g.oy * 0.7f + oy * 0.3f, g.n + 1) : (ox, oy, 1);
        }
        grip[hw] = g;
        if (g.n < 2) return null;
        gripped[hw] = now + 0.25;
        float lead = Settings.F("weather_grip_lead", 0.008f);                   // a hair ahead: the frame shows a moment later
        float x = MathF.Round(cur.X + g.ox + cursorV.X * lead), y = MathF.Round(cur.Y + g.oy + cursorV.Y * lead);
        return (x, y, x + (r.Right - r.Left), y + (r.Bottom - r.Top));
    }

    (float, float, float, float) Predict(IntPtr hw, Win32.RECT r)
    {
        double now = Clock.Now;
        float vx = 0, vy = 0;
        bool movedNow = false, resizedNow = false;
        if (seen.TryGetValue(hw, out var s))
        {
            double dt = now - s.t;
            bool moved = r.Left != s.r.Left || r.Top != s.r.Top;
            bool resized = r.Right - r.Left != s.r.Right - s.r.Left || r.Bottom - r.Top != s.r.Bottom - s.r.Top;
            movedNow = moved && dt > 1e-4; resizedNow = resized;
            if (resized) { vx = vy = 0; lastMoved[hw] = now; }
            else if (moved && dt > 1e-4)
            {
                lastMoved[hw] = now;
                float ix = (float)((r.Left - s.r.Left) / Math.Max(dt, frameDt * 0.5)), iy = (float)((r.Top - s.r.Top) / Math.Max(dt, frameDt * 0.5));
                vx = s.vx * 0.35f + ix * 0.65f; vy = s.vy * 0.35f + iy * 0.65f;
            }
            else if (dt < 1e-4) { vx = s.vx; vy = s.vy; r = s.r; }          // read twice in one frame: same answer
            else { vx = s.vx * 0.3f; vy = s.vy * 0.3f; }                       // no move this frame: it's stopping (or the mouse paused)
            if (Math.Abs(vx) < 5) vx = 0;
            if (Math.Abs(vy) < 5) vy = 0;
            vx = Math.Clamp(vx, -6000, 6000); vy = Math.Clamp(vy, -6000, 6000);
        }
        seen[hw] = (r, now, vx, vy);
        if (FromPointer(hw, r, movedNow, resizedNow) is { } held) return held;
        float lead = Settings.Bool("weather_lead") ? (float)Math.Clamp(frameDt * 1.0, 0.008, 0.03) : 0;     // off only for tests
        float dx = MathF.Round(vx * lead), dy = MathF.Round(vy * lead);
        return (r.Left + dx, r.Top + dy, r.Right + dx, r.Bottom + dy);
    }

    /// <summary>Every frame: re-read where the windows with rain, snow or leaves on them are, so everything on
    /// them moves along at once and nothing floats behind a window you're dragging.</summary>
    void TrackWindows()
    {
        if (!Win32.IsWindows || FakeWindows != null) return;
        var tracked = new HashSet<IntPtr>(piles.Keys.Concat(wet.Keys).Concat(films.Keys));
        foreach (var st in strips)
        {
            foreach (var it in st.SettledItems) if (it.Hw != IntPtr.Zero) tracked.Add(it.Hw);
            foreach (var r in st.Rills) tracked.Add(r.Hw);
            if (st.Pools.TryGetValue("drip", out var dp)) foreach (var it in dp) if (it.Until > 0 && it.Hw != IntPtr.Zero) tracked.Add(it.Hw);
        }
        bool changed = false;
        var moved = new Dictionary<IntPtr, (float, float)>();
        foreach (var hw in tracked)
        {
            if (!rects.TryGetValue(hw, out var old)) continue;
            if (!Win32.IsWindow(hw) || !Win32.IsWindowVisible(hw) || Win32.IsIconic(hw)) { nextPoll = 0; continue; }
            var nr = Predict(hw, Win32.FrameOf(hw));
            if (nr == old) continue;
            if (nr.Item3 - nr.Item1 != old.r - old.l || nr.Item4 - nr.Item2 != old.b - old.t) nextPoll = 0;
            float dx = nr.Item1 - old.l, dy = nr.Item2 - old.t;
            rects[hw] = nr;
            if (exposed.TryGetValue(hw, out var ex)) exposed[hw] = ex.Select(s => (s.x0 + dx, s.x1 + dx)).ToList();
            for (int i = 0; i < Wins.Count; i++) if (Wins[i].hw == hw) Wins[i] = (hw, nr.Item1, nr.Item2, nr.Item3, nr.Item4);
            if (dx != 0 || dy != 0) moved[hw] = (dx, dy);
            changed = true;
        }
        if (!changed) return;
        foreach (var st in strips)
        {
            if (st.Pools.TryGetValue("drip", out var dp))
                foreach (var it in dp)
                    if (it.Until > 0 && it.Phase != "fall" && moved.TryGetValue(it.Hw, out var d)) { it.X += d.Item1; it.Y += d.Item2; it.Top += d.Item2; it.Bottom += d.Item2; }
            IndexStrip(st);
        }
    }

    /// <summary>Water runs off the corners of wet windows, down their sides, and drops off the bottom.</summary>
    void Drips(Strip st, float dt, bool wetWeather)
    {
        if (!st.Pools.ContainsKey("drip")) return;
        foreach (var hw in wet.Keys.ToList())
        {
            float w = wet[hw];
            if (w < 3 || !rects.TryGetValue(hw, out var rc)) continue;
            var ex = exposed.GetValueOrDefault(hw) ?? new();
            float cr = CornerR(hw);
            foreach (var (x, ok) in new[] { (rc.l, ex.Any(s => s.x0 <= rc.l + 1)), (rc.r, ex.Any(s => s.x1 >= rc.r - 1)) })
            {
                if (ok && st.R.NextDouble() < Math.Min(1, w / 25) * 0.7 * dt * (wetWeather ? 1 : 0.3))
                {
                    var it = Free(st, "drip");
                    if (it == null) continue;
                    it.Size = U(st.R, 5.5, 7.5) * FilmK;                     // the drop's width (px)
                    it.X = x - st.Gx; it.Side = x <= rc.l ? -1 : 1;              // the window's edge, and which side of it
                    it.Top = rc.t + cr - st.Gy; it.Y = it.Top + it.Size * 0.4f; it.Vy = 0; it.Bottom = rc.b - st.Gy;
                    it.Phase = "gather"; it.Wait = U(st.R, 0.35, 0.9); it.Until = 1e9; it.Hw = hw; it.Rill = null; it.Start = st.T;
                    wet[hw] = w - 1;
                    if (films.TryGetValue(hw, out var fm) && fm.H.Length > 4)        // the drip is water leaving the ledge
                    {
                        int at = x <= rc.l ? Math.Min(fm.H.Length - 4, (int)(cr / fm.D)) : Math.Max(3, fm.H.Length - 1 - (int)(cr / fm.D)), dir = x <= rc.l ? 1 : -1;
                        for (int k = 0; k < 4; k++) fm.H[at + dir * k] *= 0.45f + 0.12f * k;
                    }
                }
            }
        }
    }

    // ------------------------------------------------------------ animating

    public void Step(double dt0)
    {
        double now = Clock.Now;
        if (now > nextPower)
        {
            nextPower = now + 20;
            Battery = Settings.Bool("weather_battery") && Win32.OnBattery();
        }
        if (strips.Count == 0) return;
        float dt = (float)Math.Min(dt0, 0.1);
        frameDt += (Math.Clamp(dt0, 1 / 240.0, 0.1) - frameDt) * 0.1;
        if (now > nextPoll) { nextPoll = now + 0.15; PollWindows(); }
        else TrackWindows();
        FadeMovingWindows(dt);
        if (!Near) FlowFilms(dt, app.Weather.Now() is { Wet: true });
        var wx = app.Weather.Now();
        if (now > nextDecay)                 // snow melts and windows dry when the weather moves on
        {
            nextDecay = now + 1;
            bool snowing = wx != null && wx.Kind == "snow";
            foreach (var hw in piles.Keys.ToList())
            {
                var pl = piles[hw];
                if (!snowing) for (int i = 0; i < pl.Length; i++) pl[i] *= 0.97f;
                if (pl.Length == 0 || pl.Max() < 0.3f) piles.Remove(hw);
            }
            foreach (var hw in wet.Keys.ToList())
            {
                wet[hw] *= wx != null && wx.Wet ? 0.985f : 0.9f;
                if (wet[hw] < 0.5f) wet.Remove(hw);
            }
        }
        if (now > nextCover)                 // duck out on a monitor showing a full-screen app (the near layer also
        {                                    // while the window you're using is maximised over it)
            nextCover = now + 0.4;
            foreach (var st in strips)
            {
                bool show = !app.Covered(st.Area.Cx, st.Area.B - 2) && !(Near && Win32.ForegroundCovers(st.Area, app.OwnPid));
                if (show != st.Shown) { st.Shown = show; st.Root.Visible = show; }
            }
        }
        foreach (var st in strips)
        {
            if (st.OwnWindow) st.Ov.Measure();
            st.Root.Scale = st.Ov.Scale;
            st.Root.Position = (new Vector2(st.Gx, st.Gy) - st.Ov.Origin) * st.Ov.Scale;
            if (!st.Shown) continue;
            StepStrip(st, dt);
            Drips(st, dt, wx != null && wx.Wet);
            IconHoles(st);
            Render(st);
            Landing(st);
        }
    }

    /// <summary>Where a pest standing on the taskbar edge would be out of the rain: in the rain shadow of a
    /// window hovering above that spot. Rain falls at a slant in the wind, so the shadow isn't straight under the
    /// window: it's shifted downwind, by more the higher the window is. A spot counts as dry when every line back
    /// up along the rain, from the pest's feet and from its head, at the gentlest and the steepest slant the
    /// gusts give, runs into the window. Worked out from the window rectangles and the wind, so it costs nothing
    /// per raindrop. Returns the x to stand at (its centre), cx itself if it's already sheltered, or null.</summary>
    public float? DrySpot(Area area, float ground, int pw, int ph, float cx)
    {
        if (!(Settings.Bool("weather_windows") && Settings.Bool("weather_sky") && Settings.Bool("weather_shelter") && strips.Count > 0)) return null;
        var spans = DrySpans(area, ground, pw, ph);
        if (spans.Count == 0) return null;
        foreach (var (a, b) in spans) if (a <= cx && cx <= b) return cx;
        var (sa, sb) = spans.OrderBy(sp => Math.Abs(Math.Max(sp.a, Math.Min(sp.b, cx)) - cx)).First();     // the nearest shelter
        var taken = app.Critters.Values.Where(c => c.Departing == null && sa - pw <= c.X + c.W / 2f && c.X + c.W / 2f <= sb + pw).Select(c => c.X + c.W / 2f).ToList();
        var spots = Enumerable.Range(0, 9).Select(i => sa + (sb - sa) * i / 8f).ToList();
        var free = spots.Where(x => taken.All(o => Math.Abs(x - o) > pw * 0.8f)).ToList();
        if (free.Count == 0) free = spots;
        return free.OrderBy(x => Math.Abs(x - cx) + Rng.U(0, pw)).First();       // near, but not all in one spot
    }

    /// <summary>The slant of what's falling (sideways pixels per pixel of fall) at its gentlest and steepest as
    /// the gusts come and go: rain follows the wind directly; snow drifts several times further.</summary>
    (float lo, float hi) Slants(Area area)
    {
        var st = strips.FirstOrDefault(x => x.Area.L <= area.Cx && area.Cx <= x.Area.R) ?? strips[0];
        bool snow = app.Weather.Now() is { Kind: "snow" or "blizzard" };
        float a = st.Wind * (1 - st.Gust), b = st.Wind * (1 + st.Gust);
        if (snow) { a *= 2.75f; b *= 5f; }
        return (Math.Min(a, b), Math.Max(a, b));
    }

    /// <summary>Stretches of the taskbar edge (pest centres) that stay dry, as worked out above.</summary>
    public List<(float a, float b)> DrySpans(Area area, float ground, int pw, int ph)
    {
        var spans = new List<(float a, float b)>();
        var (s1, s2) = Slants(area);
        float head = ground - ph * 0.75f;
        foreach (var (hw, l0, t, r0, b) in Wins)
        {
            if (b > head - 4) continue;                                         // reaching down past the pest
            float lo = float.MinValue, hi = float.MaxValue;
            foreach (var s in new[] { s1, s2 })
                foreach (var yg in new[] { head, ground })
                {
                    float A = s * (yg - b), B = s * (yg - t);
                    lo = Math.Max(lo, l0 + Math.Min(A, B));
                    hi = Math.Min(hi, r0 + Math.Max(A, B));
                }
            lo = Math.Max(lo, area.L) + pw / 2f + 6; hi = Math.Min(hi, area.R) - pw / 2f - 6;
            if (hi - lo >= 4) spans.Add((lo, hi));
        }
        return spans;
    }

    [DllImport("gdi32.dll")] static extern IntPtr CreateRectRgn(int l, int t, int r, int b);
    [DllImport("gdi32.dll")] static extern int CombineRgn(IntPtr dst, IntPtr a, IntPtr b, int mode);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr o);
    [DllImport("user32.dll")] static extern int SetWindowRgn(IntPtr h, IntPtr rgn, bool redraw);

    /// <summary>Keep the weather off the desktop icons: the weather window gets holes over each icon (a window
    /// region), so rain, snow, fog and clouds pass *behind* the icons.</summary>
    void IconHoles(Strip st)
    {
        if (Near || !st.OwnWindow) return;
        var rects0 = Settings.Bool("clear_of_icons") && !OnTop ? app.IconRects : null;
        var local = new List<Area>();
        foreach (var a in rects0 ?? new List<Area>())
        {
            var lt = st.Ov.ToLocal(new Vector2(a.L, a.T)); var rb = st.Ov.ToLocal(new Vector2(a.R, a.B));      // the window's own pixels
            var l = new Area(lt.X, lt.Y, rb.X, rb.Y);
            if (l.R > 0 && l.B > 0 && l.L < st.W && l.T < st.H) local.Add(l);
        }
        if (st.Holes != null && st.Holes.SequenceEqual(local)) return;
        st.Holes = local;
        if (!Win32.IsWindows || st.Ov.Hwnd == IntPtr.Zero) return;
        if (local.Count == 0) { SetWindowRgn(st.Ov.Hwnd, IntPtr.Zero, true); return; }
        var rgn = CreateRectRgn(0, 0, (int)st.W + 1, (int)st.H + 1);
        foreach (var a in local)
        {
            var hole = CreateRectRgn((int)a.L, (int)a.T, (int)a.R, (int)a.B);
            CombineRgn(rgn, rgn, hole, 4);          // RGN_DIFF
            DeleteObject(hole);
        }
        if (SetWindowRgn(st.Ov.Hwnd, rgn, true) == 0) DeleteObject(rgn);     // on success the window owns it
    }

    static Pool Free(Strip st, string name)
    {
        if (!st.Pools.TryGetValue(name, out var l)) return null;
        foreach (var it in l) if (it.Until == 0) return it;
        return null;
    }

    void StepStrip(Strip st, float dt)
    {
        float w = st.W, h = st.H;
        var R = st.R;
        st.T += dt;
        double t = st.T;
        float tf = (float)t;
        float gust = 1f + st.Gust * (0.5f + 0.5f * MathF.Sin(tf * 0.35f)) * MathF.Sin(tf * 0.9f + 1.3f);
        float wind = st.Wind * gust;
        float ground = h - Sc;
        if (st.RainBin >= 0) st.RainBin = SlantBin(wind, st.RainBin);     // gusts change the angle of the rain
        bool splashes = st.Pools.ContainsKey("splash");
        Vector2? ptr = null;
        var cur = app.Cursor - new Vector2(st.Gx, st.Gy);
        if (cur.X > -50 && cur.X < w + 50 && cur.Y > -50 && cur.Y < h + 50) ptr = cur;
        float swirl = 70 * Sc / 3f, swirl2 = swirl * swirl;
        foreach (var p in st.Parts)
        {
            switch (p.T)
            {
                case K.Rain:
                {
                    float y0 = p.Y;
                    p.Y += p.Vy * dt;
                    p.X += p.Vy * wind * dt;
                    var hit = Hit(st, p.X, y0, p.Y);
                    float? landed = null;
                    if (hit is { } hh)
                    {
                        if (hh.kind == 'L')
                        {
                            landed = hh.top;
                            wet[hh.hw] = Math.Min(60f, wet.GetValueOrDefault(hh.hw) + 0.5f);
                            AddWater(hh.hw, p.X + st.Gx, (0.5f + 0.4f * p.Layer) * Sc / 3f);
                        }
                    }
                    else if (p.Y > ground) landed = ground;
                    if (hit != null || landed != null)
                    {
                        if (landed is float ly && splashes && p.Layer >= 2 - (st.Drizzle ? 0 : 1) && (p.Layer >= 2 || R.NextDouble() < 0.35))
                            Splash(st, p.X, ly, t, ripple: hit == null && R.NextDouble() < 0.3, big: p.Layer == 3, spray: p.Layer >= 2);
                        p.Y = U(R, -h * 0.15, 0);
                        p.X = SpawnX(st, t, wind * h);
                    }
                    break;
                }
                case K.Snow:
                {
                    float y0 = p.Y;
                    float depthK = 0.55f + 0.45f * p.Layer / 3f;          // near flakes feel the gusts more
                    float target = p.Vy * wind * 5f * depthK;
                    p.Vx += (target - p.Vx) * Math.Min(1f, dt * 1.2f);   // a little inertia: gusts build and fade
                    float flutter = 1f + 0.3f * MathF.Sin(tf * p.F * 1.7f + p.Ph2);
                    p.Y += p.Vy * flutter * dt;
                    p.X += p.Vx * dt;
                    float x = Mod(p.X + (MathF.Sin(tf * p.F + p.Ph) + 0.45f * MathF.Sin(tf * p.F * 2.3f + p.Ph2)) * p.Amp, w + 40) - 20;
                    if (ptr is { } pp)                                    // flakes swirl away from the mouse pointer
                    {
                        float ddx = x - pp.X, ddy = p.Y - pp.Y, d2 = ddx * ddx + ddy * ddy;
                        if (d2 < swirl2 && d2 > 1)
                        {
                            float d = MathF.Sqrt(d2), push = (1 - d / swirl) * 320 * dt;
                            p.X += ddx / d * push;
                            p.Y += ddy / d * push * 0.6f;
                        }
                    }
                    if (p.Tumble)
                    {
                        int fr = (int)(tf * p.Spin + p.Ph) % 3;
                        if (fr != p.Fr) { p.Fr = fr; p.Name = $"flake_{fr}"; }
                    }
                    var hit = Hit(st, x, y0, p.Y);
                    if (hit is { } hh)
                    {
                        if (hh.kind == 'L') AddSnowTo(hh.hw, x + st.Gx, p.R * 0.45f);
                        p.Y = U(R, -h * 0.15, 0); p.X = U(R, 0, w);
                    }
                    else if (p.Y > ground - p.R) { p.Y = U(R, -h * 0.15, 0); p.X = U(R, 0, w); }
                    else if (p.Y < -h * 0.3f) p.Y = -h * 0.1f;             // a strong updraught: back in from the top later
                    p.Base = x;                                            // where it's drawn this frame
                    break;
                }
                case K.Hail:
                {
                    p.Vy += p.Bounced > 0 ? h * 1.4f * dt : 0;
                    float y0 = p.Y + p.R;
                    p.Y += p.Vy * dt;
                    p.X += (p.Vx + (p.Bounced > 0 ? 0 : p.Vy * wind * 0.5f)) * dt;
                    var hit = p.Vy > 0 ? Hit(st, p.X, y0, p.Y + p.R) : null;
                    float floor = hit is { kind: 'L' } hl ? hl.top : ground;
                    if (hit is { kind: 'I' })
                    {
                        p.Bounced = 0; p.Vy = h * U(R, 1.1, 1.5) * st.Speed; p.Vx = 0; p.Y = U(R, -h * 0.3, 0); p.X = U(R, 0, w);
                    }
                    else if (p.Y + p.R > floor)
                    {
                        if (p.Bounced < 2)                                 // bounces twice, a bit lower each time
                        {
                            if (p.Bounced == 0 && st.Pools.ContainsKey("spray"))
                                for (int i = 0, n = R.Next(1, 3); i < n; i++) Spray(st, p.X, floor, t, "ice");
                            p.Bounced++;
                            p.Vy = -Math.Abs(p.Vy) * U(R, 0.18, 0.3) * (p.Bounced == 2 ? 0.5f : 1f);
                            p.Vx = U(R, -80, 80) * Sc / 3f;
                            p.Y = floor - p.R;
                        }
                        else { p.Bounced = 0; p.Vy = h * U(R, 1.1, 1.5) * st.Speed; p.Vx = 0; p.Y = U(R, -h * 0.3, 0); p.X = U(R, 0, w); }
                    }
                    break;
                }
                case K.Glass:
                    if (p.Wait > 0) p.Wait -= dt;
                    else
                    {
                        p.Vy = Math.Min(p.Vy + 160 * dt, 220);
                        float step = p.Vy * dt;
                        p.Y += step; p.Ran += step; p.Trail += step;
                        p.X += MathF.Sin(p.Ran * 0.05f) * 6 * dt;        // wanders a little as it runs
                        if (p.Trail > 12 * Sc / 3f && st.Pools.ContainsKey("trail"))
                        {
                            p.Trail = 0;
                            var it = Free(st, "trail");
                            if (it != null && R.NextDouble() < 0.7) { it.Until = t + U(R, 0.8, 2.0); it.X = p.X; it.Y = p.Y - 4 * Sc / 3f; it.Img = "spray"; }
                        }
                        if (p.Ran > p.Run || p.Y > ground)
                        {
                            p.X = U(R, 0, w); p.Y = U(R, 0, h * 0.85); p.Vy = 0; p.Ran = 0; p.Trail = 0; p.Wait = U(R, 1, 6); p.Run = U(R, 60, 300) * Sc / 3f;
                        }
                    }
                    break;
                case K.Drift:
                    p.X += p.Vx * dt * (st.Gust > 0.3f ? gust : 1f);
                    if (p.X > w + 20) p.X = -p.Pw - 20;
                    else if (p.X < -p.Pw - 40) p.X = w + 10;
                    break;
                case K.Frost:
                {
                    int stage = Math.Min(3, (int)(t / 25));              // grows a stage every 25 seconds
                    p.Stage = stage;
                    break;
                }
                case K.Leaf:
                case K.Petal:
                {
                    bool leaf = p.T == K.Leaf;
                    float y;
                    if (leaf && !p.Fall)
                    {
                        p.X += p.Vx * gust * dt;
                        y = p.Base + MathF.Sin(tf * p.F + p.Ph) * p.Amp;
                        if (p.X > w + 30) { p.X = -30 - U(R, 0, w * 0.3); p.Base = U(R, 0.1, 0.95) * h; }
                    }
                    else
                    {
                        if (leaf && !p.HasY) { p.Y = U(R, -h, h * 0.6); p.HasY = true; }
                        float y0 = p.Y;
                        p.Y += p.Vy * dt;
                        p.X += p.Vx * gust * dt * (leaf ? 0.35f : 1f);
                        y = p.Y;
                        float xx = p.X + (!leaf ? MathF.Sin(tf * p.F + p.Ph) * p.Amp : 0);
                        if (!leaf && ptr is { } pp)
                        {
                            float ddx = xx - pp.X, ddy = y - pp.Y;
                            if (ddx * ddx + ddy * ddy < swirl2) p.X += (ddx > 0 ? 1 : -1) * 200 * dt;
                        }
                        var hit = Hit(st, xx, y0, y);
                        (float, IntPtr)? landed = null;
                        if (hit is { kind: 'L' } hl) landed = (hl.top, hl.hw);
                        else if (hit == null && y > ground) landed = (ground, IntPtr.Zero);
                        if (landed is { } ld && R.NextDouble() < (leaf ? 0.8 : 0.55)) Settle(st, p, xx, ld.Item1, ld.Item2);
                        if (hit != null || landed != null || p.X > w + 30)
                        {
                            p.Y = U(R, -h * 0.2, 0); p.X = U(R, -w * 0.3, w);
                            y = p.Y;
                        }
                    }
                    p.Base = leaf && !p.Fall ? p.Base : p.Base;
                    p.Pw = p.X + (!leaf ? MathF.Sin(tf * p.F + p.Ph) * p.Amp : 0);   // drawn x
                    p.Phh = y;                                                       // drawn y
                    int f2 = (int)((tf * p.Spins + p.Spin) / (MathF.PI / 4)) % 4;
                    p.Fr = f2;
                    break;
                }
            }
        }
        // snow knocked off a window, falling
        foreach (var e in st.Extra.ToList())
        {
            float y0 = e.Y + e.R;
            e.Vy += 700 * dt;
            e.Y += e.Vy * dt;
            var hit = Hit(st, e.X, y0, e.Y + e.R);
            if (hit is { kind: 'L' } || e.Y + e.R > ground)
            {
                if (hit is { } hh) AddSnowTo(hh.hw, e.X + st.Gx, e.R * 1.2f);
                st.Extra.Remove(e);
            }
        }
        // drips running down window sides, then dropping
        if (st.Pools.TryGetValue("drip", out var drips))
            foreach (var it in drips)
            {
                if (it.Until == 0) continue;
                float dk = FilmK;
                if (it.Phase == "gather")                          // water swelling over the corner
                {
                    it.Wait -= dt;
                    it.Y = it.Top + it.Size * (0.4f + 0.6f * Math.Clamp(1 - it.Wait / 0.9f, 0, 1));
                    if (it.Wait <= 0)
                    {
                        it.Phase = "slide"; it.Vy = 0; it.Wait = 0;
                        if (rects.TryGetValue(it.Hw, out var rc0))
                        {
                            it.Rill = new Rill { Hw = it.Hw, Right = it.X + st.Gx > (rc0.l + rc0.r) / 2, Y0 = it.Top + st.Gy - rc0.t, Y1 = it.Y + st.Gy - rc0.t,
                                                 W = it.Size * 0.4f, Dry = 1e9, Seed = st.R.Next() };
                            st.Rills.Add(it.Rill);
                        }
                    }
                }
                else if (it.Phase == "slide")                     // runs, catches, runs again (stick-slip), thinning as it wets the edge
                {
                    if (it.Wait > 0) { it.Wait -= dt; it.Vy = 0; }
                    else
                    {
                        float top = (45 + 40 * it.Size / (6f * dk)) * dk;
                        it.Vy = Math.Min(it.Vy + 220 * dk * dt, top);
                        it.Y += it.Vy * dt;
                        if (st.R.NextDouble() < 0.9 * dt) it.Wait = U(st.R, 0.08, 0.45);
                    }
                    it.Size = Math.Max(3.4f * dk, it.Size - 0.5f * dk * dt * (it.Vy > 0 ? 1 : 0));
                    if (it.Rill != null && rects.TryGetValue(it.Hw, out var rc1)) it.Rill.Y1 = it.Y + st.Gy - rc1.t;
                    if (it.Y >= it.Bottom) { it.Y = it.Bottom; it.Phase = "hang"; it.Wait = U(st.R, 0.25, 0.75); }
                }
                else if (it.Phase == "hang")                       // gathers under the bottom corner, then lets go
                {
                    it.Wait -= dt;
                    it.Size = Math.Min(it.Size * (1 + 0.5f * dt), 7.5f * dk);
                    if (it.Wait <= 0)
                    {
                        it.Phase = "fall"; it.Vy = 40 * dk;
                        if (it.Rill != null) { it.Rill.Dry = st.T; it.Rill = null; }
                    }
                }
                else
                {
                    float y0 = it.Y;
                    it.Vy += 900 * dt;
                    it.Y += it.Vy * dt;
                    var hit = Hit(st, it.X, y0, it.Y);
                    if (hit is { kind: 'L' } || it.Y > ground)
                    {
                        Splash(st, it.X, hit?.top ?? ground, t);
                        it.Until = 0;
                    }
                }
            }
        // trails dry: from the top down, then gone
        st.Rills.RemoveAll(r => !rects.ContainsKey(r.Hw) || (st.T - r.Dry > 2.2));
        foreach (var r in st.Rills) if (st.T > r.Dry) r.Y0 = Math.Min(r.Y1, r.Y0 + (r.Y1 - r.Y0) * (float)Math.Min(1, dt * 0.9));
        // settled leaves and petals fade away in time, and a strong gust can lift them off
        st.SettledItems.RemoveAll(it => t > it.Until || (gust > 1.45f && R.NextDouble() < 0.6 * dt));
        // pools: splashes, spray, trails, ripples
        if (st.Pools.TryGetValue("splash", out var sp))
            foreach (var it in sp)
                if (it.Until > 0)
                {
                    if (t > it.Until) it.Until = 0;
                    else it.Fr = Math.Min(3, (int)((t - it.Start) / 0.055));
                }
        if (st.Pools.TryGetValue("spray", out var spr))       // droplets thrown up by splashes, and hail shards
            foreach (var it in spr)
                if (it.Until > 0)
                {
                    it.Vy += 900 * Sc / 3f * dt;
                    it.X += it.Vx * dt;
                    it.Y += it.Vy * dt;
                    if (t > it.Until || (it.Vy > 0 && it.Y > it.Floor)) it.Until = 0;
                }
        if (st.Pools.TryGetValue("trail", out var tr)) foreach (var it in tr) if (it.Until > 0 && t > it.Until) it.Until = 0;
        if (st.Pools.TryGetValue("ripple", out var rp)) foreach (var it in rp) if (it.Until > 0 && t > it.Until) it.Until = 0;
        if (st.Pile is { } pile && t > pile.next)            // snow building up, re-shaped about once a second
        {
            float hgt = pile.max * Math.Min(1f, tf / pile.grow);
            int n = pile.bumps.Length - 1;
            var pts = new Vector2[pile.bumps.Length + 2];
            pts[0] = new Vector2(0, h);
            for (int i = 0; i <= n; i++) pts[i + 1] = new Vector2(w * i / n, Snap(ground - hgt * (0.75f + 0.25f * pile.bumps[i]) + Sc));
            pts[^1] = new Vector2(w, h);
            st.Pile = (pile.bumps, pile.max, pile.grow, t + 1, pts);
            st.SPile.QueueRedraw();
        }
    }

    static float Mod(float a, float m) { float r = a % m; return r < 0 ? r + m : r; }

    void Splash(Strip st, float x, float y, double t, bool ripple = false, bool big = false, bool spray = false)
    {
        var it = Free(st, "splash");
        if (it != null) { it.X = x; it.Y = y; it.Until = t + 0.22; it.Start = t; it.Fr = 0; }
        if (spray && st.Pools.ContainsKey("spray")) for (int i = 0; i < (big ? 2 : 1); i++) Spray(st, x, y, t);
        if (ripple)
        {
            var r = Free(st, "ripple");
            if (r != null) { r.X = x; r.Y = y + Sc * 0.3f; r.Until = t + 0.6; }
        }
    }

    void Spray(Strip st, float x, float y, double t, string image = "spray")
    {
        var it = Free(st, "spray");
        if (it == null) return;
        var R = st.R;
        it.X = x; it.Y = y - Sc; it.Vx = U(R, 30, 110) * (R.Next(2) == 0 ? -1 : 1) * Sc / 3f; it.Vy = -U(R, 90, 200) * Sc / 3f;
        it.Floor = y + Sc; it.Until = t + 0.7; it.Img = image;
    }

    // ------------------------------------------------------------ drawing

    void Render(Strip st)
    {
        st.BFrost.Begin(); st.BDrift.Begin(); st.BParts.Begin(); st.BPools.Begin(); st.BWin.Begin();
        int bin = st.RainBin;
        string rainAnchor = bin >= 0 ? SlantAnchor(bin) : "se";
        var rainImgs = new Frame[8];
        if (bin >= 0) for (int l = 0; l < 4; l++) for (int v = 0; v < 2; v++) rainImgs[l * 2 + v] = Img(RainName(l, bin, v));
        float tf = (float)st.T;
        foreach (var p in st.Parts)
        {
            switch (p.T)
            {
                case K.Rain: st.BParts.Add(rainImgs[p.Layer * 2 + p.V], p.X, p.Y, rainAnchor); break;
                case K.Snow: st.BParts.Add(Img(p.Name), p.Base, p.Y); break;
                case K.Hail: case K.Glass: st.BParts.Add(Img(p.Name), p.X, p.Y); break;
                case K.Drift: st.BDrift.Add(Img(p.Name), p.X, p.Y, "nw"); break;
                case K.Frost:
                {
                    var f = Img($"frost_{p.Corner}_{p.Stage}");
                    float x = p.Corner[1] == 'l' ? 0 : st.W, y = p.Corner[0] == 't' ? 0 : st.H;
                    st.BFrost.Add(f, x, y, (p.Corner[0] == 't' ? "n" : "s") + (p.Corner[1] == 'l' ? "w" : "e"));
                    break;
                }
                case K.Leaf: case K.Petal: st.BParts.Add(Img(p.BaseName + p.Fr), p.Pw, p.Phh); break;
            }
        }
        foreach (var e in st.Extra) st.BParts.Add(Img("snow_2"), e.X, e.Y);
        foreach (var (name, list) in st.Pools)
            foreach (var it in list)
            {
                if (it.Until == 0) continue;
                switch (name)
                {
                    case "splash": st.BPools.Add(Img($"splash_{it.Fr}"), it.X, it.Y, "s"); break;
                    case "spray": case "trail": st.BPools.Add(Img(it.Img ?? "spray"), it.X, it.Y); break;
                }
            }
        foreach (var it in st.SettledItems)
        {
            float x = it.Dx, y = it.Dy;
            if (it.Hw != IntPtr.Zero)
            {
                if (!rects.TryGetValue(it.Hw, out var rc)) continue;
                x = rc.l + it.Dx - st.Gx; y = rc.t + it.Dy - st.Gy;
            }
            st.BWin.Add(Img(it.Name), x, y, "s");
        }
        st.BFrost.End(); st.BDrift.End(); st.BParts.End(); st.BPools.End(); st.BWin.End();
        st.SWin.QueueRedraw();
        WindowLayers(st);
        if (st.Pools.ContainsKey("ripple")) st.SPools.QueueRedraw();
    }

    static Vector2[] Clean(List<Vector2> pts)
    {
        var o = new List<Vector2>();
        foreach (var p in pts) if (o.Count == 0 || o[^1].DistanceSquaredTo(p) > 0.01f) o.Add(p);
        if (o.Count > 1 && o[0].DistanceSquaredTo(o[^1]) < 0.01f) o.RemoveAt(o.Count - 1);
        return o.ToArray();
    }

    void FillOutline(ShapeNode n, Vector2[] pts, Color fill, Color line, float width)
    {
        if (pts.Length < 3) return;
        if (Geometry2D.TriangulatePolygon(pts).Length > 0) n.DrawColoredPolygon(pts, fill);
        var loop = new Vector2[pts.Length + 1];
        Array.Copy(pts, loop, pts.Length);
        loop[^1] = pts[0];
        n.DrawPolyline(loop, line, width, !PixelStyle);
    }

    void DrawPile(Strip st, ShapeNode n)
    {
        if (st.Pile is not { pts: { } pts }) return;
        var (fill, line, width) = SnowStyle();
        // just the top edge gets the outline (the rest is off the bottom of the screen)
        if (Geometry2D.TriangulatePolygon(pts).Length > 0) n.DrawColoredPolygon(pts, fill);
        n.DrawPolyline(pts[1..^1], line, width, !PixelStyle);
    }

    void DrawRipples(Strip st, ShapeNode n)
    {
        if (!st.Pools.TryGetValue("ripple", out var rp)) return;
        var col = PixelStyle ? new Color("#9fb6dc") : new Color("#b4c8e6");
        float width = PixelStyle ? Math.Max(1, Sc / 3) : 1;
        foreach (var it in rp)
        {
            if (it.Until == 0) continue;
            float age = 1 - (float)((it.Until - st.T) / 0.6);
            float rx = (1.5f + age * 7) * Sc, ry = rx * 0.28f;
            var pts = new Vector2[25];
            for (int i = 0; i <= 24; i++)
            {
                float a = i / 24f * MathF.Tau;
                pts[i] = new Vector2(it.X + MathF.Cos(a) * rx, it.Y + MathF.Sin(a) * ry);
            }
            n.DrawPolyline(pts, col, width, !PixelStyle);
        }
    }

    /// <summary>The shared layer for things on windows: only drops already falling (they've left the window).
    /// Each window's own snow, water, trails and clinging drops are drawn by DrawWindow on a layer of its own, so
    /// it can fade while that window is dragged.</summary>
    void DrawWindows(Strip st, ShapeNode n) => DrawDrips(st, n, IntPtr.Zero);

    /// <summary>Snow drifts, and a sheet of water, along the exposed tops of one window, with its trails and drops.</summary>
    void DrawWindow(Strip st, ShapeNode n, IntPtr hw)
    {
        if (!rects.TryGetValue(hw, out var rc)) return;
        float cr = CornerR(hw);
        var segs = exposed.GetValueOrDefault(hw) ?? new();
        if (piles.TryGetValue(hw, out var pile) && pile.Length > 0 && pile.Max() >= 0.8f)
        {
            var (fill, line, width) = SnowStyle();
            foreach (var (x0, x1) in segs)
                DrawSnowCap(st, n, pile, rc, x0, x1, x0 <= rc.l + 1, x1 >= rc.r - 1, cr, fill, line, width);
        }
        if (films.TryGetValue(hw, out var fm))
            foreach (var (x0, x1) in segs)
            {
                bool openL = x0 <= rc.l + 1, openR = x1 >= rc.r - 1;
                DrawFilm(st, n, fm, rc.l, rc.t, openL ? rc.l + cr : x0, openR ? rc.r - cr : x1, openL, openR, hw, rc, cr);
                if (openL) DrawCorner(st, n, hw, fm, rc, cr, false);
                if (openR) DrawCorner(st, n, hw, fm, rc, cr, true);
            }
        DrawDrips(st, n, hw);
    }

    // A window being dragged moves on screen at once, but our picture of it can only follow a frame or two later
    // (another app's window, drawn by Windows; our overlay, drawn by us). Up close, water on its edges visibly
    // trailed behind. So whatever sits on a window fades out while it's moving and back in once it settles - it
    // sloshes about meanwhile, so it comes back a little rearranged.
    readonly Dictionary<IntPtr, double> lastMoved = new();
    readonly Dictionary<IntPtr, float> winAlpha = new();

    void WindowLayers(Strip st)
    {
        var live = new HashSet<IntPtr>(piles.Keys.Concat(films.Keys));
        foreach (var r in st.Rills) live.Add(r.Hw);
        if (st.Pools.TryGetValue("drip", out var dp)) foreach (var it in dp) if (it.Until > 0 && it.Phase != "fall" && it.Hw != IntPtr.Zero) live.Add(it.Hw);
        foreach (var hw in st.WinNodes.Keys.Where(h => !live.Contains(h)).ToList()) { st.WinNodes[hw].QueueFree(); st.WinNodes.Remove(hw); }
        foreach (var hw in live)
        {
            if (!st.WinNodes.TryGetValue(hw, out var node) || !GodotObject.IsInstanceValid(node))
            {
                var h = hw;
                st.WinNodes[hw] = node = NewShape(st, "OnWindow", 5, n => DrawWindow(st, n, h));
            }
            float a = winAlpha.GetValueOrDefault(hw, 1);
            node.Visible = a > 0.01f;
            node.Modulate = new Color(1, 1, 1, a);
            if (node.Visible) node.QueueRedraw();
        }
    }

    void FadeMovingWindows(float dt)
    {
        double now = Clock.Now;
        foreach (var hw in rects.Keys)
        {
            bool moving = now - lastMoved.GetValueOrDefault(hw, -9) < 0.15 && !Gripped(hw);     // held by the pointer: it stays put on the window
            float a = winAlpha.GetValueOrDefault(hw, 1);
            a = moving ? Math.Max(0, a - dt * 16) : Math.Min(1, a + dt * 3.5f);       // out in ~60 ms, back in ~0.3 s
            winAlpha[hw] = a;
        }
        foreach (var hw in winAlpha.Keys.Where(h => !rects.ContainsKey(h)).ToList()) { winAlpha.Remove(hw); lastMoved.Remove(hw); grip.Remove(hw); gripped.Remove(hw); }
    }

    /// <summary>Snow lying on a window top: the pile's 8-px columns smoothed into one soft drift (sampled every few
    /// pixels), its base following the window's outline - round the corner's curve where the end is open, so it
    /// sits on the rounding instead of hanging in the air - and rounding down to the frame at open ends like a
    /// snow cap. Where another window cuts it off, it just stops at that window.</summary>
    void DrawSnowCap(Strip st, ShapeNode n, float[] pile, (float l, float t, float r, float b) rc, float x0, float x1,
                     bool openL, bool openR, float R, Color fill, Color line, float width)
    {
        int N = pile.Length;
        float Col(int i) => pile[Math.Clamp(i, 0, N - 1)];
        float H(float x)                         // smoothed height at screen x: a 5-tap kernel, then linear between columns
        {
            float u = (x - rc.l) / 8f;
            int i = (int)MathF.Floor(u); float f = u - i;
            float S(int j) => (Col(j - 2) + 4 * Col(j - 1) + 6 * Col(j) + 4 * Col(j + 1) + Col(j + 2)) / 16f;
            return S(i) * (1 - f) + S(i + 1) * f;
        }
        float Base(float x)                      // the window's top outline, down round the corners
        {
            if (R <= 0) return rc.t;
            float dl = x - rc.l, dr = rc.r - x, d = Math.Min(dl, dr);
            if (d >= R) return rc.t;
            float k = R - Math.Max(0, d);
            return rc.t + R - MathF.Sqrt(Math.Max(0, R * R - k * k));
        }
        float hMax = 0;
        for (int i = Math.Max(0, (int)((x0 - rc.l) / 8)); i <= Math.Min(N - 1, (int)((x1 - rc.l) / 8)); i++) hMax = Math.Max(hMax, pile[i]);
        if (hMax < 0.8f) return;
        float taper = Math.Max(R * 0.8f, hMax * 0.9f) + 1;           // how far in from an open end the cap rounds off
        float step = PixelStyle ? Math.Max(1, Sc) : 3;
        var top = new List<Vector2>();
        var bot = new List<Vector2>();
        int count = Math.Max(2, (int)MathF.Ceiling((x1 - x0) / step) + 1);
        for (int q = 0; q < count; q++)
        {
            float x = q == count - 1 ? x1 : Math.Min(x1, x0 + q * step);
            float h = H(x);
            float e = 1;
            if (openL) e = Math.Min(e, (x - x0) / taper);
            if (openR) e = Math.Min(e, (x1 - x) / taper);
            e = Math.Clamp(e, 0, 1);
            h *= MathF.Sqrt(1 - (1 - e) * (1 - e));                     // a rounded shoulder over the edge, like a snow cap
            float b = Base(x);
            top.Add(new Vector2(x - st.Gx, Snap(b - st.Gy - h)));
            bot.Add(new Vector2(x - st.Gx, b - st.Gy));
        }
        var poly = new List<Vector2>(top);
        for (int q = bot.Count - 1; q >= 0; q--) poly.Add(bot[q]);
        var pts = Clean(poly);
        if (pts.Length >= 3 && Geometry2D.TriangulatePolygon(pts).Length > 0) n.DrawColoredPolygon(pts, fill);
        var edge = new List<Vector2>();                                // the outline along the snow's surface only
        foreach (var v in top) if (edge.Count == 0 || edge[^1] != v) edge.Add(v);
        if (edge.Count >= 2) n.DrawPolyline(edge.ToArray(), line, width, !PixelStyle);
    }

    /// <summary>The water going round a window's top corner: a curved band following the corner's rounding, as
    /// thick as the film where it leaves the top and as thick as the trail (or nothing) where it reaches the side.</summary>
    void DrawCorner(Strip st, ShapeNode n, IntPtr hw, Film fm, (float l, float t, float r, float b) rc, float R, bool right)
    {
        float k = FilmK, dry = 0.25f * k;
        int n0 = fm.H.Length;
        int col = Math.Clamp((int)((right ? rc.r - R - rc.l : R) / fm.D), 0, n0 - 1);     // the column the film ends on
        float hEnd = col <= 0 || col >= n0 - 1 ? fm.H[col] : 0.25f * fm.H[col - 1] + 0.5f * fm.H[col] + 0.25f * fm.H[col + 1];
        if (hEnd > dry) return;                     // the film reaches the corner and draws it, in one piece
        var arc = CornerArc(st, hw, rc, R, right, 0);
        if (arc == null) return;
        var (body, rim, lw) = WaterLook();
        var (outer, inner, shine) = arc.Value;
        int N = outer.Length - 1;
        var surf = body; surf.A = body.A * 1.15f;
        var frame = body; frame.A = body.A * 0.45f;
        var pts = new Vector2[2 * (N + 1)]; var cols = new Color[pts.Length];
        for (int i = 0; i <= N; i++) { pts[2 * i] = outer[i]; cols[2 * i] = surf; pts[2 * i + 1] = inner[i]; cols[2 * i + 1] = frame; }
        var idx = new int[N * 6];
        for (int i = 0, t = 0; i < N; i++)
        {
            int a0 = 2 * i, b0 = 2 * i + 1, a1 = 2 * i + 2, b1 = 2 * i + 3;
            idx[t++] = a0; idx[t++] = a1; idx[t++] = b0; idx[t++] = b0; idx[t++] = a1; idx[t++] = b1;
        }
        RenderingServer.CanvasItemAddTriangleArray(n.GetCanvasItem(), idx, pts, cols);
        n.DrawPolylineColors(outer, shine.Select(f => new Color(rim.R, rim.G, rim.B, rim.A * f)).ToArray(), lw, !PixelStyle);
    }

    /// <summary>The water going round a window's top corner, from the top (as thick as the film there) to the side
    /// (as thick as the trail running down it, or thinning away to nothing): the surface and frame points along the
    /// corner's curve, strip-local, and how brightly each catches the light.</summary>
    (Vector2[] outer, Vector2[] inner, float[] shine)? CornerArc(Strip st, IntPtr hw, (float l, float t, float r, float b) rc, float R, bool right, float hTop)
    {
        float hSide = 0;
        foreach (var r in st.Rills)
            if (r.Hw == hw && r.Right == right && r.Y0 <= R + 1.5f && r.Y1 > r.Y0 + 1)
                hSide = Math.Max(hSide, r.W * (st.T > r.Dry ? 1 - (float)Math.Min(1, (st.T - r.Dry) / 2.2) : 1));
        if (hTop <= 0 && hSide <= 0) return null;
        var (_, _, lw) = WaterLook();
        float Rr = Math.Max(R, 0.5f);
        var c = new Vector2((right ? rc.r - Rr : rc.l + Rr) - st.Gx, rc.t + Rr - st.Gy);
        int N = Math.Clamp((int)(Rr * 1.2f), 4, 14);
        var inner = new Vector2[N + 1]; var outer = new Vector2[N + 1]; var shine = new float[N + 1];
        for (int i = 0; i <= N; i++)
        {
            float t = i / (float)N, s = t * t * (3 - 2 * t);
            float ang = MathF.PI * 0.5f + (right ? -1 : 1) * MathF.PI * 0.5f * t;        // from straight up to straight out
            var dir = new Vector2(MathF.Cos(ang), -MathF.Sin(ang));
            float h = hTop + (hSide - hTop) * s;
            if (hSide <= 0) h *= MathF.Sqrt(Math.Max(0, 1 - s));                        // nothing running down: it thins away round the corner
            inner[i] = c + dir * Rr; outer[i] = c + dir * (Rr + h);
            if (PixelStyle) outer[i] = new Vector2(MathF.Round(outer[i].X / lw) * lw, MathF.Round(outer[i].Y / lw) * lw);
            shine[i] = right ? 0.35f + 0.3f * (1 - t) : 0.65f + 0.35f * t;           // the left corner faces the light
        }
        return (outer, inner, shine);
    }

    (Color body, Color rim, float lw) WaterLook() => PixelStyle
        ? (new Color(0.66f, 0.78f, 0.93f, 0.66f), new Color(0.9f, 0.95f, 1f, 0.9f), Math.Max(1, Sc / 3))
        : (new Color(0.74f, 0.84f, 0.96f, 0.6f), new Color(1f, 1f, 1f, 0.75f), 1f);

    /// <summary>Drips in the same water as the film on top: a wet trail down the window's side that dries from the
    /// top, and the drop itself -- a bead swelling over the corner, a teardrop that runs and catches on the way
    /// down, a drop hanging under the bottom corner, then falling, stretched.</summary>
    /// <summary>hw: that window's trails and clinging drops; IntPtr.Zero: drops that are falling free.</summary>
    void DrawDrips(Strip st, ShapeNode n, IntPtr hw)
    {
        var (body, rim, lw) = WaterLook();
        float k = FilmK;
        Vector2 P(float x, float y) => PixelStyle ? new Vector2(MathF.Round(x / lw) * lw, MathF.Round(y / lw) * lw) : new Vector2(x, y);
        foreach (var r in st.Rills)
        {
            if (r.Hw != hw || !rects.TryGetValue(r.Hw, out var rc) || r.Y1 - r.Y0 < 2) continue;
            float fade = st.T > r.Dry ? 1 - (float)Math.Min(1, (st.T - r.Dry) / 2.2) : 1;
            float edgeX = (r.Right ? rc.r : rc.l) - st.Gx, outward = r.Right ? 1 : -1;
            float y0 = rc.t + r.Y0 - st.Gy, y1 = rc.t + r.Y1 - st.Gy;
            var rng = new Random(r.Seed);
            float ph = U(rng, 0, 6.3f), fr = U(rng, 0.05f, 0.11f);
            int segs = Math.Max(2, (int)((y1 - y0) / (4 * k)));
            var left = new Vector2[segs + 1]; var right = new Vector2[segs + 1];
            for (int i = 0; i <= segs; i++)
            {
                float y = y0 + (y1 - y0) * i / segs;
                float from = (y - y0) / (6 * k);                       // full width where it leaves the corner, then wavering
                float wav = 0.7f + 0.3f * MathF.Sin((y - rc.t + st.Gy) * fr / k + ph);
                float w = r.W * fade * (from < 1 ? 1 + (wav - 1) * from : wav) * Math.Min(1, (y1 - y) / (3 * k) + 0.35f);
                left[i] = P(edgeX + outward * w, y); right[i] = P(edgeX, y);      // "left" = the outer, lit side
            }
            var poly = new Vector2[(segs + 1) * 2];
            for (int i = 0; i <= segs; i++) { poly[i] = left[i]; poly[poly.Length - 1 - i] = right[i]; }
            var c = body; c.A *= 0.75f * fade;
            if (Geometry2D.TriangulatePolygon(poly).Length > 0) n.DrawColoredPolygon(poly, c);
            var rc2 = rim; rc2.A *= 0.6f * fade;
            n.DrawPolyline(left, rc2, lw, !PixelStyle);                         // the lit side
        }
        if (!st.Pools.TryGetValue("drip", out var drips)) return;
        foreach (var it in drips)
        {
            if (it.Until == 0) continue;
            if (it.Phase == "fall" ? hw != IntPtr.Zero : it.Hw != hw) continue;
            float r = it.Size * 0.5f, x = it.X + it.Side * r * 0.75f, y = it.Y;
            switch (it.Phase)
            {
                case "gather":
                {
                    float g = Math.Clamp((y - it.Top) / Math.Max(0.1f, it.Size), 0.2f, 1);
                    Drop(n, P(x, y), r * g, r * g, 0, body, rim, lw);
                    break;
                }
                case "slide":
                    Drop(n, P(x, y), r, r * (it.Vy > 1 ? 1.15f : 1f), r * (it.Vy > 1 ? 2.4f : 1.4f), body, rim, lw);
                    break;
                case "hang":
                    Drop(n, P(x, y + r * 0.6f), r, r * 1.25f, r * 1.2f, body, rim, lw);
                    break;
                default:                                                           // falling: stretched by its speed
                    float stretch = Math.Min(2.2f, 1 + it.Vy / (900 * k));
                    Drop(n, P(x, y), r * 0.85f, r * 0.85f * stretch, r * 0.6f * stretch, body, rim, lw);
                    break;
            }
        }
    }

    /// <summary>A drop of water: a round bottom (rx, ry) with a tail of the given length above it, clear with a
    /// lit rim on the upper left and a glint.</summary>
    void Drop(ShapeNode n, Vector2 c, float rx, float ry, float tail, Color body, Color rim, float lw)
    {
        if (rx < 0.4f) return;
        const int N = 14;
        var pts = new List<Vector2>(N + 3);
        for (int i = 0; i <= N; i++)                                   // the bottom half and sides, left to right
        {
            float a = MathF.PI + MathF.PI * i / N;
            pts.Add(c + new Vector2(MathF.Cos(a) * rx, -MathF.Sin(a) * ry));
        }
        if (tail > 0.5f) pts.Add(c + new Vector2(rx * 0.25f, -ry * 0.3f - tail * 0.6f));
        pts.Add(c + new Vector2(0, -ry * 0.2f - tail));                 // the tip
        if (tail > 0.5f) pts.Add(c + new Vector2(-rx * 0.25f, -ry * 0.3f - tail * 0.6f));
        var poly = pts.ToArray();
        var fill = body; fill.A = Math.Min(1, body.A * 1.25f);
        if (Geometry2D.TriangulatePolygon(poly).Length > 0) n.DrawColoredPolygon(poly, fill);
        // lit rim on the upper left, a darker edge underneath (light bending through it), and a glint
        var arc = new Vector2[6];
        for (int i = 0; i < 6; i++) { float a = MathF.PI * (0.62f + 0.5f * i / 5f); arc[i] = c + new Vector2(MathF.Cos(a) * rx * 0.92f, -MathF.Sin(a) * ry * 0.92f); }
        n.DrawPolyline(arc, rim, lw, !PixelStyle);
        var under = new Vector2[6];
        for (int i = 0; i < 6; i++) { float a = MathF.PI * (1.25f + 0.5f * i / 5f); under[i] = c + new Vector2(MathF.Cos(a) * rx * 0.95f, -MathF.Sin(a) * ry * 0.95f); }
        n.DrawPolyline(under, new Color(0.25f, 0.35f, 0.5f, PixelStyle ? 0.5f : 0.35f), lw, !PixelStyle);
        if (rx > 1.6f * FilmK)
        {
            var gp = c + new Vector2(-rx * 0.35f, -ry * 0.35f);
            if (PixelStyle) n.DrawRect(new Rect2(MathF.Round(gp.X / lw) * lw, MathF.Round(gp.Y / lw) * lw, lw, lw), new Color(1, 1, 1, 0.95f));
            else n.DrawCircle(gp, Math.Max(0.7f, rx * 0.22f), new Color(1, 1, 1, 0.9f));
        }
    }

    // ------------------------------------------------------------ water on the window tops

    float FilmK => Sc / 3f;

    int Beads(Film fm)          // tests: separate wet stretches along the edge
    {
        int c = 0; bool inside = false;
        foreach (var v in fm.H) { bool w = v > 0.25f * FilmK; if (w && !inside) c++; inside = w; }
        return c;
    }

    void AddWater(IntPtr hw, float screenX, float amount)
    {
        if (!rects.TryGetValue(hw, out var rc)) return;
        var fm = FilmFor(hw, rc);
        int i = (int)((screenX - rc.l) / fm.D);
        if (i < 0 || i >= fm.H.Length) return;
        float cap = 8f * FilmK;
        // a drop lands as a little mound: most of it where it hits, some either side
        for (int k = -1; k <= 1; k++)
        {
            int j = i + k;
            if (j < 0 || j >= fm.H.Length) continue;
            fm.H[j] = Math.Min(cap, fm.H[j] + amount * (k == 0 ? 0.5f : 0.25f));
        }
        // the impact pushes water outwards both ways: a ripple runs off along the edge
        if (fm.H[i] > 0.6f * FilmK)
        {
            float kick = 14f * FilmK * amount;
            if (i > 0) fm.F[i - 1] -= kick;
            if (i < fm.F.Length) fm.F[i] += kick;
        }
    }

    Film FilmFor(IntPtr hw, (float l, float t, float r, float b) rc)
    {
        float d = Math.Max(2f, 3f * FilmK);
        int n = Math.Max(2, (int)((rc.r - rc.l) / d) + 1);
        if (!films.TryGetValue(hw, out var fm) || fm.D != d)
        {
            fm = new Film(n, d) { LastL = rc.l };
            films[hw] = fm;
        }
        else if (fm.H.Length != n)                         // resized: keep the water that still fits
        {
            var nf = new Film(n, d) { LastL = rc.l };
            Array.Copy(fm.H, nf.H, Math.Min(n, fm.H.Length));
            films[hw] = fm = nf;
        }
        return fm;
    }

    /// <summary>Shallow water along each wet window top ("virtual pipes": the water in each column pushes on its
    /// neighbours by its height; the flow has a little momentum, so mounds spread in ripples and slosh).</summary>
    void FlowFilms(float dt, bool raining)
    {
        if (films.Count == 0) return;
        float k = FilmK;
        float g = 70f * k, drag = 8f;                    // wave speed ~ sqrt(g h); drag = how quickly it settles (it's a thin film: viscous)
        float dry = 0.18f * k, creep = 1.3f * k;           // below "dry" the edge counts as dry; water only creeps onto it from "creep" up
        float evap = (raining ? 0.03f : 0.35f) * k;        // px per second
        float soak = raining ? 0.55f : 0.12f;               // and a share per second runs off the back of the frame
        int steps = Math.Clamp((int)MathF.Ceiling(dt * 120), 1, 4);
        float h = dt / steps;
        foreach (var (hw, fm) in films.ToList())
        {
            if (!rects.TryGetValue(hw, out var rc)) continue;
            if (fm.H.Length != Math.Max(2, (int)((rc.r - rc.l) / fm.D) + 1)) FilmFor(hw, rc);
            var fmm = films[hw];
            var H = fmm.H; var F = fmm.F; int n = H.Length; float D = fmm.D;
            // the window moving sideways: the water lags behind (sloshes to the trailing side)
            float vx = dt > 0 ? (rc.l - fmm.LastL) / dt : 0;
            float accel = Math.Clamp((vx - fmm.Vx) / Math.Max(dt, 1e-3f), -6000, 6000);
            fmm.Vx = vx; fmm.LastL = rc.l;
            var ex = exposed.GetValueOrDefault(hw);
            bool openL = ex != null && ex.Any(s => s.x0 <= rc.l + 1), openR = ex != null && ex.Any(s => s.x1 >= rc.r - 1);
            for (int s = 0; s < steps; s++)
            {
                for (int i = 0; i < n - 1; i++)
                {
                    float a = H[i], b = H[i + 1];
                    // pinned: thin water doesn't spread onto a dry edge (so it sits in beads until they merge)
                    if ((b < dry && a < creep) || (a < dry && b < creep)) { F[i] = 0; continue; }
                    F[i] += h * (g * (a - b) / D - accel * 0.02f * (a + b) * 0.5f);
                    F[i] *= MathF.Max(0, 1 - drag * h);
                }
                // never move more water out of a column than it has
                for (int i = 0; i < n; i++)
                {
                    float outF = (i < n - 1 ? Math.Max(0, F[i]) : 0) + (i > 0 ? Math.Max(0, -F[i - 1]) : 0);
                    float most = H[i] * D / h;
                    if (outF > most && outF > 0)
                    {
                        float sc = most / outF;
                        if (i < n - 1 && F[i] > 0) F[i] *= sc;
                        if (i > 0 && F[i - 1] < 0) F[i - 1] *= sc;
                    }
                }
                for (int i = 0; i < n; i++)
                {
                    float inF = (i > 0 ? F[i - 1] : 0) - (i < n - 1 ? F[i] : 0);
                    H[i] = Math.Max(0, H[i] + h * inF / D);
                }
                // over an open corner a little runs off (the rest leaves as the drips)
                if (openL && H[0] > creep) H[0] -= (H[0] - creep) * Math.Min(1, 3 * h);
                if (openR && H[n - 1] > creep) H[n - 1] -= (H[n - 1] - creep) * Math.Min(1, 3 * h);
            }
            float total = 0;
            for (int i = 0; i < n; i++) { H[i] = Math.Max(0, H[i] - evap * dt - H[i] * soak * dt); total += H[i]; }
            if (total < dry) films.Remove(hw);
        }
    }

    static readonly List<Vector2> filmPts = new();

    /// <summary>How hard a column of water pushes on its neighbours. Thick water just levels out; thin water
    /// (under about 1.5 px at normal size) pushes *less* the more it has, so a thin film is unstable and pulls
    /// itself into beads -- surface tension, roughly. Rain keeps the film thick; as it eases off the film beads up.</summary>
    static float Press(float h, float k)
    {
        float h0 = 3f * k;
        return h - 3f * h * MathF.Exp(-h / h0);
    }

    /// <summary>One exposed stretch of a window's water: a clear, slightly blue body with a bright rim on top
    /// and a glint on the fuller beads.</summary>
    void DrawFilm(Strip st, ShapeNode node, Film fm, float left, float top, float x0, float x1, bool flowL = false, bool flowR = false,
                  IntPtr hw = default, (float l, float t, float r, float b) rc = default, float cornerRad = 0)
    {
        float k = FilmK, dry = 0.25f * k;
        var H = fm.H; int n = H.Length; float D = fm.D;
        var (body, rim, _) = WaterLook();
        var shade = new Color(0.25f, 0.35f, 0.5f, PixelStyle ? 0.45f : 0.3f);
        float lw = PixelStyle ? Math.Max(1, Sc / 3) : 1f;
        int i0 = Math.Max(0, (int)((x0 - left) / D)), i1 = Math.Min(n - 1, (int)((x1 - left) / D));
        float ox = st.Gx, oy = st.Gy;
        float Hs(int i) => i <= 0 || i >= n - 1 ? H[Math.Clamp(i, 0, n - 1)] : 0.25f * H[i - 1] + 0.5f * H[i] + 0.25f * H[i + 1];
        int iStart = -1;
        for (int i = i0; i <= i1 + 1; i++)
        {
            bool w = i <= i1 && Hs(i) > dry;
            if (w && iStart < 0) iStart = i;
            if (!w && iStart >= 0)
            {
                int a = iStart, b = i - 1;
                iStart = -1;
                float xa = Math.Max(x0, left + a * D - D * 0.5f), xb = Math.Min(x1, left + b * D + D * 0.5f);
                if (flowL && a == i0) xa = x0;                 // reaches the corner: runs right up to its curve
                if (flowR && b == i1) xb = x1;
                if (xb - xa < 1) continue;
                // the shape: a short wet stretch is a bead (a lens holding its water, rounder the fuller it is);
                // a long one is the film itself, rounding down to the frame at its ends (the meniscus)
                float width = xb - xa, vol = 0;
                for (int j = a; j <= b; j++) vol += Hs(j) * D;
                bool bead = width < 18 * k;
                float dome = bead ? Math.Min(1.5f * vol / Math.Max(1, width), width * 0.45f) : 0;
                float Shape(int j)
                {
                    float x = Math.Clamp(left + j * D, xa, xb);
                    if (bead)
                    {
                        float u = (x - (xa + xb) * 0.5f) / (width * 0.5f);
                        return dome * MathF.Sqrt(Math.Max(0, 1 - u * u));
                    }
                    float el = flowL && xa <= x0 + 0.5f ? 1e9f : x - xa, er = flowR && xb >= x1 - 0.5f ? 1e9f : xb - x;   // flows on round the corner
                    float edge = Math.Min(el, er), taper = Math.Min(1, edge / (2.5f * D));
                    return Hs(j) * MathF.Sqrt(taper);
                }
                filmPts.Clear();
                bool joinL = flowL && xa <= x0 + 0.5f, joinR = flowR && xb >= x1 - 0.5f;
                for (int j = a; j <= b; j++)
                {
                    float x = Math.Clamp(left + j * D, xa, xb), hj = Shape(j);
                    if (PixelStyle) { float q = Math.Max(1, Sc / 3f); x = MathF.Round(x / Sc) * Sc; hj = MathF.Round(hj / q) * q; }
                    filmPts.Add(new Vector2(x - ox, top - hj - oy));
                }
                // where it carries on round a corner, the surface reaches right to the corner's curve at full height
                if (joinL && filmPts.Count > 0 && filmPts[0].X > xa - ox + 0.01f) filmPts.Insert(0, new Vector2(xa - ox, filmPts[0].Y));
                if (joinR && filmPts.Count > 0 && filmPts[^1].X < xb - ox - 0.01f) filmPts.Add(new Vector2(xb - ox, filmPts[^1].Y));
                int m = filmPts.Count;
                if (m < 2) continue;
                var surfTop = body; surfTop.A = body.A * 1.15f;
                var atFrame = body; atFrame.A = body.A * 0.45f;
                // one strip of triangles, brightest at the surface and clearest down at the frame: (surface, frame)
                // pairs from one end to the other -- round a corner's curve too, where the water carries on that way
                var tops = new List<Vector2>(m + 30); var bots = new List<Vector2>(m + 30); var shines = new List<float>(m + 30);
                var arcL = joinL ? CornerArc(st, hw, rc, cornerRad, false, top - oy - filmPts[0].Y) : null;
                var arcR = joinR ? CornerArc(st, hw, rc, cornerRad, true, top - oy - filmPts[^1].Y) : null;
                if (arcL != null)
                    for (int q = arcL.Value.outer.Length - 1; q >= 1; q--) { tops.Add(arcL.Value.outer[q]); bots.Add(arcL.Value.inner[q]); shines.Add(arcL.Value.shine[q]); }
                else { tops.Add(new Vector2(xa - ox, top - oy)); bots.Add(new Vector2(xa - ox, top - oy)); shines.Add(-1); }
                for (int q = 0; q < m; q++)
                {
                    float dy = (q + 1 < m ? filmPts[q + 1].Y : filmPts[q].Y) - (q > 0 ? filmPts[q - 1].Y : filmPts[q].Y);   // >0: surface falling to the right
                    tops.Add(filmPts[q]); bots.Add(new Vector2(filmPts[q].X, top - oy));
                    shines.Add(Math.Clamp(0.55f + dy / Math.Max(1f, k) * 0.35f, 0.25f, 1f));       // light from the upper left
                }
                if (arcR != null)
                    for (int q = 1; q < arcR.Value.outer.Length; q++) { tops.Add(arcR.Value.outer[q]); bots.Add(arcR.Value.inner[q]); shines.Add(arcR.Value.shine[q]); }
                else { tops.Add(new Vector2(xb - ox, top - oy)); bots.Add(new Vector2(xb - ox, top - oy)); shines.Add(-1); }
                int pc = tops.Count;
                var tp = new Vector2[2 * pc]; var tc = new Color[tp.Length];
                for (int q = 0; q < pc; q++)
                {
                    tp[2 * q] = tops[q]; tc[2 * q] = shines[q] < 0 ? atFrame : surfTop;
                    tp[2 * q + 1] = bots[q]; tc[2 * q + 1] = atFrame;
                }
                var idx = new int[(pc - 1) * 6];
                for (int q = 0, t = 0; q + 1 < pc; q++)
                {
                    int a0 = 2 * q, b0 = 2 * q + 1, a1 = 2 * q + 2, b1 = 2 * q + 3;
                    idx[t++] = a0; idx[t++] = a1; idx[t++] = b0;
                    idx[t++] = b0; idx[t++] = a1; idx[t++] = b1;
                }
                RenderingServer.CanvasItemAddTriangleArray(node.GetCanvasItem(), idx, tp, tc);
                // the bright surface, along the film and round the corners
                var rimPts = new List<Vector2>(pc); var rimCols = new List<Color>(pc);
                for (int q = 0; q < pc; q++)
                    if (shines[q] >= 0) { rimPts.Add(tops[q]); rimCols.Add(new Color(rim.R, rim.G, rim.B, rim.A * shines[q])); }
                if (rimPts.Count >= 2) node.DrawPolylineColors(rimPts.ToArray(), rimCols.ToArray(), lw, !PixelStyle);
                node.DrawLine(new Vector2(xa - ox, top - oy + lw * 0.5f), new Vector2(xb - ox, top - oy + lw * 0.5f), shade, lw);   // where it meets the frame
                // a glint on each fuller bead
                for (int j = Math.Max(a, 1); j < Math.Min(b, n - 1); j++)
                {
                    float hj = Shape(j);
                    if (hj > 1.4f * k && hj >= Shape(j - 1) && hj >= Shape(j + 1))
                    {
                        var c = new Vector2(left + j * D - D * 0.4f - ox, top - hj * 0.62f - oy);
                        if (PixelStyle) node.DrawRect(new Rect2(MathF.Round(c.X / lw) * lw, MathF.Round(c.Y / lw) * lw, lw, lw), new Color(1, 1, 1, 0.95f));
                        else node.DrawCircle(c, Math.Max(0.8f, 0.45f * k), new Color(1, 1, 1, 0.9f));
                    }
                }
            }
        }
    }

    public Dictionary<string, object> Status() => new()
    {
        ["strips"] = strips.Count,
        ["exposed"] = exposed.ToDictionary(kv => ((long)kv.Key).ToString(), kv => kv.Value.Select(s => new[] { (int)s.x0, (int)s.x1 }).ToList()),
        ["parts"] = strips.Sum(s => s.Parts.Count),
        ["drawn"] = strips.Sum(s => s.BParts.Count + s.BPools.Count + s.BWin.Count + s.BDrift.Count + s.BFrost.Count),
        ["wins"] = Wins.Count,
        ["piles"] = piles.Count,
        ["wet"] = wet.Count,
        ["drips"] = strips.SelectMany(st => st.Pools.GetValueOrDefault("drip") ?? new List<Pool>()).Where(it => it.Until > 0).Select(it => $"{it.Phase} {it.X:0},{it.Y:0}").ToList(),
        ["rills"] = strips.Sum(st => st.Rills.Count),
        ["wind"] = strips.Count > 0 ? Math.Round(strips[0].Wind, 3) : 0,
        ["dry"] = strips.Count > 0 && !Near ? DrySpans(strips[0].Area, strips[0].Area.B, 120, 96).Select(d => new[] { (int)d.a, (int)d.b }).ToList() : null,
        ["rects"] = rects.ToDictionary(kv => ((long)kv.Key).ToString(), kv => new[] { kv.Value.l, kv.Value.t, kv.Value.r, kv.Value.b }),
        ["films"] = films.ToDictionary(kv => ((long)kv.Key).ToString(), kv => new { max = Math.Round(kv.Value.H.Max(), 2), volume = Math.Round(kv.Value.H.Sum() * kv.Value.D), beads = Beads(kv.Value) }),
        ["settled"] = strips.Sum(s => s.SettledItems.Count),
        ["shown"] = strips.Count(s => s.Shown),
        ["on_top"] = OnTop,
        ["hwnds"] = strips.Select(s => (long)s.Ov.Hwnd).ToList(),
        ["win"] = strips.Select(s =>
        {
            var d = new Dictionary<string, object> { ["own"] = s.OwnWindow, ["size"] = new[] { s.Ov.Win.Size.X, s.Ov.Win.Size.Y }, ["scale"] = new[] { s.Ov.Scale.X, s.Ov.Scale.Y },
                ["origin"] = new[] { s.Ov.Origin.X, s.Ov.Origin.Y }, ["root_visible"] = s.Root.IsVisibleInTree(), ["godot_visible"] = s.Ov.Win.Visible, ["mode"] = s.Ov.Win.Mode.ToString() };
            if (Win32.IsWindows && s.Ov.Hwnd != IntPtr.Zero)
            {
                Win32.WindowRect(s.Ov.Hwnd, out var r);
                d["rect"] = new[] { r.Left, r.Top, r.Right, r.Bottom };
                d["ex"] = Win32.GetExStyle(s.Ov.Hwnd);
                d["visible"] = Win32.IsWindowVisible(s.Ov.Hwnd);
                d["iconic"] = Win32.IsIconic(s.Ov.Hwnd);
            }
            return d;
        }).ToList(),
    };
}

/// <summary>Everything weather on screen: the sky layer, the near-camera layer, and the mossy taskbar.</summary>
public sealed class WeatherFx
{
    readonly App app;
    public readonly SkyLayer Sky, Near;
    readonly List<Sprite2D> moss = new();
    string mossSig;

    public WeatherFx(App app)
    {
        this.app = app;
        Sky = new SkyLayer(app, false);
        Near = new SkyLayer(app, true);
    }

    public float? DrySpot(Area a, float ground, int w, int h, float cx) => Sky.DrySpot(a, ground, w, h, cx);
    public void Clear() { Sky.Clear(); Near.Clear(); ClearMoss(); }
    public void Rebuild() { Sky.Rebuild(); Near.Rebuild(); mossSig = null; }
    public void Restack() { Sky.Restack(); Near.Restack(); }
    public void Lift() { Sky.Lift(); Near.Lift(); }
    public IEnumerable<IntPtr> BackWindows() => Sky.OnTop ? Array.Empty<IntPtr>() : Sky.Hwnds;
    public object Status() => new Dictionary<string, object> { ["sky"] = Sky.Status(), ["near"] = Near.Status(), ["moss"] = moss.Count, ["props"] = moss.Count(m => GodotObject.IsInstanceValid(m) && m.HasMeta("x")) };

    public void Sync()
    {
        Sky.Sync();
        Near.Sync();
        SyncMoss();
    }

    public void Step(double dt)
    {
        Sky.Step(dt);
        Near.Step(dt);
        // an overlay that was rebuilt (monitor setting, a monitor unplugged) takes its moss with it: start again
        if (moss.Any(m => !GodotObject.IsInstanceValid(m) || m.IsQueuedForDeletion())) { ClearMoss(); SyncMoss(); }
        foreach (var m in moss)                // duck out on a monitor showing a full-screen app
        {
            var v = m.GetMeta("area").AsVector4();
            var a = new Area(v.X, v.Y, v.Z, v.W);
            bool show = !app.Covered(a.Cx, a.B - 2);
            if (m.Visible != show) m.Visible = show;
            var ov = app.Ovs.ForArea(a);
            if (ov != null) PlaceMoss(m, ov, a);
        }
    }

    // ---- the ground along the top edge of the taskbar: moss (toadstools, glowing mushrooms), a street kerb
    // (hydrant, cone, storm drain) or a lawn (daisies, clover).
    public static readonly (string id, string label)[] Grounds = { ("none", "None"), ("moss", "Moss"), ("street", "Street"), ("grass", "Grass") };
    public static string CanFor(string ground) => ground switch { "street" => "dumpster", "grass" => "bin", _ => "can" };

    // With weather on it turns wet, snowy, leafy or night-glowy to match.
    string Variant()
    {
        var wx = app.Weather.Now();
        if (wx == null) return "moss";
        if (wx.Kind == "snow") return "snow";
        if (wx.Wet) return "wet";
        if (wx.Windy) return "leaves";
        return wx.Night ? "night" : "moss";
    }

    void ClearMoss()
    {
        foreach (var m in moss) if (GodotObject.IsInstanceValid(m)) m.QueueFree();
        moss.Clear();
        mossSig = null;
    }

    void SyncMoss()
    {
        if (!Settings.Bool("ground") || app.Snoozed() || app.Quitting) { if (moss.Count > 0) ClearMoss(); return; }
        string kind = Settings.Str("ground_kind", "moss") is "street" or "grass" ? Settings.Str("ground_kind") : "moss";
        string sig = string.Join("|", app.Ovs.List.Select(o => o.Area.ToString() + "#" + o.GetHashCode())) + app.Scale + Settings.Str("style") + Variant() + kind;
        if (sig == mossSig) return;
        ClearMoss();
        mossSig = sig;
        var sp = new Sprites("_ground", app.Scale, Settings.Str("style", "painted"));
        string v = Variant();
        string name = v == "moss" ? kind : $"{kind}_{v}";
        var tile = sp.Has(name) ? sp.Get(name, 'r') : sp.Has(kind) ? sp.Get(kind, 'r') : sp.Get("moss", 'r');
        if (tile == null) return;
        foreach (var ov in app.Ovs.List)
        {
            var a = ov.Area;
            var s = new Sprite2D
            {
                Texture = tile.Tex, Centered = false, RegionEnabled = true, TextureRepeat = CanvasItem.TextureRepeatEnum.Enabled,
                RegionRect = new Rect2(0, 0, a.W / tile.Draw, tile.Tex.GetHeight()), ZIndex = -5,
            };
            s.SetMeta("area", new Vector4(a.L, a.T, a.R, a.B));
            s.SetMeta("draw", tile.Draw);
            s.SetMeta("h", tile.H);
            s.SetMeta("sc", sp.Scale);
            ov.Sky.AddChild(s);
            PlaceMoss(s, ov, a);
            moss.Add(s);
            Props(sp, kind, v, ov, a);
        }
    }

    /// <summary>The props along one screen's ground (hydrants and barricades, flowers and fences, stumps and ferns):
    /// placed one by one at uneven gaps from a shuffled bag, so the same one never comes twice in a row and no
    /// stretch repeats. The same screen always gets the same scene (seeded by the ground and the screen).</summary>
    void Props(Sprites sp, string kind, string v, Overlay ov, Area a)
    {
        if (sp.Meta["props"]?[kind] is not System.Text.Json.Nodes.JsonArray list || list.Count == 0) return;
        var names = list.Select(n => (string)n?["name"]).Where(n => n != null).ToList();
        int seed = 17;
        foreach (char ch in kind) seed = seed * 31 + ch;
        seed = seed * 31 + (int)a.L; seed = seed * 31 + (int)a.W;
        var rng = new Random(seed);
        float k = sp.Scale / 3f;
        var bag = new List<string>();
        string last = null;
        float x = a.L + rng.Next(30, 200) * k;
        var tint = v switch { "night" => new Color(0.62f, 0.66f, 0.86f), "wet" => new Color(0.84f, 0.86f, 0.93f), _ => Colors.White };
        while (true)
        {
            if (bag.Count == 0)
            {
                bag = names.OrderBy(_ => rng.Next()).ToList();
                if (bag.Count > 1 && bag[0] == last) (bag[0], bag[^1]) = (bag[^1], bag[0]);
            }
            string n = bag[0];
            bag.RemoveAt(0);
            last = n;
            string frame = $"prop_{kind}_{n}" + (v == "snow" ? "_snow" : "");
            char face = rng.Next(2) == 0 ? 'r' : 'l';
            var f = sp.Has(frame) ? sp.Get(frame, face) : sp.Get($"prop_{kind}_{n}", face);
            if (f == null) continue;
            if (x + f.W > a.R - 10) break;
            var s = new Sprite2D { Texture = f.Tex, Centered = false, ZIndex = -4, Modulate = tint };
            s.SetMeta("area", new Vector4(a.L, a.T, a.R, a.B));
            s.SetMeta("draw", f.Draw);
            s.SetMeta("h", f.H);
            s.SetMeta("sc", sp.Scale);
            s.SetMeta("x", x);
            ov.Sky.AddChild(s);
            PlaceMoss(s, ov, a);
            moss.Add(s);
            x += f.W + (rng.Next(3) == 0 ? rng.Next(-4, 16) : rng.Next(40, 230)) * k;   // now and then a little cluster
        }
    }

    static void PlaceMoss(Sprite2D s, Overlay ov, Area a)
    {
        float draw = (float)s.GetMeta("draw"), h = (int)s.GetMeta("h"), sc = (int)s.GetMeta("sc");
        // bottom row sits on the taskbar's top edge, exactly like the pests' and the can's
        float x = s.HasMeta("x") ? (float)s.GetMeta("x") : a.L;          // a prop keeps its own place along the ground
        s.Position = ov.ToLocal(new Vector2(x, a.B - h + sc));
        s.Scale = ov.Scale * draw;
    }
}
