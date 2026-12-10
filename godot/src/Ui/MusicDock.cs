using System;
using Godot;

namespace DesktopPests;

/// <summary>A small mixer standing beside the trash can, about half its height. Top row: mute, and the vibe that's
/// playing between ‹ and › (click the name for a menu of every palette and preset, Follow the weather and a new
/// piece). Bottom row: the master volume (drag; double-click for 50 %) with the music's level moving inside its
/// track, and a new piece. A label pops up above for a moment when something changes. Shown while the music is on,
/// or while the pointer is near the can; right-click opens the Den's Music tab.</summary>
public sealed class MusicDock : Thing
{
    readonly App app;
    readonly MixerNode n;
    string press;
    double labelUntil, nearUntil, meterAt;
    string label = "";
    float meter;

    public MusicDock(App app) : base(0, 0)
    {
        this.app = app;
        Layer = "Ui";
        Z = 45;
        n = new MixerNode();
        Node = n;
        Node.Visible = false;
        Visible = false;
        OnPress = Press;
        OnMotion = p => { if (press == "volume") SetVolume(n.VolumeAt(Local(p).X)); };
        OnRelease = Release;
        OnDouble = p =>
        {
            if (n.RegionAt(Local(p)) == "volume") { SetVolume(0.5); Settings.Save(); }
            else Press(p);
        };
        OnRight = p => app.Den.Open("music");
    }

    Vector2 Local(Vector2 screen) => new(screen.X - X, screen.Y - Y);
    public override bool Hit(Vector2 s) => Visible && s.X >= X && s.Y >= Y && s.X < X + W && s.Y < Y + H;
    void Say(string text, double secs = 2.5) { label = text; labelUntil = Clock.Now + secs; }

    void EnsureOn()
    {
        if (app.Music.Playing) return;
        Settings.Set("music", true);
        Settings.Set("music_muted", false);
        app.SettingsChanged();
    }

    void SetVolume(double v)
    {
        v = Math.Round(Math.Clamp(v, 0, 1), 2);
        Settings.Set("music_volume", v);
        app.Music.Apply();
        Say($"Volume {v * 100:0}%", 1.5);
    }

    void Press(Vector2 p)
    {
        press = n.RegionAt(Local(p));
        if (press == "volume") SetVolume(n.VolumeAt(Local(p).X));
    }

    void Release(Vector2 p)
    {
        string was = press;
        press = null;
        if (was == "volume") { Settings.Save(); app.Den.Refresh(); return; }
        if (was == null || n.RegionAt(Local(p)) != was) return;
        Main.Event("music dock " + was);
        switch (was)
        {
            case "mute":
                if (!app.Music.Playing) { EnsureOn(); Say("Music on"); }
                else { app.Music.SetMuted(!app.Music.Muted); Say(app.Music.Muted ? "Muted" : app.Music.ShortName()); }
                break;
            case "prev": EnsureOn(); app.Music.SetMuted(false); app.Music.StepStyle(-1); Say(app.Music.ShortName()); break;
            case "next": EnsureOn(); app.Music.SetMuted(false); app.Music.StepStyle(+1); Say(app.Music.ShortName()); break;
            case "new": EnsureOn(); app.Music.NewPiece(); Say("A new piece"); break;
            case "name": VibeMenu(); break;
        }
        app.Den.Refresh();
    }

    /// <summary>Every palette and preset, Follow the weather, a new piece, the Music tab.</summary>
    void VibeMenu()
    {
        var m = new MenuBuilder();
        m.Check("Follow the weather", app.Music.FollowsWeather, on => { EnsureOn(); app.Music.SetFollowWeather(on); Say(app.Music.ShortName()); app.Den.Refresh(); });
        string shown = app.Music.StyleShown();
        var choices = app.Music.StyleChoices();
        m.Label("Palettes");
        foreach (var (id, lab) in choices)
        {
            if (id.StartsWith("u:")) continue;
            string i2 = id;
            m.Radio(lab, id == shown && !app.Music.FollowsWeather, () => { EnsureOn(); app.Music.SetMuted(false); app.Music.SetStyle(i2); Say(app.Music.ShortName()); app.Den.Refresh(); });
        }
        if (choices.Exists(c => c.id.StartsWith("u:")))
        {
            m.Label("Your presets");
            foreach (var (id, lab) in choices)
            {
                if (!id.StartsWith("u:")) continue;
                string i2 = id;
                m.Radio(lab, id == shown, () => { EnsureOn(); app.Music.SetMuted(false); app.Music.SetStyle(i2); Say(app.Music.ShortName()); app.Den.Refresh(); });
            }
        }
        m.Sep();
        m.Cmd("New piece", () => { EnsureOn(); app.Music.NewPiece(); Say("A new piece"); });
        m.Cmd("Music settings...", () => app.Den.Open("music"));
        app.Menu.Show(m, new Vector2(X, Y));
    }

