using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>A pest: behaviour, animation states, and how it reacts to you.</summary>
public sealed class Critter
{
    public static readonly Dictionary<string, string[]> TypeLines = new()
    {
        ["start"] = new[] { "*cracks knuckles*", "I'll help!", "tap tap tap", "let's get to work", "*opens tiny laptop*" },
        ["during"] = new[] { "I'm writing a novel too", "wpm: yes", "*furious tapping*", "keeping up!", "type type type", "is this a spreadsheet?", "I don't know what I'm typing either" },
        ["done"] = new[] { "*closes laptop*", "good work, team", "*stretches*", "phew", "saved it. probably." },
    };
    public static readonly string[] ShelterLines = { "dry under here!", "this window makes a nice roof", "*shakes off the rain*", "ahh, shelter", "I'll wait it out here", "nobody close this window" };
    public static readonly string[] ClickLines = { "click click click!", "whatcha clicking?", "are you winning?", "so much clicking", "*watches the clicks*", "you got it, click it", "ooh, a clicking contest" };
    public static readonly string[] WelcomeLines = { "welcome back!", "oh hi! you're back!", "there you are!", "we missed you (a little)", "you're back! we didn't touch anything.", "*perks up*" };
    static readonly string[] FireLines = { "FIRE!!", "nope nope nope", "this is fine.", "*runs*", "AAAA!" };
    static readonly string[] PhewLines = { "phew.", "is it out?", "*cautiously returns*", "that was a lot." };

    readonly App app;
    public readonly string Id;
    public readonly Sprites S;
    public readonly bool Temp;            // a visiting flock member (Commit Murder); leaves on its own
    public double? LeaveAt;
    // a special move in progress (Specials): called every frame in the "special" state, and when it's over
    public Action<double> SpecialTick;
    public Action SpecialEnd, OnEmerge;
    public Silk Thread;                   // the spider's dragline, while it's on one
    public Web InWeb;                     // the web the spider is sitting in
    public Action OnPet;                  // replaces the usual petting while set (the spider in its web)
    public IntPtr PerchedOn;              // the window a bird is sitting on top of
    public (IntPtr hw, float x) PerchAim; // where it's flying to sit (so two birds don't pick the same spot)
    float perchDx;
    double tapBack;
    public bool Expired;
    public Action Departing;              // set while walking/flying off for good (sent home, or quitting)
    public string Name;
    public readonly string KindOf, SpookStyle, CanStyle;
    public readonly bool Nocturnal;
    readonly float[] grab;
    readonly string[] hunts;
    Critter prey;
    readonly JsonObject lines;
    public readonly SpriteWin Win;
    public readonly Bubble Bubble;
    public readonly Anim Anim;
    public char Facing;
    public Area Area;
    public bool Exiting;
    public bool EdgeClip;                // only ever seen on its own monitor (a visiting rat runs in and out at its edges)
    public float X, Y, Yoff, Vx, Vy;
    public Critter Base;                 // the pest this one is sitting on (dropped on its head)
    float stackDx; double noStackUntil;
    public string State = "idle";
    public double T, Dur = 2;
    float target;
    Action then;
    public float Speed;
    (float x0, float y0, float x1, float y1, float T, float arc) flight;
    public bool Hidden;
    char edge = 'l';
    Vector2? press;
    public bool Dragging;
    readonly List<(double t, float x, float y)> motion = new();
    public double SpookCooldown;
    double nextZzz;
    public double? ShySince;
    public Snack Eating;
    int typeSeen;
    double tapUntil;
    string typingKey;

    public Critter(App app, string pid, Sprites sprites = null, bool temp = false)
    {
        this.app = app;
        Id = pid;
        S = sprites ?? new Sprites(pid, app.Scale, Settings.Str("style", "painted"));
        Temp = temp;
        Name = S.MStr("name", ArtFiles.Cap(pid));
        if (!temp && app.PestState(pid).Nick is { Length: > 0 } nick) Name = nick;
        KindOf = S.MStr("kind", "ground");
        SpookStyle = S.MStr("spook", "hide");
        CanStyle = S.MStr("can", "dig");
        Nocturnal = S.MBool("nocturnal", true);
        grab = S.Meta["grab"] is JsonArray ga ? new[] { (float)ga[0].GetValue<double>(), (float)ga[1].GetValue<double>() } : new[] { 0.5f, 0.15f };
        hunts = S.Meta["hunts"] is JsonArray ha ? ha.Select(h => h.GetValue<string>()).ToArray() : Array.Empty<string>();
        lines = S.Meta["lines"] as JsonObject ?? new JsonObject();
        Size = (float)Math.Clamp(S.MNum("size", 1), 0.5, 2.0);
        Win = new SpriteWin(W, H, 2) { Extra = Size };
        Bubble = new Bubble();
        Anim = new Anim(S);
        Facing = Rng.Chance(0.5) ? 'r' : 'l';
        Area = app.SpawnArea();
        X = Rng.U(Area.L + 50, Math.Max(Area.L + 51, Area.R - W - 50));
        Y = GroundY();
        SpookCooldown = Clock.Now + 5;
        Win.OnPress = OnPress;
        Win.OnMotion = OnMotion;
        Win.OnRelease = OnRelease;
        Win.OnRight = p => app.OpenMenu(p, this);
        Anim.Play("idle");
        Go("idle", Rng.U(1.5, 3));
    }

    // ---- helpers
    /// <summary>Drawn this much bigger than the art (pet.json "size": the bear is a big bear). Everything about
    /// where it stands, where it's grabbed, where it speaks and what sits on it goes by the drawn size.</summary>
    public readonly float Size = 1;
    public int W => (int)Math.Round(S.W * Size);
    public int H => (int)Math.Round(S.H * Size);
    public int Sc => S.Scale;
    float Px => S.Scale * Size;                // one art pixel, as drawn
    public bool IsBird => KindOf == "bird";
    public float GroundY() => Area.B - H + Px;
    public Vector2 Center() => new(X + W / 2f, Y + H / 2f);
    void RefreshArea() { var c = Center(); Area = app.AreaAt(c.X, c.Y); }
    public PestState St => app.PestState(Id);

    public string Line(string key, string def = "")
    {
        if (lines[key] is JsonArray a && a.Count > 0) return a[Rng.R.Next(a.Count)].GetValue<string>();
        return def;
    }
    public bool HasLines(string key) => lines[key] is JsonArray a && a.Count > 0;

    /// <summary>force: always show (reminders). reply: an answer to something you did, shown even in calm mode
    /// or focus, as long as speech bubbles are on.</summary>
    public void Say(string text, double seconds = 3, bool force = false, bool reply = false)
    {
        if (string.IsNullOrEmpty(text)) return;
        if (!force)
        {
            if (!Settings.Bool("chatty") || State == "announce") return;
            if (app.Quiet() && !reply) return;
        }
        bool fresh = !Bubble.Shown;
        Bubble.Say(text, seconds);
        if (fresh) app.Sfx.Play("pop", X + W / 2f);
    }

    // ---- reminders are delivered by a critter
    public void Announce(string text, double seconds = 25)
    {
        Recall();
        Anim.Play("alert");
        Go("announce", seconds);
        Say(text, seconds, force: true);
        app.Sfx.Play("chime", X + W / 2f);
        Bubble.OnDismiss = EndAnnounce;
    }

    void EndAnnounce()
    {
        Bubble.OnDismiss = null;
        if (State == "announce") { Anim.Play("happy"); Go("happy", 1.0); }
    }

    public void Cheer(string text)
    {
        if (State is not ("idle" or "walk" or "look" or "hold" or "sleep" or "happy")) Recall();
        Anim.Play("happy");
        Go("happy", 1.5);
        Say(text, 3.5, force: true);
    }

