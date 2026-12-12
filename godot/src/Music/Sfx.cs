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
    const float BufferSeconds = 0.5f;
    double lastTick;
    float worstFrame;
    long lastSkips;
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

    /// <summary>The computer was locked: silence now, including whatever is already queued to play.</summary>
    public void Hush()
    {
        playing.Clear(); drops.Clear();
        rain = wind = rainT = windT = 0;
        pb?.ClearBuffer();
    }

    public void Stop()
    {
        playing.Clear();
        player?.Stop();
    }

    static bool On(string group) => Settings.Bool("sfx") && Settings.Bool("sfx_" + group);

    /// <summary>Play a sound coming from screen x (null: the middle).</summary>
    public void Play(string kind, float? x = null)
    {
        if (!Kinds.TryGetValue(kind, out var k) || !On(k.group) || app.Snoozed() || app.Locked || app.Quitting || (app.Stream?.CallQuietSound ?? false)) return;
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
        var gen = new AudioStreamGenerator { MixRate = SR, BufferLength = BufferSeconds };
        player = new AudioStreamPlayer { Stream = gen, Name = "Sfx" };
        app.Root.AddChild(player);
        player.Play();
        pb = (AudioStreamGeneratorPlayback)player.GetStreamPlayback();
    }

    public void Tick()
    {
        AirTargets();
        if (player == null) { if (rainT > 0 || windT > 0) Ensure(); else return; }
        player.VolumeDb = Mathf.LinearToDb(Mathf.Pow(Math.Max(0.001f, Settings.F("sfx_volume", 0.5f)), 1.5f));
        // Keep a short lead queued, longer when frames run slow (everything out, heavy weather), so the rain and
        // wind never stutter; short when light, so a pat or a pop is heard right away.
        double now = Clock.Now, dt = lastTick > 0 ? Math.Min(1, now - lastTick) : 0.016;
        lastTick = now;
        worstFrame = Math.Max((float)dt, worstFrame - (float)dt * 0.01f);
        if (pb.GetSkips() > lastSkips) { lastSkips = pb.GetSkips(); worstFrame = Math.Min(0.2f, Math.Max(worstFrame, 0.06f) * 1.5f); }
        float lead = Math.Clamp(worstFrame * 3f, 0.06f, 0.45f);
        int queued = (int)(SR * BufferSeconds) - pb.GetFramesAvailable();
        int n = Math.Min(pb.GetFramesAvailable(), Math.Max(0, (int)(SR * lead) - queued));
        if (n <= 0) return;
        if (buf.Length != n) buf = new Vector2[n];
        Array.Clear(buf);
        RenderAir(buf, n);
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
        if (Main.Args.ContainsKey("sfx-wav")) foreach (var v in buf) recorded.Add(v);       // tests: keep what was played
    }

    readonly List<Vector2> recorded = new();

    /// <summary>Tests: write what the sound effects played to a WAV file (16-bit stereo).</summary>
    public void SaveRecording(string path)
    {
        using var f = System.IO.File.Create(path);
        using var w = new System.IO.BinaryWriter(f);
        int bytes = recorded.Count * 4;
        w.Write("RIFF"u8.ToArray()); w.Write(36 + bytes); w.Write("WAVEfmt "u8.ToArray()); w.Write(16); w.Write((short)1); w.Write((short)2);
        w.Write(SR); w.Write(SR * 4); w.Write((short)4); w.Write((short)16); w.Write("data"u8.ToArray()); w.Write(bytes);
        foreach (var v in recorded) { w.Write((short)Math.Clamp(v.X * 32767, -32768, 32767)); w.Write((short)Math.Clamp(v.Y * 32767, -32768, 32767)); }
    }

    // ---------------------------------------------------------------- rain and wind
    // A bed that plays as long as the weather does: rain as soft hiss plus drops (how heavy follows the forecast's
    // intensity and the amount setting), wind as a breathy band of noise that swells with the same gusts that push
    // the rain and snow on screen. Fades in and out over a few seconds; quiet while snoozing or hidden.
    float rainT, windT, rain, wind, gustT = 1, gust = 1, dropRate;
    double airChecked;
    // filter states (left, right)
    float rLpL, rLpR, rHpL, rHpR, wBp1L, wBp2L, wBp1R, wBp2R, pinkL, pinkR;
    double windPh;
    readonly List<(int pos, int len, float f, float ph, float amp, float pan)> drops = new();

    void AirTargets()
    {
        double now = Clock.Now;
        if (now - airChecked < 0.1) return;
        airChecked = now;
        rainT = windT = 0;
        if (!Settings.Bool("sfx") || !Settings.Bool("sfx_weather") || app.Snoozed() || app.Locked || app.Quitting || (app.Stream?.CallQuietSound ?? false)) return;
        var wx = app.Weather.Now();
        var air = app.Sky.Sky.Air();
        if (wx == null || air is not var (amount, w, g)) return;
        float vol = Settings.F("sfx_weather_volume", 0.5f) * 2;               // 50% is as designed
        float amt = MathF.Sqrt(Math.Clamp(amount, 0.25f, 2f));               // twice the drops isn't twice as loud
        if (wx.Wet)
        {
            float k = Math.Clamp(0.2f + 0.8f * wx.Intensity, 0.15f, 1.2f) * (wx.Kind == "storm" ? 1.25f : 1f);
            rainT = 0.36f * k * amt * vol;
            dropRate = (40 + 420 * k) * amt;                                  // drops a second
        }
        // wind: subtle, louder when it's actually windy or storming; snow brings a soft hush of it
        float wk = wx.Windy || wx.Kind == "storm" ? 0.35f + 0.65f * w : wx.Kind == "snow" ? 0.25f + 0.3f * w : 0.12f * w;
        windT = 0.065f * wk * vol;
        gustT = g;
    }

    void RenderAir(Vector2[] o, int n)
    {
        float dt = n / (float)SR;
        float fade = Math.Min(1, dt / 2.5f);
        rain += (rainT - rain) * fade;
        wind += (windT - wind) * fade;
        gust += (gustT - gust) * Math.Min(1, dt / 0.4f);
        if (rain < 1e-4f && wind < 1e-4f && drops.Count == 0) return;
        // the hiss: brighter and fuller as it gets heavier
        float rk = Math.Clamp(rain / 0.36f, 0, 1.5f);
        float lpA = 1 - MathF.Exp(-MathF.Tau * (800 + 2000 * rk) / SR), hpA = 1 - MathF.Exp(-MathF.Tau * 350 / SR);
        // the wind: a band that rises and opens with the gusts
        float g = Math.Max(0.2f, gust);
        float wf = 180 + 420 * (g - 0.4f), wq = 1.4f + 1.2f * Math.Clamp(windT / 0.065f, 0, 1);
        float wgv = MathF.Tan(MathF.PI * wf / SR), wkk = 1 / wq, wa1 = 1 / (1 + wgv * (wgv + wkk)), wa2 = wgv * wa1;
        float wAmp = wind * g * g;
        // new drops for this block
        int count = (int)(dropRate * dt * Math.Min(1, rk) + rnd.NextDouble());
        for (int i = 0; i < count && rain > 1e-3f && drops.Count < 300; i++)
        {
            bool big = rnd.NextDouble() < 0.12;
            drops.Add((rnd.Next(0, n), (int)(SR * (big ? 0.03 : 0.012)), (float)(big ? 600 + rnd.NextDouble() * 1000 : 1500 + rnd.NextDouble() * 2500), 0,
                rain * (big ? 0.8f : 0.35f) * (0.4f + 0.6f * (float)rnd.NextDouble()), (float)rnd.NextDouble()));
        }
        for (int i = 0; i < n; i++)
        {
            // pink-ish noise per channel (one-pole tilt), so left and right don't sound like one mono source
            pinkL = 0.97f * pinkL + 0.03f * N() * 6; pinkR = 0.97f * pinkR + 0.03f * N() * 6;
            float nl = N() * 0.3f + pinkL * 0.7f, nr = N() * 0.3f + pinkR * 0.7f;
            rLpL += lpA * (nl - rLpL); rLpR += lpA * (nr - rLpR);
            rHpL += hpA * (rLpL - rHpL); rHpR += hpA * (rLpR - rHpR);
            float l = (rLpL - rHpL) * rain, r = (rLpR - rHpR) * rain;
            // wind (the two sides breathe slightly apart)
            float v1 = wa1 * wBp1L + wa2 * (nl - wBp2L), v2 = wBp2L + wgv * v1; wBp1L = 2 * v1 - wBp1L; wBp2L = 2 * v2 - wBp2L;
            float u1 = wa1 * wBp1R + wa2 * (nr - wBp2R), u2 = wBp2R + wgv * u1; wBp1R = 2 * u1 - wBp1R; wBp2R = 2 * u2 - wBp2R;
            windPh += 0.13 / SR;
            float sway = 0.5f + 0.5f * (float)Math.Sin(windPh * Math.Tau);
            l += v1 * wAmp * (0.7f + 0.6f * sway) * 2.2f;
            r += u1 * wAmp * (1.3f - 0.6f * sway) * 2.2f;
            o[i] += new Vector2(l, r);
        }
        // the drops: tiny decaying blips, scattered left to right
        for (int j = drops.Count - 1; j >= 0; j--)
        {
            var d = drops[j];
            float gl = MathF.Cos(d.pan * MathF.PI / 2), gr = MathF.Sin(d.pan * MathF.PI / 2);
            int start = Math.Max(0, d.pos), i0 = d.pos < 0 ? -d.pos : 0;
            int k = 0;
            for (int i = start; i < n && i0 + k < d.len; i++, k++)
            {
                int age = i0 + k;
                float t = age / (float)SR;
                float x = MathF.Sin(MathF.Tau * d.f * t * (1 - 0.3f * age / d.len)) * MathF.Exp(-age / (d.len * 0.25f)) * d.amp;
                o[i] += new Vector2(x * gl, x * gr);
            }
            int left = d.len - (i0 + k);
            if (left <= 0) drops.RemoveAt(j);
            else drops[j] = (d.pos - n, d.len, d.f, d.ph, d.amp, d.pan);
        }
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
