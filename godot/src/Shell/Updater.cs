using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using Godot;

namespace DesktopPests;

/// <summary>Updates for copies downloaded from our own site ("direct"; Steam, the Microsoft Store and itch update
/// their own copies). About a minute after starting, then twice a day, it fetches a small file from the site
/// saying which build is newest. Nothing about you or your PC is sent: it's a plain download, like opening a web
/// page. If there's a newer build, it downloads it in the background and checks it three ways before using it:
/// the update file must carry FUZZLAB's signature (checked against the public key built into the app), the
/// download must come from the same site, and its size and SHA-256 must match what the signed file says. The new
/// files go in when you quit (or when you choose "Restart and update"): a small script waits for the app to
/// close, copies them over, and starts it again if you asked to restart.</summary>
public sealed class Updater
{
    /// <summary>The update file. Its signature is checked with PublicKey; the build it names must be on this host.</summary>
    public const string ManifestUrl = "https://desktoppests.fuzzlab.net/updates/latest.json";

    /// <summary>FUZZLAB's update-signing public key (ECDSA P-256, SubjectPublicKeyInfo, base64). Empty: updates
    /// are off - the app never installs anything it can't verify. tools/make_update_key.py makes the key pair;
    /// the private half only ever lives in the repo's UPDATE_SIGNING_KEY secret.</summary>
    public const string PublicKey = "";

    // tests only (--update-url=, --update-key=, --update-build=): a local server and a throwaway key
    static string Url => Main.Args.TryGetValue("update-url", out var u) ? u : ManifestUrl;
    static string Key => Main.Args.TryGetValue("update-key", out var k) ? k : PublicKey;

    readonly App app;
    double nextCheck = 60;
    bool busy;
    public string Status = "";
    public JsonObject Ready;               // the verified manifest of a build that's downloaded and unpacked
    string staged;                         // where it's unpacked, waiting to go in

    public Updater(App app) { this.app = app; }

    /// <summary>This copy's build number (build.txt next to the program, written by the release build), or 0.</summary>
    public static int Build
    {
        get
        {
            try
            {
                if (Main.Args.TryGetValue("update-build", out var tb) && int.TryParse(tb, out int t)) return t;
                var f = Path.Combine(Path.GetDirectoryName(OS.GetExecutablePath()) ?? "", "build.txt");
                return File.Exists(f) && int.TryParse(File.ReadAllText(f).Trim(), out int b) ? b : 0;
            }
            catch { return 0; }
        }
    }

    /// <summary>Why updates are off for this copy, or null if this copy updates itself.</summary>
    public static string Unavailable()
    {
        if (App.Distribution != "direct") return App.Distribution switch
        {
            "steam" => "Steam keeps this copy up to date.",
            "msstore" => "The Microsoft Store keeps this copy up to date.",
            "itch" => "The itch app keeps this copy up to date.",
            _ => "This copy is updated by the store it came from.",
        };
        if (!OperatingSystem.IsWindows() && !Main.Args.ContainsKey("update-url")) return "Automatic updates are Windows-only for now.";
        if (Key.Length == 0) return "Automatic updates aren't switched on in this build yet.";
        if (Build == 0) return "This is a test build; it doesn't update itself.";
        return null;
    }

    static string StageRoot => Path.Combine(OS.GetUserDataDir(), "update");

    public void Tick()
    {
        if (Main.Args.ContainsKey("update-url") && nextCheck > 3) nextCheck = 3;
        if (busy || Ready != null || Unavailable() != null || !Settings.Bool("auto_update")) return;
        if (Clock.Now < nextCheck) return;
        nextCheck = Clock.Now + 12 * 3600;
        CheckNow();
    }

    public void CheckNow()
    {
        if (busy || Unavailable() != null) return;
        busy = true;
        Status = "Checking...";
        Task.Run(async () =>
        {
            string result;
            try { result = await Check(); }
            catch (Exception e) { result = "Couldn't check: " + e.Message; Log.Error("update: " + e); }
            Callable.From(() => { Status = result; busy = false; if (Ready != null) Announce(); }).CallDeferred();
        });
    }

