using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>Thin lines drawn in an overlay: a web's strands or a spider's thread. Points are screen pixels from the
/// node's own position. Each line is drawn twice, a faint dark hairline under a pale one, so it shows on light
/// and dark windows alike.</summary>
public partial class StrandNode : Node2D
{
    public readonly List<(Vector2 a, Vector2 b, float alpha)> Lines = new();
    public float Width = 1, Alpha = 1;

    public override void _Draw()
    {
        foreach (var (a, b, al) in Lines)
        {
            float k = al * Alpha;
            if (k <= 0.01f) continue;
            DrawLine(a, b, new Color(0.1f, 0.08f, 0.1f, 0.22f * k), Width + 1.2f, true);
            DrawLine(a, b, new Color(1, 1, 1, 0.78f * k), Width, true);
        }
    }
}

/// <summary>A single strand from a fixed point to the spider (a dragline).</summary>
public sealed class Silk : Thing
{
    readonly StrandNode n;
    public Silk(float x, float y) : base(2, 2)
    {
        Interactive = false;
        n = new StrandNode { ZIndex = -1, Width = 1 };
        Node = n;
        Move(x, y);
    }
    public override bool Hit(Vector2 s) => false;

    public void To(float x, float y)
    {
        n.Lines.Clear();
        n.Lines.Add((Vector2.Zero, new Vector2(x - X, y - Y), 0.9f));
        n.QueueRedraw();
    }
}

/// <summary>A cobweb near a top corner of a screen, spun by the spider. Clicks pass through it everywhere but its
/// middle, where a right-click offers to sweep it away.</summary>
public sealed class Web : Thing
{
    readonly StrandNode n;
    public readonly float R;
    public readonly int Seed;
    public readonly Area Area;
    public float Grow;                          // 0..1 while being spun
    public float Fade = 1;                      // 1 normally; falls to 0 when swept away
    public bool Sweeping;
    readonly List<(Vector2 tip, float len, float ang)> spokes = new();
    readonly List<(Vector2 a, Vector2 b)> anchors = new();
    float drawn = -1;

    public Web(Area area, float hx, float hy, float r, int seed, float grow, int sc) : base(2, 2)
    {
        Area = area; R = r; Seed = seed; Grow = grow;
        n = new StrandNode { ZIndex = -30, Width = Math.Max(1f, sc / 3f) };
        Node = n;
        Z = -30;
        var rng = new Random(seed);
        int count = 9 + rng.Next(3);
        float a0 = (float)rng.NextDouble();
        for (int i = 0; i < count; i++)
        {
            float ang = (i + a0 + ((float)rng.NextDouble() - 0.5f) * 0.35f) * MathF.Tau / count;
            float len = r * (0.88f + (float)rng.NextDouble() * 0.18f);
            spokes.Add((new Vector2(MathF.Cos(ang), MathF.Sin(ang)) * len, len, ang));
        }
        Move(hx, hy);
        // tie it to the top of the screen, and to the side it's nearest
        float top = area.T - hy;
        var up = spokes.OrderBy(s => s.tip.Y).First().tip;
        anchors.Add((up, new Vector2(up.X + (float)(rng.NextDouble() - 0.5) * r * 0.3f, top)));
        bool left = hx < area.Cx;
        float wall = (left ? area.L : area.R) - hx;
        var side = spokes.OrderBy(s => left ? s.tip.X : -s.tip.X).First().tip;
        anchors.Add((side, new Vector2(wall, side.Y + (float)(rng.NextDouble() - 0.5) * r * 0.3f)));
        var corner = spokes.OrderBy(s => (left ? s.tip.X : -s.tip.X) + s.tip.Y).First().tip;
        if (Math.Abs(wall) < r * 3.2f) anchors.Add((corner, new Vector2(wall, top)));
        Redraw();
    }

    public float Hx => X;
    public float Hy => Y;

    public override bool Hit(Vector2 s) => Visible && Fade > 0.5f && (s - new Vector2(X, Y)).Length() < Math.Max(8, R * 0.16f);

    public void Redraw()
    {
        float g = Math.Clamp(Grow, 0, 1);
        if (Math.Abs(g - drawn) < 0.004f && !Sweeping) return;
        drawn = g;
        n.Alpha = Fade;
        n.Lines.Clear();
        float sp = Math.Clamp(g / 0.3f, 0, 1);
        foreach (var (a, b) in anchors) if (g > 0.03f) n.Lines.Add((a, a + (b - a) * Math.Clamp((g - 0.03f) / 0.12f, 0, 1), 0.8f));
        foreach (var s in spokes) n.Lines.Add((Vector2.Zero, s.tip * sp, 0.9f));
        int rings = 7;
        for (int k = rings; k >= 1; k--)
        {
            float start = 0.3f + 0.7f * (rings - k) / rings, f = 0.18f + 0.82f * k / rings;
            float vis = Math.Clamp((g - start) / (0.7f / rings), 0, 1);
            if (vis <= 0) continue;
            int segs = (int)Math.Ceiling(spokes.Count * vis);
            for (int i = 0; i < segs; i++)
            {
                var p = spokes[i].tip * f;
                var q = spokes[(i + 1) % spokes.Count].tip * f;
                n.Lines.Add((p, (p + q) / 2f * 0.97f, 0.7f));                 // sagging a little between spokes
                n.Lines.Add(((p + q) / 2f * 0.97f, q, 0.7f));
            }
        }
        n.QueueRedraw();
    }
}