    // ---- hunting (the stray cat stalks birds and the rat, then pounces)
    Critter FindPrey()
    {
        var ok = new[] { "idle", "walk", "look", "hold" };
        var list = app.Critters.Values.Concat(app.Flock).Where(c => c != this && (hunts.Contains(c.KindOf) || hunts.Contains(c.Id))
            && !c.Hidden && !c.Dragging && c.Departing == null && c.Area == Area && ok.Contains(c.State) && c.ShySince == null).ToList();
        if (list.Count == 0) return null;
        float cx = Center().X;
        return list.OrderBy(c => Math.Abs(c.Center().X - cx)).First();
    }

    void Hunt()
    {
        prey = FindPrey();
        if (prey == null) { Land(); return; }
        Say(Line("hunt", "*crouches*"), 1.5);
        Speed = S.Speed("walk") * 0.45f * Sc / 3f;
        Anim.Play("walk");
        Go("stalk", 14);
    }

    void DoStalk(double dt)
    {
        var p = prey;
        if (p == null || p.Hidden || p.Dragging || p.Area != Area || !app.Critters.ContainsValue(p) && !app.Flock.Contains(p)
            || p.State is "fly" or "perch" or "perch_loot" or "in_can" or "offscreen" || T > Dur)
        {
            prey = null;
            Land();
            return;
        }
        float dx = p.X - X;
        Facing = dx > 0 ? 'r' : 'l';
        if (Math.Abs(dx) < W * 1.3f) { WalkTo(p.X - MathF.CopySign(W * 0.35f, dx), run: true, then: Pounce); return; }
        X += MathF.CopySign(Speed * (float)dt, dx);
    }

    void Pounce()
    {
        var p = prey;
        prey = null;
        Say(Line("pounce", "*POUNCE*"), 1.5);
        if (p != null && (app.Critters.ContainsValue(p) || app.Flock.Contains(p)) && Math.Abs(p.X - X) < W * 0.9f) p.Spook(forced: true);
        Anim.Play("happy");
        Go("happy", 1.2);
    }

    // ---- moving between monitors
    public void Travel(Area dest, Action then = null)
    {
        if (dest == Area) { if (then != null) then(); else Land(); return; }
        if (IsBird)
        {
            FlyTo(Rng.U(dest.L + 40, Math.Max(dest.L + 41, dest.R - W - 40)), dest.B - H + Sc, then);
            return;
        }
        bool right = dest.Cx >= Area.Cx;
        float tx = right ? Area.R + 2 : Area.L - W - 2;
        Exiting = true;
        WalkTo(tx, then: () => Arrive(dest, right, then), clamp: false);
    }

    void Arrive(Area dest, bool fromLeft, Action then)
    {
        Exiting = false;
        Area = dest;
        X = fromLeft ? dest.L - W / 2f : dest.R - W / 2f;
        Y = GroundY();
        Facing = fromLeft ? 'r' : 'l';
        Win.Unhide();
        float inside = fromLeft ? dest.L + Rng.U(60, 300) : dest.R - W - Rng.U(60, 300);
        WalkTo(inside, then: then);
    }

    public void DropThread() { Thread?.Destroy(); Thread = null; }

    public void Go(string state, double? dur = null)
    {
        if (state != "stacked") Base = null;
        if (state != "special") { DropThread(); InWeb = null; OnPet = null; }
        if (state != "win_perch") PerchedOn = IntPtr.Zero;
        if (state is not ("fly" or "win_perch")) PerchAim = default;
        State = state;
        T = 0;
        Dur = dur ?? 3.0;
        Yoff = 0;
    }

    public void WalkTo(float x, bool run = false, Action then = null, bool clamp = true)
    {
        if (clamp) x = Math.Clamp(x, Area.L, Math.Max(Area.L, Area.R - W));
        target = x;
        this.then = then;
        Speed = S.Speed(run ? "run" : "walk") * Sc / 3f;
        var wx = app.Weather.Now();
        if (wx != null && !run) Speed *= wx.Speed();
        Anim.Play(run ? "run" : "walk");
        Go("walk");
    }

    /// <summary>Birds only: flap along an arc to (x, y).</summary>
    public void FlyTo(float x, float y, Action then = null, bool fast = false)
    {
        float dist = MathF.Sqrt((x - X) * (x - X) + (y - Y) * (y - Y));
        float speed = S.Speed("fly", 300) * Sc / 3f * (fast ? 1.4f : 1f);
        float arc = Math.Min(140 * Sc / 3f, dist * 0.3f);
        flight = (X, Y, x, y, Math.Max(0.35f, dist / speed), arc);
        this.then = then;
        Facing = x >= X ? 'r' : 'l';
        Anim.Play("fly");
        Go("fly");
    }

    bool CanHere() { var can = app.Can; return CanStyle != "none" && can.Free() && can.Area == Area; }

    // ---- birds perch on the tops of open windows, riding along if the window is dragged
    public void PerchOnWindow()
    {
        if (app.Ledges.Pick(this) is not { } spot) { Land(); return; }
        var (hw, x) = spot;
        PerchAim = spot;
        var r = app.Ledges.Rects[hw];
        FlyTo(x - W / 2f, r.t - FeetRow(), then: () =>
        {
            if (!app.Ledges.Rects.TryGetValue(hw, out var now) || !app.Ledges.StillOpen(hw, X + W / 2f, W / 2f)) { FlyTo(X, GroundY()); return; }
            Anim.Play("stand");
            Go("win_perch", Rng.U(12, 40));
            PerchedOn = hw;
            perchDx = X - now.l;
            if (Rng.Chance(0.3)) Say(Rng.Pick(new[] { "nice view up here", "*settles in*", "good ledge", "I can see everything" }), 2.2);
        });
    }

    void DoWinPerch(double dt)
    {
        var hw = PerchedOn;
        if (!app.Ledges.Rects.TryGetValue(hw, out var r))       // the window closed (or the list is between reads)
        {
            if (T > 0.5) { PerchedOn = IntPtr.Zero; FlyTo(X, GroundY()); }
            return;
        }
        X = r.l + perchDx;                                        // ride along with the window
        Y = r.t - FeetRow();
        RefreshArea();
        if (!app.Ledges.StillOpen(hw, X + W / 2f, W / 2f) || Y < Area.T)      // covered, or pushed off the top
        {
            PerchedOn = IntPtr.Zero;
            FlyTo(Math.Clamp(X, Area.L, Area.R - W), GroundY());
            return;
        }
        if (Rng.F() < dt * 0.15) { Anim.Play(Rng.Chance(0.5) ? "peck" : "stand"); }
        if (T > Dur)
        {
            PerchedOn = IntPtr.Zero;
            if (Rng.Chance(0.35)) PerchOnWindow(); else FlyTo(Rng.U(Area.L, Area.R - W), GroundY());
        }
    }

    List<char> FreeSides()
    {
        float mid = Y + H / 2f;
        var sides = new List<char>();
        if (app.AreaAt(Area.L - 20, mid) == Area) sides.Add('l');
        if (app.AreaAt(Area.R + 20, mid) == Area) sides.Add('r');
        return sides;
    }

