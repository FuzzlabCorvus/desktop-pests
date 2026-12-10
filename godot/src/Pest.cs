using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace DesktopPests;

/// <summary>One pest: its frames, its animations from pet.json, and a small behaviour loop (idle, walk,
/// picked up, falling). The full behaviour set from the Python build gets ported onto this.</summary>
public partial class Pest : Node2D
{
    public string Id = "jimothy";
    public string DisplayName = "Jimothy";
    public Roofs Roofs;
    public string State = "idle";
    public bool FacingRight = true;
    public float Scale1 = 1f;

    readonly Dictionary<string, Texture2D> tex = new();
    readonly Dictionary<string, Image> img = new();
    readonly Dictionary<string, (float fps, string[] frames)> anims = new();
    Sprite2D sprite;
    string anim = "idle";
    float animT, stateT, stateDur = 2, targetX, walkSpeed = 55, vy;
    public Vector2 Size;
    public int FeetRow;
    Random rnd;
    public Vector2 DragOffset;

    public override void _Ready()
    {
        rnd = new Random(Id.GetHashCode());
        string dir = $"res://art/pests/{Id}";
        using var f = FileAccess.Open($"{dir}/pet.json", FileAccess.ModeFlags.Read);
        var meta = JsonDocument.Parse(f.GetAsText()).RootElement;
        DisplayName = meta.TryGetProperty("name", out var n) ? n.GetString() : Id;
        if (meta.TryGetProperty("speeds", out var sp) && sp.TryGetProperty("walk", out var ws)) walkSpeed = ws.GetSingle();
        foreach (var a in meta.GetProperty("animations").EnumerateObject())
        {
            var frames = new List<string>();
            foreach (var fr in a.Value.GetProperty("frames").EnumerateArray()) frames.Add(fr.GetString());
            anims[a.Name] = (a.Value.TryGetProperty("fps", out var fps) ? fps.GetSingle() : 4f, frames.ToArray());
        }
        foreach (var file in DirAccess.GetFilesAt($"{dir}/frames"))
        {
            string name = file.EndsWith(".import") ? file[..^7] : file;
            if (!name.EndsWith(".png") || tex.ContainsKey(name[..^4])) continue;
            var t = GD.Load<Texture2D>($"{dir}/frames/{name}");
            if (t == null) continue;
            tex[name[..^4]] = t;
        }
        sprite = new Sprite2D { Centered = false, TextureFilter = TextureFilterEnum.Nearest };
        AddChild(sprite);
        var first = Frame("idle_0");
        Size = first.GetSize();
        FeetRow = FindFeet(first);
        Position = new Vector2(Roofs.Width * 0.3f, Roofs.Ground - FeetRow);
        Go("idle", 2);
    }

    Texture2D Frame(string name)
    {
        string key = name + (FacingRight ? "_r" : "_l");
        if (tex.TryGetValue(key, out var t)) return t;
        return tex.TryGetValue(name + "_r", out t) ? t : null;
    }

    Image ImageOf(Texture2D t)
    {
        string k = t.ResourcePath;
        if (!img.TryGetValue(k, out var i)) { i = t.GetImage(); img[k] = i; }
        return i;
    }

    int FindFeet(Texture2D t)
    {
        var i = ImageOf(t);
        for (int y = i.GetHeight() - 1; y >= 0; y--)
            for (int x = 0; x < i.GetWidth(); x++)
                if (i.GetPixel(x, y).A > 0.5f) return y + 1;
        return i.GetHeight();
    }

    /// <summary>Is this point (overlay coordinates) on a visible pixel of the pest?</summary>
    public bool Hit(Vector2 p)
    {
        var t = sprite.Texture;
        if (t == null) return false;
        var local = p - Position;
        if (local.X < 0 || local.Y < 0 || local.X >= Size.X || local.Y >= Size.Y) return false;
        var i = ImageOf(t);
        // a little forgiveness: any opaque pixel within 3 px counts
        for (int dy = -3; dy <= 3; dy += 3)
            for (int dx = -3; dx <= 3; dx += 3)
            {
                int x = (int)local.X + dx, y = (int)local.Y + dy;
                if (x >= 0 && y >= 0 && x < i.GetWidth() && y < i.GetHeight() && i.GetPixel(x, y).A > 0.4f) return true;
            }
        return false;
    }

