using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

/// <summary>Palettes for every window, menu and speech bubble: "Cozy" for pixel art, "Warm" for painted, each in
/// light and dark. "auto" follows Windows' own light/dark app setting.</summary>
public static class Look
{
    public sealed class Pal
    {
        public string Name;
        public bool Dark;
        public Color Bg, Card, Card2, Line, Ink, Muted, Accent, AccentInk, Accent2, Soft, Food, Water, Energy, Heart, Track, Danger, Shadow;
    }

    static Pal P(string name, bool dark, params string[] c) => new()
    {
        Name = name, Dark = dark, Bg = new(c[0]), Card = new(c[1]), Card2 = new(c[2]), Line = new(c[3]), Ink = new(c[4]),
        Muted = new(c[5]), Accent = new(c[6]), AccentInk = new(c[7]), Accent2 = new(c[8]), Soft = new(c[9]), Food = new(c[10]),
        Water = new(c[11]), Energy = new(c[12]), Heart = new(c[13]), Track = new(c[14]), Danger = new(c[15]), Shadow = new(c[16]),
    };

    static readonly Dictionary<string, Pal> Light = new()
    {
        ["pixel"] = P("Cozy", false, "#f7f1e6", "#fffdf8", "#f1e8d8", "#e6dac5", "#2b2430", "#8b8091", "#e2763f", "#ffffff", "#4f9a6a",
                      "#fbe3d3", "#e8a33c", "#4f9be0", "#69c26b", "#d9506e", "#ece2d0", "#c94a4a", "#e9dfcd"),
        ["painted"] = P("Warm", false, "#f1efe7", "#fdfcf8", "#e9e6da", "#dcd8c8", "#2c2a26", "#878274", "#b8643d", "#ffffff", "#6d8f5b",
                        "#f2dfd3", "#d99a45", "#5b93c9", "#79a85f", "#c4546a", "#e3dfd2", "#b84a3e", "#e0dccd"),
    };
    static readonly Dictionary<string, Pal> DarkP = new()
    {
        ["pixel"] = P("Cozy", true, "#1c1a20", "#25222a", "#302c36", "#3a3541", "#f4ede3", "#a59cab", "#ef8a55", "#1c1a20", "#6fbf8a",
                      "#4a3127", "#f0b04d", "#62acee", "#7bd27c", "#ec6784", "#38333f", "#ee6b6b", "#121015"),
        ["painted"] = P("Warm", true, "#1a1b18", "#232420", "#2d2e29", "#393a33", "#eeebe1", "#a19d8f", "#d9845a", "#1a1b18", "#93b57f",
                        "#45302a", "#e6aa58", "#73a7da", "#8fbe75", "#e0718a", "#34352f", "#e06a5c", "#111210"),
    };

    public static readonly Dictionary<string, (Color fill, Color edge, Color text)> BubbleLight = new()
    {
        ["pixel"] = (new("#fffdf6"), new("#231f26"), new("#231f26")),
        ["painted"] = (new("#fdf9f1"), new("#3a332d"), new("#2c2a26")),
    };
    public static readonly Dictionary<string, (Color fill, Color edge, Color text)> BubbleDark = new()
    {
        ["pixel"] = (new("#25222a"), new("#f4ede3"), new("#f4ede3")),
        ["painted"] = (new("#262722"), new("#d9d4c4"), new("#eeebe1")),
    };

    public static bool IsDark;
    public static string Mode = "auto";
    public static event Action Changed;

    public static string Style => Settings.Str("style", "painted") == "painted" ? "painted" : "pixel";
    public static Pal T => (IsDark ? DarkP : Light)[Style];
    public static (Color fill, Color edge, Color text) Bubble => (IsDark ? BubbleDark : BubbleLight)[Style];

    /// <summary>Is Windows set to dark mode for apps? (Settings > Personalisation > Colours.)</summary>
    public static bool SystemDark()
    {
        if (!OperatingSystem.IsWindows()) return false;
        try
        {
            using var k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
            return k?.GetValue("AppsUseLightTheme") is int v && v == 0;
        }
        catch { return false; }
    }

    /// <summary>Returns true if light/dark actually changed.</summary>
    public static bool Apply(string mode)
    {
        bool dark = mode == "auto" ? SystemDark() : mode == "dark";
        bool changed = dark != IsDark;
        Mode = mode;
        IsDark = dark;
        return changed;
    }

    public static void Restyle() => Changed?.Invoke();

    public static Color Shade(Color c, float amt) => amt >= 0 ? c.Lerp(Colors.White, amt) : c.Lerp(Colors.Black, -amt);

    static Font ui, uiBold, title;
    /// <summary>Windows' own UI font (Segoe UI), or Godot's built-in one elsewhere.</summary>
    public static Font UiFont => ui ??= Sys(400);
    public static Font Bold => uiBold ??= Sys(700);
    public static Font Title => title ??= Sys(700, true);

    static Font Sys(int weight, bool display = false)
    {
        var f = new SystemFont
        {
            FontNames = display ? new[] { "Segoe UI Variable Display", "Segoe UI", "Noto Sans", "DejaVu Sans" }
                                : new[] { "Segoe UI Variable Text", "Segoe UI", "Noto Sans", "DejaVu Sans" },
            FontWeight = weight,
            Antialiasing = TextServer.FontAntialiasing.Lcd,
            Hinting = TextServer.Hinting.Light,
        };
        return f;
    }

    /// <summary>Points (as Tk counts them) to pixels.</summary>
    public static int Pt(float pt) => (int)Math.Round(pt * 96 / 72f * App.Dpi);
}