    // ---- decision making
    public void Think()
    {
        var can = app.Can;
        if (can.Burning && can.Area == Area) { FleeFire(); return; }
        int hour = DateTime.Now.Hour;
        bool active, sleepy;
        if (Nocturnal) { active = hour >= 20 || hour < 6; sleepy = hour >= 9 && hour < 17; }
        else { active = hour >= 7 && hour < 18; sleepy = hour >= 22 || hour < 5; }
        bool canOk = CanHere();
        var o = new Dictionary<string, double>();
        if (Settings.Bool("calm"))
        {
            o["wander"] = 12; o["look"] = 22; o["idle"] = 34; o["dig"] = canOk ? 6 : 0; o["sleep"] = sleepy ? 18 : 10;
            if (IsBird) { o["flit"] = 4; o["peck"] = 10; }
        }
        else
        {
            o["wander"] = 40; o["look"] = 12; o["idle"] = 14; o["dig"] = canOk ? (active ? 28 : 16) : 0;
            o["sleep"] = sleepy ? 12 : 5; o["hide"] = 5;
            if (IsBird) { o["flit"] = 22; o["peck"] = 18; }
            if (SpookStyle == "play_dead") o["dead"] = 3;
            if (app.MultiMonitor()) o["travel"] = 7;
            if (hunts.Length > 0 && FindPrey() != null) o["hunt"] = 14;
        }
        if (Climbing.Can(this) && Settings.Bool("spider_webs")) o["climb"] = Settings.Bool("calm") ? 4 : 9;
        if (Groove.Can(this)) o["groove"] = app.Music.Bpm > 0 ? 34 : 6;
        if (IsBird && !Temp && Settings.Bool("birds_perch") && app.Ledges.Pick(this) != null) o["perch_win"] = Settings.Bool("calm") ? 5 : 14;
        WeatherOptions(o, canOk);
        NeedsOptions(o);
        InputOptions(o);
        double total = o.Values.Sum();
        double r = Rng.R.NextDouble() * total;
        string choice = "idle";
        foreach (var kv in o)
        {
            choice = kv.Key;
            r -= kv.Value;
            if (r <= 0) break;
        }
        switch (choice)
        {
            case "wander":
                float span = Area.W * Rng.U(0.1, 0.45);
                WalkTo(X + Rng.Sign() * span * (IsBird ? 0.4f : 1f));
                break;
            case "flit": FlyTo(Rng.U(Area.L, Area.R - W), GroundY()); break;
            case "peck": Anim.Play("peck"); Go("look", Rng.U(2.5, 5)); break;
            case "look": Anim.Play("stand"); Go("look", Rng.U(3, 6)); break;
            case "dig": GoDig(); break;
            case "sleep": Nap(); break;
            case "hide": Hide(); break;
            case "dead": PlayDead(); break;
            case "hunt": Hunt(); break;
            case "climb": Climbing.Start(app, this); break;
            case "groove": Groove.Start(app, this); break;
            case "perch_win": PerchOnWindow(); break;
            case "travel":
                var others = app.Monitors.Where(m => m != Area).ToList();
                if (others.Count > 0) Travel(Rng.Pick(others)); else Land();
                break;
            case "type_along": StartTyping(); break;
            case "snack":
                var sn = WantedSnack();
                if (sn != null) GoEat(sn); else { Anim.Play("idle"); Go("idle", 1); }
                break;
            case "need_talk":
                Anim.Play(IsBird ? "stand" : "idle");
                Go("look", Rng.U(2.5, 4));
                Say(NeedLine(), 3);
                break;
            case "shelter_window":       // rain or snow: go and stand under an open window
                var dry = DrySpot();
                if (dry == null) { Anim.Play("idle"); Go("idle", 1); break; }
                float tx = dry.Value - W / 2f;
                void ArriveDry()
                {
                    Anim.Play("idle");
                    Go("idle", Rng.U(6, 12));
                    if (Rng.Chance(0.5)) Say(Rng.Pick(ShelterLines), 2.5);
                }
                if (IsBird) FlyTo(tx, GroundY(), ArriveDry); else WalkTo(tx, run: true, then: ArriveDry);
                break;
            case "shelter":              // rain: duck into the trash until it eases off
                Say(WeatherLine(), 2.5);
                Hide();
                break;
            case "weather_talk":
                Anim.Play(IsBird ? "stand" : "idle");
                Go("look", Rng.U(2.5, 4));
                Say(WeatherLine(), 3);
                break;
            default: Anim.Play("idle"); Go("idle", Rng.U(2, 5)); break;
        }
    }

    /// <summary>The x (screen, centre) of the nearest dry spot under an open window, or null.</summary>
    float? DrySpot()
    {
        if (Temp || Hidden || Departing != null) return null;
        return app.Sky?.DrySpot(Area, Area.B, W, H, X + W / 2f);
    }

    /// <summary>Weather nudges what a pest feels like doing next.</summary>
    void WeatherOptions(Dictionary<string, double> o, bool canOk)
    {
        var wx = app.Weather.Now();
        if (wx == null) return;
        void Mul(string k, double f) { if (o.ContainsKey(k)) o[k] *= f; }
        void Add(string k, double v) => o[k] = (o.TryGetValue(k, out var x) ? x : 0) + v;
        float? dry = (wx.Wet || wx.Kind == "snow" || wx.Hail) && Settings.Bool("weather_shelter") ? DrySpot() : null;
        if (dry != null)
        {
            if (Math.Abs(dry.Value - (X + W / 2f)) < 2)       // already there: stay put and watch it come down
            {
                Mul("wander", 0.1); Mul("flit", 0.1); Mul("travel", 0.1);
                Add("idle", 20); Add("look", 12); Add("sleep", 8);
            }
            else Add("shelter_window", 70 * (0.6 + wx.Intensity));
            if (Settings.Bool("chatty")) Add("weather_talk", 3);
            return;
        }
        if (wx.Wet)
        {
            if (IsBird) { Mul("flit", 0.25); Add("look", 14); Add("idle", 10); }
            else
            {
                Mul("wander", 0.45); Add("sleep", 6);
                if (canOk && SpookStyle != "fly_away") Add("shelter", 30 * (0.6 + wx.Intensity));
            }
        }
        if (wx.Kind == "snow") { Mul("wander", 0.6); Mul("flit", 0.5); Add("sleep", 10); }
        if (wx.Kind == "fog") Add("look", 14);
        if (wx.Windy) { Mul("flit", 0.3); Add(IsBird ? "idle" : "look", 8); }
        if (wx.Hot) { Mul("wander", 0.5); Add("sleep", 22); }
        if (wx.Night && !Nocturnal) Add("sleep", 10);
        if (Settings.Bool("chatty")) Add("weather_talk", 3);
    }

    // ---- needs
    public double PMult(string key) => Needs.PersMult.TryGetValue(St.Pers, out var m) && m.TryGetValue(key, out var v) ? v : 1.0;

    void NeedsOptions(Dictionary<string, double> o)
    {
        if (Temp) return;
        var st = St;
        foreach (var k in new[] { "wander", "travel", "sleep" }) if (o.ContainsKey(k)) o[k] *= PMult(k);
        if (Settings.Bool("needs"))
        {
            if (st.Energy < 0.3) o["sleep"] = (o.TryGetValue("sleep", out var s) ? s : 0) + 30 * (0.3 - st.Energy) / 0.3 + (st.Energy < 0.1 ? 40 : 0);
            if (st.Hunger > 0.55 && o.ContainsKey("dig")) o["dig"] *= 1.7;     // rummaging for scraps
            double talk = (Settings.Bool("chatty") ? 2 : 0) * PMult("talk");
            if (talk > 0 && (st.Hunger > 0.6 || st.Thirst > 0.6 || st.Energy < 0.2))
                o["need_talk"] = (o.TryGetValue("need_talk", out var n) ? n : 0) + talk;
        }
        if (WantedSnack() != null) o["snack"] = 60;
    }

