using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using Godot;

namespace DesktopPests;

/// <summary>"Copy diagnostics" (Settings > Help): where the monitors are and how they're scaled, and where each
/// overlay window really is against where the app thinks it is, as text to paste into a bug report. Positions and
/// sizes only: no window titles, no file paths, nothing of yours.</summary>
public static class Diag
{
    public static string Text(App app)
    {
        var d = new Dictionary<string, object>
        {
            ["version"] = $"{App.Version}, build {Updater.Build}, from {App.Distribution}",
            ["os"] = OS.GetName() + " " + OS.GetVersion(),
            ["overlay_dpi"] = Settings.Str("overlay_dpi", "stretched") + (Win32.ThreadPerMonitor ? " (whole thread)" : ""),
            ["monitors_setting"] = Settings.Str("monitors"),
            ["app_monitors"] = app.Monitors.Select(m => new[] { m.L, m.T, m.R, m.B }).ToList(),
            ["windows_dpi"] = Win32.DpiInfo(app.Ovs.List.Count > 0 ? app.Ovs.List[0].Hwnd : IntPtr.Zero),
            ["godot_screens"] = Enumerable.Range(0, DisplayServer.GetScreenCount()).Select(i => new
            {
                pos = new[] { DisplayServer.ScreenGetPosition(i).X, DisplayServer.ScreenGetPosition(i).Y },
                size = new[] { DisplayServer.ScreenGetSize(i).X, DisplayServer.ScreenGetSize(i).Y },
                dpi = DisplayServer.ScreenGetDpi(i), scale = DisplayServer.ScreenGetScale(i),
                primary = i == DisplayServer.GetPrimaryScreen(),
            }).ToList(),
            ["overlays"] = app.Ovs.List.Select(ov =>
            {
                Win32.RECT r = default;
                bool have = Win32.IsWindows && Win32.WindowRect(ov.Hwnd, out r);
                var cs = Win32.ClientSize(ov.Hwnd);
                return new Dictionary<string, object>
                {
                    ["area"] = new[] { ov.Area.L, ov.Area.T, ov.Area.R, ov.Area.B },
                    ["real_rect"] = have ? new[] { r.Left, r.Top, r.Right, r.Bottom } : null,
                    ["real_client"] = new[] { cs.w, cs.h },
                    ["window_dpi"] = Win32.WindowDpi(ov.Hwnd),
                    ["godot_pos"] = new[] { ov.Win.Position.X, ov.Win.Position.Y },
                    ["godot_size"] = new[] { ov.Win.Size.X, ov.Win.Size.Y },
                    ["godot_screen"] = ov.Win.CurrentScreen,
                    ["origin"] = new[] { ov.Origin.X, ov.Origin.Y },
                    ["scale"] = new[] { ov.Scale.X, ov.Scale.Y },
                    ["shown"] = new[] { ov.Win.Visible, Win32.IsWindows && ov.Hwnd != IntPtr.Zero && Win32.IsWindowVisible(ov.Hwnd) },
                    ["pests_here"] = app.Critters.Values.Where(c => c.Area == ov.Area).Select(c => $"{c.Id} {c.State} at {Math.Round(c.X)},{Math.Round(c.Y)}{(c.Hidden ? " (hidden)" : "")}").ToList(),
                };
            }).ToList(),
        };
        var sb = new System.Text.StringBuilder("Desktop Pests diagnostics\n");
        foreach (var (k, v) in d)
        {
            if (v is System.Collections.IList list && k != "windows_dpi")
                for (int i = 0; i < list.Count; i++) sb.AppendLine($"{k}[{i}]: {JsonSerializer.Serialize(list[i])}");
            else sb.AppendLine($"{k}: {JsonSerializer.Serialize(v)}");
        }
        return sb.ToString();
    }
}
