using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace DesktopPests;

/// <summary>Following windows as they move, for anything drawn on them: the weather's water, snow and leaves, and
/// birds perched on top. Read every frame, from the pointer while a window is dragged with the mouse, and pushed a
/// little ahead along the way it's going, since the picture reaches the screen a moment after it's drawn.</summary>
public sealed class WindowFollow
{
    /// <summary>How far ahead to draw things on a window being dragged (the "Keep up with dragged windows" slider),
    /// in seconds: the time between drawing a frame and it showing, which differs from computer to computer.</summary>
    public static float Lead => Math.Clamp(Settings.F("drag_lead_ms", 33), 0, 120) / 1000f;

    // Where a window is drawn lags where it really is by the frames between reading it and the picture reaching
    // the screen (Godot's queue plus the compositor's), so water on a window being dragged trailed behind it and
    // caught up when it stopped. So: track each window's speed and draw everything on it where it will be by the
    // time this frame shows. Standing still, that's exactly where it is.
    readonly Dictionary<IntPtr, (Win32.RECT r, double t, float vx, float vy)> seen = new();
    public double FrameDt = 1 / 60.0;
    public readonly Dictionary<IntPtr, double> LastMoved = new();

    public void KeepOnly(IEnumerable<IntPtr> live)
    {
        var keep = new HashSet<IntPtr>(live);
        foreach (var hw in seen.Keys.Where(h => !keep.Contains(h)).ToList()) seen.Remove(hw);
    }

    public void Forget(IntPtr hw) { seen.Remove(hw); LastMoved.Remove(hw); grip.Remove(hw); gripped.Remove(hw); }

    /// <summary>Where a window is, for something drawn on it this frame (see Predict).</summary>
    public (float l, float t, float r, float b) Now(IntPtr hw) => Predict(hw, Win32.FrameOf(hw));

    // Dragging with the mouse: the window keeps a fixed offset from the pointer, and the pointer is the newest thing
    // Windows knows (the window's own position comes after it). So while a window is held and moving with the
    // pointer, what's on it is placed from the pointer, read as late as possible, instead of from a guessed speed;
    // the water then stays on the window through the drag instead of fading out. Only the pointer and the mouse
    // button are read (as the pests already do), never keys.
    readonly Dictionary<IntPtr, (float ox, float oy, int n)> grip = new();
    readonly Dictionary<IntPtr, double> gripped = new();
    Godot.Vector2 cursorWas; double cursorAt; Godot.Vector2 cursorV;

    public bool Gripped(IntPtr hw) => Clock.Now < gripped.GetValueOrDefault(hw, -9);

    (float, float, float, float)? FromPointer(IntPtr hw, Win32.RECT r, bool moved, bool resized)
    {
        if (!Settings.Bool("weather_grip") || resized || !Win32.MouseDown()) { grip.Remove(hw); return null; }
        double now = Clock.Now;
        var cur = Win32.Cursor();
        if (now - cursorAt > 1e-4)
        {
            var v = (cur - cursorWas) / (float)Math.Max(now - cursorAt, 0.004);
            cursorV = cursorV * 0.4f + v * 0.6f;
            cursorWas = cur; cursorAt = now;
        }
        float ox = r.Left - cur.X, oy = r.Top - cur.Y;
        if (!grip.TryGetValue(hw, out var g)) g = (ox, oy, 0);
        if (moved)
        {
            // the window trails the pointer by the move it hasn't made yet, so allow for the pointer's own step
            float slack = 3 + cursorV.Length() * 0.03f;
            g = Math.Abs(ox - g.ox) <= slack && Math.Abs(oy - g.oy) <= slack ? (g.ox * 0.7f + ox * 0.3f, g.oy * 0.7f + oy * 0.3f, g.n + 1) : (ox, oy, 1);
        }
        grip[hw] = g;
        if (g.n < 2) return null;
        gripped[hw] = now + 0.25;
        float lead = Lead;
        float x = MathF.Round(cur.X + g.ox + cursorV.X * lead), y = MathF.Round(cur.Y + g.oy + cursorV.Y * lead);
        return (x, y, x + (r.Right - r.Left), y + (r.Bottom - r.Top));
    }

    public (float, float, float, float) Predict(IntPtr hw, Win32.RECT r)
    {
        double now = Clock.Now;
        float vx = 0, vy = 0;
        bool movedNow = false, resizedNow = false;
        if (seen.TryGetValue(hw, out var s))
        {
            double dt = now - s.t;
            bool moved = r.Left != s.r.Left || r.Top != s.r.Top;
            bool resized = r.Right - r.Left != s.r.Right - s.r.Left || r.Bottom - r.Top != s.r.Bottom - s.r.Top;
            movedNow = moved && dt > 1e-4; resizedNow = resized;
            if (resized) { vx = vy = 0; LastMoved[hw] = now; }
            else if (moved && dt > 1e-4)
            {
                LastMoved[hw] = now;
                float ix = (float)((r.Left - s.r.Left) / Math.Max(dt, FrameDt * 0.5)), iy = (float)((r.Top - s.r.Top) / Math.Max(dt, FrameDt * 0.5));
                vx = s.vx * 0.35f + ix * 0.65f; vy = s.vy * 0.35f + iy * 0.65f;
            }
            else if (dt < 1e-4) { vx = s.vx; vy = s.vy; r = s.r; }          // read twice in one frame: same answer
            else { vx = s.vx * 0.3f; vy = s.vy * 0.3f; }                       // no move this frame: it's stopping (or the mouse paused)
            if (Math.Abs(vx) < 5) vx = 0;
            if (Math.Abs(vy) < 5) vy = 0;
            vx = Math.Clamp(vx, -6000, 6000); vy = Math.Clamp(vy, -6000, 6000);
        }
        seen[hw] = (r, now, vx, vy);
        if (FromPointer(hw, r, movedNow, resizedNow) is { } held) return held;
        float lead = Settings.Bool("weather_lead") ? (float)Math.Clamp(FrameDt * 1.0, 0.008, 0.03) : 0;     // off only for tests
        float dx = MathF.Round(vx * lead), dy = MathF.Round(vy * lead);
        return (r.Left + dx, r.Top + dy, r.Right + dx, r.Bottom + dy);
    }
}