/// <summary>The spider's webs: at most two, kept between runs.</summary>
public sealed class Webs
{
    readonly App app;
    public readonly List<Web> All = new();
    public const int Max = 2;

    public Webs(App app)
    {
        this.app = app;
        if (Settings.S["webs"] is JsonArray a)
            foreach (var w in a.OfType<JsonObject>())
            {
                float x = (float?)w["x"] ?? 0, y = (float?)w["y"] ?? 0;
                var area = app.AreaAt(x, y);
                if (!area.Contains(x, y)) continue;
                Make(area, x, y, (float?)w["r"] ?? 54, (int?)w["seed"] ?? 1, 1);
            }
    }

    public Web On(Area a) => All.FirstOrDefault(w => w.Area == a && !w.Sweeping);

    public Web Make(Area area, float x, float y, float r, int seed, float grow)
    {
        while (All.Count(w => !w.Sweeping) >= Max) All.First(w => !w.Sweeping).Sweeping = true;
        var web = new Web(area, x, y, r, seed, grow, app.Scale);
        web.OnRight = at => Menu(web, at);
        All.Add(web);
        return web;
    }

    public void Menu(Web w, Vector2 at)
    {
        var m = new MenuBuilder();
        m.Header("Spider web", "the spider is quite proud of it");
        m.Cmd("Sweep it away", () => Sweep(w));
        if (All.Count(x => !x.Sweeping) > 1) m.Cmd("Sweep all the webs", SweepAll);
        app.Menu.Show(m, at);
    }

    public void Sweep(Web w)
    {
        if (w.Sweeping) return;
        w.Sweeping = true;
        app.Sfx.Play("plop", w.X);
        var sp = app.Critters.Values.FirstOrDefault(c => c.InWeb == w);
        sp?.Say(Rng.Pick(new[] { "hey! I live there", "my web!!", "*sigh* I'll make another", "rude." }), 2.2, reply: true);
        Save();
    }

    public void SweepAll() { foreach (var w in All.ToList()) Sweep(w); }

    public void Save()
    {
        var a = new JsonArray();
        foreach (var w in All.Where(w => !w.Sweeping && w.Grow >= 1))
            a.Add(new JsonObject { ["x"] = (int)w.X, ["y"] = (int)w.Y, ["r"] = (int)w.R, ["seed"] = w.Seed });
        Settings.S["webs"] = a;
        Settings.Save();
    }

    public void Update(double dt)
    {
        foreach (var w in All.ToList())
        {
            if (w.Sweeping)
            {
                w.Fade -= (float)dt * 2.5f;
                if (w.Fade <= 0) { All.Remove(w); w.Destroy(); continue; }
            }
            w.Redraw();
        }
    }

    public void Clear() { foreach (var w in All) w.Destroy(); All.Clear(); }
}

/// <summary>What the spider does instead of only walking about: climbs a screen edge, walks along the top, spins a
/// web (or goes home to the one it has), sits in it a while, and comes back down on a thread. All of it runs as
/// a special-move tick, so anything that recalls the spider (a menu order, being picked up) ends it cleanly.</summary>
public static class Climbing
{
    public static bool Can(Critter c) => c.S.MBool("climber", false) && !c.Temp;

    public static void Start(App app, Critter c, bool asked = false)
    {
        var a = c.Area;
        var home = app.Webs.On(a);
        bool left = home != null ? home.X < a.Cx : c.X + c.W / 2f < a.Cx;
        float r = 18 * c.Sc;
        float hx = home?.X ?? (left ? a.L + r + Rng.U(8, 22) * c.Sc : a.R - r - Rng.U(8, 22) * c.Sc);
        float hy = home?.Y ?? a.T + r + 5 * c.Sc;
        if (asked) c.Say(home != null ? "back to my web!" : c.Line("web", "*spin spin spin*"), 2, reply: true);
        float wallX = left ? a.L : a.R - c.W;
        c.WalkTo(wallX, then: () => Up(app, c, left, hx, hy, r, home));
    }

    static float Climb(Critter c) => c.S.Speed("climb", 38) * c.Sc / 3f;

    static void Up(App app, Critter c, bool left, float hx, float hy, float r, Web home)
    {
        var a = c.Area;
        c.Facing = left ? 'r' : 'l';
        c.X = left ? a.L : a.R - c.W;
        c.Anim.Play("climb");
        c.Go("special", 9999);
        c.SpecialTick = dt =>
        {
            c.Y -= Climb(c) * (float)dt;
            if (c.Y <= a.T) Across(app, c, left, hx, hy, r, home);
        };
    }

