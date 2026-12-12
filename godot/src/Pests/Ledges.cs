using System;
using System.Collections.Generic;
using System.Linq;

namespace DesktopPests;

/// <summary>The open tops of windows, for the birds to perch on. Reads only where windows are (positions, the same
/// as the weather does: never titles or contents), a few times a second and only while a bird is out. A stretch
/// of a window's top edge is open when nothing in front of it covers the edge; with the pests behind the windows,
/// the strip just above it must be open desktop too.</summary>
public sealed class Ledges
{
    readonly App app;
    double next;
    public readonly Dictionary<IntPtr, (float l, float t, float r, float b)> Rects = new();
    public readonly Dictionary<IntPtr, List<(float x0, float x1)>> Open = new();
    public readonly WindowFollow Follow = new();         // perched birds ride along every frame, like the weather

    /// <summary>Where a window is right now, for a bird sitting on it (read this frame, not at the last look round).</summary>
    public (float l, float t, float r, float b)? Now(IntPtr hw)
    {
        if (Fake != null) return Rects.TryGetValue(hw, out var fr) ? fr : null;
        if (!Win32.IsWindows || !Win32.IsWindow(hw) || !Win32.IsWindowVisible(hw) || Win32.IsIconic(hw)) return null;
        return Follow.Now(hw);
    }
    public static List<(IntPtr h, float l, float t, float r, float b)> Fake;     // tests

    public Ledges(App app) { this.app = app; }

    public void Update()
    {
        if (Clock.Now < next) return;
        next = Clock.Now + 0.2;
        Rects.Clear(); Open.Clear();
        if (!app.Critters.Values.Any(c => c.IsBird && !c.Hidden)) return;
        var list = Fake ?? Win32.VisibleWindows(app.OwnPid).Select(w => (w.h, (float)w.r.Left, (float)w.r.Top, (float)w.r.Right, (float)w.r.Bottom)).ToList();
        bool behind = !Settings.Bool("topmost");
        for (int i = 0; i < list.Count; i++)
        {
            var (hw, l, t, r, b) = list[i];
            Rects[hw] = (l, t, r, b);
            var segs = new List<(float, float)> { (l + 6, r - 6) };          // not right on the rounded corners
            for (int j = 0; j < list.Count; j++)
            {
                if (j == i) continue;
                var (_, l2, t2, r2, b2) = list[j];
                bool coversEdge = j < i && t2 <= t + 2 && t - 40 < b2;          // a window in front, over the edge or where the bird would sit
                bool coversAbove = behind && t2 <= t - 2 && t - 2 < b2;
                if (!coversEdge && !coversAbove) continue;
                var cut = new List<(float, float)>();
                foreach (var (x0, x1) in segs)
                {
                    if (r2 <= x0 || l2 >= x1) cut.Add((x0, x1));
                    else
                    {
                        if (l2 > x0) cut.Add((x0, l2));
                        if (r2 < x1) cut.Add((r2, x1));
                    }
                }
                segs = cut;
            }
            Open[hw] = segs.Where(s => s.Item2 - s.Item1 >= 30).Select(s => (s.Item1 - l, s.Item2 - l)).ToList();    // from the window's left edge, so they move with it
        }
    }

    /// <summary>Somewhere on this screen a bird of this width could land: a window, and x (the bird's middle).</summary>
    public (IntPtr hw, float x)? Pick(Critter bird)
    {
        var a = bird.Area;
        var spots = new List<(IntPtr, float)>();
        foreach (var (hw, segs) in Open)
        {
            var (l, t, r, b) = Rects[hw];
            if (t < a.T + bird.H + 10 || t > a.B - 140 || l >= a.R || r <= a.L) continue;      // room above it, not down by the taskbar
            foreach (var (rx0, rx1) in segs)
            {
                float x0 = rx0 + l, x1 = rx1 + l;
                float lo = Math.Max(x0, a.L) + bird.W * 0.55f, hi = Math.Min(x1, a.R) - bird.W * 0.55f;
                if (hi <= lo) continue;
                float x = (float)Rng.U(lo, hi);
                if (app.Critters.Values.Concat(app.Flock).Any(o => o != bird && (o.PerchedOn == hw && Math.Abs(o.X + o.W / 2f - x) < bird.W
                                                                              || o.PerchAim.hw == hw && Math.Abs(o.PerchAim.x - x) < bird.W))) continue;
                spots.Add((hw, x));
            }
        }
        return spots.Count == 0 ? null : spots[Rng.R.Next(spots.Count)];
    }

    /// <summary>Still a place to sit? (The window's there, and the stretch under the bird is still open.) cx is the
    /// bird's middle from the window's left edge.</summary>
    public bool StillOpen(IntPtr hw, float cx, float halfW)
    {
        if (!Open.TryGetValue(hw, out var segs)) return false;
        return segs.Any(s => cx - halfW * 0.6f >= s.x0 && cx + halfW * 0.6f <= s.x1);
    }
}
