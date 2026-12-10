using System;
using Godot;

namespace DesktopPests;

/// <summary>Small music controls that sit beside the trash can: mute, the previous and next style, and a new piece,
/// without opening the Den. A label pops up above them for a moment with what's playing. Shown while the music is
/// on (or while the pointer is near the can, so the music can be switched on from here); right-click opens the
/// Den's Music tab.</summary>
public sealed class MusicDock : Thing
{
    readonly App app;
    readonly DockNode n;
    int pressSeg = -1;
    double labelUntil, nearUntil;
    string label = "", lastKey;

    public MusicDock(App app) : base(0, 0)
    {
        this.app = app;
        Layer = "Ui";
        Z = 45;
        n = new DockNode();
        Node = n;
        Node.Visible = false;
        Visible = false;
        OnPress = p => pressSeg = Seg(p);
        OnRelease = p => { int s = Seg(p); if (s >= 0 && s == pressSeg) Act(s); pressSeg = -1; };
        OnRight = p => app.Den.Open("music");
    }

    int Seg(Vector2 p)
    {
        if (p.X < X || p.Y < Y || p.X >= X + W || p.Y >= Y + H) return -1;
        return Math.Clamp((int)((p.X - X) / Math.Max(1, n.Btn)), 0, 3);
    }

    public override bool Hit(Vector2 s) => Visible && s.X >= X && s.Y >= Y && s.X < X + W && s.Y < Y + H;

    void Say(string text) { label = text; labelUntil = Clock.Now + 2.5; }

    void EnsureOn()
    {
        if (app.Music.Playing) return;
        Settings.Set("music", true);
        Settings.Set("music_muted", false);
        app.SettingsChanged();
    }

    void Act(int seg)
    {
        Main.Event("music dock " + seg);
        switch (seg)
        {
            case 0:
                if (!app.Music.Playing) { EnsureOn(); Say("Music on"); }
                else { app.Music.SetMuted(!app.Music.Muted); Say(app.Music.Muted ? "Muted" : app.Music.ShortName()); }
                break;
            case 1: EnsureOn(); app.Music.SetMuted(false); app.Music.StepStyle(-1); Say(app.Music.ShortName()); break;
            case 2: EnsureOn(); app.Music.SetMuted(false); app.Music.StepStyle(+1); Say(app.Music.ShortName()); break;
            case 3: EnsureOn(); app.Music.NewPiece(); Say("A new piece"); break;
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
            bool near = (cur.X > can.X - pad - W && cur.X < can.X + can.Win.W + pad + W && cur.Y > can.Y - pad && cur.Y < can.Y + can.Win.H + pad);
            if (near) nearUntil = now + 3;
        }
        bool show = want && (app.Music.Playing || now < nearUntil);
        if (!show) { if (Visible) Hide(); return; }
        if (!Visible) Unhide();

        n.Btn = Look.Pt(10) + Kit.Px(12);
        W = (int)(n.Btn * 4); H = (int)n.Btn;
        float x = can.X - W - Kit.Px(6);
        if (x < can.Area.L + 4) x = can.X + can.Win.W + Kit.Px(6);
        float y = can.Y + (can.Win.H - H) * 0.55f;
        Move(MathF.Round(x), MathF.Round(y));

        n.Off = !app.Music.Playing;
        n.MutedNow = app.Music.Muted;
        n.Hover = Seg(cur);
        n.Label = now < labelUntil ? label : null;
        n.LabelPt = Look.Pt(9);
        string key = $"{n.Btn}|{n.Off}|{n.MutedNow}|{n.Hover}|{n.Label}|{Look.Bubble}";
        if (key != lastKey) { lastKey = key; n.QueueRedraw(); }
    }
}

public partial class DockNode : Node2D
{
    public float Btn = 24;
    public int Hover = -1;
    public bool Off, MutedNow;
    public string Label;
    public int LabelPt = 12;