    // ---- typing along with you (only *that* you type is known, never what)
    void InputOptions(Dictionary<string, double> o)
    {
        if (Temp || !Settings.Bool("react_input")) return;
        var w = app.Watcher;
        double now = Clock.Now;
        if (w.Typing(now) && S.Meta["typing"] != null)
        {
            int busy = app.Critters.Values.Count(c => c.State == "typing");
            if (busy < (Settings.Bool("calm") ? 1 : 2)) o["type_along"] = 70;
        }
        double idle = w.Idle(now);
        if (idle > 300) o["sleep"] = (o.TryGetValue("sleep", out var s) ? s : 0) + Math.Min(60, idle / 15);
    }

    /// <summary>Typing frames: the pet's two typing poses with the tiny laptop drawn in front.</summary>
    bool BuildTyping()
    {
        string key = $"{S.Scale}/{Settings.Str("style")}/{app.ItemSprites.GetHashCode()}";
        if (typingKey == key && S.Anims.ContainsKey("typing")) return true;
        if (S.Meta["typing"] is not JsonObject meta) return false;
        var props = app.ItemSprites;
        try
        {
            var lap = meta["laptop"].AsArray();
            float lx = (float)lap[0].GetValue<double>(), lbottom = (float)lap[1].GetValue<double>();
            var frames = meta["frames"].AsArray().Select(f => f.GetValue<string>()).Take(2).ToArray();
            foreach (char d in "rl")
                for (int i = 0; i < frames.Length; i++)
                {
                    var b = S.Get(frames[i], d);
                    var l = props.Get($"laptop_{i % 2}", d);
                    if (b == null || l == null) return false;
                    var img = (Image)b.Img.Duplicate();
                    img.Convert(Image.Format.Rgba8);
                    var limg = (Image)l.Img.Duplicate();
                    limg.Convert(Image.Format.Rgba8);
                    float k = l.Draw / b.Draw;              // laptop pixels to frame pixels
                    if (Math.Abs(k - 1) > 0.01f)
                        limg.Resize(Math.Max(1, (int)Math.Round(limg.GetWidth() * k)), Math.Max(1, (int)Math.Round(limg.GetHeight() * k)),
                            k < 1 ? Image.Interpolation.Lanczos : Image.Interpolation.Nearest);     // finer laptop art shrinks smoothly
                    float sc = S.Scale / b.Draw;            // sprite-grid units to frame pixels
                    int lw = limg.GetWidth(), lh = limg.GetHeight();
                    int x = d == 'r' ? (int)Math.Round(lx * sc) : img.GetWidth() - (int)Math.Round(lx * sc) - lw;
                    int y = (int)Math.Round((lbottom + 1) * sc) - lh;
                    img.BlendRect(limg, new Rect2I(0, 0, lw, lh), new Vector2I(x, y));
                    S.Images[($"_type_{i}", d)] = new Frame(ImageTexture.CreateFromImage(img), b.Draw);
                }
        }
        catch (Exception e) { Log.Error("typing frames: " + e.Message); return false; }
        S.Anims["typing"] = (0.01f, new[] { "_type_0", "_type_1" });
        typingKey = key;
        return true;
    }

    void StartTyping()
    {
        if (!BuildTyping()) { Anim.Play("idle"); Go("idle", 2); return; }
        Anim.Play("typing", restart: true);
        Anim.I = 0;                             // resting pose; each keystroke is a quick tap
        Go("typing", Rng.U(40, 120));
        typeSeen = app.Watcher.KeyEvents;
        tapUntil = 0;
        if (Rng.Chance(0.3)) Say(Rng.Pick(TypeLines["start"]), 2.2);
    }

    void DoTyping(double dt)
    {
        var w = app.Watcher;
        double now = Clock.Now;
        if (w.KeyEvents != typeSeen)            // a keystroke: one quick tap, in time with you
        {
            typeSeen = w.KeyEvents;
            if (Anim.I == 0 && now >= tapUntil + 0.05) { Anim.I = 1; Anim.T = 0; tapUntil = now + 0.1; }
        }
        if (Anim.I == 1 && now >= tapUntil) { Anim.I = 0; Anim.T = 0; }
        if (now - w.LastKey > 1.6 || T > Dur)
        {
            Anim.Play(Rng.Chance(0.5) ? "happy" : "idle");
            Go("idle", Rng.U(1.5, 3));
            if (Rng.Chance(0.35)) Say(Rng.Pick(TypeLines["done"]), 2.5);
        }
        else if (Rng.F() < dt / 90 && Settings.Bool("chatty")) Say(Rng.Pick(TypeLines["during"]), 2.5);
    }

    /// <summary>A click nearby: look over at it.</summary>
    public void GlanceAt(float px)
    {
        if (State is "idle" or "look" or "hold" or "eat") Facing = px > X + W / 2f ? 'r' : 'l';
    }

    public bool Likes(string item) => !(Needs.Dislikes.TryGetValue(Id, out var d) && d.Contains(item));
    public bool IsFavourite(string item) => app.ItemMeta[item]?["favourite_of"] is JsonArray a && a.Any(x => x.GetValue<string>() == Id);

    public bool Wants(string item)
    {
        if (!Likes(item)) return false;
        if (IsFavourite(item)) return true;
        var fixes = app.ItemMeta[item]?["fixes"] as JsonObject;
        if (!Settings.Bool("needs")) return true;
        var st = St;
        return fixes != null && ((fixes.ContainsKey("hunger") && st.Hunger > 0.22) || (fixes.ContainsKey("thirst") && st.Thirst > 0.22));
    }

    public Snack WantedSnack()
    {
        Snack best = null;
        float bd = 1e9f;
        foreach (var sn in app.Snacks)
        {
            if (sn.Gone || !sn.Landed() || sn.Area != Area || (sn.Claimed != null && sn.Claimed != this)) continue;
            if (!Wants(sn.Item)) continue;
            float d = Math.Abs(sn.Cx - (X + W / 2f));
            if (d < bd) { best = sn; bd = d; }
        }
        return best;
    }

    public void GoEat(Snack snack, bool shout = false)
    {
        snack.Claimed = this;
        snack.ClaimedAt = Clock.Now;
        Eating = snack;
        int side = X + W / 2f < snack.Cx ? -1 : 1;
        float x = snack.Cx - W / 2f + side * W * 0.32f;
        if (shout) Say(Needs.Line("food"), 1.8);
        bool fav = IsFavourite(snack.Item);
        if (IsBird) FlyTo(x, GroundY(), StartEat, fast: fav);
        else WalkTo(x, run: fav || St.Hunger > 0.6, then: StartEat);
    }

    void StartEat()
    {
        var sn = Eating;
        if (sn == null || sn.Gone || (sn.Claimed != null && sn.Claimed != this)) { Anim.Play("idle"); Go("idle", 1); return; }
        sn.ClaimedAt = Clock.Now;
        Facing = sn.Cx > X + W / 2f ? 'r' : 'l';
        if (!Likes(sn.Item))
        {
            sn.Claimed = null;
            Say(Needs.Line("refuse"), 2.2, reply: true);
            Anim.Play(IsBird ? "stand" : "idle");
            Go("look", 2);
            return;
        }
        Say(Needs.Line(IsFavourite(sn.Item) ? "fav" : "nom"), 2.0, reply: true);
        Anim.Play(IsBird ? "peck" : "hold");
        Go("eat", 1.1);
    }

    void DoEat(double dt)
    {
        var sn = Eating;
        if (sn == null || sn.Gone) { Think(); return; }
        sn.ClaimedAt = Clock.Now;
        if (T > Dur)
        {
            if (sn.Bite()) FinishEat(sn);
            else
            {
                if (Rng.Chance(0.4)) Say(Needs.Line("nom"), 1.2);
                Go("eat", 1.1);
            }
        }
    }

