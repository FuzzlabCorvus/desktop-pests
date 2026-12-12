using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace DesktopPests;

/// <summary>Each pest's special move, from its menu: the crows' Commit Murder and the possum playing dead, and one
/// for everybody else. All of them use the pests' own animations.</summary>
public static class Specials
{
    /// <summary>The special move's menu label for this pest, or null if it has none.</summary>
    public static string Label(Critter c) => c.Id switch
    {
        "jimothy" => "Work from home",
        "raccoon" => "Trash heist",
        "possum" => "Play dead",
        "rat" => "Call the mischief",
        "cat" => "Zoomies",
        "crow" => null,                   // Commit Murder has its own menu entry (and Disperse)
        "magpie" => "Fetch something shiny",
        "seagull" => "Chip raid",
        "bear" => "Bear hug",
        "spider" => "Drop in",
        "dog" => "Drop the beat",
        _ => null,
    };

    public static void Do(App app, Critter c)
    {
        app.Stats.Count("specials");
        app.Order(c, () =>
        {
            switch (c.Id)
            {
                case "jimothy": WorkFromHome(app, c); break;
                case "raccoon": TrashHeist(app, c); break;
                case "possum": c.PlayDeadNow(); break;
                case "rat": Mischief(app, c); break;
                case "cat": Zoomies(app, c); break;
                case "magpie": Shiny(app, c); break;
                case "seagull": ChipRaid(app, c); break;
                case "bear": BearHug(app, c); break;
                case "spider": Climbing.DropIn(app, c); break;
                case "dog": DropTheBeat(app, c); break;
            }
            Main.Event($"special {c.Id}");
        });
    }

    // ---- DJ Scruffy (the stray dog): sets up a tiny turntable, starts a fresh piece of music, and everyone on its screen dances
    static void DropTheBeat(App app, Critter c)
    {
        double len = Rng.U(16, 22);
        bool music = app.Music.Playing && !app.Music.Muted;
        c.Anim.Play("dj");
        c.Go("special", len);
        Groove.Sync(app, c);
        c.Say(music ? c.Line("drop", "let's DROP the BEAT") : "*beatboxes* (the music's off)", 2.6, reply: true);
        if (music && !app.Music.Borrow("Glitch Hop", len + 1)) app.Music.NewPiece();     // the older engine has no Glitch Hop
        float fx = c.X + c.W / 2f;
        foreach (var o in app.Critters.Values.ToList())
        {
            if (o == c || o.Area != c.Area || o.Hidden || o.Dragging || o.Departing != null) continue;
            if (o.State is not ("idle" or "walk" or "look" or "hold" or "happy" or "sleep")) continue;
            float side = o.X + o.W / 2f < fx ? -1 : 1;
            float spot = fx + side * Rng.U(c.W * 0.7f, c.W * 2.2f) - o.W / 2f;
            double rest = len - 3;
            o.WalkTo(spot, run: true, then: () => { o.Facing = o.X + o.W / 2f < fx ? 'r' : 'l'; o.Anim.Play("happy"); o.Go("happy", Math.Max(2, rest)); });
        }
        double nextLine = Clock.Now + Rng.U(5, 8);
        c.SpecialTick = dt =>
        {
            Groove.Sync(app, c);
            if (Clock.Now > nextLine) { c.Say(c.Line(Rng.Chance(0.5) ? "drop" : "groove", "*wikka wikka*"), 2); nextLine = Clock.Now + Rng.U(6, 9); }
        };
        c.SpecialEnd = () => { app.Music.Unborrow(); c.Say(Rng.Pick(new[] { "thank you, goodnight!", "*bows*", "same time tomorrow?" }), 2.4); c.Anim.Play("happy"); c.Go("happy", 1.2); };
    }

    // ---- Jimothy: opens the little laptop and does some very important work for a while
    static readonly string[] Corporate = {
        "per my last email", "circling back on this", "let's take this offline", "quick sync?", "reply all. obviously.",
        "*moves meeting to 4:59*", "new deck who dis", "can everyone see my screen", "this could've been an email",
        "*sets status to busy*", "ok but what's the trash KPI", "pinging the team", "I'm on mute? I'm on mute.",
    };

    static void WorkFromHome(App app, Critter c)
    {
        if (!c.StartLaptop(Rng.U(25, 45)))
        {
            c.Say("my laptop's at the office", 2, reply: true);
            return;
        }
        c.Say(Rng.Pick(Corporate), 3, reply: true);
        double nextTap = 0, nextLine = Clock.Now + Rng.U(6, 10);
        c.SpecialTick = dt =>
        {
            double now = Clock.Now;
            if (now > nextTap) { c.Tap(); nextTap = now + Rng.U(0.08, Rng.Chance(0.15) ? 1.2 : 0.35); }  // typing in bursts
            if (now > nextLine) { c.Say(Rng.Pick(Corporate), 2.6); nextLine = now + Rng.U(7, 13); }
        };
        c.SpecialEnd = () => c.Say(Rng.Pick(new[] { "ok logging off", "that's a wrap", "*closes laptop dramatically*" }), 2.2);
    }

