using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

/// <summary>Little sounds for the pests, synthesized on the spot (no sample files): a two-note chirp when you pet
/// one, a squeak when you pick one up, a thud or a plop when it lands, a rattle from the can, crunching snacks,
/// caws, a whoosh when a bird takes off, a pop when a speech bubble appears, chimes for reminders. Notes are in
/// the music's key while it plays. Sounds come from where they happen (left or right).</summary>
public sealed class Sfx
{
    const int SR = 44100;
    readonly App app;
    AudioStreamPlayer player;
    AudioStreamGeneratorPlayback pb;
    sealed class Playing { public float[] L, R; public int Pos; }
    readonly List<Playing> playing = new();
    readonly Dictionary<string, double> lastPlayed = new();
    Vector2[] buf = new Vector2[4096];
    readonly Random rnd = new();

    static readonly Dictionary<string, (string group, double gap)> Kinds = new()
    {
        ["pet"] = ("pests", 0.12), ["squeak"] = ("pests", 0.2), ["thud"] = ("pests", 0.15), ["plop"] = ("pests", 0.1),
        ["rattle"] = ("pests", 0.6), ["crunch"] = ("pests", 0.25), ["caw"] = ("pests", 0.15), ["whoosh"] = ("pests", 0.3),
        ["fire"] = ("pests", 2), ["pop"] = ("bubbles", 0.15), ["chime"] = ("alerts", 1), ["earn"] = ("alerts", 0.4),
    };

    public Sfx(App app) { this.app = app; }

    static bool On(string group) => Settings.Bool("sfx") && Settings.Bool("sfx_" + group);

    /// <summary>Play a sound coming from screen x (null: the middle).</summary>
    public void Play(string kind, float? x = null)
    {
        if (!Kinds.TryGetValue(kind, out var k) || !On(k.group) || app.Snoozed() || app.Quitting) return;
        double now = Clock.Now;
        if (lastPlayed.TryGetValue(kind, out var t) && now - t < k.gap) return;
        lastPlayed[kind] = now;
        if (playing.Count >= 12) return;
        float[] mono;
        try { mono = Make(kind); }
        catch (Exception e) { Log.Error("sfx: " + e.Message); return; }
        var a = app.Primary;
        float pan = x is float px ? Math.Clamp((px - a.L) / Math.Max(1, a.W), 0, 1) : 0.5f;
        float gl = MathF.Cos(pan * MathF.PI / 2) * 1.2f, gr = MathF.Sin(pan * MathF.PI / 2) * 1.2f;
        var p = new Playing { L = new float[mono.Length], R = new float[mono.Length] };
        for (int i = 0; i < mono.Length; i++) { p.L[i] = mono[i] * gl; p.R[i] = mono[i] * gr; }
        Ensure();
        playing.Add(p);
    }

    void Ensure()
    {
        if (player != null) return;
        var gen = new AudioStreamGenerator { MixRate = SR, BufferLength = 0.15f };
        player = new AudioStreamPlayer { Stream = gen, Name = "Sfx" };
        app.Root.AddChild(player);
        player.Play();
        pb = (AudioStreamGeneratorPlayback)player.GetStreamPlayback();
    }

    public void Tick()
    {
        if (player == null) return;
        player.VolumeDb = Mathf.LinearToDb(Mathf.Pow(Math.Max(0.001f, Settings.F("sfx_volume", 0.5f)), 1.5f));
        int n = pb.GetFramesAvailable();
        if (n <= 0) return;
        if (buf.Length != n) buf = new Vector2[n];
        Array.Clear(buf);
        for (int j = playing.Count - 1; j >= 0; j--)
        {
            var p = playing[j];
            int k = Math.Min(n, p.L.Length - p.Pos);
            for (int i = 0; i < k; i++) buf[i] += new Vector2(p.L[p.Pos + i], p.R[p.Pos + i]);
            p.Pos += k;
            if (p.Pos >= p.L.Length) playing.RemoveAt(j);
        }
        for (int i = 0; i < n; i++) buf[i] = new Vector2(MathF.Tanh(buf[i].X), MathF.Tanh(buf[i].Y));    // never clip
        pb.PushBuffer(buf);
    }

    // ---------------------------------------------------------------- the sounds
    float Note(int degree, int octave)
    {
        var (root, scale) = app.Music.KeyNow();
        int oct = (int)Math.Floor(degree / 7.0), d = ((degree % 7) + 7) % 7;
        int midi = 12 * (octave + 1) + root + scale[d] + 12 * oct;
        return 440f * MathF.Pow(2, (midi - 69) / 12f);
    }