    void FinishEat(Snack sn)
    {
        Eating = null;
        var fixes = app.ItemMeta[sn.Item]?["fixes"] as JsonObject;
        bool fav = IsFavourite(sn.Item);
        double k = fav ? 1.5 : 1.0;
        double F(string n) => fixes?[n] is JsonValue v && v.TryGetValue(out double d) ? d : 0;
        if (!Temp)
        {
            var st = St;
            st.Hunger = Math.Max(0, st.Hunger - F("hunger") * k);
            st.Thirst = Math.Max(0, st.Thirst - F("thirst") * k);
            st.Fond = Math.Min(1, st.Fond + F("fond") + (fav ? 0.08 : 0.04));
        }
        Anim.Play("happy");
        Go("happy", 1.6);
        Say(Needs.Line("full"), 2.2, reply: true);
    }

    string NeedLine()
    {
        var st = St;
        if (st.Hunger > 0.85) return Needs.Line("starving");
        if (st.Hunger > 0.6) return Needs.Line("hungry");
        if (st.Thirst > 0.6) return Needs.Line("thirsty");
        return Needs.Line("tired");
    }

    public string WeatherLine()
    {
        var wx = app.Weather.Now();
        if (wx == null) return "";
        string key = wx.Key();
        var l = new List<string>();
        if (Forecast.Species.TryGetValue(Id, out var sp) && sp.TryGetValue(key, out var a)) { l.AddRange(a); l.AddRange(a); }
        if (Forecast.Lines.TryGetValue(key, out var b)) l.AddRange(b);
        return l.Count > 0 ? Rng.Pick(l) : "";
    }

    public void GoDig()
    {
        var can = app.Can;
        if (CanStyle == "none")                  // picture pets don't fit in the trash
        {
            Say("I don't fit in there!", 2, reply: true);
            Anim.Play("idle"); Go("idle", 2);
            return;
        }
        if (can.Free() && can.Area != Area)
        {
            if (app.MultiMonitor()) Travel(can.Area, GoDig);
            else { Say("the trash can is on another screen"); Land(); }
            return;
        }
        if (!can.Free())
        {
            Say(can.Visible ? "someone's already in the trash" : "no trash can :(");
            Anim.Play("idle"); Go("idle", 2);
            return;
        }
        if (CanStyle == "perch") FlyTo(can.SpotFor(this), can.PerchY(Sc), Perch);
        else WalkTo(can.SpotFor(this), then: () => EnterCan("dig"), clamp: false);
    }

    public void Nap()
    {
        Anim.Play("sleep");
        Go("sleep", Rng.U(15, 35));
        nextZzz = 0;
    }

    public void Hide()
    {
        if (SpookStyle == "fly_away") { FlyAway(); return; }
        if (CanStyle == "dig" && CanHere() && Rng.Chance(0.6))
        {
            WalkTo(app.Can.SpotFor(this), run: true, then: () => EnterCan("hide"), clamp: false);
            return;
        }
        if (SpookStyle == "play_dead") { PlayDead(); return; }
        var sides = FreeSides();
        if (sides.Count == 0) { WalkTo(X + Rng.Sign() * 400, run: true); return; }
        float cx = Center().X;
        edge = sides.OrderBy(s => s == 'l' ? cx - Area.L : Area.R - cx).First();
        float tx = edge == 'l' ? Area.L - W : Area.R;
        WalkTo(tx, run: true, then: Offscreen, clamp: false);
    }

    public void FlyAway()
    {
        var sides = FreeSides();
        if (sides.Count == 0) sides = new List<char> { 'l', 'r' };
        float cx = Center().X;
        edge = sides.OrderBy(s => s == 'l' ? cx - Area.L : Area.R - cx).First();
        float tx = edge == 'l' ? Area.L - W - 20 : Area.R + 20;
        float ty = Area.T + Area.H * Rng.U(0.05, 0.35);
        FlyTo(tx, ty, Offscreen, fast: true);
        app.Sfx.Play("whoosh", X + W / 2f);
    }

    public void PlayDeadNow() => PlayDead();
    public void Vanish() => Offscreen();

    /// <summary>Specials: the little laptop out, typing (taps come from Tap), in the "special" state.</summary>
    public bool StartLaptop(double seconds)
    {
        if (!BuildTyping()) return false;
        Anim.Play("typing", restart: true);
        Anim.I = 0;
        Go("special", seconds);
        return true;
    }
    public void Tap() { if (Anim.Name == "typing") { Anim.I = 1; Anim.T = 0; tapBack = Clock.Now + 0.1; } }

    void PlayDead()
    {
        Anim.Play("dead");
        Go("dead", Rng.U(6, 12));
        Say(Line("dead", "*plays dead*"), 2.5);
    }

    public void EnterCan(string mode)
    {
        var can = app.Can;
        if (!can.Free()) { Anim.Play("idle"); Go("idle", 1); return; }
        Hidden = true;
        Win.Hide();
        Bubble.Hush();
        can.Occupy(this, mode);
        if (mode == "dig") app.Trash.Refresh();
        Go("in_can", mode == "dig" ? Rng.U(4.5, 8) : Rng.U(5, 11));
    }

    public void Emerge(string line = null)
    {
        var can = app.Can;
        string mode = can.Mode;
        can.Vacate();
        can.Rattle(0.4);
        Hidden = false;
        Area = can.Area;
        int side = Rng.Sign();
        float reach = can.Win.W / 2f + W * 0.2f;       // step out beside the container, whatever its size
        float x = can.SpotFor(this) + side * reach;
        if (x < Area.L || x > Area.R - W) { side = -side; x = can.SpotFor(this) + side * reach; }
        X = x; Y = GroundY();
        Facing = side > 0 ? 'r' : 'l';
        Win.Unhide();
        var hook = OnEmerge;
        OnEmerge = null;
        if (hook != null) { hook(); return; }
        if (line != null)
        {
            Anim.Play("alert"); Go("idle", 1.5);
            Say(line, 2.5);
        }
        else if (mode == "dig")
        {
            Anim.Play("hold");
            Go("hold", Rng.U(3.5, 5));
            if (!Temp) St.Hunger = Math.Max(0, St.Hunger - 0.06);     // nibbled some scraps
            if (!Temp && Rng.Chance(0.12))
            {
                var item = app.EarnSnack(reason: "found");
                if (item != null)
                {
                    Say(Needs.Line("found").Replace("{item}", app.ItemLabel(item).ToLowerInvariant()), 4);
                    return;
                }
            }
            Say(LootLine(), 5);
        }
        else { Anim.Play("idle"); Go("idle", 1.5); }
    }

    void Perch()
    {
        var can = app.Can;
        if (!can.Free())           // someone beat us to the lid: flutter down beside the can instead
        {
            int side = Rng.Sign();
            float x = can.SpotFor(this) + side * (can.Win.W / 2f + Rng.U(0.1, 0.8) * W);
            FlyTo(Math.Clamp(x, Area.L, Area.R - W), GroundY());
            return;
        }
        can.Percher = this;
        Facing = Rng.Chance(0.5) ? 'r' : 'l';
        Anim.Play("peck");
        Go("perch", Rng.U(4, 7));
        app.Trash.Refresh();
    }

    public void LeavePerch(string line = null)
    {
        var can = app.Can;
        if (can.Percher == this) can.Percher = null;
        Area = can.Area;
        FlyTo(Rng.U(Area.L, Area.R - W), GroundY(), fast: line != null);
        if (line != null) Say(line, 2);
    }

