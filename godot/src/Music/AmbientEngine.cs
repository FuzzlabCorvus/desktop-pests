using System;
using System.Collections.Generic;

namespace DesktopPests;

/// <summary>The Ambient Machine's sound engine (from Ambient Machine Studio's makeEngine), ported line for line:
/// an arp, sparkle bells and a pad over four drifting drones, through a tempo-locked echo and an 8-line FDN
/// reverb, then a soft limiter. "Room readings" (temperature, humidity, air, light, light colour, motion) steer
/// the key, mode, filter, tempo and density; Desktop Pests feeds them from the weather, the time of day and how
/// busy you are. Same seed and readings give the same piece as the JS original.</summary>
public sealed class AmbientEngine
{
    public const int SR = 44100, BLOCK = 128;
    const int NUM_VOICES = 16, NUM_DRONES = 4, POLY = NUM_VOICES - NUM_DRONES, NUM_PARTS = 16;
    const int ARP = 0, SPK = 1, PAD = 3, DRN = 4;
    const double TWO_PI = 6.283185307179586;
    const int IDLE = 0, ATTACK = 1, DECAY = 2, SUSTAIN = 3, RELEASE = 4;
    const int DLY_MAX_MS = 600;
    const int DLY_LEN = 2 * DLY_MAX_MS * 11025 / 1000 + 16;
    const int FDN_LINES = 8, FDN_MOD_MARGIN = 24;
    static readonly int[] FDN_BASE = { 1031, 1327, 1523, 1801, 2111, 2503, 2917, 3331 };
    static readonly double[] FDN_MOD_RATE = { 0.31, 0.23, 0.37, 0.19, 0.29, 0.43, 0.17, 0.27 };
    static readonly double[] FDN_IN_SIGN = { 1, -1, 1, 1, -1, 1, -1, -1 };
    const int PRE_RING = 4410 + 8;
    static readonly double[] DLY_LFO_HZ = { 0.13, 0.071, 0.047 };
    static readonly double[][] DRONE_RATES = {
        new[] { 0.11, 0.043, 0.021, 0.031, 0.037 }, new[] { 0.17, 0.067, 0.033, 0.047, 0.053 },
        new[] { 0.23, 0.091, 0.027, 0.059, 0.071 }, new[] { 0.07, 0.031, 0.019, 0.023, 0.000 } };
    static readonly double[] DRONE_MORPH = { 1.0, 0.7, 0.0, 0.0 };
    static readonly double[] DRONE_PAN = { 1.0, 1.0, 1.0, 0.0 };
    static readonly int[] SIM_SPEEDS = { 1, 4, 16, 64 };
    static readonly int[] ARP_DIVS = { 6, 4, 3, 2 };
    static readonly (int w, double a, double d, double s, double r)[] PRESETS0 = {
        (0, 0.005, 0.15, 0.70, 0.25), (1, 0.005, 0.10, 0.60, 0.20), (2, 0.003, 0.20, 0.80, 0.15), (3, 0.250, 0.30, 0.80, 0.80),
        (0, 0.001, 0.25, 0.00, 0.20), (2, 0.010, 0.05, 0.90, 0.08), (0, 0.300, 0.30, 0.80, 0.60), (3, 0.001, 0.80, 0.00, 0.60) };
    public static readonly (string name, int arp, int spk, int pad, double saw, string blurb)[] PALETTES = {
        ("Glass", 7, 4, 3, 0.15, "E-piano arp, plucked sparkle, sine pad, almost-sine drone"),
        ("Warm", 4, 7, 6, 0.45, "Plucked arp, bell sparkle, strings pad, half-saw drone"),
        ("Chip", 1, 4, 5, 0.80, "Square arp, plucked sparkle, organ pad, buzzy drone"),
        ("Choir", 3, 7, 6, 0.30, "Slow sine swells, bells, strings pad"),
        ("Organ", 5, 7, 5, 0.55, "Organ arp and pad, bells"),
        ("Analog", 0, 4, 6, 0.60, "Saw-lead arp through the filter, plucks, strings pad") };
    static readonly int[][] MODES = {
        new[] { 0, 1, 3, 5, 7, 8, 10 }, new[] { 0, 2, 3, 5, 7, 8, 10 }, new[] { 0, 2, 3, 5, 7, 9, 10 },
        new[] { 0, 2, 4, 5, 7, 9, 10 }, new[] { 0, 2, 4, 5, 7, 9, 11 }, new[] { 0, 2, 4, 6, 7, 9, 11 } };
    public static readonly string[] MODE_NAMES = { "Phrygian", "Aeolian", "Dorian", "Mixolydian", "Ionian", "Lydian" };
    public static readonly string[] NOTE_NAMES = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };

    // ------------------------------------------------------------------ parameters (defaults from the registry)
    public readonly Dictionary<string, double> P = Defaults();
    static readonly HashSet<string> ExpMaps = new() { "filter" };

    static Dictionary<string, double> Defaults()
    {
        var p = new Dictionary<string, double>
        {
            ["vol"] = 0.8, ["masterGain"] = 0.6, ["fixedGain"] = 1.2, ["autoLevel"] = 0, ["agcTarget"] = 0.15, ["agcMax"] = 8, ["limT"] = 0.70, ["limK"] = 0.22,
            ["voice.arp"] = 7, ["voice.spk"] = 4, ["voice.pad"] = 3,
            ["drn.on"] = 1, ["drn.lvl"] = 1, ["sub.on"] = 1, ["sub.lvl"] = 1, ["drn.buzz"] = 0.15, ["drn.depth"] = 1, ["drn.rate"] = 1, ["drn.glide"] = 8, ["drn.fade"] = 6,
            ["drn.octave"] = 0, ["drn.l0"] = 0.55, ["drn.l1"] = 0.32, ["drn.l2"] = 0.16, ["drn.l3"] = 0.30,
            ["key"] = -1, ["mode"] = -1, ["tempoTrim"] = 1, ["densityTrim"] = 1, ["tempoEase"] = 0.01, ["chordSteps"] = 64,
            ["pad.four"] = 1.0 / 3, ["padBase"] = 48, ["pad.velLo"] = 55, ["pad.velHi"] = 75, ["arpDir"] = 0, ["arpRate"] = 0, ["arpOct"] = 2, ["arpJump"] = 0.12, ["arpBase"] = 60,
            ["arp.lenLo"] = 1.2, ["arp.lenHi"] = 3.2, ["arp.velLo"] = 55, ["arp.velHi"] = 95, ["spkBase"] = 72, ["spkSpan"] = 10, ["spk.lenLo"] = 400, ["spk.lenHi"] = 1200,
            ["spk.velLo"] = 50, ["spk.velHi"] = 90,
            ["rv.on"] = 1, ["rv.lvl"] = 1, ["rv.damp"] = 4500, ["rv.hp"] = 150, ["rv.pre"] = 20, ["rv.in"] = 0.30, ["rv.mod"] = 6, ["rv.diff"] = 0.6,
            ["ec.on"] = 1, ["ec.lvl"] = 1, ["ec.steps"] = 2, ["ec.wobble"] = 0.015, ["ec.fbSwing"] = 0.10, ["ec.mixSwing"] = 0.25, ["ec.lfo"] = 1, ["ec.tone"] = 2500, ["ec.cross"] = 0.35,
            ["m.root.src"] = 1, ["m.mode.src"] = 7, ["room.tempLo"] = 16, ["room.tempHi"] = 30,
            ["room.orient.auto"] = 1, ["room.orient"] = 0, ["room.speed"] = 0, ["room.pause"] = 0, ["solo"] = 0, ["seed"] = 1,
        };
        int[] cw = { 4, 1, 1, 2, 2, 2, 0 };
        for (int i = 0; i < 7; i++) p["cw" + i] = cw[i];
        foreach (var (k, vol, panDepth, send, cut) in new[] { ("arp", 0.75, 0.30, 0.90, 1.0), ("spk", 0.60, 0.38, 0.70, 1.5), ("pad", 0.70, 0.20, 0.12, 0.7) })
        {
            p[k + ".on"] = 1; p[k + ".lvl"] = 1; p[k + ".pan"] = 0.5; p[k + ".panDepth"] = panDepth; p[k + ".panSpeed"] = 1; p[k + ".send"] = send; p[k + ".cut"] = cut;
        }
        for (int i = 0; i < 8; i++)
        {
            var q = PRESETS0[i];
            p[$"pr{i}.w"] = q.w; p[$"pr{i}.a"] = q.a; p[$"pr{i}.d"] = q.d; p[$"pr{i}.s"] = q.s; p[$"pr{i}.r"] = q.r;
        }
        void Map(string key, int src, double lo, double hi) { p[$"m.{key}.src"] = src; p[$"m.{key}.lo"] = lo; p[$"m.{key}.hi"] = hi; }
        Map("filter", 4, 250, 8000); Map("atk", 2, 0.5, 4.0); Map("rel", 2, 0.6, 3.0); Map("rt60", 2, 2.5, 8.5); Map("rvMix", 3, 0.30, 0.70);
        Map("dlFb", 4, 0.50, 0.34); Map("dlMix", 6, 0.45, 0.30); Map("tempo", 6, 51, 61); Map("arpDens", 6, 0.55, 0.95); Map("spkDens", 6, 0.025, 0.15);
        Map("droneTone", 0, 0.30, 0.80);
        foreach (var (s, d) in new[] { ("temp", 23.0), ("hum", 48.0), ("air", 0.45), ("light", 0.5), ("cool", 0.5), ("motion", 0.3) }) { p[$"room.{s}.auto"] = 1; p[$"room.{s}"] = d; }
        return p;
    }

    double V(string k) => P[k];
    bool B(string k) => P[k] != 0;
    int I(string k) => (int)P[k];

    // ------------------------------------------------------------------ helpers
    static double Clamp01(double x) => x < 0 ? 0 : (x > 1 ? 1 : x);
    static double Clampf(double x, double lo, double hi) => x < lo ? lo : (x > hi ? hi : x);
    static double MidiToFreq(double n) => 440 * Math.Pow(2, (n - 69) / 12);
    static double DecayCoef(double s) => Math.Exp(-1 / (s * SR));
    static double CutoffToCoef(double fc) => fc >= 7500 ? 1 : Math.Min(1, 1 - Math.Exp(-TWO_PI * fc / SR));
    static double Smooth1(double cur, double tgt, double k) { double d = tgt - cur; return Math.Abs(d) < 0.0005 ? tgt : cur + k * d; }

    static readonly float[] SINE = MakeSine();
    static float[] MakeSine() { var s = new float[1025]; for (int i = 0; i <= 1024; i++) s[i] = (float)Math.Sin(TWO_PI * i / 1024); return s; }
    static double SineLookup(double t) { double x = t * 1024; int i = (int)x; double f = x - i; return SINE[i] + ((double)SINE[i + 1] - SINE[i]) * f; }
    static double PolyBlep(double t, double dt)
    {
        if (t < dt) { t /= dt; return t + t - t * t - 1; }
        if (t > 1 - dt) { t = (t - 1) / dt; return t * t + t + t + 1; }
        return 0;
    }
    static double Oscillator(int w, double t, double dt)
    {
        switch (w)
        {
            case 0: return (2 * t - 1) - PolyBlep(t, dt);
            case 1:
            {
                double v = t < 0.5 ? 1 : -1; v += PolyBlep(t, dt);
                double t2 = t + 0.5; if (t2 >= 1) t2 -= 1;
                return v - PolyBlep(t2, dt);
            }
            case 2: return 1 - 4 * Math.Abs(t - 0.5);
            default: return SineLookup(t);
        }
    }

    uint rngState;
    double Rnd()
    {
        unchecked
        {
            rngState = rngState + 0x6D2B79F5;
            uint a = rngState;
            uint t = (a ^ (a >> 15)) * (1 | a);
            t = (t + (t ^ (t >> 7)) * (61 | t)) ^ t;
            return (t ^ (t >> 14)) / 4294967296.0;
        }
    }
    void Seed(double seed) { rngState = unchecked((uint)((ulong)seed * 2654435761UL)); }

    sealed class Voice
    {
        public double[] Lfo = new double[5];
        public int Stage, Note, Channel, Wave;
        public bool Drone, Held;
        public double Freq, TargetFreq, GlideCoef, Phase, Vel, Env, AtkInc, DecCoef, RelCoef, Sus, Lp1, Lp2, Lp3, Lp4;
        public long Age;
        public Voice() { Reset(); }
        public void Reset()
        {
            Stage = IDLE; Drone = false; Held = false; Note = 0; Channel = 0; Wave = 0;
            Freq = 0; TargetFreq = 0; GlideCoef = 0; Phase = 0; Vel = 0; Env = 0;
            AtkInc = 0; DecCoef = 0; RelCoef = 0; Sus = 0; Lp1 = Lp2 = Lp3 = Lp4 = 0;
            for (int k = 0; k < 5; k++) Lfo[k] = 0;
            Age = 0;
        }
    }

    sealed class Part { public double Expr = 1, Pan = 0.5, Bend = 1, AtkScale = 1, RelScale = 1, LpA = 1; }

    sealed class Line
    {
        public short[] Buf; public int Len, W, Delay; public double Lp, Gain = 0.9, ModPh, ModRate, ModOff, ModStep;
    }

    public sealed class Env { public double TempC = 23, Hum = 48, Air = 0.45, Light = 0.5, Cool = 0.5, Motion = 0.3, FiltB = 0.5, ModeB = 0.5; public int Orient; }
    sealed class Sm { public double TempC = 23, Hum = 48, Air = 0.45, Cool = 0.5, Motion = 0.3; }

    // ------------------------------------------------------------------ state
    long samples;
    Voice[] voices;
    Part[] parts;
    long ageCounter;
    public bool Muted;
    int pv = -1;
    double[] dlyLfo, panPh;
    readonly List<(int ch, int note, double at)> pend = new();
    public readonly Env E = new();
    readonly Sm sm = new();
    double simT, lastSimMs, lastMapMs, lastSimUpdate;
    public int RootPc, ModeIdx = 3;
    int pendingRoot, pendingMode = 3;
    double rootLatch, modeLatch = 3;
    public int ChordDeg;
    List<int> padNotes = new();
    List<int> arpPool = new() { 0 };
    int arpPos, arpDir = 1;
    long stepCounter;
    public double Bpm = 56;
    double stepMs = 15000 / 56.0, arpLatch;
    int arpDiv = 4;
    double nextStepAt;
    readonly Dictionary<string, double> M = new();
    double agcLvl, agcGain;
    double[] pSm, dSm;
    double rvSm, dlSm, volSm, muteSm;
    readonly double[] mixL = new double[BLOCK], mixR = new double[BLOCK], send = new double[BLOCK];
    readonly float[] blkL = new float[BLOCK], blkR = new float[BLOCK];
    int blkPos = BLOCK;
    /// <summary>When set, Desktop Pests supplies the readings instead of the simulated room.</summary>
    public Action<Env> Drive;

    public AmbientEngine(double seed = 1) { Restart(seed); }

    public void Restart(double seed)
    {
        P["seed"] = seed;
        Seed(seed);
        samples = 0;
        voices = new Voice[NUM_VOICES];
        for (int i = 0; i < NUM_VOICES; i++) voices[i] = new Voice();
        parts = new Part[NUM_PARTS];
        for (int p = 0; p < NUM_PARTS; p++) parts[p] = new Part();
        ageCounter = 0; Muted = false; pv = -1; dlyLfo = new[] { 0, 0.33, 0.67 };
        panPh = new[] { 0, 1.0, 2.0 };
        pend.Clear();
        E.TempC = 23; E.Hum = 48; E.Air = 0.45; E.Light = 0.5; E.Cool = 0.5; E.Motion = 0.3; E.Orient = 0; E.FiltB = 0.5; E.ModeB = 0.5;
        sm.TempC = 23; sm.Hum = 48; sm.Air = 0.45; sm.Cool = 0.5; sm.Motion = 0.3;
        simT = Rnd() * 600; lastSimMs = -1; lastMapMs = -1e9; lastSimUpdate = 0;
        RootPc = 0; ModeIdx = 3; pendingRoot = 0; pendingMode = 3;
        rootLatch = 0; modeLatch = 3;
        ChordDeg = 0; padNotes = new(); arpPool = new() { 0 }; arpPos = 0; arpDir = 1;
        stepCounter = 0; Bpm = 56; stepMs = 15000 / 56.0; arpLatch = 0; arpDiv = 4;
        M.Clear();
        agcLvl = 0.05; agcGain = V("fixedGain");
        pSm = new double[] { 1, 1, 1 }; dSm = new double[] { 1, 1, 1, 1 };
        rvSm = 1; dlSm = 1; volSm = V("vol"); muteSm = 1;
        blkPos = BLOCK;
        ReverbInit(); DelayInit();
        SimUpdate(0);
        E.FiltB = E.Light;
        E.ModeB = 0.5 * E.Light + 0.5 * E.Cool;
        sm.TempC = E.TempC; sm.Hum = E.Hum; sm.Air = E.Air; sm.Cool = E.Cool; sm.Motion = E.Motion;
        rootLatch = Clampf(Src(I("m.root.src")) * 12, 0, 11.99);
        modeLatch = Clampf(Src(I("m.mode.src")) * 6, 0, 5.99);
        UpdateMappings();
        RootPc = pendingRoot; ModeIdx = pendingMode;
        int oct = 12 * I("drn.octave");
        StartDrone(0, 36 + RootPc + oct);
        StartDrone(1, 55 + RootPc + oct);
        StartDrone(2, 60 + RootPc + oct);
        StartDrone(3, DroneSubNote(RootPc));
        nextStepAt = 500;
        lastSimMs = 0; lastMapMs = 0;
    }

    public void Palette(int i)
    {
        var p = PALETTES[((i % PALETTES.Length) + PALETTES.Length) % PALETTES.Length];
        P["voice.arp"] = p.arp; P["voice.spk"] = p.spk; P["voice.pad"] = p.pad; P["drn.buzz"] = p.saw;
        UpdateMappings(); RechordNow();
    }

    double NowMs() => samples / (double)SR * 1000;

    // ---------------------------------------------------------------- the room (simulated, or driven)
    void SimUpdate(double nowMs, bool force = false)
    {
        if (Drive != null) { Drive(E); return; }
        double dt = (nowMs - lastSimUpdate) * 0.001;
        lastSimUpdate = nowMs;
        if (!B("room.pause") && !force) simT += dt * SIM_SPEEDS[I("room.speed") & 3];
        double t = simT;
        double O(string name, double v) => B("room." + name + ".auto") ? v : V("room." + name);
        E.TempC = O("temp", 23 + 5.5 * Math.Sin(t / 150) + 0.5 * Math.Sin(t / 23));
        E.Hum = O("hum", 48 + 18 * Math.Sin(t / 210 + 1));
        E.Air = O("air", Clamp01(0.45 + 0.40 * Math.Sin(t / 95 + 2)));
        E.Light = O("light", Clamp01(0.50 + 0.38 * Math.Sin(t / 140 + 0.5) + 0.07 * Math.Sin(t / 11)));
        E.Cool = O("cool", Clamp01(0.50 + 0.32 * Math.Sin(t / 230 + 2.5)));
        E.Motion = O("motion", Clamp01(0.30 + 0.28 * Math.Sin(t / 37) + 0.18 * Math.Sin(t / 8.3 + 1.3)));
        int[] seq = { 0, 2, 1, 2 };
        E.Orient = B("room.orient.auto") ? seq[(int)Math.Floor(t / 45) & 3] : I("room.orient");
    }

    double Src(int i)
    {
        switch (i)
        {
            case 1: { double span = Math.Max(1, V("room.tempHi") - V("room.tempLo")); return Clamp01((sm.TempC - V("room.tempLo")) / span); }
            case 2: return Clamp01((sm.Hum - 20) / 60);
            case 3: return sm.Air;
            case 4: return E.FiltB;
            case 5: return sm.Cool;
            case 6: return sm.Motion;
            case 7: return E.ModeB;
            default: return 0;
        }
    }

    double Mv(string key)
    {
        int s = I("m." + key + ".src");
        double lo = V("m." + key + ".lo");
        if (s == 0) return lo;
        double hi = V("m." + key + ".hi"), t = Src(s);
        if (ExpMaps.Contains(key)) return lo * Math.Pow(hi / lo, t);
        return lo + (hi - lo) * t;
    }

    // ---------------------------------------------------------------- conductor
    int ScaleNote(int deg) { int oct = (int)Math.Floor(deg / 7.0), d = deg % 7; return oct * 12 + MODES[ModeIdx][d]; }
    int RegBase(double m) => (int)m + RootPc - (RootPc > 6 ? 12 : 0);
    int RandInt(double n) => (int)Math.Floor(Rnd() * n);
    int DroneSubNote(int pc) { int n = 24 + pc + 12 * I("drn.octave"); if (n < 28) n += 12; return n; }

    void UpdateMappings()
    {
        double k = 1 - Math.Exp(-0.05 / 0.3);
        sm.TempC += k * (E.TempC - sm.TempC); sm.Hum += k * (E.Hum - sm.Hum);
        sm.Air += k * (E.Air - sm.Air); sm.Cool += k * (E.Cool - sm.Cool); sm.Motion += k * (E.Motion - sm.Motion);
        E.FiltB += 0.05 * (E.Light - E.FiltB);
        E.ModeB += 0.05 * ((0.5 * E.Light + 0.5 * E.Cool) - E.ModeB);
        M["filter"] = Mv("filter");
        parts[ARP].LpA = CutoffToCoef(M["filter"] * V("arp.cut"));
        parts[SPK].LpA = CutoffToCoef(M["filter"] * V("spk.cut"));
        parts[PAD].LpA = CutoffToCoef(M["filter"] * V("pad.cut"));
        M["atk"] = Mv("atk"); M["rel"] = Mv("rel");
        foreach (var ch in new[] { ARP, SPK, PAD }) { parts[ch].AtkScale = M["atk"]; parts[ch].RelScale = M["rel"]; }
        M["rt60"] = Mv("rt60");
        M["rvMix"] = Clampf(Mv("rvMix") * V("rv.lvl"), 0, 0.9);
        M["dlFb"] = Mv("dlFb");
        M["dlMix"] = Clampf(Mv("dlMix") * V("ec.lvl"), 0, 0.9);
        M["tempo"] = Mv("tempo");
        M["arpDens"] = Mv("arpDens"); M["spkDens"] = Mv("spkDens");
        M["droneTone"] = Clamp01(Mv("droneTone"));
        M["echoMs"] = Clampf(stepMs * V("ec.steps"), 150, DLY_MAX_MS);
        double rx = Clampf(Src(I("m.root.src")) * 12, 0, 11.99);
        if (Math.Abs(rx - rootLatch) > 0.8) rootLatch = rx;
        pendingRoot = V("key") >= 0 ? I("key") : (int)Math.Floor(rootLatch);
        double mx = Clampf(Src(I("m.mode.src")) * 6, 0, 5.99);
        if (Math.Abs(mx - modeLatch) > 0.8) modeLatch = mx;
        pendingMode = V("mode") >= 0 ? I("mode") : (int)Math.Floor(modeLatch);
    }

    void SchedOff(int ch, int note, double at) => pend.Add((ch, note, at));
    void ServicePending(double now)
    {
        for (int i = pend.Count - 1; i >= 0; i--)
        {
            var q = pend[i];
            if (now >= q.at) { NoteOff(q.ch, q.note); pend.RemoveAt(i); }
        }
    }

    int PresetOf(int ch) => pv >= 0 ? pv : ch == ARP ? I("voice.arp") : ch == SPK ? I("voice.spk") : I("voice.pad");

    int AllocVoice(int ch, int note)
    {
        var v = voices;
        for (int i = 0; i < POLY; i++) if (v[i].Stage != IDLE && v[i].Note == note && v[i].Channel == ch) return i;
        for (int i = 0; i < POLY; i++) if (v[i].Stage == IDLE) return i;
        int idx = -1; double oldest = double.PositiveInfinity;
        for (int i = 0; i < POLY; i++) if (v[i].Stage == RELEASE && v[i].Age < oldest) { oldest = v[i].Age; idx = i; }
        if (idx >= 0) return idx;
        oldest = double.PositiveInfinity;
        for (int i = 0; i < POLY; i++) if (v[i].Age < oldest) { oldest = v[i].Age; idx = i; }
        return idx;
    }

    void NoteOn(int ch, int note, int vel)
    {
        if (vel == 0) { NoteOff(ch, note); return; }
        var v = voices[AllocVoice(ch, note)];
        v.Reset();
        v.Age = ++ageCounter; v.Channel = ch; v.Note = note;
        double velF = vel / 127.0;
        v.Vel = velF * (velF * 0.5 + 0.5);
        int pi = PresetOf(ch);
        var part = parts[ch];
        v.Wave = I($"pr{pi}.w");
        v.Freq = MidiToFreq(note);
        v.Sus = V($"pr{pi}.s");
        v.AtkInc = Math.Min(1, 1 / (V($"pr{pi}.a") * part.AtkScale * SR));
        v.DecCoef = 1 - DecayCoef(V($"pr{pi}.d"));
        v.RelCoef = 1 - DecayCoef(V($"pr{pi}.r") * part.RelScale);
        v.Stage = ATTACK; v.Held = true;
    }

    void NoteOff(int ch, int note)
    {
        for (int i = 0; i < NUM_VOICES; i++)
        {
            var v = voices[i];
            if (v.Stage != IDLE && !v.Drone && v.Stage != RELEASE && v.Held && v.Note == note && v.Channel == ch) { v.Held = false; v.Stage = RELEASE; }
        }
    }

    void StartDrone(int slot, int midiNote)
    {
        var v = voices[POLY + slot];
        v.Reset();
        v.Drone = true; v.Held = true; v.Channel = DRN;
        v.Freq = v.TargetFreq = MidiToFreq(midiNote);
        v.GlideCoef = 1 - Math.Exp(-BLOCK / (V("drn.glide") * SR));
        v.AtkInc = 1 / (V("drn.fade") * SR);
        v.Vel = 1;
        for (int k = 0; k < 5; k++) v.Lfo[k] = Rnd();
        v.Stage = ATTACK;
    }
    void SetDroneTarget(int slot, int midiNote, double detune) => voices[POLY + slot].TargetFreq = MidiToFreq(midiNote) * detune;

    int ChordPick()
    {
        double tot = 0;
        for (int i = 0; i < 7; i++) tot += V("cw" + i);
        if (tot <= 0) return 0;
        double r = Rnd() * tot;
        for (int i = 0; i < 7; i++) { r -= V("cw" + i); if (r < 0) return i; }
        return 0;
    }

    void BuildArpPool()
    {
        int[] cd = { ChordDeg % 7, (ChordDeg + 2) % 7, (ChordDeg + 4) % 7 };
        var pool = new List<int>();
        for (int oct = 0; oct < V("arpOct"); oct++) for (int k = 0; k < 3; k++) pool.Add(cd[k] + 7 * oct);
        pool.Sort();
        arpPool = pool;
        if (arpPos >= pool.Count) arpPos = pool.Count - 1;
    }

    void NewChord()
    {
        RootPc = pendingRoot; ModeIdx = pendingMode;
        int bas = 36 + RootPc + 12 * I("drn.octave");
        SetDroneTarget(0, bas, 1.0);
        SetDroneTarget(1, bas + 19, 1.003);
        SetDroneTarget(2, bas + 24, 0.998);
        SetDroneTarget(3, DroneSubNote(RootPc), 1.0);
        foreach (var n0 in padNotes) NoteOff(PAD, n0);
        ChordDeg = ChordPick();
        int[] offs = { 0, 2, 4, 6 };
        int n = Rnd() < V("pad.four") ? 4 : 3;
        padNotes = new List<int>();
        double lo = V("pad.velLo"), hi = Math.Max(lo + 1, V("pad.velHi"));
        for (int k = 0; k < n; k++)
        {
            int note = (int)V("padBase") + RootPc + ScaleNote(ChordDeg + offs[k]);
            padNotes.Add(note);
            NoteOn(PAD, note, (int)lo + RandInt(hi - lo));
        }
        BuildArpPool();
    }
    public void RechordNow() { NewChord(); stepCounter = 1; }

    void ArpStep(double now)
    {
        double dens = Clampf(M["arpDens"] * V("densityTrim"), 0, 1);
        if (Rnd() >= dens) return;
        int d = I("arpDir");
        if (d == 0) d = E.Orient == 0 ? 1 : E.Orient == 1 ? 2 : 3;
        int n = arpPool.Count;
        if (d == 1) { arpPos++; if (arpPos >= n) arpPos = 0; }
        else if (d == 2) { arpPos--; if (arpPos < 0) arpPos = n - 1; }
        else
        {
            arpPos += arpDir;
            if (arpPos >= n - 1) { arpPos = n - 1; arpDir = -1; }
            else if (arpPos <= 0) { arpPos = 0; arpDir = 1; }
        }
        if (Rnd() < V("arpJump")) arpPos = RandInt(n);
        int note = RegBase(V("arpBase")) + ScaleNote(arpPool[arpPos]);
        double lo = V("arp.velLo"), hi = Math.Max(lo + 1, V("arp.velHi"));
        NoteOn(ARP, note, (int)lo + RandInt(hi - lo));
        double len = V("arp.lenLo") + (V("arp.lenHi") - V("arp.lenLo")) * (RandInt(20) / 20.0);
        SchedOff(ARP, note, now + stepMs * arpDiv * len);
    }

    public void SparkleStep(double now, bool force)
    {
        double p = Clampf(M["spkDens"] * V("densityTrim"), 0, 1);
        if (!force && Rnd() >= p) return;
        int note = RegBase(V("spkBase")) + ScaleNote(RandInt(Math.Max(1, V("spkSpan"))));
        double lo = V("spk.velLo"), hi = Math.Max(lo + 1, V("spk.velHi"));
        NoteOn(SPK, note, force ? 110 : (int)lo + RandInt(hi - lo));
        double a = V("spk.lenLo"), b = Math.Max(a + 1, V("spk.lenHi"));
        SchedOff(SPK, note, now + a + RandInt(b - a));
    }
    public void Bell() => SparkleStep(NowMs(), true);

    void DoStep(double now)
    {
        double target = M["tempo"] * V("tempoTrim");
        Bpm += V("tempoEase") * (target - Bpm);
        stepMs = 15000 / Bpm;
        double mx = Clampf(sm.Motion * 4, 0, 3.99);
        if (Math.Abs(mx - arpLatch) > 0.7) arpLatch = mx;
        arpDiv = V("arpRate") > 0 ? I("arpRate") : ARP_DIVS[(int)Math.Floor(arpLatch)];
        if (stepCounter % (long)V("chordSteps") == 0) NewChord();
        if (stepCounter % arpDiv == 0) ArpStep(now);
        SparkleStep(now, false);
        stepCounter++;
    }

    void Control(double now)
    {
        if (now - lastSimMs >= 100) { lastSimMs = now; SimUpdate(now); }
        if (now - lastMapMs >= 50) { lastMapMs = now; UpdateMappings(); }
        ServicePending(now);
        int guard = 0;
        while (now >= nextStepAt && guard++ < 4) { DoStep(now); nextStepAt += stepMs; }
        if (now - nextStepAt > 2000) nextStepAt = now + stepMs;
    }

    // ---------------------------------------------------------------- reverb: 8-line FDN
    Line[] fdn;
    short[] fdnPre;
    int fdnPreW, ap1I, ap2I;
    double[] fdnAp1, fdnAp2, y;
    double fdnHp, dampA, hpA, rvL, rvR;

    void ReverbInit()
    {
        fdn = new Line[FDN_LINES];
        for (int i = 0; i < FDN_LINES; i++)
        {
            int d = FDN_BASE[i], len = d + FDN_MOD_MARGIN;
            fdn[i] = new Line { Buf = new short[len], Len = len, W = 0, Lp = 0, Gain = 0.9, Delay = d, ModPh = i / (double)FDN_LINES, ModRate = FDN_MOD_RATE[i] };
        }
        fdnPre = new short[PRE_RING]; fdnPreW = 0;
        fdnAp1 = new double[113]; fdnAp2 = new double[337]; ap1I = 0; ap2I = 0;
        fdnHp = 0; dampA = 0.47; hpA = 0.02;
        rvL = 0; rvR = 0;
        y = new double[FDN_LINES];
    }

    void ReverbBlockUpdate(double dt)
    {
        double rt = Clampf(M["rt60"], 0.4, 14);
        dampA = 1 - Math.Exp(-TWO_PI * V("rv.damp") / SR);
        hpA = 1 - Math.Exp(-TWO_PI * V("rv.hp") / SR);
        double depth = Math.Max(0, Math.Min(20, V("rv.mod")));
        foreach (var L in fdn)
        {
            L.Gain = Math.Pow(10, -3 * L.Delay / (rt * SR));
            L.ModPh += L.ModRate * dt; if (L.ModPh >= 1) L.ModPh -= 1;
            double target = depth * Math.Sin(TWO_PI * L.ModPh);
            L.ModStep = (target - L.ModOff) / BLOCK;
        }
    }

    static short S16(double v) => (short)v;     // like storing into an Int16Array: truncates toward zero

    void ReverbProcess(double inp)
    {
        if (double.IsNaN(inp)) inp = 0;
        fdnHp += hpA * (inp - fdnHp);
        double x = inp - fdnHp;
        if (x > 1) x = 1; else if (x < -1) x = -1;
        int pd = (int)Math.Min(PRE_RING - 2, Math.Round(V("rv.pre") * SR / 1000, MidpointRounding.AwayFromZero));
        fdnPre[fdnPreW] = S16(x * 32767);
        int rp = fdnPreW - pd; if (rp < 0) rp += PRE_RING;
        x = fdnPre[rp] * (1 / 32767.0);
        if (++fdnPreW >= PRE_RING) fdnPreW = 0;
        double g = V("rv.diff");
        { double d = fdnAp1[ap1I]; double v = x - g * d; fdnAp1[ap1I] = v; x = d + g * v; if (++ap1I >= 113) ap1I = 0; }
        { double d = fdnAp2[ap2I]; double v = x - g * d; fdnAp2[ap2I] = v; x = d + g * v; if (++ap2I >= 337) ap2I = 0; }
        double sum = 0;
        for (int i = 0; i < FDN_LINES; i++)
        {
            var L = fdn[i];
            L.ModOff += L.ModStep;
            double d = L.Delay + L.ModOff;
            if (d < 2) d = 2; else if (d > L.Len - 3) d = L.Len - 3;
            int di = (int)d; double fr = d - di;
            int r0 = L.W - di; if (r0 < 0) r0 += L.Len;
            int r1 = r0 - 1; if (r1 < 0) r1 += L.Len;
            double v0 = (L.Buf[r0] * (1 - fr) + L.Buf[r1] * fr) * (1 / 32767.0);
            L.Lp += dampA * (v0 - L.Lp);
            double v = L.Lp * L.Gain;
            y[i] = v; sum += v;
        }
        double s = sum * (2.0 / FDN_LINES);
        double inG = V("rv.in");
        for (int i = 0; i < FDN_LINES; i++)
        {
            var L = fdn[i];
            double w = y[i] - s + x * (inG * FDN_IN_SIGN[i]);
            if (double.IsNaN(w)) w = 0; else if (w > 1) w = 1; else if (w < -1) w = -1;
            L.Buf[L.W] = S16(w * 32767);
            if (++L.W >= L.Len) L.W = 0;
        }
        rvL = 0.5 * (y[0] + y[2] - y[5] - y[7]);
        rvR = 0.5 * (y[1] + y[3] - y[4] - y[6]);
    }

    // ---------------------------------------------------------------- echo
    short[] dlyBuf;
    int dlyW, dlyPhase;
    double dlyAcc, dlyLp, t1p, t1c, t2p, t2c, dlyLpA, dlyTq, dlyTqStep, dlyFbCur, dlL, dlR;

    void DelayInit()
    {
        dlyBuf = new short[DLY_LEN];
        dlyW = 0; dlyPhase = 0; dlyAcc = 0; dlyLp = 0;
        t1p = t1c = t2p = t2c = 0;
        dlyLpA = 1 - Math.Exp(-TWO_PI * V("ec.tone") / 11025);
        double t = Clampf(M.TryGetValue("echoMs", out var e) && e != 0 ? e : 520, 120, DLY_MAX_MS);
        dlyTq = t * 11.025; dlyTqStep = 0; dlyFbCur = 0.40;
        dlyLfo ??= new[] { 0, 0.33, 0.67 };
    }

    double DelayBlockUpdate(double dt)
    {
        for (int k = 0; k < 3; k++) { dlyLfo[k] += DLY_LFO_HZ[k] * V("ec.lfo") * dt; if (dlyLfo[k] >= 1) dlyLfo[k] -= 1; }
        double s0 = Math.Sin(TWO_PI * dlyLfo[0]), s1 = Math.Sin(TWO_PI * dlyLfo[1]), s2 = Math.Sin(TWO_PI * dlyLfo[2]);
        double t = Clampf(M["echoMs"] * (1 + V("ec.wobble") * s0), 120, DLY_MAX_MS);
        dlyTqStep = (t * 11.025 - dlyTq) / (BLOCK / 4.0);
        dlyFbCur = Clampf(M["dlFb"] + V("ec.fbSwing") * s1, 0.05, 0.6);
        dlyLpA = 1 - Math.Exp(-TWO_PI * V("ec.tone") / 11025);
        return Clampf(M["dlMix"] * (1 + V("ec.mixSwing") * s2), 0, 1);
    }

    double DlyRead(double back)
    {
        int ti = (int)back; double tf = back - ti;
        int a = dlyW - ti; if (a < 0) a += DLY_LEN;
        int b = a - 1; if (b < 0) b += DLY_LEN;
        return (dlyBuf[a] * (1 - tf) + dlyBuf[b] * tf) * (1 / 32767.0);
    }

    void DelayProcess(double x)
    {
        if (double.IsNaN(x)) x = 0;
        dlyAcc += x;
        if (++dlyPhase >= 4)
        {
            dlyPhase = 0;
            dlyTq += dlyTqStep;
            double inp = dlyAcc * 0.25; dlyAcc = 0;
            double t1 = DlyRead(dlyTq), t2 = DlyRead(dlyTq * 2);
            t1p = t1c; t1c = t1; t2p = t2c; t2c = t2;
            dlyLp += dlyLpA * (t1 - dlyLp);
            double w = inp + dlyFbCur * dlyLp;
            if (double.IsNaN(w)) w = 0; else if (w > 1) w = 1; else if (w < -1) w = -1;
            dlyBuf[dlyW] = S16(w * 32767);
            if (++dlyW >= DLY_LEN) dlyW = 0;
        }
        double f = dlyPhase * 0.25;
        double a1 = t1p + (t1c - t1p) * f, a2 = t2p + (t2c - t2p) * f;
        double c = V("ec.cross");
        dlL = 0.9 * a1 + c * a2;
        dlR = 0.9 * a2 + c * a1;
    }

    // ---------------------------------------------------------------- one block of audio
    void RenderBlock(float[] outL, float[] outR, int off)
    {
        double now = NowMs();
        Control(now);
        Array.Clear(mixL); Array.Clear(mixR); Array.Clear(send);
        double blkDt = BLOCK / (double)SR;
        double kPart = 1 - Math.Exp(-blkDt / 0.05), kDrone = 1 - Math.Exp(-blkDt / 0.8);
        double kFx = 1 - Math.Exp(-blkDt / 0.15), kVol = 1 - Math.Exp(-blkDt / 0.06);
        int solo = I("solo");
        double On(string flag, int idx) => (B(flag) && (solo == 0 || solo == idx)) ? 1 : 0;
        double[] pT = { On("arp.on", 1) * V("arp.lvl"), On("spk.on", 2) * V("spk.lvl"), On("pad.on", 3) * V("pad.lvl") };
        double[] dT = { On("drn.on", 4) * V("drn.lvl"), On("drn.on", 4) * V("drn.lvl"), On("drn.on", 4) * V("drn.lvl"), On("sub.on", 5) * V("sub.lvl") };
        int[] pIdx = { ARP, SPK, PAD };
        for (int i = 0; i < 3; i++) pSm[i] = Smooth1(pSm[i], pT[i], kPart);
        for (int s = 0; s < 4; s++) dSm[s] = Smooth1(dSm[s], dT[s], kDrone);
        rvSm = Smooth1(rvSm, B("rv.on") ? 1 : 0, kFx);
        dlSm = Smooth1(dlSm, B("ec.on") ? 1 : 0, kFx);
        volSm = Smooth1(volSm, V("vol"), kVol);
        muteSm = Smooth1(muteSm, Muted ? 0 : 1, kVol);
        string[] pk = { "arp", "spk", "pad" };
        double[] pr = { 0.13, 0.071, 0.05 };
        for (int i = 0; i < 3; i++)
        {
            panPh[i] += pr[i] * V(pk[i] + ".panSpeed") * blkDt;
            parts[pIdx[i]].Pan = Clamp01(V(pk[i] + ".pan") + V(pk[i] + ".panDepth") * Math.Sin(panPh[i]));
        }
        parts[DRN].Pan = 0.5;
        double mv = V("masterGain");
        var gl = new double[5]; var gr = new double[5]; var gb = new double[5];
        for (int i = 0; i < 3; i++)
        {
            int ch = pIdx[i];
            double a = parts[ch].Pan * Math.PI * 0.5;
            gb[ch] = mv * pSm[i] * (i == 0 ? 0.5625 : i == 1 ? 0.36 : 0.49);
            gl[ch] = Math.Cos(a) * 1.4142 * gb[ch];
            gr[ch] = Math.Sin(a) * 1.4142 * gb[ch];
        }
        gb[DRN] = mv * 0.4225;
        double dRate = V("drn.rate"), dDepth = V("drn.depth"), dTone = M["droneTone"], dSaw = V("drn.buzz");
        double glideC = 1 - Math.Exp(-BLOCK / (V("drn.glide") * SR));
        double[] dronePart = { V("drn.l0"), V("drn.l1"), V("drn.l2"), V("drn.l3") };
        for (int vi = 0; vi < NUM_VOICES; vi++)
        {
            var v = voices[vi];
            if (v.Stage == IDLE) continue;
            if (v.Drone)
            {
                int slot = vi - POLY;
                for (int k = 0; k < 5; k++) { v.Lfo[k] += DRONE_RATES[slot][k] * dRate * blkDt; if (v.Lfo[k] >= 1) v.Lfo[k] -= 1; }
                double vib = 1 + 0.004 * dDepth * Math.Sin(TWO_PI * v.Lfo[0]);
                double amod = 1 - 0.38 * dDepth * (0.5 + 0.5 * Math.Sin(TWO_PI * v.Lfo[1]));
                double morph = Clamp01(dSaw * DRONE_MORPH[slot] + 0.30 * dDepth * Math.Sin(TWO_PI * v.Lfo[2]) * DRONE_MORPH[slot]);
                double fc = 150 * Math.Pow(2, 2 + 4 * dTone + 1.3 * dDepth * Math.Sin(TWO_PI * v.Lfo[3]));
                double fa = CutoffToCoef(fc);
                double pan = 0.5 + 0.38 * dDepth * Math.Sin(TWO_PI * v.Lfo[4]) * DRONE_PAN[slot];
                double pa = pan * Math.PI * 0.5;
                double L = Math.Cos(pa) * 1.4142 * gb[DRN], R = Math.Sin(pa) * 1.4142 * gb[DRN];
                v.Freq += (v.TargetFreq - v.Freq) * glideC;
                double dt = v.Freq * vib / SR;
                double gain = dronePart[slot] * amod * dSm[slot];
                double phase = v.Phase, env = v.Env, lp1 = v.Lp1, lp2 = v.Lp2, lp3 = v.Lp3, lp4 = v.Lp4;
                for (int i = 0; i < BLOCK; i++)
                {
                    if (env < 1) { env += v.AtkInc; if (env > 1) env = 1; }
                    double x = SineLookup(phase);
                    if (morph > 0.001) x += morph * (((2 * phase - 1) - PolyBlep(phase, dt)) - x);
                    lp1 += fa * (x - lp1); lp2 += fa * (lp1 - lp2); lp3 += fa * (lp2 - lp3); lp4 += fa * (lp3 - lp4);
                    double s = lp4 * env * gain;
                    mixL[i] += s * L; mixR[i] += s * R;
                    phase += dt; if (phase >= 1) phase -= 1;
                }
                if (!(Math.Abs(lp1) < 100) || !(Math.Abs(lp2) < 100) || !(Math.Abs(lp3) < 100) || !(Math.Abs(lp4) < 100) || !(phase >= 0 && phase < 1)) { lp1 = lp2 = lp3 = lp4 = 0; phase = 0; }
                v.Phase = phase; v.Env = env; v.Lp1 = lp1; v.Lp2 = lp2; v.Lp3 = lp3; v.Lp4 = lp4;
                if (env >= 1) v.Stage = SUSTAIN;
                continue;
            }
            {
                int ch = v.Channel;
                double L = gl[ch], R = gr[ch];
                double dt = v.Freq * parts[ch].Bend / SR;
                double fa = parts[ch].LpA;
                string pk2 = ch == ARP ? "arp" : ch == SPK ? "spk" : "pad";
                double dsv = V(pk2 + ".send") * 0.5 * (L + R);
                double phase = v.Phase, env = v.Env, lp1 = v.Lp1, lp2 = v.Lp2;
                int st = v.Stage;
                for (int i = 0; i < BLOCK; i++)
                {
                    if (st == ATTACK) { env += v.AtkInc; if (env >= 1) { env = 1; st = DECAY; } }
                    else if (st == DECAY) { env += (v.Sus - env) * v.DecCoef; if (env - v.Sus < 0.001) { env = v.Sus; st = v.Sus < 0.002 ? IDLE : SUSTAIN; } }
                    else if (st == RELEASE) { env -= env * v.RelCoef; if (env < 0.0005) { env = 0; st = IDLE; } }
                    if (st == IDLE) break;
                    double x = Oscillator(v.Wave, phase, dt);
                    lp1 += fa * (x - lp1); lp2 += fa * (lp1 - lp2);
                    double s = lp2 * env * v.Vel;
                    mixL[i] += s * L; mixR[i] += s * R; send[i] += s * dsv;
                    phase += dt; if (phase >= 1) phase -= 1;
                }
                if (!(Math.Abs(lp1) < 100) || !(Math.Abs(lp2) < 100) || !(phase >= 0 && phase < 1)) { lp1 = lp2 = 0; phase = 0; }
                v.Phase = phase; v.Env = env; v.Lp1 = lp1; v.Lp2 = lp2; v.Stage = st;
            }
        }
        // echo first, so repeats also go through the reverb
        {
            double dlWet = DelayBlockUpdate(blkDt) * dlSm;
            for (int i = 0; i < BLOCK; i++)
            {
                DelayProcess(send[i]);
                mixL[i] += dlL * dlWet; mixR[i] += dlR * dlWet;
            }
        }
        double mix = M["rvMix"] * rvSm;
        ReverbBlockUpdate(blkDt);
        double absSum = 0;
        bool bad = false;
        for (int i = 0; i < BLOCK; i++)
        {
            double l = mixL[i], r = mixR[i];
            ReverbProcess((l + r) * 0.5);
            l += rvL * mix; r += rvR * mix;
            if (!(Math.Abs(l) < 50) || !(Math.Abs(r) < 50)) { l = 0; r = 0; bad = true; }
            mixL[i] = l; mixR[i] = r;
            absSum += Math.Abs(l) + Math.Abs(r);
        }
        if (bad) { ReverbInit(); DelayInit(); agcLvl = 0.05; agcGain = V("fixedGain"); }
        // gain stage
        double gPrev = agcGain;
        {
            double avg = absSum * (1.0 / (2 * BLOCK));
            double agcAtk = 1 - Math.Exp(-blkDt / 0.5), agcRel = 1 - Math.Exp(-blkDt / 3.0);
            agcLvl += (avg > agcLvl ? agcAtk : agcRel) * (avg - agcLvl);
            bool useAgc = B("autoLevel");
            double gT = useAgc ? Clampf(V("agcTarget") / (agcLvl + 0.01), 0.25, V("agcMax")) : V("fixedGain");
            agcGain += (useAgc ? 0.2 : 0.03) * (gT - agcGain);
        }
        double gStep = (agcGain - gPrev) / BLOCK;
        double outTrim = volSm * volSm * muteSm;
        double T = V("limT"), K = V("limK");
        for (int i = 0; i < BLOCK; i++)
        {
            double g = gPrev + gStep * i;
            double xl = mixL[i] * g, xr = mixR[i] * g;
            double l = SoftLimit(xl, T, K) * outTrim, r = SoftLimit(xr, T, K) * outTrim;
            outL[off + i] = (float)Clampf(l * 0.9765625, -1, 1);
            outR[off + i] = (float)Clampf(r * 0.9765625, -1, 1);
        }
        samples += BLOCK;
    }

    static double SoftLimit(double x, double T, double K)
    {
        double a = Math.Abs(x);
        if (a <= T) return x;
        double y = T + K * Math.Tanh((a - T) / K);
        return x < 0 ? -y : y;
    }

    /// <summary>Fill any number of samples.</summary>
    public void Render(float[] outL, float[] outR, int n, int start = 0)
    {
        int done = 0;
        while (done < n)
        {
            if (blkPos >= BLOCK) { RenderBlock(blkL, blkR, 0); blkPos = 0; }
            int take = Math.Min(BLOCK - blkPos, n - done);
            Array.Copy(blkL, blkPos, outL, start + done, take);
            Array.Copy(blkR, blkPos, outR, start + done, take);
            blkPos += take; done += take;
        }
    }

    public string Describe() => $"{NOTE_NAMES[RootPc]} {MODE_NAMES[ModeIdx]}, {Bpm:0} BPM";
}