    // ---- Regular Raccoon: dives into the trash and flings loot out of it for everyone
    static void TrashHeist(App app, Critter c)
    {
        var can = app.Can;
        if (!can.Free() || can.Area != c.Area)
        {
            c.Say(can.Free() ? "the trash is on another screen" : "the trash is busy. rude.", 2, reply: true);
            return;
        }
        c.Say("heist time", 1.6, reply: true);
        c.WalkTo(can.SpotFor(c), run: true, clamp: false, then: () =>
        {
            c.EnterCan("dig");
            c.Dur = 2.6;
            c.OnEmerge = () =>
            {
                var items = app.ItemMeta.Select(kv => kv.Key).Where(k => app.ItemSprites.Get($"{k}_0", 'r') != null).ToList();
                int n = items.Count == 0 ? 0 : Rng.R.Next(2, 5);
                for (int i = 0; i < n; i++)
                {
                    string item = Rng.Pick(items);
                    float dx = Rng.U(-1, 1) * 220 * c.Sc / 3f;
                    app.After(0.12 * i, () => app.DropSnack(item, can.Cx + dx, can.Y - 40 * c.Sc / 3f, gift: true));
                }
                can.Rattle(0.8);
                c.Anim.Play("happy"); c.Go("happy", 1.6);
                c.Say(n > 0 ? Rng.Pick(new[] { "LOOT FOR EVERYONE", "free snacks, courtesy of the bin", "the trash provides" }) : "...it was all receipts", 3);
            };
        });
    }

    // ---- Rat: a mischief of rats (that's the word) scurries across the screen
    static void Mischief(App app, Critter rat)
    {
        rat.Anim.Play("alert"); rat.Go("idle", 1.5);
        rat.Say("*squeak* (calling the mischief)", 2.2, reply: true);
        app.Sfx.Play("rattle", rat.Center().X);
        var a = rat.Area;
        int n = Math.Clamp((int)(a.W / 260), 6, 14);
        bool fromLeft = Rng.Chance(0.5);
        double t = 0.6;
        for (int i = 0; i < n; i++)
        {
            t += Rng.U(0.05, 0.4);
            app.After(t, () =>
            {
                if (!app.Critters.ContainsValue(rat) || app.Snoozed()) return;
                var r = new Critter(app, rat.Id, rat.S, temp: true) { Area = a, EdgeClip = true };
                r.X = fromLeft ? a.L - r.W - Rng.U(0, 60) : a.R + Rng.U(0, 60);
                r.Win.Hide();                    // starts off the edge of this monitor, not on the one next to it
                r.Y = r.GroundY();
                float stop = Rng.U(a.L + 80, a.R - r.W - 80);
                // most dash straight across; a few stop for a sniff on the way
                void Across() { r.WalkTo(fromLeft ? a.R + 20 : a.L - r.W - 20, run: true, clamp: false, then: r.Vanish); r.Speed *= Rng.U(0.9f, 1.5f); }
                if (Rng.Chance(0.3)) { r.WalkTo(stop, run: true, then: () => { r.Anim.Play("stand"); r.Go("special", Rng.U(0.6, 1.6)); r.SpecialEnd = Across; }); r.Speed *= Rng.U(0.9f, 1.4f); }
                else Across();
                if (Rng.Chance(0.25)) r.Say(Rng.Pick(new[] { "squeak", "*skitter*", "!!", "cheese??" }), 1.2);
                app.Flock.Add(r);
            });
        }
    }

    // ---- Stray Cat: tears back and forth across the screen for no reason at all
    static void Zoomies(App app, Critter c)
    {
        int legs = Rng.R.Next(3, 7);
        var a = c.Area;
        c.Say("!!!", 1.2, reply: true);
        void Leg(int left)
        {
            if (left == 0)
            {
                c.Anim.Play("stand"); c.Go("idle", Rng.U(2, 3));
                c.Say(Rng.Pick(new[] { "...", "*acts like nothing happened*", "*licks paw*" }), 2.2);
                return;
            }
            float x = c.X + c.W / 2f < a.Cx ? Rng.U(a.R - c.W - 300, a.R - c.W) : Rng.U(a.L, a.L + 300);
            c.WalkTo(x, run: true, then: () => Leg(left - 1));
            c.Speed *= 1.9f;
        }
        Leg(legs);
    }

