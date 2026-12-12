using System;
using System.Collections.Generic;
using System.Text.Json.Nodes;

namespace DesktopPests;

/// <summary>Needs (hunger, thirst, energy, fondness), personalities and snack rules.</summary>
public static class Needs
{
    public static readonly (string id, string label, string blurb)[] Personalities = {
        ("easygoing", "Easygoing", "content with whatever comes along"),
        ("greedy", "Greedy", "gets hungry sooner and runs for snacks"),
        ("sleepy", "Sleepy", "tires quickly and naps a lot"),
        ("chatty", "Chatty", "has a lot to say"),
        ("quiet", "Quiet", "keeps to themself"),
        ("adventurous", "Adventurous", "wanders, explores, sleeps less"),
    };
    public static bool IsPersonality(string p) => Array.Exists(Personalities, x => x.id == p);

    public static readonly Dictionary<string, Dictionary<string, double>> PersMult = new()
    {
        ["greedy"] = new() { ["hunger"] = 1.4 },
        ["sleepy"] = new() { ["energy"] = 1.5, ["sleep"] = 1.6 },
        ["chatty"] = new() { ["talk"] = 1.8 },
        ["quiet"] = new() { ["talk"] = 0.4 },
        ["adventurous"] = new() { ["wander"] = 1.5, ["travel"] = 1.6, ["sleep"] = 0.7 },
    };
    public static readonly Dictionary<string, string> DefaultPersonality = new()
    {
        ["jimothy"] = "greedy", ["raccoon"] = "adventurous", ["possum"] = "sleepy", ["rat"] = "chatty",
        ["cat"] = "quiet", ["crow"] = "chatty", ["magpie"] = "adventurous", ["seagull"] = "greedy",
        ["bear"] = "sleepy", ["spider"] = "quiet", ["frog"] = "chatty",
    };
    public static readonly Dictionary<string, HashSet<string>> Dislikes = new() { ["cat"] = new() { "apple", "berries", "bread", "juice" } };
    public static readonly Dictionary<string, int> StarterSnacks = new()
    {
        ["pizza"] = 2, ["cookie"] = 2, ["fish"] = 1, ["peanut"] = 3, ["water"] = 2, ["apple"] = 1, ["cheese"] = 1,
        ["fries"] = 1, ["bread"] = 2, ["berries"] = 1, ["juice"] = 1, ["bananabread"] = 2,
    };

    /// <summary>Snacks added in updates: an existing stash gets these once (so a new snack doesn't start at 0).</summary>
    public static readonly Dictionary<string, int> NewSnacks = new() { ["bananabread"] = 2 };
    public const int SnackCap = 20;
    // how fast needs build up, per second (hunger and thirst go up; energy goes down while awake)
    public const double HungerRate = 1 / 14400.0, ThirstRate = 1 / 10800.0, TireRate = 1 / 10800.0, RestRate = 1 / 1500.0;

    public static readonly Dictionary<string, string[]> Lines = new()
    {
        ["hungry"] = new[] { "I'm peckish...", "*stomach rumbles*", "is it snack time? it feels like snack time.", "the trash is looking tasty", "I could eat. I can always eat." },
        ["starving"] = new[] { "I'm STARVING.", "food. please. anything.", "*stares at you meaningfully*", "feed meeee" },
        ["thirsty"] = new[] { "so thirsty...", "is there a puddle anywhere?", "*licks lips*" },
        ["tired"] = new[] { "*yawns*", "so sleepy...", "nap. need nap." },
        ["food"] = new[] { "FOOD!", "snack!!", "ooh, is that for me?", "mine!", "*sniff sniff* ...!" },
        ["nom"] = new[] { "nom nom", "*munch munch*", "nom", "*crunch*", "*slurp*" },
        ["fav"] = new[] { "MY FAVOURITE!", "you remembered!!", "best. day. ever.", "*happy wiggle*" },
        ["full"] = new[] { "*satisfied burp*", "that hit the spot", "thank you!", "*content sigh*" },
        ["refuse"] = new[] { "*sniffs* ...no.", "absolutely not.", "I don't eat that.", "*turns up nose*" },
        ["found"] = new[] { "found a {item} in the trash! stashing it in the Den.", "ooh, a {item}! saving it for later." },
    };
    public static string Line(string key) => Rng.Pick(Lines[key]);
}

