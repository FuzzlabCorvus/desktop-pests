using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;

namespace DesktopPests;

/// <summary>AMELIA's music engine (the AmbientAMY firmware on the AMY synthesizer, built as native/bin/amelia.dll).
/// See native/README.md. The library sits next to DesktopPests.exe in the exported game, and in native/bin when
/// running from the editor.</summary>
public static class AmeliaLib
{
    const string L = "amelia";
    static bool resolverSet;
    static bool? available;
    public static string LoadError;

    public static bool Available
    {
        get
        {
            if (available != null) return available.Value;
            SetResolver();
            try { available = amelia_block_size() > 0; }
            catch (Exception e) { available = false; LoadError = e.Message; Log.Error("AMELIA engine not loaded: " + e.Message); }
            return available.Value;
        }
    }

    static void SetResolver()
    {
        if (resolverSet) return;
        resolverSet = true;
        try
        {
            NativeLibrary.SetDllImportResolver(typeof(AmeliaLib).Assembly, (name, asm, path) =>
            {
                if (name != L) return IntPtr.Zero;
                string file = OperatingSystem.IsWindows() ? "amelia.dll" : OperatingSystem.IsMacOS() ? "libamelia.dylib" : "libamelia.so";
                string exeDir = Path.GetDirectoryName(Godot.OS.GetExecutablePath()) ?? "";
                foreach (var dir in new[] { exeDir, Godot.ProjectSettings.GlobalizePath("res://native/bin"), AppContext.BaseDirectory })
                {
                    var p = Path.Combine(dir, file);
                    if (File.Exists(p) && NativeLibrary.TryLoad(p, out var h)) return h;
                }
                return IntPtr.Zero;
            });
        }
        catch (InvalidOperationException) { }       // already set
    }

    [DllImport(L)] public static extern int amelia_block_size();
    [DllImport(L)] public static extern int amelia_sample_rate();
    [DllImport(L)] public static extern int amelia_start(uint seed, [MarshalAs(UnmanagedType.LPUTF8Str)] string settings);
    [DllImport(L)] public static extern int amelia_render(short[] interleaved, int frames);
    [DllImport(L)] public static extern void amelia_exec([MarshalAs(UnmanagedType.LPUTF8Str)] string line);
    [DllImport(L)] public static extern void amelia_room(float tempC, float rh);
    [DllImport(L)] public static extern void amelia_input(int n, float v);
    [DllImport(L)] public static extern float amelia_param([MarshalAs(UnmanagedType.LPUTF8Str)] string name);
    [DllImport(L)] static extern void amelia_state(out int key, out int mode, out int style, out int palette, out float bpm, byte[] name, int nameLen);
    [DllImport(L)] public static extern int amelia_palette_count();
    [DllImport(L)] static extern int amelia_palette_name(int i, byte[] buf, int len);
    [DllImport(L)] static extern int amelia_output(byte[] buf, int len);
    [DllImport(L)] public static extern void amelia_stop();
    [DllImport(L)] public static extern void amelia_shape(int synth, int what, float v);
    [DllImport(L)] public static extern void amelia_set_stream(int on);
    [DllImport(L)] public static extern int amelia_param_count();
    [DllImport(L)] static extern int amelia_param_name(int i, byte[] buf, int len);
    [DllImport(L)] public static extern float amelia_param_base([MarshalAs(UnmanagedType.LPUTF8Str)] string name);
    [DllImport(L)] public static extern void amelia_shape_reset();

    public static string ParamName(int i)
    {
        var b = new byte[64];
        return amelia_param_name(i, b, b.Length) == 1 ? Encoding.UTF8.GetString(b).TrimEnd('\0') : null;
    }

    /// <summary>Everything the engine has said since last time (a big read, for the Sound studio).</summary>
    public static string OutputAll()
    {
        var sb = new StringBuilder();
        var b = new byte[65536];
        for (int i = 0; i < 16; i++)
        {
            int n = amelia_output(b, b.Length);
            if (n <= 0) break;
            sb.Append(Encoding.UTF8.GetString(b, 0, n));
            if (n < b.Length - 1) break;
        }
        return sb.ToString();
    }
    [DllImport(L)] static extern int amelia_palette_settings(int i, byte[] buf, int len);
    [DllImport(L)] static extern int amelia_param_info([MarshalAs(UnmanagedType.LPUTF8Str)] string name, out float min, out float max, out float def, out int type, byte[] labels, int len);

    /// <summary>What choosing palette i sets, as (name, value) pairs.</summary>
    public static List<(string name, string value)> PaletteSettings(int i)
    {
        var b = new byte[2048];
        int n = amelia_palette_settings(i, b, b.Length);
        var o = new List<(string, string)>();
        foreach (var part in Encoding.UTF8.GetString(b, 0, Math.Max(0, n)).Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            var kv = part.Trim().Split(' ', 2);
            if (kv.Length == 2) o.Add((kv[0], kv[1]));
        }
        return o;
    }

    /// <summary>A setting's range, default and choice labels (null if there's no such setting).</summary>
    public static (float min, float max, float def, int type, string[] labels)? ParamInfo(string name)
    {
        var b = new byte[512];
        if (amelia_param_info(name, out var mn, out var mx, out var def, out var type, b, b.Length) == 0) return null;
        string l = Encoding.UTF8.GetString(b).TrimEnd('\0');
        return (mn, mx, def, type, l.Length > 0 ? l.Split('|') : Array.Empty<string>());
    }

    public static (int key, int mode, int style, int palette, float bpm, string name) State()
    {
        var b = new byte[64];
        amelia_state(out int k, out int m, out int s, out int p, out float bpm, b, b.Length);
        return (k, m, s, p, bpm, Str(b));
    }

    public static string PaletteName(int i)
    {
        var b = new byte[64];
        return amelia_palette_name(i, b, b.Length) != 0 ? Str(b) : "";
    }

    public static string Output()
    {
        var b = new byte[8192];
        int n = amelia_output(b, b.Length);
        return n > 0 ? Encoding.UTF8.GetString(b, 0, n) : "";
    }

    static string Str(byte[] b) { int n = Array.IndexOf(b, (byte)0); return Encoding.UTF8.GetString(b, 0, n < 0 ? b.Length : n); }

    public static readonly string[] Keys = { "C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B" };
    public static readonly string[] ModeNames = { "Phrygian", "Aeolian", "Dorian", "Mixolydian", "Ionian", "Lydian" };
    public static readonly string[] StyleNames = { "Ambient", "Groove", "Adventure", "Industrial", "Epic", "Glitch Hop", "Lo-Fi" };
    /// <summary>Scale steps of each mode (for sound effects in key with the music).</summary>
    public static readonly int[][] Modes = {
        new[] { 0, 1, 3, 5, 7, 8, 10 }, new[] { 0, 2, 3, 5, 7, 8, 10 }, new[] { 0, 2, 3, 5, 7, 9, 10 },
        new[] { 0, 2, 4, 5, 7, 9, 10 }, new[] { 0, 2, 4, 5, 7, 9, 11 }, new[] { 0, 2, 4, 6, 7, 9, 11 } };
}
