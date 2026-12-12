using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Godot;

namespace DesktopPests;

/// <summary>Crash reports, for testers to send in. Two kinds:
///  * an error the app couldn't recover from (an unhandled .NET exception): written straight away;
///  * the app ending without shutting down properly (the engine crashed, or it was killed): noticed at the next
///    start, because the "running" marker it leaves while open is still there.
/// A report is a text file in the settings folder's "crashes" folder: what happened, the app's version and
/// copy, Windows and graphics versions, a few settings (style, size, weather mode; no town, no notes, no
/// to-dos), and the last lines of the app's own error log and Godot's log. Nothing is sent anywhere: Settings >
/// Help shows them, copies one, or opens the folder, and it's up to you whether to send it.</summary>
public static class Crash
{
    public static string Dir => Path.Combine(Settings.Dir, "crashes");
    static string Marker => Path.Combine(Settings.Dir, "running.marker");
    /// <summary>Set at start if the last session ended without shutting down (its report's path).</summary>
    public static string LastUnclean;

    public static void Start()
    {
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Write("An error the app couldn't recover from", e.ExceptionObject as Exception);
        TaskScheduler.UnobservedTaskException += (_, e) => { Log.Error("background task: " + e.Exception); e.SetObserved(); };
        try
        {
            if (File.Exists(Marker)) pendingWhen = File.ReadAllText(Marker).Trim();
            Directory.CreateDirectory(Settings.Dir);
            File.WriteAllText(Marker, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"));
        }
        catch { }
    }

    static string pendingWhen;

    /// <summary>Once the settings are loaded (so the report can say how things were set up): the report for a
    /// last session that didn't shut down.</summary>
    public static void SettingsLoaded()
    {
        if (pendingWhen == null) return;
        LastUnclean = Write($"The last session (started {pendingWhen}) ended without shutting down: it crashed, froze and was closed, or the PC lost power", null);
        pendingWhen = null;
    }

    /// <summary>A clean shutdown: no report next time.</summary>
    public static void Stop() { try { File.Delete(Marker); } catch { } }

    public static string[] Reports()
    {
        try { return Directory.Exists(Dir) ? Directory.GetFiles(Dir, "crash-*.txt").OrderByDescending(f => f).ToArray() : Array.Empty<string>(); }
        catch { return Array.Empty<string>(); }
    }

    public static string Write(string what, Exception e)
    {
        try
        {
            Directory.CreateDirectory(Dir);
            var sb = new StringBuilder();
            sb.AppendLine("Desktop Pests crash report");
            sb.AppendLine(what + ".");
            sb.AppendLine($"When: {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
            sb.AppendLine($"Version: {App.Version}, build {Updater.Build}, from {App.Distribution}");
            sb.AppendLine($"System: {OS.GetName()} {OS.GetVersion()}, {OS.GetProcessorName()} ({OS.GetProcessorCount()} threads), {System.Environment.WorkingSet / 1048576} MB in use");
            try { sb.AppendLine($"Graphics: {RenderingServer.GetVideoAdapterName()} ({RenderingServer.GetVideoAdapterVendor()}), {RenderingServer.GetCurrentRenderingDriverName()} {RenderingServer.GetVideoAdapterApiVersion()}"); } catch { }
            try { sb.AppendLine($"Monitors: {DisplayServer.GetScreenCount()} ({string.Join(", ", Enumerable.Range(0, DisplayServer.GetScreenCount()).Select(i => $"{DisplayServer.ScreenGetSize(i).X}x{DisplayServer.ScreenGetSize(i).Y} @ {DisplayServer.ScreenGetScale(i):0.##}x"))})"); } catch { }
            sb.AppendLine($"Settings: style {Settings.Str("style")}, size {Settings.Str("size")}, weather {Settings.Str("weather")}, " +
                          $"{(Settings.Bool("weather_front") ? "in front of" : "behind")} windows, music {(Settings.Bool("music") ? "on" : "off")}, " +
                          $"pests {string.Join(" ", (Settings.S["pests"] as System.Text.Json.Nodes.JsonArray)?.Select(n => n?.ToString()) ?? Array.Empty<string>())}");
            if (e != null) { sb.AppendLine(); sb.AppendLine("The error:"); sb.AppendLine(e.ToString()); }
            Tail(sb, "The app's error log (last lines)", Path.Combine(Settings.Dir, "error.log"), 40);
            Tail(sb, "Godot's log (last lines)", Path.Combine(OS.GetUserDataDir(), "logs", "godot.log"), 60);
            string path = Path.Combine(Dir, $"crash-{DateTime.Now:yyyyMMdd-HHmmss}.txt");
            File.WriteAllText(path, sb.ToString());
            foreach (var old in Reports().Skip(10)) { try { File.Delete(old); } catch { } }      // keep the newest ten
            return path;
        }
        catch { return null; }
    }

    static void Tail(StringBuilder sb, string title, string path, int lines)
    {
        try
        {
            if (!File.Exists(path)) return;
            using var fs = new FileStream(path, FileMode.Open, System.IO.FileAccess.Read, FileShare.ReadWrite);
            using var r = new StreamReader(fs);
            var all = r.ReadToEnd().Split('\n');
            sb.AppendLine();
            sb.AppendLine(title + ":");
            foreach (var l in all.Skip(Math.Max(0, all.Length - lines))) sb.AppendLine(l.TrimEnd());
        }
        catch { }
    }
}