    public override void _Draw()
    {
        var (fill, edge, ink) = Look.Bubble;
        float w = Btn * 4, h = Btn;
        DrawRect(new Rect2(0, 0, w, h), edge);
        DrawRect(new Rect2(2, 2, w - 4, h - 4), fill);
        for (int i = 0; i < 4; i++)
        {
            if (i == Hover) DrawRect(new Rect2(i * Btn + 2, 2, Btn - (i == 3 ? 4 : 2), h - 4), new Color(ink, 0.12f));
            if (i > 0) DrawLine(new Vector2(i * Btn, 5), new Vector2(i * Btn, h - 5), new Color(edge, 0.35f), 1);
        }
        float s = Btn * 0.2f;
        var dim = new Color(ink, Off ? 0.45f : 1f);
        // 0: speaker, with waves, or crossed out when muted or off
        var c0 = new Vector2(Btn * 0.45f, h / 2);
        DrawColoredPolygon(new[] { c0 + new Vector2(-s * 1.3f, -s * 0.5f), c0 + new Vector2(-s * 0.5f, -s * 0.5f), c0 + new Vector2(s * 0.4f, -s * 1.3f),
                                   c0 + new Vector2(s * 0.4f, s * 1.3f), c0 + new Vector2(-s * 0.5f, s * 0.5f), c0 + new Vector2(-s * 1.3f, s * 0.5f) }, dim);
        if (Off || MutedNow)
        {
            var x0 = c0 + new Vector2(s * 1.0f, -s * 0.7f);
            DrawLine(x0, x0 + new Vector2(s * 1.4f, s * 1.4f), dim, 2);
            DrawLine(x0 + new Vector2(0, s * 1.4f), x0 + new Vector2(s * 1.4f, 0), dim, 2);
        }
        else
        {
            DrawArc(c0 + new Vector2(s * 0.3f, 0), s * 1.0f, -0.9f, 0.9f, 8, dim, 1.6f);
            DrawArc(c0 + new Vector2(s * 0.3f, 0), s * 1.7f, -0.9f, 0.9f, 10, dim, 1.6f);
        }
        // 1, 2: previous and next style
        var c1 = new Vector2(Btn * 1.5f, h / 2);
        DrawColoredPolygon(new[] { c1 + new Vector2(s, -s * 1.1f), c1 + new Vector2(s, s * 1.1f), c1 + new Vector2(-s, 0) }, dim);
        var c2 = new Vector2(Btn * 2.5f, h / 2);
        DrawColoredPolygon(new[] { c2 + new Vector2(-s, -s * 1.1f), c2 + new Vector2(-s, s * 1.1f), c2 + new Vector2(s, 0) }, dim);
        // 3: a new piece (a circular arrow)
        var c3 = new Vector2(Btn * 3.5f, h / 2);
        DrawArc(c3, s * 1.2f, 0.6f, 5.6f, 16, dim, 1.8f);
        var tip = c3 + new Vector2(MathF.Cos(0.6f), MathF.Sin(0.6f)) * s * 1.2f;
        DrawColoredPolygon(new[] { tip + new Vector2(-s * 0.7f, -s * 0.1f), tip + new Vector2(s * 0.5f, -s * 0.5f), tip + new Vector2(s * 0.2f, s * 0.8f) }, dim);
        // what's playing, for a moment, above
        if (!string.IsNullOrEmpty(Label))
        {
            var f = Look.Bold;
            var ts = f.GetStringSize(Label, HorizontalAlignment.Left, -1, LabelPt);
            float lw = ts.X + 16, lh = ts.Y + 8, lx = w - lw;
            if (lx > 0) lx = (w - lw) / 2;
            var rect = new Rect2(lx, -lh - 4, lw, lh);
            DrawRect(rect, edge);
            DrawRect(new Rect2(rect.Position + new Vector2(2, 2), rect.Size - new Vector2(4, 4)), fill);
            DrawString(f, new Vector2(lx + 8, -lh - 4 + 4 + f.GetAscent(LabelPt)), Label, HorizontalAlignment.Left, -1, LabelPt, ink);
        }
    }
}
