using System;
using Godot;

namespace DesktopPests;

/// <summary>A little DJ mixer standing beside the trash can, about its size. Along the top, the master controls:
/// mute, the previous and next style, a new piece. Below them a voice selector (pad, arpeggio, bells, drone, bass,
/// air, drums) and that voice's level fader and tone knob (its filter), with a level meter between them. Drag the
/// fader or the knob (double-click to put it back as designed); a label above shows what changed. Shown while the
/// music is on, or while the pointer is near the can; right-click opens the Den's Music tab.</summary>
public sealed class MusicDock : Thing
{
    readonly App app;
    readonly MixerNode n;
    string press;                                  // what the press started on
    float dragY, dragFrom;
    double labelUntil, nearUntil;
    string label = "";
    float meter;
    double meterAt;

    static readonly string[] Short = { "PAD", "ARP", "BELLS", "DRONE", "BASS", "AIR", "DRUMS" };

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
        OnMotion = Drag;
        OnRelease = Release;
        OnDouble = p =>
        {
            string r = n.RegionAt(Local(p));
            if (r == "fader") { app.Music.SetVoice(Voice.id, "lvl", null); Say($"{Voice.name}: level as designed"); Settings.Save(); }
            else if (r == "knob" && Voice.synth > 0) { app.Music.SetVoice(Voice.id, "cut", null); Say($"{Voice.name}: tone as designed"); Settings.Save(); }
            else Press(p);
        };
        OnRight = p => app.Den.Open("music");
    }

    int VoiceIndex
    {
        get => Math.Clamp(Settings.Int("music_dock_voice"), 0, Music.Voices.Length - 1);
        set { Settings.Set("music_dock_voice", (value + Music.Voices.Length) % Music.Voices.Length); Settings.Save(); }
    }

    (string id, string name, int synth, string lvl, string snd) Voice => Music.Voices[VoiceIndex];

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

    static double Level(string voice) => Music.VoiceValue(voice, "lvl") ?? 1;
    static double ToneU(string voice) => Math.Log(Math.Max(1e-3, Music.VoiceValue(voice, "cut") ?? 1)) / Math.Log(4);   // -1..1: x0.25..x4

    void Press(Vector2 p)
    {
        press = n.RegionAt(Local(p));
        dragY = p.Y;
        if (press == "fader")
        {
            var v = Voice;
            SetLevel(v.id, n.FaderValue(Local(p).Y));               // a press on the track jumps there
            dragFrom = (float)Level(v.id);
        }
        else if (press == "knob") dragFrom = (float)ToneU(Voice.id);
    }

    void SetLevel(string voice, double x)
    {
        x = Math.Clamp(x, 0, 1.5);
        if (Math.Abs(x - 1) < 0.04) x = 1;                          // a detent at "as designed"
        app.Music.SetVoice(voice, "lvl", x == 1 ? null : x);
        Say($"{Voice.name} level {(x == 1 ? "as designed" : $"{x * 100:0}%")}", 1.5);
    }

    void Drag(Vector2 p)
    {
        var v = Voice;
        if (press == "fader") SetLevel(v.id, dragFrom + (dragY - p.Y) / Math.Max(1, n.FaderLen) * 1.5);
        else if (press == "knob" && v.synth > 0)
        {
            double u = Math.Clamp(dragFrom + (dragY - p.Y) / (n.H * 0.8), -1, 1);
            if (Math.Abs(u) < 0.06) u = 0;
            double m = Math.Pow(4, u);
            app.Music.SetVoice(v.id, "cut", u == 0 ? null : m);
            Say($"{v.name} tone {(u == 0 ? "as designed" : u < 0 ? $"darker (x{m:0.##})" : $"brighter (x{m:0.##})")}", 1.5);
        }
    }

    void Release(Vector2 p)
    {
        string was = press;
        press = null;
        if (was is "fader" or "knob") { Settings.Save(); return; }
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
            case "vprev": VoiceIndex--; Say(Voice.name, 1.5); break;
            case "vnext": case "vname": VoiceIndex++; Say(Voice.name, 1.5); break;
        }
        app.Den.Refresh();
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

        // about the size of the can, standing on the same ground beside it
        float h = Math.Max(84, can.Win.H), w = Math.Max(110, can.Win.W * 1.15f);
        n.Layout(w, h);
        W = (int)w; H = (int)h;
        float x = can.X - W - Kit.Px(8);
        if (x < can.Area.L + 4) x = can.X + can.Win.W + Kit.Px(8);
        float y = can.Y + can.Win.H - H;
        Move(MathF.Round(x), MathF.Round(y));

        var v = Voice;
        n.Off = !app.Music.Playing;
        n.MutedNow = app.Music.Muted;
        n.Hover = press ?? n.RegionAt(Local(cur));
        n.Label = now < labelUntil ? label : null;
        n.VoiceName = Short[VoiceIndex];
        n.LevelValue = (float)Level(v.id);
        n.ToneU = (float)ToneU(v.id);
        n.HasTone = v.synth > 0;
        float pk = app.Music.Playing && !app.Music.Muted ? app.Music.Peak : 0;
        float db = pk > 1e-4f ? 20 * MathF.Log10(pk) : -60;
        float target = Math.Clamp((db + 24) / 24, 0, 1);                // -24 dB .. full scale
        meter = target > meter ? target : meter - (float)(1.2 * Math.Max(0.001, now - meterAt));   // fast up, slow down
        meterAt = now;
        n.Meter = Math.Max(0, meter);
        n.QueueRedraw();                                            // the meter moves with the music
    }
}

/// <summary>Draws the mixer, and knows where its parts are.</summary>
public partial class MixerNode : Node2D
{
    public float W, H;
    public bool Off, MutedNow, HasTone;
    public string Hover, Label, VoiceName = "PAD";
    public float LevelValue = 1, ToneU, Meter;
    Rect2 row1, row2, faderTrack, knobBox, meterBox;
    float btn;
    public float FaderLen => faderTrack.Size.Y;

    public void Layout(float w, float h)
    {
        W = w; H = h;
        float u = h / 96f, pad = 5 * u;
        row1 = new Rect2(pad, pad, w - 2 * pad, 20 * u);
        btn = row1.Size.X / 4;
        row2 = new Rect2(pad, row1.End.Y + 4 * u, w - 2 * pad, 15 * u);
        float top3 = row2.End.Y + 5 * u, bot3 = h - pad - 9 * u;        // room for the small labels underneath
        float colW = (w - 2 * pad) / 3;
        faderTrack = new Rect2(pad + colW * 0.5f - 2 * u, top3 + 4 * u, 4 * u, bot3 - top3 - 8 * u);
        meterBox = new Rect2(pad + colW * 1.5f - 5 * u, top3 + 2 * u, 10 * u, bot3 - top3 - 4 * u);
        float kr = Math.Min(colW * 0.42f, (bot3 - top3) * 0.45f);
        knobBox = new Rect2(pad + colW * 2.5f - kr, (top3 + bot3) / 2 - kr, kr * 2, kr * 2);
    }

    public double FaderValue(float y) => (faderTrack.End.Y - y) / Math.Max(1, faderTrack.Size.Y) * 1.5;

    public string RegionAt(Vector2 p)
    {
        if (p.X < 0 || p.Y < 0 || p.X >= W || p.Y >= H) return null;
        if (row1.HasPoint(p)) return Math.Clamp((int)((p.X - row1.Position.X) / btn), 0, 3) switch { 0 => "mute", 1 => "prev", 2 => "next", _ => "new" };
        if (row2.HasPoint(p))
        {
            float aw = row2.Size.Y * 1.1f;
            return p.X < row2.Position.X + aw ? "vprev" : p.X > row2.End.X - aw ? "vnext" : "vname";
        }
        if (faderTrack.Grow(W * 0.12f).HasPoint(p)) return "fader";
        if (knobBox.Grow(W * 0.06f).HasPoint(p)) return "knob";
        return null;
    }

    public override void _Draw()
    {
        if (W <= 0) return;
        var (fill, edge, ink) = Look.Bubble;
        var accent = Look.T.Accent;
        float u = H / 96f;
        var dim = new Color(ink, Off ? 0.45f : 1f);
        // the case
        DrawRect(new Rect2(0, 0, W, H), edge);
        DrawRect(new Rect2(2, 2, W - 4, H - 4), fill);
        DrawLine(new Vector2(4, row1.End.Y + 2 * u), new Vector2(W - 4, row1.End.Y + 2 * u), new Color(edge, 0.3f), 1);
        DrawLine(new Vector2(4, row2.End.Y + 2.5f * u), new Vector2(W - 4, row2.End.Y + 2.5f * u), new Color(edge, 0.3f), 1);

        // master row
        for (int i = 0; i < 4; i++)
        {
            string id = i switch { 0 => "mute", 1 => "prev", 2 => "next", _ => "new" };
            var r = new Rect2(row1.Position.X + i * btn, row1.Position.Y, btn, row1.Size.Y);
            if (Hover == id) DrawRect(r.Grow(-1), new Color(ink, 0.12f));
            if (i > 0) DrawLine(new Vector2(r.Position.X, r.Position.Y + 3), new Vector2(r.Position.X, r.End.Y - 3), new Color(edge, 0.3f), 1);
            Icon(i, r.GetCenter(), Math.Min(btn, row1.Size.Y) * 0.22f, dim);
        }

        // voice selector
        float aw = row2.Size.Y * 1.1f;
        var lr = new Rect2(row2.Position, new Vector2(aw, row2.Size.Y));
        var rr = new Rect2(row2.End.X - aw, row2.Position.Y, aw, row2.Size.Y);
        if (Hover == "vprev") DrawRect(lr, new Color(ink, 0.12f));
        if (Hover == "vnext") DrawRect(rr, new Color(ink, 0.12f));
        if (Hover == "vname") DrawRect(new Rect2(lr.End.X, row2.Position.Y, rr.Position.X - lr.End.X, row2.Size.Y), new Color(ink, 0.08f));
        float t = row2.Size.Y * 0.22f;
        var c = lr.GetCenter(); DrawColoredPolygon(new[] { c + new Vector2(t, -t * 1.2f), c + new Vector2(t, t * 1.2f), c + new Vector2(-t, 0) }, ink);
        c = rr.GetCenter(); DrawColoredPolygon(new[] { c + new Vector2(-t, -t * 1.2f), c + new Vector2(-t, t * 1.2f), c + new Vector2(t, 0) }, ink);
        var f = Look.Bold;
        int fs = Math.Max(8, (int)(row2.Size.Y * 0.62f));
        var ts = f.GetStringSize(VoiceName, HorizontalAlignment.Left, -1, fs);
        DrawString(f, new Vector2(row2.GetCenter().X - ts.X / 2, row2.Position.Y + (row2.Size.Y - ts.Y) / 2 + f.GetAscent(fs)), VoiceName, HorizontalAlignment.Left, -1, fs, ink);

        // level fader: a track with marks, the "as designed" mark stronger, and the cap
        var tr = faderTrack;
        DrawRect(tr, new Color(edge, 0.55f));
        for (int i = 0; i <= 6; i++)
        {
            float y = tr.End.Y - tr.Size.Y * i / 6f;
            float len = i == 4 ? 7 * u : 4 * u;                         // 4/6 of 1.5 = 100 %
            DrawLine(new Vector2(tr.End.X + 2 * u, y), new Vector2(tr.End.X + 2 * u + len, y), new Color(ink, i == 4 ? 0.7f : 0.3f), 1);
        }
        float cy = tr.End.Y - tr.Size.Y * Math.Clamp(LevelValue / 1.5f, 0, 1);
        var cap = new Rect2(tr.GetCenter().X - 8 * u, cy - 4 * u, 16 * u, 8 * u);
        DrawRect(cap, edge);
        DrawRect(cap.Grow(-1.5f), Hover == "fader" ? accent.Lightened(0.15f) : accent);
        DrawLine(new Vector2(cap.Position.X + 2, cy), new Vector2(cap.End.X - 2, cy), new Color(Look.T.AccentInk, 0.8f), 1);

        // meter: segments lit by the music's level
        int segs = 8;
        float sh = meterBox.Size.Y / segs;
        float lit = Math.Clamp(Meter, 0, 1) * segs;
        for (int i = 0; i < segs; i++)
        {
            var sr = new Rect2(meterBox.Position.X, meterBox.End.Y - (i + 1) * sh + 1, meterBox.Size.X, sh - 2);
            bool on = i < lit;
            var col = i >= segs - 2 ? accent : ink;
            DrawRect(sr, new Color(col, on ? (i >= segs - 2 ? 1f : 0.75f) : 0.12f));
        }

        // tone knob: a dial from -135 to +135 degrees, a dot at "as designed"
        var kc = knobBox.GetCenter();
        float kr = knobBox.Size.X / 2;
        var kcol = HasTone ? ink : new Color(ink, 0.3f);
        DrawCircle(kc, kr, edge);
        DrawCircle(kc, kr - 1.5f, Hover == "knob" && HasTone ? fill.Darkened(0.06f) : fill);
        DrawArc(kc, kr + 3 * u, Mathf.DegToRad(135), Mathf.DegToRad(405), 24, new Color(ink, 0.25f), 1);
        var top = kc + new Vector2(0, -(kr + 3 * u));
        DrawCircle(top, 1.5f * u, new Color(ink, 0.6f));
        float ang = Mathf.DegToRad(-90 + 135 * Math.Clamp(ToneU, -1, 1));
        var tip = kc + new Vector2(MathF.Cos(ang), MathF.Sin(ang)) * (kr - 3 * u);
        DrawLine(kc, tip, HasTone ? accent : kcol, 2.5f * u);

        // labels under the controls
        int ls = Math.Max(7, (int)(8 * u));
        void Under(string s, float cx2, Color col)
        {
            var sz = f.GetStringSize(s, HorizontalAlignment.Left, -1, ls);
            DrawString(f, new Vector2(cx2 - sz.X / 2, H - 4 * u - sz.Y + f.GetAscent(ls)), s, HorizontalAlignment.Left, -1, ls, col);
        }
        Under("LEVEL", tr.GetCenter().X + 2 * u, new Color(ink, 0.7f));
        Under("TONE", kc.X, new Color(ink, HasTone ? 0.7f : 0.3f));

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

    void Icon(int i, Vector2 c0, float s, Color col)
    {
        switch (i)
        {
            case 0:                                                     // speaker; crossed out when muted or off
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
                break;
            case 1: DrawColoredPolygon(new[] { c0 + new Vector2(s, -s * 1.1f), c0 + new Vector2(s, s * 1.1f), c0 + new Vector2(-s, 0) }, col); break;
            case 2: DrawColoredPolygon(new[] { c0 + new Vector2(-s, -s * 1.1f), c0 + new Vector2(-s, s * 1.1f), c0 + new Vector2(s, 0) }, col); break;
            default:                                                    // a new piece: a circular arrow
                DrawArc(c0, s * 1.2f, 0.6f, 5.6f, 16, col, 1.8f);
                var tip = c0 + new Vector2(MathF.Cos(0.6f), MathF.Sin(0.6f)) * s * 1.2f;
                DrawColoredPolygon(new[] { tip + new Vector2(-s * 0.7f, -s * 0.1f), tip + new Vector2(s * 0.5f, -s * 0.5f), tip + new Vector2(s * 0.2f, s * 0.8f) }, col);
                break;
        }
    }
}