    public void Evict()
    {
        if (State == "in_can") Emerge(Line("evicted", "HEY"));
        else if (State is "perch" or "perch_loot") LeavePerch(Line("evicted", "HEY"));
    }

    string LootLine()
    {
        string name = OperatingSystem.IsWindows() && Settings.Bool("real_trash") ? app.Trash.Pick() : null;
        if (name != null)
        {
            string shortName = name.Length <= 30 ? name : name[..27] + "...";
            return Line("loot_real", "\"{f}\"").Replace("{f}", shortName);
        }
        return Line("loot_junk", "found some trash");
    }

    void Offscreen()
    {
        Hidden = true;
        Win.Hide();
        if (Temp) { Expired = true; Go("offscreen", 999); return; }    // a visiting flock crow has gone home
        Go("offscreen", !IsBird ? Rng.U(2, 5) : Rng.U(5, 12));
    }

    void ComeBack()
    {
        if (IsBird)
        {
            Hidden = false;
            Win.Unhide();
            FlyTo(Rng.U(Area.L + 50, Area.R - W - 50), GroundY());
            Say(Line("back"), 2);
            return;
        }
        Hidden = false;
        float tucked = (float)S.MNum("peek_cols", 20) * Px;    // columns kept off-screen; the head shows
        if (edge == 'l') { Facing = 'r'; X = Area.L - tucked; }
        else { Facing = 'l'; X = Area.R - (W - tucked); }
        Y = GroundY();
        Win.Unhide();
        Anim.Play("idle");
        Go("peek", Rng.U(2.5, 5));
    }

    // ---- stacking: a pest dropped onto another sits on its head for a while, riding along, then hops down
    float FeetRow() => H - Px;                                          // from the sprite's top to where its feet are
    float StackTop(Critter o) => o.Y + o.Yoff + (o.Anim.Image(o.Facing) is { } f ? (f.MidTop() + o.Sc) * o.Size : (float)o.S.MNum("top_row", 4) * o.Px);

    int StackHeight() { int n = 1; for (var b = Base; b != null && n < 10; b = b.Base) n++; return n; }

    bool CanStackOn(Critter o) =>
        o != this && o.Area == Area && !o.Hidden && !o.Dragging && o.Departing == null && !o.Exiting && o.Base != this
        && o.State is not ("fly" or "in_can" or "offscreen" or "fall" or "dangle" or "intro" or "perch" or "perch_loot" or "dead")
        && o.StackHeight() < 4;

    /// <summary>The pest whose head the feet pass through between feet0 and feet1 (screen y) at centre x.</summary>
    Critter StackTarget(float cx, float feet0, float feet1)
    {
        Critter best = null; float bestTop = float.MaxValue;
        foreach (var o in app.Critters.Values)
        {
            if (!CanStackOn(o)) continue;
            float top = StackTop(o);
            if (Math.Abs(cx - (o.X + o.W / 2f)) > o.W * 0.32f) continue;
            if (feet1 < top || feet0 > top + 6 * Sc) continue;
            if (top < bestTop) { best = o; bestTop = top; }        // the highest head first (a stack's top)
        }
        return best;
    }

    void StackOn(Critter o)
    {
        Base = o;
        stackDx = Math.Clamp(X + W / 2f - (o.X + o.W / 2f), -o.W * 0.12f, o.W * 0.12f);
        Y = StackTop(o) - FeetRow();
        Anim.Play(Rng.Chance(0.5) ? "happy" : "idle");
        Go("stacked", Rng.U(18, 40));
        Main.Event($"stacked {Id} on {o.Id}");
        if (Rng.Chance(0.7)) Say(Line("stacked", Rng.Pick(new[] { "nice view up here", "*sits on {base}*", "i live here now", "comfy" })).Replace("{base}", o.Name.Split(' ')[^1].ToLowerInvariant()), 2.2);
        if (Rng.Chance(0.5)) app.After(2.6, () => { if (Base == o && !o.Hidden) o.Say(o.Line("stacked_on", Rng.Pick(new[] { "...hey", "is something on my head", "rude.", "ok but only for a minute" })), 2); });
    }

    void DoStacked(double dt)
    {
        var o = Base;
        if (o == null || !CanStackOnStill(o)) { HopDown(false); return; }
        X = o.X + o.W / 2f + stackDx - W / 2f;
        Y = StackTop(o) - FeetRow();
        Facing = o.Facing;
        if (Anim.Name == "happy" && T > 1.5) Anim.Play("idle");
        if (T > Dur) HopDown(true);
    }

    bool CanStackOnStill(Critter o) =>
        o.Area == Area && !o.Hidden && !o.Dragging && o.Departing == null && !o.Exiting && o.State is not ("fly" or "in_can" or "offscreen" or "dangle" or "perch" or "perch_loot");

    /// <summary>Off the head and back to the ground: a little hop sideways, or just a fall if the pest below left.</summary>
    void HopDown(bool hop)
    {
        Base = null;
        noStackUntil = Clock.Now + 1.5;
        Vx = hop ? (Rng.Chance(0.5) ? 1 : -1) * 180 * Sc / 3f : 0;
        Vy = hop ? -420 * Sc / 3f : 0;
        Anim.Play("dangle");
        Go("fall");
    }

    public void Land()
    {
        Anim.Play("idle");
        Go("idle", Rng.U(1.5, 3));
    }

    // ---- leaving for good: sent home, or the app is quitting
    public void Depart(Action onGone, bool fast = false)
    {
        if (Departing != null) return;
        Recall();
        Departing = onGone ?? (() => { });
        prey = null;
        Bubble.OnDismiss = null;
        var a = Area;
        float cx = Center().X;
        char side = cx - a.L < a.R - cx ? 'l' : 'r';
        float limit = fast ? 3.5f : 6f;           // seconds, so a wide screen isn't a marathon
        if (IsBird)
        {
            float tx = side == 'l' ? a.L - W - 30 : a.R + 30;
            float ty = a.T + a.H * Rng.U(0.05, 0.3);
            FlyTo(tx, ty, Gone, fast: true);
            flight.T = Math.Min(flight.T, limit);
        }
        else
        {
            float tx = side == 'l' ? a.L - W - 2 : a.R + 2;
            float dist = Math.Abs(tx - X);
            float walk = S.Speed("walk") * Sc / 3f;
            Exiting = true;             // hide on crossing the edge (no floating on a neighbour monitor)
            WalkTo(tx, run: dist / limit > walk * 1.8f, then: Gone, clamp: false);
            Speed = Math.Max(Speed, dist / limit);
        }
    }

    void Gone()
    {
        Exiting = false;
        Hidden = true;
        Win.Hide();
        Bubble.Hush();
        Go("offscreen", 999);
        Departing?.Invoke();
    }

    /// <summary>Changed your mind before it got off screen: it turns around and stays.</summary>
    public void CancelDepart()
    {
        if (Departing == null) return;
        Departing = null;
        Recall();
        Land();
        Say(Rng.Pick(new[] { "...actually, I'll stay.", "oh! ok!", "*turns around*" }), 2, reply: true);
    }

    // ---- dumpster fire: run to the far side of the screen and cower until it's out
    public void FleeFire()
    {
        var can = app.Can;
        if (Departing != null || Dragging || (Hidden && State != "in_can") || can.Area != Area) return;
        if (State == "in_can") Emerge();
        if (State is "perch" or "perch_loot" && can.Percher == this) can.Percher = null;
        prey = null;
        Bubble.OnDismiss = null;
        var a = Area;
        bool right = can.Cx < a.Cx;
        float margin = Rng.U(0, W * 3.0);
        float tx = right ? a.R - W - margin : a.L + margin;
        Say(HasLines("fire") ? Line("fire") : Rng.Pick(FireLines), 2, reply: true);
        if (IsBird) FlyTo(tx, GroundY(), Cower, fast: true);
        else
        {
            if (State is "fall" or "dangle" or "dead" or "sleep") Y = GroundY();
            WalkTo(tx, run: true, then: Cower);
        }
    }

