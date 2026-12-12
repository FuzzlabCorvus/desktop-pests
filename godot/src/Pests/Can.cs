using System;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>The shared trash can (or dumpster, or wheelie bin). Pests dig and hide in it; birds perch on it.</summary>
public sealed class TrashCan
{
    public const int FeetRow = 29;          // sprite row critters stand on
    readonly App app;
    public readonly Sprites S;
    public SpriteWin Win;
    readonly Anim anim;
    public string Kind;
    Anim occAnim;
    double fireUntil, smokeUntil, rattleUntil;
    public float X, Y;
    public Critter Occupant, Percher;
    public string Mode;                      // null | "dig" | "hide"
    (Vector2 at, float ox, float oy, bool moved)? drag;
    public Area Area;

    public TrashCan(App app)
    {
        this.app = app;
        S = new Sprites("_trashcan", app.Scale, Settings.Str("style", "painted"));
        Win = new SpriteWin(S.W, S.H, 0);
        anim = new Anim(S);
        Kind = Settings.Str("container", "can");
        if (Containers()[Kind] == null) Kind = "can";
        anim.Play($"{Kind}_idle");
        FitWindow();
        Area = app.Primary;
        Win.OnPress = OnPress;
        Win.OnMotion = OnMotion;
        Win.OnRelease = OnRelease;
        Win.OnRight = p => app.OpenMenu(p, Occupant ?? Percher ?? app.AnyCritter());
    }

    public JsonObject Containers() => S.Meta["containers"] as JsonObject ?? new JsonObject { ["can"] = new JsonObject { ["name"] = "Trash can", ["perch_row"] = 7 } };
    JsonObject Info => Containers()[Kind] as JsonObject ?? new JsonObject();

    public void Rescale()
    {
        float cx = Cx;
        S.Load(app.Scale, Settings.Str("style", "painted"));
        FitWindow();
        X = cx - Win.W / 2f;
        Win.Img = null;
        Ground();
    }

    /// <summary>The dumpster is bigger than the other containers, so the window is sized per container.</summary>
    void FitWindow()
    {
        var fs = Info["frame_size"]?.AsArray() ?? S.Meta["frame_size"].AsArray();
        Win.Resize(fs[0].GetValue<int>() * S.Scale, fs[1].GetValue<int>() * S.Scale);
    }

    public float Cx => X + Win.W / 2f;
    public float SpotFor(Critter c) => Cx - c.W / 2f;

    public void PlaceDefault(double? savedX)
    {
        var a = app.Primary;
        float x = savedX != null ? (float)savedX.Value : a.R - Win.W - 160;
        X = x;
        Y = a.B - Win.H;
        Ground();
    }

    public void Ground()
    {
        Area = app.AreaAt(X + Win.W / 2f, Y + Win.H / 2f);
        Y = Area.B - Win.H + S.Scale;
        X = Math.Clamp(X, Area.L, Area.R - Win.W);
    }

    /// <summary>Screen y for a bird whose feet should stand on the lid (or its handle).</summary>
    public float PerchY(int critterScale)
    {
        int row = Info["perch_row"]?.GetValue<int>() ?? (int)S.MNum("perch_row", 7);
        return Y + row * S.Scale - FeetRow * critterScale;
    }

    public bool CanBurn => Info["fire"] is JsonValue v && v.TryGetValue(out bool b) && b;
    public bool Burning => Clock.Now < fireUntil;
    public bool Smoking => Clock.Now < smokeUntil;

    public void SetKind(string kind)
    {
        if (Containers()[kind] == null || kind == Kind) return;
        fireUntil = smokeUntil = 0;
        Occupant?.Evict();
        Percher?.Evict();
        float cx = Cx;
        Kind = kind;
        FitWindow();
        X = cx - Win.W / 2f;
        Ground();
        Win.Img = null;
        Rattle(0.4);
    }

    public void StartFire(double seconds = 22)
    {
        if (!CanBurn || !Visible) return;
        Occupant?.Emerge(Occupant.Line("fire", "FIRE!!"));
        Percher?.LeavePerch();
        fireUntil = Clock.Now + seconds;
        smokeUntil = fireUntil + 6;
        app.Sfx.Play("fire", Cx);
        app.FireAlarm();
    }

    public void PutOut(bool quiet = false)
    {
        if (Burning) { fireUntil = Clock.Now; smokeUntil = fireUntil + (quiet ? 0 : 5); }
    }

    public bool Visible => Settings.Bool("show_can");
    public bool Free() => Visible && Occupant == null && Percher == null && !Burning;

    public void Occupy(Critter c, string mode)
    {
        Occupant = c; Mode = mode;
        occAnim = new Anim(c.S);
        string name = $"{Kind}_{(mode == "dig" ? "dig" : "peek")}";
        if (!c.S.Anims.ContainsKey(name)) name = mode == "dig" ? "can_dig" : "can_peek";   // drawn before this container existed
        occAnim.Play(name);
    }

    public void Vacate() { Occupant = null; Mode = null; occAnim = null; }
    public void Rattle(double seconds = 0.5)
    {
        rattleUntil = Clock.Now + seconds;
        if (Visible) app.Sfx.Play("rattle", Cx);
    }

    public void Update(double dt)
    {
        if (!Visible || app.Covered(X + Win.W / 2f, Y + Win.H / 2f)) { Win.Hide(); return; }
        Win.Unhide();
        Frame img;
        if (Burning && CanBurn && S.Anims.ContainsKey("dumpster_fire")) { anim.Play("dumpster_fire"); anim.Step(dt); img = anim.Image('r'); }
        else if (Smoking && CanBurn && S.Anims.ContainsKey("dumpster_smoke") && Occupant == null) { anim.Play("dumpster_smoke"); anim.Step(dt); img = anim.Image('r'); }
        else if (Occupant != null && occAnim != null) { occAnim.Step(dt); img = occAnim.Image('r'); }
        else { anim.Play(Clock.Now < rattleUntil ? $"{Kind}_rattle" : $"{Kind}_idle"); anim.Step(dt); img = anim.Image('r'); }
        Win.Show(img);
        Win.Move(X, Y);
    }

    void OnPress(Vector2 p) => drag = (p, X, Y, false);

    void OnMotion(Vector2 p)
    {
        if (drag is not { } d) return;
        if (d.moved || Math.Abs(p.X - d.at.X) + Math.Abs(p.Y - d.at.Y) > 5)
        {
            drag = (d.at, d.ox, d.oy, true);
            X = d.ox + p.X - d.at.X;
            Y = d.oy + p.Y - d.at.Y;
        }
    }

    void OnRelease(Vector2 p)
    {
        if (drag is not { } d) return;
        drag = null;
        if (d.moved)
        {
            Ground();
            Settings.Set("can_x", (int)X);
            Settings.Save();
        }
        else Rattle();
        Occupant?.Evict();
        Percher?.Evict();
    }
}
