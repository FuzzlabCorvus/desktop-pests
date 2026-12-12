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
            if (File.Exists(Marker))
            {
                var lines = File.ReadAllLines(Marker);
                pendingWhen = lines.FirstOrDefault()?.Trim();
                pendingLast = string.Join("\n", lines.Skip(1));                 // how it was doing at its last heartbeat
            }
            Directory.CreateDirectory(Settings.Dir);
            started = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
            File.WriteAllText(Marker, started);
        }
        catch { }
        new System.Threading.Thread(Watchdog) { IsBackground = true, Name = "watchdog", Priority = System.Threading.ThreadPriority.BelowNormal }.Start();
    }

    // ---- the heartbeat: the frame says it's alive (and which part it's in); a watchdog thread notices if it stops,
    // and keeps the marker up to date, so a report can say whether the app froze, and where, or just vanished.
    static string started, pendingLast;
    static long beatAt = -1;                       // System.Environment.TickCount64 of the last frame
    public static volatile string Phase = "starting";
    public static volatile float Fps;

    /// <summary>Called at the start of every frame.</summary>
    public static void Beat(float fps) { beatAt = System.Environment.TickCount64; Fps = fps; }

    static void Watchdog()
    {
        bool stalled = false;
        while (true)
        {
            System.Threading.Thread.Sleep(2000);
            try
            {
                long b = System.Threading.Interlocked.Read(ref beatAt);
                if (b < 0 || started == null) continue;
                double since = (System.Environment.TickCount64 - b) / 1000.0;
                var p = System.Diagnostics.Process.GetCurrentProcess();
                string state = $"Last heartbeat: {DateTime.Now.AddSeconds(-since):HH:mm:ss}, in: {Phase}, {Fps:0} fps, " +
                               $"memory {p.WorkingSet64 / 1048576} MB ({GC.GetTotalMemory(false) / 1048576} MB .NET), {p.HandleCount} handles, {p.Threads.Count} threads";
                File.WriteAllText(Marker, started + "\n" + state);
                if (since > 20 && !stalled)
                {
                    stalled = true;
                    Log.Error($"frozen: no frame for {since:0} s, in {Phase}");
                    WritePlain($"The app stopped responding (no frame for {since:0} seconds) while in: {Phase}", state);
                }
                else if (since < 5 && stalled) { stalled = false; Log.Error("unfrozen: frames again"); }
            }
            catch { }
        }
    }

    /// <summary>A report written from the watchdog thread: only what's safe to read off the main thread.</summary>
    static void WritePlain(string what, string state)
    {
        try
        {
            Directory.CreateDirectory(Dir);
            var sb = new StringBuilder();
            sb.AppendLine("Desktop Pests crash report");
            sb.AppendLine(what + ".");
            sb.AppendLine($"When: {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
            sb.AppendLine($"Version: {App.Version}, build {Updater.Build}");
            sb.AppendLine($"System: {System.Runtime.InteropServices.RuntimeInformation.OSDescription}, {System.Environment.ProcessorCount} threads");
            sb.AppendLine(state);
            Tail(sb, "The app's error log (last lines)", Path.Combine(Settings.Dir, "error.log"), 40);
            Tail(sb, "Godot's log (last lines)", Path.Combine(OS.GetUserDataDir(), "logs", "godot.log"), 80);
            File.WriteAllText(Path.Combine(Dir, $"crash-{DateTime.Now:yyyyMMdd-HHmmss}.txt"), sb.ToString());
        }
        catch { }
    }

    static string pendingWhen;

    /// <summary>Once the settings are loaded (so the report can say how things were set up): the report for a
    /// last session that didn't shut down.</summary>
    public static void SettingsLoaded()
    {
        if (pendingWhen == null) return;
        LastUnclean = Write($"The last session (started {pendingWhen}) ended without shutting down: it crashed, froze and was closed, or the PC lost power", null, last: true);
        pendingWhen = null;
    }

    /// <summary>A clean shutdown: no report next time.</summary>
    public static void Stop() { try { File.Delete(Marker); } catch { } }

    public static string[] Reports()
    {
        try { return Directory.Exists(Dir) ? Directory.GetFiles(Dir, "crash-*.txt").OrderByDescending(f => f).ToArray() : Array.Empty<string>(); }
        catch { return Array.Empty<string>(); }
    }

    public static string Write(string what, Exception e, bool last = false)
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
            if (last && !string.IsNullOrEmpty(pendingLast)) sb.AppendLine(pendingLast);      // how that session was doing at the end
            if (e != null) { sb.AppendLine(); sb.AppendLine("The error:"); sb.AppendLine(e.ToString()); }
            Tail(sb, "The app's error log (last lines)", Path.Combine(Settings.Dir, "error.log"), 40);
            if (last)
            {
                // that session's state at its last heartbeat, and its own Godot log (this session has started a new
                // one; Godot keeps the earlier ones, dated)
                var logs = Path.Combine(OS.GetUserDataDir(), "logs");
                var prev = Directory.Exists(logs) ? new DirectoryInfo(logs).GetFiles("godot*.log").Where(f => f.Name != "godot.log")
                    .OrderByDescending(f => f.LastWriteTimeUtc).FirstOrDefault() : null;
                if (prev != null) Tail(sb, $"Godot's log from that session ({prev.Name}, last lines)", prev.FullName, 80);
            }
            else Tail(sb, "Godot's log (last lines)", Path.Combine(OS.GetUserDataDir(), "logs", "godot.log"), 60);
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