    void Cower()
    {
        Facing = app.Can.Cx > X + W / 2f ? 'r' : 'l';     // keep an eye on it
        Anim.Play("alert");
        Go("cower", 999);
    }

    void DoCower(double dt)
    {
        if (!app.Can.Burning) { Say(Rng.Pick(PhewLines), 2); Land(); return; }
        if (Rng.F() < dt * 0.12) Say(HasLines("fire") ? Line("fire") : Rng.Pick(FireLines), 1.5);
    }

    public void Spook(bool forced = false)
    {
        if (Departing != null || State == "cower") return;
        if (State is "sleep" or "dead" or "fly" or "perch" or "perch_loot" or "announce" or "in_can" or "offscreen") return;
        if (Dragging || Hidden) return;
        SpookCooldown = Clock.Now + 20;
        Anim.Play("alert");
        Say(Line("spook", "!"), 1.2);
        Go("alert", 0.45);
    }

    // ---- per-frame update
    static readonly HashSet<string> Grounded = new() { "idle", "walk", "look", "hold", "happy", "sleep", "alert", "stalk", "dead", "peek", "cower", "eat", "typing" };

    public void Update(double dt)
    {
        T += dt;
        // safety net: nothing should stand or walk on thin air
        if (Grounded.Contains(State) && !Dragging && !Hidden && Y < GroundY() - 2 * Sc)
        {
            if (IsBird) FlyTo(X, GroundY());
            else { Vx = Vy = 0; Go("fall"); }
        }
        if (Temp && LeaveAt != null && Clock.Now > LeaveAt && State is "idle" or "walk" or "look" or "hold" or "sleep" or "happy")
        {
            LeaveAt = null;
            if (Rng.Chance(0.35)) Say(Rng.Pick(new[] { "caw.", "*flaps off*", "CAW" }), 1.2);
            FlyAway();
        }
        switch (State)
        {
            case "idle": case "look": if (T > Dur) Think(); break;
            case "hold": DoHold(); break;
            case "alert": if (T > Dur) { if (SpookStyle == "play_dead") PlayDead(); else Hide(); } break;
            case "walk": DoWalk(dt); break;
            case "fly": DoFly(); break;
            case "perch": DoPerch(dt); break;
            case "perch_loot": DoPerchLoot(); break;
            case "win_perch": DoWinPerch(dt); break;
            case "sleep": DoSleep(); break;
            case "dead": if (T > Dur) { Say(Line("revive", "...is it gone?"), 2); Anim.Play("stand"); Go("look", 2.5); } break;
            case "happy": Yoff = -MathF.Abs(MathF.Sin((float)T * 9)) * 4 * Sc; if (T > Dur) Land(); break;
            case "in_can": DoInCan(dt); break;
            case "offscreen": if (T > Dur) ComeBack(); break;
            case "peek":
                if (T > Dur) WalkTo(edge == 'l' ? Area.L + Rng.U(100, 400) : Area.R - W - Rng.U(100, 400));
                break;
            case "announce":
                if (Anim.Name == "alert" && T > 0.7) Anim.Play("stand");
                if (T > Dur) { Bubble.OnDismiss = null; Land(); }
                break;
            case "fall": DoFall(dt); break;
            case "stacked": DoStacked(dt); break;
            case "stalk": DoStalk(dt); break;
            case "cower": DoCower(dt); break;
            case "eat": DoEat(dt); break;
            case "typing": DoTyping(dt); break;
            case "special":
                SpecialTick?.Invoke(dt);
                if (Anim.Name == "typing" && Anim.I == 1 && Clock.Now > tapBack) { Anim.I = 0; Anim.T = 0; }
                if (T > Dur)
                {
                    var end = SpecialEnd;
                    SpecialTick = null; SpecialEnd = null; Yoff = 0;
                    if (end != null) end();
                    if (State == "special") { Anim.Play("idle"); Go("idle", 1.5); }
                }
                break;
            case "intro": case "dangle": break;
            default: if (T > Dur) Land(); break;
        }
        if (Hidden) return;
        Anim.Step(dt);
        Win.Show(Anim.Image(Facing));
        Win.Move(X, Y + Yoff);
    }

    public (float cx, float top, Area area) BubbleAnchor()
    {
        var can = app.Can;
        if (State == "in_can") return (can.Cx, can.Y + 4 * can.S.Scale, can.Area);
        float top = (float)S.MNum("top_row", 4) * Px;
        var rider = app.Critters.Values.FirstOrDefault(o => o.Base == this && o.State == "stacked");
        if (rider != null) { var (_, rt, _) = rider.BubbleAnchor(); return (X + W / 2f, Math.Min(rt, Y + Yoff + top), Area); }   // speak over the whole stack
        return (X + W / 2f, Y + Yoff + top, Area);
    }

    void DoHold()
    {
        if (T > Dur)
        {
            if (Rng.Chance(0.5)) WalkTo(X + (Facing == 'r' ? 1 : -1) * Rng.U(150, 400));
            else Think();
        }
    }

    void DoWalk(double dt)
    {
        if (Exiting)
        {
            float cx = X + W / 2f;
            if (cx < Area.L || cx > Area.R) { Win.Hide(); X = target; }    // don't show up floating on the neighbouring monitor
        }
        else if (EdgeClip)
        {
            float cx = X + W / 2f;
            if (cx < Area.L || cx > Area.R) Win.Hide(); else Win.Unhide();   // comes out of (and goes into) the screen's edge
        }
        float dx = target - X;
        if (dx != 0) Facing = dx > 0 ? 'r' : 'l';
        float step = Speed * (float)dt;
        if (Math.Abs(dx) <= step)
        {
            X = target;
            var t = then;
            then = null;
            if (t != null) t(); else Land();
        }
        else X += MathF.CopySign(step, dx);
    }

    void DoFly()
    {
        var f = flight;
        float p = Math.Min(1f, (float)T / f.T);
        float e = p * p * (3 - 2 * p);              // ease in/out
        X = f.x0 + (f.x1 - f.x0) * e;
        Y = f.y0 + (f.y1 - f.y0) * e - MathF.Sin(MathF.PI * p) * f.arc;
        if (p >= 1)
        {
            var t = then;
            then = null;
            RefreshArea();
            if (t != null) t(); else Land();
        }
    }

    void DoPerch(double dt)
    {
        var can = app.Can;
        X = can.SpotFor(this); Y = can.PerchY(Sc);      // ride along if the can moves
        if (Settings.Bool("chatty") && Rng.F() < dt * 0.3) Say(Line("dig"), 1.5);
        if (Rng.F() < dt * 0.8) can.Rattle(0.25);
        if (T > Dur)
        {
            Anim.Play("hold");
            Go("perch_loot", Rng.U(3.5, 5));
            Say(LootLine(), 5);
        }
    }

    void DoPerchLoot()
    {
        var can = app.Can;
        X = can.SpotFor(this); Y = can.PerchY(Sc);
        if (T > Dur) LeavePerch();
    }

    void DoSleep()
    {
        if (T > nextZzz) { Say("z z Z", 2.2); nextZzz = T + 4.5; }
        if (T > Dur) { Say("*big yawn*", 2); Anim.Play("stand"); Go("look", 2.5); }
    }

