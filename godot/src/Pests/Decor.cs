using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>Decorations along the taskbar: trees, plants, mushrooms, a signpost with your own words. They stand
/// behind the pests, sway a little in the wind, and can be dragged along the ground, flipped or removed
/// (right-click). Kept in settings as "decor": [{kind, x, text, flip}].</summary>
public sealed class Decorations
{
    public sealed class Piece
    {
        public string Kind = "tree", Text = "";
        public float X;
        public bool Flip, Front;         // Front: stands in front of the pests and the can instead of behind them
        public float Size = 1;           // drawn this much bigger or smaller (trees, bushes, flowers and mushrooms vary a little)
        public SpriteWin Win;
        public Label Words;
        public int Frame;
        public double NextSway;
        public (Vector2 at, float ox, bool moved)? Drag;
        public Area Area;
    }

    readonly App app;
    public Sprites S;
    public readonly List<Piece> Pieces = new();
    public Action Changed;
    public const int MaxPieces = 24;

    public Decorations(App app)
    {
        this.app = app;
        S = new Sprites("_decor", app.Scale, Settings.Str("style", "painted"));
        if (Settings.S["decor"] is JsonArray a)
            foreach (var n in a.OfType<JsonObject>())
                if (Kinds.ContainsKey((string)n["kind"] ?? ""))
                    Make(new Piece { Kind = (string)n["kind"], X = (float?)n["x"] ?? app.Primary.L + 100, Text = (string)n["text"] ?? "", Flip = (bool?)n["flip"] ?? false, Front = (bool?)n["front"] ?? false,
                                   Size = Varies.Contains((string)n["kind"]) && (float?)n["size"] is float sz ? sz : SizeFor((string)n["kind"], false) });
    }

    public JsonObject Kinds => S.Meta["decor"] as JsonObject ?? new JsonObject();

    // trees stand a little taller than the art, the birdhouse a little smaller; the growing things each come out a
    // slightly different size, so a row of them looks planted rather than stamped
    static readonly Dictionary<string, float> BaseSize = new() { ["tree"] = 1.18f, ["pine"] = 1.18f, ["birdhouse"] = 0.85f };
    static readonly HashSet<string> Varies = new() { "tree", "pine", "bush", "sunflower", "mushrooms" };
    public static float SizeFor(string kind, bool fresh) =>
        BaseSize.GetValueOrDefault(kind, 1f) * (fresh && Varies.Contains(kind) ? (float)Rng.U(0.86, 1.14) : 1f);

    void Fit(Piece p)
    {
        p.Win.Extra = p.Size;
        p.Win.Resize((int)Math.Round(S.W * p.Size), (int)Math.Round(S.H * p.Size));
    }
    public string Label(string kind) => (string)Kinds[kind]?["label"] ?? ArtFiles.Cap(kind);

    void Make(Piece p)
    {
        p.Win = new SpriteWin(S.W, S.H, -2);
        Fit(p);
        p.Win.OnPress = at => p.Drag = (at, p.X, false);
        p.Win.OnMotion = at =>
        {
            if (p.Drag is not { } d) return;
            if (d.moved || Math.Abs(at.X - d.at.X) > 4) { p.Drag = (d.at, d.ox, true); p.X = d.ox + at.X - d.at.X; Place(p); }
        };
        p.Win.OnRelease = at =>
        {
            var d = p.Drag; p.Drag = null;
            if (d is { moved: true }) Save();
            else { p.Frame = 1 - p.Frame; Show(p); app.Sfx.Play("plop", p.X + p.Win.W / 2f); }      // a poke: it wobbles
        };
        p.Win.OnRight = at => Menu(p, at);
        Pieces.Add(p);
        Show(p);
        Place(p);
        Restack();
    }

    /// <summary>Draw order: the list runs back to front; behind everything else unless a piece is set in front.</summary>
    void Restack()
    {
        for (int i = 0; i < Pieces.Count; i++)
            Pieces[i].Win.Spr.ZIndex = Pieces[i].Win.Z = (Pieces[i].Front ? 20 : -40) + i;     // Z: clicks go to the one in front
    }

    public void ToFront(Piece p) { Pieces.Remove(p); Pieces.Add(p); Restack(); Save(); }
    public void ToBack(Piece p) { Pieces.Remove(p); Pieces.Insert(0, p); Restack(); Save(); }

    void Show(Piece p)
    {
        p.Win.Show(S.Get($"{p.Kind}_{p.Frame}", p.Flip ? 'l' : 'r'));
        if (Kinds[p.Kind]?["board"] is JsonArray board) Words(p, board);
        else if (p.Words != null) { p.Words.QueueFree(); p.Words = null; }
    }

    /// <summary>The signpost's words, written on its board in the sprite's own pixels (so pixel style stays chunky).</summary>
    void Words(Piece p, JsonArray board)
    {
        var img = p.Win.Img;
        if (img == null) return;
        float k = img.Tex.GetWidth() / (float)(S.Meta["frame_size"]?[0]?.GetValue<int>() ?? 36);       // texture px per logical px
        float x0 = (float)board[0], y0 = (float)board[1], x1 = (float)board[2], y1 = (float)board[3];
        if (p.Flip) (x0, x1) = (36 - x1, 36 - x0);
        if (p.Words == null || !GodotObject.IsInstanceValid(p.Words))
        {
            p.Words = new Label { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
                AutowrapMode = TextServer.AutowrapMode.WordSmart, ClipText = true, TextureFilter = CanvasItem.TextureFilterEnum.Linear };
            p.Words.AddThemeFontOverride("font", Look.Bold);
            p.Win.Spr.AddChild(p.Words);
        }
        string t = p.Text.Length > 0 ? p.Text : "Pest Crossing";
        p.Words.Text = t;
        float bw = (x1 - x0 - 2) * k, bh = (y1 - y0 - 1.5f) * k;
        float D = img.Draw;                                   // the label lives in screen pixels so its text is crisp
        p.Words.Position = new Vector2((x0 + 1) * k, (y0 + 0.8f) * k);
        p.Words.Scale = Vector2.One / D;
        bw *= D; bh *= D;
        p.Words.Size = new Vector2(bw, bh);
        int fs = (int)Math.Max(7, Math.Min(bh * (t.Length > 14 ? 0.36f : 0.46f), bw / Math.Max(4, t.Length) * 1.9f));
        p.Words.AddThemeFontSizeOverride("font_size", fs);
        p.Words.AddThemeColorOverride("font_color", new Color("4a2f1c"));
        p.Words.AddThemeConstantOverride("line_spacing", -fs / 4);
    }