    // ---- Magpie: goes after your pointer (shiny), flies off with the idea, and comes back with a present
    static void Shiny(App app, Critter c)
    {
        var p = app.Cursor;
        var a = c.Area;
        float x = Math.Clamp(p.X - c.W / 2f, a.L, a.R - c.W), y = Math.Clamp(p.Y - c.H, a.T, c.GroundY());
        c.Say("ooh. shiny.", 1.6, reply: true);
        c.FlyTo(x, y, fast: true, then: () =>
        {
            c.Anim.Play("fly"); c.Go("special", 1.4);
            c.SpecialTick = dt => c.Yoff = MathF.Sin((float)c.T * 10) * 3 * c.Sc / 3f;   // hovering
            c.SpecialEnd = () =>
            {
                c.Say("MINE", 1.2);
                c.FlyAway();
                app.After(Rng.U(9, 14), () =>
                {
                    if (!app.Critters.ContainsValue(c) || c.Hidden || c.Area != a) return;
                    var items = app.ItemMeta.Select(kv => kv.Key).ToList();
                    if (items.Count == 0) return;
                    app.DropSnack(Rng.Pick(items), c.X + c.W / 2f, c.Y - 30 * c.Sc / 3f, gift: true);
                    c.Say(Rng.Pick(new[] { "brought you something", "a gift. for you. (it's not shiny)", "trade?" }), 3);
                });
            };
        });
    }

    // ---- Brown Bear: lumbers over to the nearest pest and gives it a big hug; with nobody around, waves at you
    static void BearHug(App app, Critter bear)
    {
        var friend = app.Critters.Values
            .Where(o => o != bear && o.Area == bear.Area && !o.Hidden && !o.Dragging && o.Departing == null && o.State is not ("fly" or "in_can" or "offscreen"))
            .OrderBy(o => Math.Abs(o.X - bear.X)).FirstOrDefault();
        if (friend == null)
        {
            bear.Anim.Play(bear.S.Anims.ContainsKey("wave") ? "wave" : "happy");
            bear.Go("special", 2.6);
            bear.Say(Rng.Pick(new[] { "hi friend!!", "*big friendly wave*", "hello hello!" }), 2.4, reply: true);
            return;
        }
        bear.Say("hug time!", 1.5, reply: true);
        float side = friend.X + friend.W / 2f > bear.X + bear.W / 2f ? -1 : 1;
        float x = friend.X + friend.W / 2f + side * (bear.W * 0.45f) - bear.W / 2f;
        bear.WalkTo(x, then: () =>
        {
            if (friend.Hidden || friend.Departing != null) { bear.Say("...oh, they left", 2); return; }
            bear.Facing = friend.X > bear.X ? 'r' : 'l';
            bear.Anim.Play("hold"); bear.Go("special", 2.4);
            bear.Say(Rng.Pick(new[] { "*BEAR HUG*", "*squeeze*", "you're my best friend" }), 2.4);
            friend.Recall();
            friend.Facing = bear.X > friend.X ? 'r' : 'l';
            friend.Anim.Play("happy"); friend.Go("happy", 2.4);
            app.After(0.6, () => friend.Say(Rng.Pick(new[] { "♥", "*squished*", "can't... breathe... ♥", "aww" }), 2));
            bear.SpecialEnd = () => { bear.Anim.Play("happy"); bear.Go("happy", 1.2); };
        });
    }

    // ---- Seagull: swoops on any food in sight and makes off with it; with none, a screaming fly-by
    static void ChipRaid(App app, Critter c)
    {
        var a = c.Area;
        var food = app.Snacks.Where(s => !s.Gone && s.Area == a).OrderBy(s => Math.Abs(s.Cx - c.X)).FirstOrDefault();
        if (food != null)
        {
            var victim = food.Claimed;
            c.Say("CHIPS!!!", 1.5, reply: true);
            c.FlyTo(food.Cx - c.W / 2f, food.Y - c.H * 0.4f, fast: true, then: () =>
            {
                if (!food.Gone)
                {
                    food.Remove();
                    if (victim != null && victim != c && !victim.Hidden) victim.Say(Rng.Pick(new[] { "HEY!", "that was MINE", "...rude" }), 2);
                }
                c.Say("MINE", 1.4);
                c.FlyAway();
            });
            return;
        }
        // nobody's eating: dive-bomb along the bottom of the screen, screaming, and land at the far end
        bool right = c.X + c.W / 2f < a.Cx;
        float low = c.GroundY() - c.H * 0.9f;
        c.Say("CHIPS!!!", 1.8, reply: true);
        c.FlyTo(right ? a.L + 60 : a.R - c.W - 60, low - c.H * 2, fast: true, then: () =>
            c.FlyTo(right ? a.R - c.W - 80 : a.L + 80, low, fast: true, then: () =>
                c.FlyTo(c.X, c.GroundY(), then: () => { c.Say(Rng.Pick(new[] { "no chips.", "*disappointed squawk*", "I'll be back" }), 2); c.Land(); })));
    }
}