    public void Update()
    {
        var can = app.Can;
        var cur = app.Cursor;
        double now = Clock.Now;
        bool canShown = can.Visible && can.Win.Visible && can.Win.Node != null && can.Win.Node.IsVisibleInTree();
        bool want = Settings.Bool("music_widget") && canShown && !app.Snoozed() && !app.Quitting;
        if (want)
        {
            float pad = 60;
            if (cur.X > can.X - pad - W && cur.X < can.X + can.Win.W + pad + W && cur.Y > can.Y - pad && cur.Y < can.Y + can.Win.H + pad)
                nearUntil = now + 3;
        }
        bool show = want && (app.Music.Playing || now < nearUntil || press != null);
        if (!show) { if (Visible) Hide(); return; }
        if (!Visible) Unhide();

        // about half the can's height, standing on the same ground beside it
        float h = Math.Max(46, can.Win.H * 0.5f), w = Math.Max(124, can.Win.W * 1.05f);
        n.Layout(w, h);
        W = (int)w; H = (int)h;
        float x = can.X - W - Kit.Px(8);
        if (x < can.Area.L + 4) x = can.X + can.Win.W + Kit.Px(8);
        Move(MathF.Round(x), MathF.Round(can.Y + can.Win.H - H));

        n.Off = !app.Music.Playing;
        n.MutedNow = app.Music.Muted;
        n.Hover = press ?? n.RegionAt(Local(cur));
        n.Label = now < labelUntil ? label : null;
        n.Name = app.Music.Playing ? app.Music.ShortName() : "Music off";
        n.Volume = (float)Settings.Num("music_volume", 0.5);
        float pk = app.Music.Playing && !app.Music.Muted ? app.Music.Peak : 0;
        float db = pk > 1e-4f ? 20 * MathF.Log10(pk) : -60;
        float target = Math.Clamp((db + 24) / 24, 0, 1);                 // -24 dB .. full scale
        meter = target > meter ? target : meter - (float)(1.2 * Math.Max(0.001, now - meterAt));
        meterAt = now;
        n.Meter = Math.Max(0, meter) * n.Volume;                         // after the volume, as you hear it
        n.QueueRedraw();
    }
}

/// <summary>Draws the mixer and knows where its parts are.</summary>
public partial class MixerNode : Node2D
{
    public float W, H;
    public bool Off, MutedNow;
    public string Hover, Label, Name = "";
    public float Volume = 0.5f, Meter;
    Rect2 mute, prev, name, next, track, newp;

    public void Layout(float w, float h)
    {
        W = w; H = h;
        float u = h / 48f, pad = 4 * u, r1 = 22 * u, r2 = 16 * u;
        float y1 = pad, y2 = h - pad - r2;
        mute = new Rect2(pad, y1, r1, r1);
        prev = new Rect2(mute.End.X + 2 * u, y1, 14 * u, r1);
        next = new Rect2(w - pad - 14 * u, y1, 14 * u, r1);
        name = new Rect2(prev.End.X, y1, next.Position.X - prev.End.X, r1);
        newp = new Rect2(w - pad - r1, y2, r1, r2);
        track = new Rect2(pad + 2 * u, y2, newp.Position.X - pad - 6 * u, r2);
    }

    public double VolumeAt(float x) => (x - track.Position.X) / Math.Max(1, track.Size.X);

    public string RegionAt(Vector2 p)
    {
        if (p.X < 0 || p.Y < 0 || p.X >= W || p.Y >= H) return null;
        if (mute.HasPoint(p)) return "mute";
        if (prev.HasPoint(p)) return "prev";
        if (next.HasPoint(p)) return "next";
        if (name.HasPoint(p)) return "name";
        if (newp.HasPoint(p)) return "new";
        if (track.Grow(H * 0.08f).HasPoint(p)) return "volume";
        return null;
    }