    void DoInCan(double dt)
    {
        var can = app.Can;
        if (!can.Visible) { Emerge(); return; }
        if (can.Mode == "dig" && Settings.Bool("chatty") && Rng.F() < dt * 0.35) Say(Line("dig", "*rummage*"), 1.6);
        if (T > Dur) Emerge();
    }

    void DoFall(double dt)
    {
        float d = (float)dt;
        Vy += 2600 * Sc / 3f * d;
        float feet0 = Y + FeetRow();
        X += Vx * d;
        Y += Vy * d;
        if (Vy > 0 && Clock.Now > noStackUntil && StackTarget(X + W / 2f, feet0, Y + FeetRow()) is { } under)
        {
            Vx = Vy = 0;
            app.Sfx.Play("plop", X + W / 2f);
            StackOn(under);
            return;
        }
        Vx *= 1 - 1.5f * d;
        if (Y < Area.T) { Y = Area.T; Vy = Math.Abs(Vy) * 0.3f; }
        RefreshArea();
        X = Math.Clamp(X, Area.L, Math.Max(Area.L, Area.R - W));
        if (Y >= GroundY())
        {
            Y = GroundY();
            bool hard = Vy > 1500 * Sc / 3f;
            app.Sfx.Play(hard ? "thud" : "plop", X + W / 2f);
            Vx = Vy = 0;
            var can = app.Can;
            if (CanStyle == "dig" && CanHere() && Math.Abs(Center().X - can.Cx) < can.Win.W * 0.3f)
            {
                X = can.SpotFor(this);
                EnterCan("hide");
                return;
            }
            if (hard && SpookStyle == "play_dead")
            {
                Anim.Play("dead"); Go("dead", Rng.U(5, 9));
                Say(Line("land", "*faints*"), 2);
                return;
            }
            Anim.Play("alert");
            Go("idle", 1.2);
            if (hard) Say(Line("land", "oof"), 1.5);
        }
    }

    // ---- mouse
    public void WatchPointer(float px, float py, float speed)
    {
        if (Departing != null || Settings.Bool("calm")) return;
        if (Hidden || Dragging || State is not ("idle" or "walk" or "look" or "hold")) return;
        if (Clock.Now < SpookCooldown) return;
        var c = Center();
        if (MathF.Sqrt((px - c.X) * (px - c.X) + (py - c.Y) * (py - c.Y)) < W * 0.9f && speed > 1800 * App.Dpi) Spook();
    }

    void OnPress(Vector2 p)
    {
        if (Departing != null) return;
        press = p;
        motion.Clear();
        motion.Add((Clock.Now, p.X, p.Y));
    }

    void OnMotion(Vector2 p)
    {
        if (press is not { } sp) return;
        if (!Dragging && Math.Abs(p.X - sp.X) + Math.Abs(p.Y - sp.Y) > 6)
        {
            if (State is "perch" or "perch_loot" && app.Can.Percher == this) app.Can.Percher = null;
            if (State == "in_can") return;
            Base = null;
            Dragging = true;
            Main.Event("picked up " + Id);
            app.Sfx.Play("squeak", p.X);
            Anim.Play("dangle");
            Go("dangle");
            Bubble.Hush();
            if (Rng.Chance(0.4)) Say(Line("grabbed", "hey!!"), 1.5);
        }
        if (Dragging)
        {
            X = p.X - W * grab[0];
            Y = p.Y - H * grab[1];
            double now = Clock.Now;
            motion.Add((now, p.X, p.Y));
            motion.RemoveAll(m => now - m.t >= 0.12);
        }
    }

    void OnRelease(Vector2 p)
    {
        bool wasDrag = Dragging;
        Dragging = false;
        press = null;
        if (!wasDrag) { Petted(); return; }
        RefreshArea();
        if (IsBird)                                    // birds just glide back down (or onto a head they were dropped over)
        {
            if (StackTarget(X + W / 2f, Y + H, float.MaxValue) is { } o)
                FlyTo(o.X + o.W / 2f - W / 2f, StackTop(o) - FeetRow(), then: () => { if (CanStackOn(o)) StackOn(o); else Land(); });
            else FlyTo(Math.Clamp(X, Area.L, Area.R - W), GroundY());
            return;
        }
        if (motion.Count >= 2)
        {
            var (t0, x0, y0) = motion[0];
            var (t1, x1, y1) = motion[^1];
            float dt = (float)Math.Max(t1 - t0, 1e-3);
            Vx = Math.Clamp((x1 - x0) / dt, -2500, 2500);
            Vy = Math.Clamp((y1 - y0) / dt, -1500, 1500);
        }
        else Vx = Vy = 0;
        Go("fall");
    }

    public void Petted()
    {
        if (Departing != null) return;
        if (Hidden || State is "fly" or "perch" or "perch_loot") return;
        if (State == "announce") { Bubble.Dismiss(); return; }
        if (OnPet != null && State == "special") { OnPet(); app.Sfx.Play("pet", X + W / 2f); return; }
        if (State == "sleep") { Say(Line("wake", "mrrf"), 2, reply: true); Anim.Play("stand"); Go("look", 2); return; }
        if (State == "dead") { Say(Line("still_dead", "(still dead)"), 1.8, reply: true); Dur = Math.Max(Dur, T + 3); return; }
        if (!Temp) St.Fond = Math.Min(1, St.Fond + 0.03);
        Main.Event("petted " + Id);
        if (!Temp) { app.Stats.Count("pets"); app.Stats.Count("pet_" + Id); }
        app.Sfx.Play("pet", X + W / 2f);
        app.Music.Pet();
        Anim.Play("happy");
        Go("happy", 1.3);
        Say(Line("pet", "♥"), 1.5, reply: true);
    }

    public void ComeHere()
    {
        if (Hidden) return;
        var p = app.Cursor;
        if (IsBird) FlyTo(p.X - W / 2f, GroundY());
        else WalkTo(p.X - W / 2f, run: true);
    }

    /// <summary>Pull the critter out of wherever it is so it can take an order.</summary>
    public void Recall()
    {
        SpecialTick = null; SpecialEnd = null; OnEmerge = null; Yoff = 0;
        if (State == "special") { Anim.Play("idle"); Go("idle", 1); }
        if (State == "stacked") HopDown(true);
        if (Exiting)
        {
            Exiting = false;
            X = Math.Clamp(X, Area.L, Area.R - W);
            Win.Unhide();
        }
        if (State == "in_can") Emerge();
        else if (State is "perch" or "perch_loot" && app.Can.Percher == this) app.Can.Percher = null;
        if (Hidden)
        {
            Hidden = false;
            X = Math.Clamp(X, Area.L, Area.R - W);
            Y = GroundY();
            Win.Unhide();
        }
        if (State is "fly" or "dangle" or "fall" or "perch" or "perch_loot" or "win_perch") Y = GroundY();
        if (!IsBird && !Hidden && !Dragging && State is "idle" && Y < GroundY() - 2 * Sc) Y = GroundY();   // off a wall or out of a web
    }

    public void Rescale()
    {
        int old = Sc;
        if (State == "typing") { Anim.Play("idle"); Go("idle", 1); }
        typingKey = null;
        S.Anims.Remove("typing");
        S.Load(app.Scale, Settings.Str("style", "painted"));
        Win.Resize(W, H);
        Win.Img = null;
        if (State is "fly" or "perch" or "perch_loot" or "special" or "win_perch") { Recall(); Land(); }
        Y = GroundY();
        Speed *= Sc / (float)old;
    }

    public void Destroy()
    {
        var can = app.Can;
        if (can.Occupant == this) can.Vacate();
        if (can.Percher == this) can.Percher = null;
        DropThread();
        Win.Destroy();
        Bubble.Destroy();
    }
}