    static void Across(App app, Critter c, bool left, float hx, float hy, float r, Web home)
    {
        var a = c.Area;
        c.Y = a.T;
        c.Anim.Play("ceiling");
        float tx = hx - c.W / 2f;
        c.SpecialTick = dt =>
        {
            float step = Climb(c) * 1.2f * (float)dt, dx = tx - c.X;
            if (Math.Abs(dx) <= step) { c.X = tx; DropToHub(app, c, hx, hy, r, home); return; }
            c.X += MathF.CopySign(step, dx);
        };
    }

    // the hang frames hold the spider at their top, head down: its back (where the thread is) at the top middle
    static float BackY(Critter c) => c.Y + 1 * c.Sc;

    static void DropToHub(App app, Critter c, float hx, float hy, float r, Web home)
    {
        var a = c.Area;
        c.Anim.Play("hang");
        var silk = c.Thread = new Silk(hx, a.T);
        float stop = hy - 12 * c.Sc;                     // its body over the middle of the web
        c.SpecialTick = dt =>
        {
            c.Y += Climb(c) * (float)dt;
            if (c.Y >= stop) c.Y = stop;
            silk.To(hx, BackY(c));
            if (c.Y >= stop) { c.DropThread(); if (home != null && !home.Sweeping) Sit(app, c, home); else Spin(app, c, hx, hy, r); }
        };
    }

    static void Spin(App app, Critter c, float hx, float hy, float r)
    {
        var web = app.Webs.Make(c.Area, hx, hy, r, Rng.R.Next(1, 1 << 30), 0);
        c.InWeb = web;
        c.Anim.Play("spin");
        double took = Rng.U(16, 24);
        float y0 = c.Y;
        c.SpecialTick = dt =>
        {
            if (web.Sweeping) { Down(app, c, hx, null); return; }
            web.Grow += (float)(dt / took);
            c.Yoff = MathF.Sin((float)c.T * 5) * 1.5f * c.Sc / 3f;
            c.Facing = ((int)(c.T * 1.5) & 1) == 0 ? 'r' : 'l';          // turning about as it works
            if (Rng.F() < dt * 0.05) c.Say(c.Line("web", "*spin spin spin*"), 2);
            if (web.Grow >= 1)
            {
                web.Grow = 1;
                app.Webs.Save();
                c.Say(c.Line("web_done", "there. cozy."), 2.5);
                Sit(app, c, web);
            }
        };
    }

    static void Sit(App app, Critter c, Web web)
    {
        c.InWeb = web;
        c.Anim.Play("hang");
        double until = c.T + Rng.U(30, 80);
        c.SpecialTick = dt =>
        {
            c.Yoff = MathF.Sin((float)c.T * 1.3f) * 1.2f * c.Sc / 3f;      // swaying in the web
            if (web.Sweeping || c.T > until) Down(app, c, web.X, web);
        };
        c.OnPet = () => { c.Say(c.Line("pet", "♥"), 1.5, reply: true); c.Yoff -= 3 * c.Sc; };
    }

    static void Down(App app, Critter c, float hx, Web web, float? fromY = null)
    {
        c.OnPet = null;
        c.InWeb = null;
        c.Yoff = 0;
        c.Facing = 'r';
        c.Anim.Play("hang");
        var silk = c.Thread = new Silk(hx, fromY ?? BackY(c));
        if (Rng.Chance(0.5)) c.Say(c.Line("descend", "coming down!"), 2);
        float landAt = c.GroundY() - 4 * c.Sc;
        c.SpecialTick = dt =>
        {
            c.Y += Climb(c) * 2.2f * (float)dt;
            silk.To(hx, BackY(c));
            if (c.Y >= landAt) Land(c);
        };
    }

    static void Land(Critter c)
    {
        c.DropThread();
        c.SpecialTick = null;
        c.Y = c.GroundY();
        c.Anim.Play("happy");
        c.Go("happy", 0.6);
    }

    /// <summary>The special: drops in on a thread right by your pointer, says hi, and carries on down.</summary>
    public static void DropIn(App app, Critter c)
    {
        var p = app.Cursor;
        var a = app.AreaAt(p.X, p.Y);
        c.Area = a;
        float hx = Math.Clamp(p.X + 30 * c.Sc / 3f, a.L + c.W, a.R - c.W);
        c.X = hx - c.W / 2f;
        c.Y = a.T - c.H;
        c.Facing = 'r';
        c.Anim.Play("hang");
        c.Go("special", 9999);
        var silk = c.Thread = new Silk(hx, a.T);
        float stop = Math.Clamp(p.Y - c.H * 0.4f, a.T + 10, c.GroundY() - 20 * c.Sc);
        double paused = -1;
        c.SpecialTick = dt =>
        {
            if (paused < 0)
            {
                c.Y += Climb(c) * 4f * (float)dt;
                if (c.Y >= stop) { c.Y = stop; paused = c.T; c.Say(c.Line("descend", "hi from up here"), 2.5, reply: true); }
            }
            else
            {
                c.Yoff = MathF.Sin((float)(c.T - paused) * 4) * 2 * c.Sc / 3f;
                if (c.T - paused > 3.5)
                {
                    c.Yoff = 0;
                    c.DropThread();
                    Down(app, c, hx, null, a.T);
                    return;
                }
            }
            silk.To(hx, c.Y + c.Yoff + 1 * c.Sc);
        };
    }
}
