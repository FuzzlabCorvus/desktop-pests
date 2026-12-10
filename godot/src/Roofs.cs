using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

/// <summary>Where falling things land: for every column of the overlay, the highest window top above the
/// ground (or the ground itself). Rebuilt every frame from the windows' positions, so rain stops on a window
/// the moment you move it.</summary>
public class Roofs
{
    public const int Col = 4;                       // pixels per column
    public float[] Top = Array.Empty<float>();
    public int[] Owner = Array.Empty<int>();        // which window (index into Rects) a column's roof belongs to; -1 = ground
    public readonly List<Rect2> Rects = new();      // windows in overlay coordinates, front to back
    public float Ground;
    public int Width;

    public void Resize(int width, float ground)
    {
        Width = width;
        Ground = ground;
        int n = width / Col + 2;
        if (Top.Length != n) { Top = new float[n]; Owner = new int[n]; }
    }

    /// <summary>Windows' screen rectangles (front to back) -> roof map. overlay = the overlay's own frame in the same
    /// coordinates; scale = overlay pixels per screen pixel.</summary>
    public void Rebuild(IList<Win32.RECT> screenRects, Win32.RECT overlay, Vector2 scale)
    {
        Rects.Clear();
        foreach (var r in screenRects)
            Rects.Add(new Rect2((r.Left - overlay.Left) * scale.X, (r.Top - overlay.Top) * scale.Y,
                                (r.Right - r.Left) * scale.X, (r.Bottom - r.Top) * scale.Y));
        Fill();
    }

    public void SetRects(IEnumerable<Rect2> rects)
    {
        Rects.Clear();
        Rects.AddRange(rects);
        Fill();
    }

    void Fill()
    {
        for (int i = 0; i < Top.Length; i++) { Top[i] = Ground; Owner[i] = -1; }
        for (int w = 0; w < Rects.Count; w++)
        {
            var r = Rects[w];
            if (r.Position.Y >= Ground - 2 || r.End.Y <= 0) continue;            // below the work area or off the top
            float t = Mathf.Max(r.Position.Y, -10000);
            int c0 = Mathf.Max(0, (int)(r.Position.X / Col)), c1 = Mathf.Min(Top.Length - 1, (int)(r.End.X / Col));
            for (int c = c0; c <= c1; c++)
                if (t < Top[c]) { Top[c] = t; Owner[c] = w; }
        }
    }

    public float At(float x)
    {
        int c = (int)(x / Col);
        if (c < 0 || c >= Top.Length) return Ground;
        return Top[c];
    }

    public int OwnerAt(float x)
    {
        int c = (int)(x / Col);
        return c < 0 || c >= Owner.Length ? -1 : Owner[c];
    }

    /// <summary>Is (x, y) under a roof, i.e. inside some window or below the ground?</summary>
    public bool Sheltered(float x, float y) => y > At(x) + 1;
}
