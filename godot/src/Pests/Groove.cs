using System;

namespace DesktopPests;

/// <summary>Pests that move to the music (the DJ frog): a bob on every beat of whatever is playing.</summary>
public static class Groove
{
    public static bool Can(Critter c) => c.S.MBool("grooves", false);

    /// <summary>Two bobs per pass through the groove frames, one on each beat. Beatboxing at 96 when the music's off.</summary>
    public static void Sync(App app, Critter c)
    {
        if (!c.S.Anims.TryGetValue(c.Anim.Name, out var a) || a.frames.Length == 0) return;
        float bpm = app.Music.Bpm > 0 ? app.Music.Bpm : 96;
        double fps = bpm / 60.0 * (a.frames.Length / 2.0);
        c.Anim.Rate = fps / Math.Max(0.001, a.fps);
    }

    public static void Start(App app, Critter c)
    {
        bool music = app.Music.Bpm > 0;
        c.Anim.Play("groove");
        Sync(app, c);
        c.Go("look", music ? Rng.U(8, 18) : Rng.U(4, 7));
        if (Rng.Chance(0.35)) c.Say(c.Line(music ? "groove" : "quiet", "*nods*"), 2.2);
    }
}