/// <summary>A pest's saved state (needs, nickname, personality), a live view onto settings["pest_state"][id].</summary>
public sealed class PestState
{
    public readonly JsonObject O;
    public PestState(JsonObject o) { O = o; }
    double G(string k) => O[k] is JsonValue v && v.TryGetValue(out double d) ? d : 0;
    public double Hunger { get => G("hunger"); set => O["hunger"] = value; }
    public double Thirst { get => G("thirst"); set => O["thirst"] = value; }
    public double Energy { get => G("energy"); set => O["energy"] = value; }
    public double Fond { get => G("fond"); set => O["fond"] = value; }
    public string Nick { get => O["nick"] is JsonValue v && v.TryGetValue(out string s) ? s : ""; set => O["nick"] = value; }
    public string Pers { get => O["pers"] is JsonValue v && v.TryGetValue(out string s) ? s : "easygoing"; set => O["pers"] = value; }
}

/// <summary>A snack dropped on the desktop: falls to the taskbar, waits to be eaten (three bites), then is gone.</summary>
public sealed class Snack
{
    readonly App app;
    public readonly string Item;
    Sprites s;
    public readonly SpriteWin Win;
    public Area Area;
    public float X, Y, Vy;
    public int W, H, Bites;
    public Critter Claimed;
    public double ClaimedAt;
    readonly double born;
    public bool Gone;

    public Snack(App app, string item, float xr, float yr)
    {
        this.app = app;
        Item = item;
        s = app.ItemSprites;
        W = s.W; H = s.H;
        Win = new SpriteWin(W, H, 1) { Interactive = false };
        Area = app.AreaAt(xr, yr);
        X = Math.Clamp(xr - W / 2f, Area.L, Area.R - W);
        Y = Math.Min(yr - H / 2f, Ground());
        born = Clock.Now;
        Win.Show(s.Get($"{item}_0", 'r'));
        Win.Move(X, Y);
    }

    public float Ground() => Area.B - H + s.Scale;
    public bool Landed() => Y >= Ground() - 0.5f;
    public float Cx => X + W / 2f;

    public void Update(double dt)
    {
        if (Gone) return;
        if (!Landed())
        {
            Vy += 2600 * (float)dt;
            Y = Math.Min(Y + Vy * (float)dt, Ground());
        }
        if (Claimed != null)
        {
            var c = Claimed;
            if (c.Departing != null || c.Hidden || !app.Critters.ContainsValue(c) ||
                (c.State != "walk" && c.State != "fly" && c.State != "eat" && Clock.Now - ClaimedAt > 2))
                Claimed = null;
        }
        if (Clock.Now - born > 30 * 60 && Claimed == null) { Remove(); return; }     // nobody wanted it
        Win.Move(X, Y);
    }

    public bool Bite()
    {
        Bites++;
        app.Sfx.Play("crunch", Cx);
        if (Bites >= 3) { Remove(); return true; }
        Win.Show(s.Get($"{Item}_{Bites}", 'r'));
        return false;
    }

    public void Remove()
    {
        Gone = true;
        Win.Destroy();
        app.Snacks.Remove(this);
    }

    public void Rescale()
    {
        s = app.ItemSprites;
        W = s.W; H = s.H;
        Win.Resize(W, H);
        Win.Img = null;
        Win.Show(s.Get($"{Item}_{Math.Min(Bites, 2)}", 'r'));
        Y = Ground();
    }
}