    public Rect2 Bounds => new(Position, Size);
    float GroundY => Roofs.Ground - FeetRow;

    void Play(string name)
    {
        if (anim == name) return;
        anim = name;
        animT = 0;
    }

    public void Go(string state, float dur)
    {
        State = state;
        stateT = 0;
        stateDur = dur;
        Play(state switch { "walk" => "walk", "drag" => anims.ContainsKey("dangle") ? "dangle" : "idle", "fall" => anims.ContainsKey("dangle") ? "dangle" : "idle", _ => "idle" });
    }

    public void PickUp(Vector2 grabAt)
    {
        DragOffset = grabAt - Position;
        Go("drag", 999);
    }

    /// <summary>Follow the cursor, but never off the overlay (he'd be invisible there, and lost).</summary>
    public void DragTo(Vector2 p, Vector2 bounds)
    {
        var q = p - DragOffset;
        Position = new Vector2(Mathf.Clamp(q.X, -Size.X * 0.3f, bounds.X - Size.X * 0.7f), Mathf.Clamp(q.Y, -Size.Y * 0.3f, bounds.Y - FeetRow));
    }

    /// <summary>Back on screen if something put him off it (a monitor change, a bad drop).</summary>
    void KeepOnScreen()
    {
        float maxX = Mathf.Max(0, Roofs.Width - Size.X);
        if (Position.X < 0 || Position.X > maxX)
            Position = new Vector2(Mathf.Clamp(Position.X, 0, maxX), Position.Y);
        if (State != "drag" && (Position.Y < -Size.Y || Position.Y > GroundY + 1))
            Position = new Vector2(Position.X, Mathf.Min(Position.Y, GroundY));
    }

    public void Drop()
    {
        vy = 0;
        Go("fall", 999);
    }

    public void Pet()
    {
        Play(anims.ContainsKey("happy") ? "happy" : "idle");
        State = "happy";
        stateT = 0;
        stateDur = 1.6f;
    }

    public override void _Process(double delta)
    {
        float dt = (float)delta;
        stateT += dt;
        animT += dt;
        switch (State)
        {
            case "idle":
            case "happy":
                Position = new Vector2(Position.X, GroundY);
                if (stateT > stateDur)
                {
                    targetX = Mathf.Clamp(Position.X + (float)(rnd.NextDouble() - 0.5) * 700, 0, Mathf.Max(0, Roofs.Width - Size.X));
                    FacingRight = targetX > Position.X;
                    Go("walk", 999);
                }
                break;
            case "walk":
                float step = walkSpeed * Scale1 * dt * Mathf.Sign(targetX - Position.X);
                if (Mathf.Abs(targetX - Position.X) <= Mathf.Abs(step)) { Position = new Vector2(targetX, GroundY); Go("idle", 1.5f + (float)rnd.NextDouble() * 3); }
                else Position = new Vector2(Position.X + step, GroundY);
                break;
            case "fall":
                vy += 2600 * dt;
                float ny = Position.Y + vy * dt;
                if (ny >= GroundY) { Position = new Vector2(Position.X, GroundY); Go("idle", 1.2f); }
                else Position = new Vector2(Position.X, ny);
                break;
        }
        if (State != "drag") KeepOnScreen();
        var (fps, frames) = anims.TryGetValue(anim, out var a) ? a : (2f, new[] { "idle_0" });
        int fi = (int)(animT * fps) % frames.Length;
        var t = Frame(frames[fi]);
        if (t != null) sprite.Texture = t;
    }
}