    float[] Make(string kind)
    {
        switch (kind)
        {
            case "pet":
            {
                int d = rnd.Next(0, 5);
                var o = new float[(int)(SR * 0.42)];
                Tone(o, 0, Note(d, 5), Note(d, 5), 0.2f, Wave.Tri, 0.004f, 0.16f, 0.32f);
                Tone(o, 0.09f, Note(d + 2, 5), Note(d + 2, 5), 0.3f, Wave.Tri, 0.004f, 0.22f, 0.3f);
                return o;
            }
            case "squeak":
            {
                var o = new float[(int)(SR * 0.16)];
                Tone(o, 0, 900, 1550, 0.08f, Wave.Sine, 0.005f, 0.07f, 0.22f);
                Tone(o, 0.075f, 1550, 1250, 0.07f, Wave.Sine, 0.003f, 0.06f, 0.2f);
                return o;
            }
            case "thud":
            {
                var o = new float[(int)(SR * 0.25)];
                Tone(o, 0, 150, 45, 0.22f, Wave.Sine, 0.002f, 0.12f, 0.75f);
                NoiseBurst(o, 0, 0.05f, 300, 0, 0.35f);
                return o;
            }
            case "plop":
            {
                var o = new float[(int)(SR * 0.12)];
                Tone(o, 0, 560, 260, 0.09f, Wave.Sine, 0.002f, 0.06f, 0.3f);
                return o;
            }
            case "rattle":
            {
                var o = new float[(int)(SR * 0.3)];
                for (int i = 0; i < 4; i++) Metal(o, 0.055f * i + (float)rnd.NextDouble() * 0.01f, 0.05f, 0.22f - i * 0.03f);
                return o;
            }
            case "crunch":
            {
                var o = new float[(int)(SR * 0.2)];
                Crackle(o, 0, 0.06f, 0.35f, 2500);
                Crackle(o, 0.08f, 0.05f, 0.25f, 2500);
                return o;
            }
            case "caw":
            {
                var o = new float[(int)(SR * 0.24)];
                Caw(o, 0, 0.2f, 0.22f);
                return o;
            }
            case "whoosh":
            {
                var o = new float[(int)(SR * 0.42)];
                Sweep(o, 0.4f, 350, 2600, 0.2f);
                return o;
            }
            case "fire":
            {
                var o = new float[(int)(SR * 1.2)];
                Crackle(o, 0, 1.15f, 0.22f, 1400);
                NoiseBurst(o, 0, 1.1f, 600, 0, 0.08f);
                return o;
            }
            case "pop":
            {
                var o = new float[(int)(SR * 0.05)];
                Tone(o, 0, 1300, 850, 0.035f, Wave.Sine, 0.001f, 0.02f, 0.12f);
                return o;
            }
            case "chime":
            {
                var o = new float[(int)(SR * 1.6)];
                Bell(o, 0, Note(0, 5), 1.3f, 0.22f);
                Bell(o, 0.16f, Note(4, 5), 1.3f, 0.2f);
                return o;
            }
            case "earn":
            {
                var o = new float[(int)(SR * 0.3)];
                Tone(o, 0, Note(4, 5), Note(4, 5), 0.08f, Wave.Square, 0.002f, 0.06f, 0.09f);
                Tone(o, 0.075f, Note(7, 5), Note(7, 5), 0.18f, Wave.Square, 0.002f, 0.14f, 0.09f);
                return o;
            }
        }
        return Array.Empty<float>();
    }

    enum Wave { Sine, Tri, Square, Saw }

    /// <summary>A note gliding from f0 to f1 (exponentially), with a quick attack and an exponential decay.</summary>
    static void Tone(float[] o, float at, float f0, float f1, float dur, Wave w, float atk, float dec, float vol)
    {
        int s0 = (int)(at * SR), n = (int)(dur * SR);
        double ph = 0;
        for (int i = 0; i < n && s0 + i < o.Length; i++)
        {
            float t = i / (float)SR, p = i / (float)n;
            float f = f0 * MathF.Pow(f1 / f0, p);
            ph += f / SR;
            float x = w switch
            {
                Wave.Sine => MathF.Sin((float)(ph * Math.Tau)),
                Wave.Tri => 1 - 4 * MathF.Abs((float)(ph - Math.Floor(ph)) - 0.5f),
                Wave.Square => (ph - Math.Floor(ph)) < 0.5 ? 0.6f : -0.6f,
                _ => 2 * (float)(ph - Math.Floor(ph)) - 1,
            };
            float env = Math.Min(1, t / atk) * MathF.Exp(-t / dec) * Math.Min(1, (n - i) / (SR * 0.004f));
            o[s0 + i] += x * env * vol;
        }
    }

    float N() => (float)(rnd.NextDouble() * 2 - 1);

    /// <summary>Filtered noise: low-passed at lp (0 = none), high-passed at hp (0 = none).</summary>
    void NoiseBurst(float[] o, float at, float dur, float lp, float hp, float vol)
    {
        int s0 = (int)(at * SR), n = (int)(dur * SR);
        float a = lp > 0 ? 1 - MathF.Exp(-MathF.Tau * lp / SR) : 1, b = hp > 0 ? 1 - MathF.Exp(-MathF.Tau * hp / SR) : 0;
        float y = 0, h = 0;
        for (int i = 0; i < n && s0 + i < o.Length; i++)
        {
            y += a * (N() - y);
            h += b * (y - h);
            float env = MathF.Exp(-i / (float)n * 4) * Math.Min(1, i / (SR * 0.002f));
            o[s0 + i] += (y - h) * env * vol;
        }
    }

