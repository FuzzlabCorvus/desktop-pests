using System;
using Godot;

namespace DesktopPests;

/// <summary>A pixel-style speech bubble that floats above whoever is talking. Click it to dismiss.</summary>
public sealed class Bubble : Thing
{
    readonly BubbleNode n;
    public bool Shown;
    public double Until;
    public Action OnDismiss;
    public Vector2 Size;

    public Bubble() : base(0, 0)
    {
        Layer = "Ui";
        Z = 50;
        n = new BubbleNode();
        Node = n;
        Node.Visible = false;
        Visible = false;
        OnPress = _ => Dismiss();
    }

    public void Dismiss()
    {
        Hush();
        var cb = OnDismiss;
        OnDismiss = null;
        cb?.Invoke();
    }

    public void Say(string text, double seconds = 3.0)
    {
        n.Text = text;
        n.Layout();
        Size = n.BoxSize;
        W = (int)Size.X; H = (int)Size.Y;
        Until = Clock.Now + seconds;
        Shown = true;
        Visible = true;
        n.Visible = true;
        n.QueueRedraw();
    }

    public void Follow(float cx, float top, Area area)
    {
        if (Until == 0) return;
        if (Clock.Now > Until) { Hush(); return; }
        float x = Math.Min(Math.Max(cx - Size.X / 2, area.L + 2), area.R - Size.X - 2);
        float y = Math.Max(top - Size.Y, area.T);
        Move(x, y);
    }

    public void Hush()
    {
        Until = 0;
        if (Shown)
        {
            Shown = false;
            Visible = false;
            if (n != null && GodotObject.IsInstanceValid(n)) n.Visible = false;
        }
    }

    public void Restyle() => n.QueueRedraw();

    public override bool Hit(Vector2 s) => Shown && s.X >= X && s.Y >= Y && s.X < X + Size.X && s.Y < Y + Size.Y - 8;
}

public partial class BubbleNode : Node2D
{
    public string Text = "";
    public Vector2 BoxSize;
    Vector2 textSize;
    const int Pad = 9, K = 4, Tail = 8;
    int fs;

    public void Layout()
    {
        fs = Look.Pt(10);
        var f = Look.Bold;
        float wrap = 240 * App.Dpi;
        textSize = f.GetMultilineStringSize(Text, HorizontalAlignment.Left, wrap, fs);
        if (textSize.X > wrap) textSize.X = wrap;
        float w = MathF.Ceiling(textSize.X) + 2 * Pad, h = MathF.Ceiling(textSize.Y) + 2 * Pad;
        BoxSize = new Vector2(w + 1, h + Tail + 1);
    }

    public override void _Draw()
    {
        var (fill, edge, ink) = Look.Bubble;
        float w = BoxSize.X - 1, h = BoxSize.Y - Tail - 1;
        float k = K;
        // the stepped "pixel" outline, then the fill, then the tail
        var pts = new Vector2[] {
            new(k, 0), new(w - k, 0), new(w - k, 2), new(w - 2, 2), new(w - 2, k), new(w, k), new(w, h - k), new(w - 2, h - k),
            new(w - 2, h - 2), new(w - k, h - 2), new(w - k, h), new(k, h), new(k, h - 2), new(2, h - 2), new(2, h - k), new(0, h - k),
            new(0, k), new(2, k), new(2, 2), new(k, 2) };
        DrawColoredPolygon(pts, edge);
        DrawRect(new Rect2(2, 2, w - 4, h - 4), fill);
        float mx = MathF.Floor(w / 2);
        DrawColoredPolygon(new Vector2[] { new(mx - 7, h - 3), new(mx + 7, h - 3), new(mx, h + Tail - 1) }, edge);
        DrawColoredPolygon(new Vector2[] { new(mx - 4, h - 3.5f), new(mx + 4, h - 3.5f), new(mx, h + Tail - 5) }, fill);
        var f = Look.Bold;
        DrawMultilineString(f, new Vector2(Pad, Pad + f.GetAscent(fs)), Text, HorizontalAlignment.Left, 240 * App.Dpi, fs, -1, ink);
    }
}