    void Place(Piece p)
    {
        p.Area = app.AreaAt(p.X + p.Win.W / 2f, app.Primary.B - 4);
        p.X = Math.Clamp(p.X, p.Area.L - p.Win.W * 0.3f, p.Area.R - p.Win.W * 0.7f);
        p.Win.Move(p.X, p.Area.B - p.Win.H + S.Scale);
    }

    public void Add(string kind, string text = "")
    {
        if (Pieces.Count >= MaxPieces || !Kinds.ContainsKey(kind)) return;
        var a = app.Primary;
        // somewhere with room: away from the can and the other decorations
        float best = a.L + a.W * 0.3f, bestGap = -1;
        for (int i = 0; i < 24; i++)
        {
            float x = Rng.U(a.L + 20, a.R - S.W - 20);
            float gap = Math.Abs(x - app.Can.X);
            foreach (var o in Pieces) gap = Math.Min(gap, Math.Abs(x - o.X));
            if (gap > bestGap) { bestGap = gap; best = x; }
        }
        Make(new Piece { Kind = kind, X = best, Text = text, Flip = Rng.Chance(0.5), Size = SizeFor(kind, true) });
        Save();
    }

    public void Remove(Piece p)
    {
        p.Win.Destroy();
        Pieces.Remove(p);
        Restack();
        Save();
    }

    public void Clear()
    {
        foreach (var p in Pieces) p.Win.Destroy();
        Pieces.Clear();
        Save();
    }

    public void SetText(Piece p, string text) { p.Text = text.Trim(); Show(p); Save(); }

    void Save()
    {
        var a = new JsonArray();
        foreach (var p in Pieces) a.Add(new JsonObject { ["kind"] = p.Kind, ["x"] = (int)p.X, ["text"] = p.Text, ["flip"] = p.Flip, ["front"] = p.Front, ["size"] = Math.Round(p.Size, 3) });
        Settings.S["decor"] = a;
        Settings.Save();
        Changed?.Invoke();
    }

    void Menu(Piece p, Vector2 at)
    {
        var m = new MenuBuilder();
        m.Header(Label(p.Kind), "drag it along the taskbar");
        if (Kinds[p.Kind]?["board"] != null) m.Cmd("Write on the sign...", () => SignDialog(p));
        m.Cmd("Flip", () => { p.Flip = !p.Flip; Show(p); Save(); });
        m.Cmd("Bring to front", () => ToFront(p));
        m.Cmd("Send to back", () => ToBack(p));
        m.Check("In front of the pests", p.Front, on => { p.Front = on; Restack(); Save(); });
        m.Cmd("Remove", () => Remove(p));
        m.Sep();
        m.Cmd("More decorations...", () => app.Den.Open("style"));
        app.Menu.Show(m, at);
    }

    public void SignDialog(Piece p)
    {
        var d = new Dialog("The sign says...");
        Kit.Text(d.Body, "A few words for the signpost:", 10);
        var e = Kit.Entry(d.Body, p.Text, "Pest Crossing", 260);
        e.MaxLength = 28;
        var row = Kit.Row(d.Body);
        Kit.Spacer(row);
        void Ok() { SetText(p, e.Text); d.Close(); }
        e.TextSubmitted += _ => Ok();
        Kit.Pill(row, "Cancel", d.Close, "ghost");
        Kit.Pill(row, "Write it", Ok, "primary");
        d.Show();
        e.GrabFocus();
    }

    public void Rescale()
    {
        S = new Sprites("_decor", app.Scale, Settings.Str("style", "painted"));
        foreach (var p in Pieces)
        {
            float cx = p.X + p.Win.W / 2f;
            Fit(p);
            p.Win.Img = null;
            Show(p);
            p.X = cx - p.Win.W / 2f;
            Place(p);
        }
    }

    public void Reground() { foreach (var p in Pieces) Place(p); }

    /// <summary>A gentle sway in the wind: the second frame now and then, more often when it's windy.</summary>
    public void Update(double dt)
    {
        double now = Clock.Now;
        var wx = app.Weather.Now();
        float wind = wx == null ? 0.2f : Math.Clamp(Math.Abs(wx.WindX ?? 0) + (wx.Windy || wx.Kind is "storm" or "blizzard" ? 0.6f : 0.1f), 0.1f, 1f);
        foreach (var p in Pieces)
        {
            if (p.Drag != null || now < p.NextSway) continue;
            p.Frame = p.Frame == 0 && Rng.Chance(wind) ? 1 : 0;
            p.NextSway = now + (p.Frame == 1 ? Rng.U(0.35, 0.7) : Rng.U(1.2, 4) / Math.Max(0.3, wind));
            Show(p);
        }
    }
}