    /// <summary>Tin can: noise through two ringing band-passes.</summary>
    void Metal(float[] o, float at, float dur, float vol)
    {
        int s0 = (int)(at * SR), n = (int)(dur * SR);
        float[] fs = { 2700 + N() * 200, 4100 + N() * 300 };
        foreach (var f in fs)
        {
            float g = MathF.Tan(MathF.PI * f / SR), q = 18, k = 1 / q, a1 = 1 / (1 + g * (g + k)), a2 = g * a1;
            float ic1 = 0, ic2 = 0;
            for (int i = 0; i < n * 2 && s0 + i < o.Length; i++)
            {
                float x = i < n / 4 ? N() * (1 - i / (n / 4f)) : 0;
                float v1 = a1 * ic1 + a2 * (x - ic2), v2 = ic2 + g * v1;
                ic1 = 2 * v1 - ic1; ic2 = 2 * v2 - ic2;
                o[s0 + i] += v1 * vol * 1.5f * MathF.Exp(-i / (float)n * 2.5f);
            }
        }
    }

    /// <summary>Crackles: sparse clicks, high-passed (crunching, fire).</summary>
    void Crackle(float[] o, float at, float dur, float vol, float density)
    {
        int s0 = (int)(at * SR), n = (int)(dur * SR);
        float h = 0, y = 0, b = 1 - MathF.Exp(-MathF.Tau * 900 / SR);
        float pClick = density / SR;
        float ring = 0;
        for (int i = 0; i < n && s0 + i < o.Length; i++)
        {
            if (rnd.NextDouble() < pClick) ring = N() > 0 ? 1 : -1;
            ring *= 0.93f;
            y = ring * (0.6f + 0.4f * N());
            h += b * (y - h);
            float env = MathF.Sin(MathF.PI * i / n);
            o[s0 + i] += (y - h) * env * vol;
        }
    }

    /// <summary>A crow: a buzzy saw falling in pitch with a fast wobble, through a band-pass.</summary>
    void Caw(float[] o, float at, float dur, float vol)
    {
        int s0 = (int)(at * SR), n = (int)(dur * SR);
        double ph = 0;
        float f0 = 700 + N() * 60, g = MathF.Tan(MathF.PI * 1300 / SR), k = 1 / 2.5f, a1 = 1 / (1 + g * (g + k)), a2 = g * a1, ic1 = 0, ic2 = 0;
        for (int i = 0; i < n && s0 + i < o.Length; i++)
        {
            float p = i / (float)n, f = f0 * (1 - 0.3f * p) * (1 + 0.04f * MathF.Sin(i * MathF.Tau * 32 / SR));
            ph += f / SR;
            float x = 2 * (float)(ph - Math.Floor(ph)) - 1;
            float v1 = a1 * ic1 + a2 * (x - ic2), v2 = ic2 + g * v1;
            ic1 = 2 * v1 - ic1; ic2 = 2 * v2 - ic2;
            float env = Math.Min(1, i / (SR * 0.015f)) * MathF.Pow(1 - p, 0.7f);
            o[s0 + i] += v1 * env * vol * 2;
        }
    }

    /// <summary>Wind past the ears: noise through a band-pass sweeping up, swelling and fading.</summary>
    void Sweep(float[] o, float dur, float f0, float f1, float vol)
    {
        int n = Math.Min(o.Length, (int)(dur * SR));
        float ic1 = 0, ic2 = 0;
        for (int i = 0; i < n; i++)
        {
            float p = i / (float)n, f = f0 * MathF.Pow(f1 / f0, p);
            float g = MathF.Tan(MathF.PI * f / SR), k = 1 / 1.5f, a1 = 1 / (1 + g * (g + k)), a2 = g * a1;
            float v1 = a1 * ic1 + a2 * (N() - ic2), v2 = ic2 + g * v1;
            ic1 = 2 * v1 - ic1; ic2 = 2 * v2 - ic2;
            o[i] += v1 * MathF.Sin(MathF.PI * p) * vol * 2;
        }
    }

    /// <summary>A small bell: a few inharmonic partials, the high ones dying first.</summary>
    static void Bell(float[] o, float at, float f, float dur, float vol)
    {
        int s0 = (int)(at * SR), n = (int)(dur * SR);
        (float ratio, float amp, float dec)[] parts = { (1, 1, 0.9f), (2.76f, 0.45f, 0.35f), (5.4f, 0.22f, 0.15f), (8.93f, 0.1f, 0.08f) };
        for (int i = 0; i < n && s0 + i < o.Length; i++)
        {
            float t = i / (float)SR, x = 0;
            foreach (var (ratio, amp, dec) in parts) x += amp * MathF.Sin(MathF.Tau * f * ratio * t) * MathF.Exp(-t / dec);
            o[s0 + i] += x * vol * Math.Min(1, t / 0.002f);
        }
    }
}