    public override void _Draw()
    {
        if (W <= 0) return;
        var (fill, edge, ink) = Look.Bubble;
        var accent = Look.T.Accent;
        float u = H / 48f;
        var dim = new Color(ink, Off ? 0.45f : 1f);
        DrawRect(new Rect2(0, 0, W, H), edge);
        DrawRect(new Rect2(2, 2, W - 4, H - 4), fill);
        void Hi(string id, Rect2 r) { if (Hover == id) DrawRect(r, new Color(ink, 0.12f)); }

        // mute
        Hi("mute", mute);
        Speaker(mute.GetCenter(), mute.Size.Y * 0.2f, dim);
        // ‹ name ›
        Hi("prev", prev); Hi("next", next); Hi("name", name);
        float t = prev.Size.Y * 0.16f;
        var c = prev.GetCenter(); DrawColoredPolygon(new[] { c + new Vector2(t, -t * 1.3f), c + new Vector2(t, t * 1.3f), c + new Vector2(-t, 0) }, dim);
        c = next.GetCenter(); DrawColoredPolygon(new[] { c + new Vector2(-t, -t * 1.3f), c + new Vector2(-t, t * 1.3f), c + new Vector2(t, 0) }, dim);
        var f = Look.Bold;
        int fs = Math.Max(8, (int)(10 * u));
        string nm = Fit(f, Name, fs, name.Size.X - 6 * u);
        var ts = f.GetStringSize(nm, HorizontalAlignment.Left, -1, fs);
        DrawString(f, new Vector2(name.GetCenter().X - ts.X / 2, name.Position.Y + (name.Size.Y - ts.Y) / 2 + f.GetAscent(fs) - 1.5f * u), nm, HorizontalAlignment.Left, -1, fs, dim);
        // a small caret under the name: it opens a menu
        var cc = new Vector2(name.GetCenter().X, name.End.Y - 2.5f * u);
        DrawColoredPolygon(new[] { cc + new Vector2(-2.5f * u, -1.5f * u), cc + new Vector2(2.5f * u, -1.5f * u), cc + new Vector2(0, 1f * u) }, new Color(ink, 0.45f));

        // the volume: a track, the level moving inside it, the cap at the volume
        var tr = new Rect2(track.Position.X, track.GetCenter().Y - 3 * u, track.Size.X, 6 * u);
        DrawRect(tr, new Color(edge, 0.45f));
        DrawRect(new Rect2(tr.Position, new Vector2(tr.Size.X * Math.Clamp(Meter, 0, 1), tr.Size.Y)), new Color(accent, 0.45f));
        float cx = tr.Position.X + tr.Size.X * Math.Clamp(Volume, 0, 1);
        var cap = new Rect2(cx - 3.5f * u, track.Position.Y, 7 * u, track.Size.Y);
        DrawRect(cap, edge);
        DrawRect(cap.Grow(-1.5f), Hover == "volume" ? accent.Lightened(0.15f) : accent);
        // a new piece
        Hi("new", newp);
        var nc = newp.GetCenter(); float s = newp.Size.Y * 0.26f;
        DrawArc(nc, s, 0.6f, 5.6f, 16, dim, 1.6f);
        var tip = nc + new Vector2(MathF.Cos(0.6f), MathF.Sin(0.6f)) * s;
        DrawColoredPolygon(new[] { tip + new Vector2(-s * 0.6f, -s * 0.1f), tip + new Vector2(s * 0.45f, -s * 0.45f), tip + new Vector2(s * 0.15f, s * 0.7f) }, dim);

        // what changed, for a moment, above
        if (!string.IsNullOrEmpty(Label))
        {
            int ps = Math.Max(9, (int)(11 * u));
            var lsz = f.GetStringSize(Label, HorizontalAlignment.Left, -1, ps);
            float lw = lsz.X + 16, lh = lsz.Y + 8, lx = (W - lw) / 2;
            var rect = new Rect2(lx, -lh - 6, lw, lh);
            DrawRect(rect, edge);
            DrawRect(rect.Grow(-2), fill);
            DrawString(f, new Vector2(lx + 8, rect.Position.Y + 4 + f.GetAscent(ps)), Label, HorizontalAlignment.Left, -1, ps, ink);
        }
    }

    static string Fit(Font f, string s, int size, float width)
    {
        if (f.GetStringSize(s, HorizontalAlignment.Left, -1, size).X <= width) return s;
        while (s.Length > 1 && f.GetStringSize(s + "…", HorizontalAlignment.Left, -1, size).X > width) s = s[..^1];
        return s.TrimEnd() + "…";
    }

    void Speaker(Vector2 c0, float s, Color col)
    {
        c0 -= new Vector2(s * 0.5f, 0);
        DrawColoredPolygon(new[] { c0 + new Vector2(-s * 1.3f, -s * 0.5f), c0 + new Vector2(-s * 0.5f, -s * 0.5f), c0 + new Vector2(s * 0.4f, -s * 1.3f),
                                   c0 + new Vector2(s * 0.4f, s * 1.3f), c0 + new Vector2(-s * 0.5f, s * 0.5f), c0 + new Vector2(-s * 1.3f, s * 0.5f) }, col);
        if (Off || MutedNow)
        {
            var x0 = c0 + new Vector2(s * 1.0f, -s * 0.7f);
            DrawLine(x0, x0 + new Vector2(s * 1.4f, s * 1.4f), col, 2);
            DrawLine(x0 + new Vector2(0, s * 1.4f), x0 + new Vector2(s * 1.4f, 0), col, 2);
        }
        else
        {
            DrawArc(c0 + new Vector2(s * 0.3f, 0), s * 1.0f, -0.9f, 0.9f, 8, col, 1.6f);
            DrawArc(c0 + new Vector2(s * 0.3f, 0), s * 1.7f, -0.9f, 0.9f, 10, col, 1.6f);
        }
    }
}