    async Task<string> Check()
    {
        var http = Forecast.Http;
        var manifestBytes = await http.GetByteArrayAsync(Url);
        var sig = Convert.FromBase64String((await http.GetStringAsync(Url + ".sig")).Trim());
        using (var ec = ECDsa.Create())
        {
            ec.ImportSubjectPublicKeyInfo(Convert.FromBase64String(Key), out _);
            if (!ec.VerifyData(manifestBytes, sig, HashAlgorithmName.SHA256, DSASignatureFormat.Rfc3279DerSequence))
                return "The update file's signature didn't check out, so it was ignored.";
        }
        var m = JsonNode.Parse(manifestBytes) as JsonObject ?? throw new InvalidDataException("not an object");
        int build = (int?)m["build"] ?? 0;
        string version = (string)m["version"] ?? "?";
        if (build <= Build) return $"Up to date (build {Build}).";
        var url = new Uri((string)m["url"] ?? throw new InvalidDataException("no url"));
        var home = new Uri(Url);
        if (url.Scheme != home.Scheme || url.Host != home.Host || url.Port != home.Port || (url.Scheme != "https" && !Main.Args.ContainsKey("update-url"))) return "The update file pointed somewhere unexpected, so it was ignored.";
        long size = (long?)m["size"] ?? 0;
        string sha = ((string)m["sha256"] ?? "").ToLowerInvariant();
        if (size <= 0 || size > 600_000_000 || sha.Length != 64) return "The update file was incomplete, so it was ignored.";

        Directory.CreateDirectory(StageRoot);
        foreach (var old in Directory.GetFileSystemEntries(StageRoot)) { try { if (Directory.Exists(old)) Directory.Delete(old, true); else File.Delete(old); } catch { } }
        string zip = Path.Combine(StageRoot, $"build-{build}.zip");
        using (var resp = await http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead))
        {
            resp.EnsureSuccessStatusCode();
            using var src = await resp.Content.ReadAsStreamAsync();
            using var dst = File.Create(zip);
            await src.CopyToAsync(dst);
        }
        var fi = new FileInfo(zip);
        string got;
        using (var fs = File.OpenRead(zip)) got = Convert.ToHexString(SHA256.HashData(fs)).ToLowerInvariant();
        if (fi.Length != size || got != sha) { File.Delete(zip); return "The download didn't match the signed update file, so it was thrown away."; }
        string dir = Path.Combine(StageRoot, $"build-{build}");
        ZipFile.ExtractToDirectory(zip, dir, overwriteFiles: true);
        File.Delete(zip);
        if (!File.Exists(Path.Combine(dir, "DesktopPests.exe"))) { Directory.Delete(dir, true); return "The update was missing the program, so it was thrown away."; }
        staged = dir;
        Ready = m;
        return $"Version {version} is downloaded and goes in when you quit.";
    }

    void Announce()
    {
        string v = (string)Ready?["version"] ?? "";
        app.Announce("update", new[] { $"psst. a new version ({v}) is ready. it goes in when you quit", $"update ready! ({v}) restart whenever" }, 20);
        app.Den.Refresh();
    }

    /// <summary>Called as the app shuts down: if a verified build is waiting, hand over to the install script.</summary>
    public void InstallOnExit(bool restart = false)
    {
        if (Ready == null || staged == null || !Directory.Exists(staged) || !OperatingSystem.IsWindows()) return;
        try
        {
            string target = Path.GetDirectoryName(OS.GetExecutablePath()) ?? "";
            string probe = Path.Combine(target, ".update-test");
            try { File.WriteAllText(probe, "x"); File.Delete(probe); }
            catch { Log.Error("update: the program's folder isn't writable; skipping"); return; }       // e.g. under Program Files
            string script = Path.Combine(StageRoot, "install.ps1");
            File.WriteAllText(script, string.Join("\r\n", new[]
            {
                "param([int]$Id, [string]$From, [string]$To, [int]$Restart)",
                "try { Wait-Process -Id $Id -Timeout 60 -ErrorAction SilentlyContinue } catch {}",
                "Start-Sleep -Milliseconds 500",
                "robocopy $From $To /E /R:5 /W:1 /NFL /NDL /NJH /NJS | Out-Null",
                "if ($LASTEXITCODE -lt 8) { Remove-Item -Recurse -Force $From }",
                "if ($Restart -eq 1) { Start-Process -FilePath (Join-Path $To 'DesktopPests.exe') }",
            }), Encoding.UTF8);
            var psi = new ProcessStartInfo("powershell.exe")
            {
                UseShellExecute = false, CreateNoWindow = true, WindowStyle = ProcessWindowStyle.Hidden,
            };
            foreach (var a in new[] { "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script,
                                      "-Id", System.Environment.ProcessId.ToString(), "-From", staged, "-To", target, "-Restart", restart ? "1" : "0" })
                psi.ArgumentList.Add(a);
            Process.Start(psi);
            Ready = null;
        }
        catch (Exception e) { Log.Error("update install: " + e); }
    }

    public void RestartAndUpdate()
    {
        restartWanted = true;
        app.Quit();
    }
    public bool restartWanted;
}
