using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.Json.Nodes;
using Godot;

namespace DesktopPests;

/// <summary>The Sound studio: the AMELIA panel, connected to the app instead of to the ESP32, for designing the
/// app's palettes by ear. While it's switched on (a Den switch, not saved: it's a tool for the person making the
/// sounds), the app listens on this computer only (127.0.0.1, port 47800) for one WebSocket connection. Lines from
/// the panel go to AMELIA's console in the app, exactly as they would over USB, and everything AMELIA answers
/// (its status stream included) goes back. A few extra commands, "desk ...", work with Desktop Pests' palettes:
/// list them, save what's playing as one (by name), play one, delete one, or go back to the ones the app ships.</summary>
public sealed class Studio
{
    public const int Port = 47800;
    readonly App app;
    TcpServer server;
    WebSocketPeer peer;
    readonly List<WebSocketPeer> closing = new();
    bool open, trusted;
    public bool Enabled { get; private set; }
    public bool Connected => open;
    public string State => !Enabled ? "off" : open ? "connected" : server != null && server.IsListening() ? $"waiting on 127.0.0.1:{Port}" : "not listening";

    public Studio(App app) { this.app = app; }

    public void SetEnabled(bool on)
    {
        Enabled = on;
        if (!on) Stop();
        Main.Event("sound studio " + (on ? "on" : "off"));
    }

    void Stop()
    {
        if (open) { open = false; app.Music.StudioEnd(); }
        peer?.Close();
        peer = null;
        server?.Stop();
        server = null;
    }

    public void Tick()
    {
        if (!Enabled) return;
        if (server == null)
        {
            server = new TcpServer();
            var err = server.Listen(Port, "127.0.0.1");                // this computer only
            if (err != Error.Ok) { Log.Error($"sound studio: can't listen on {Port}: {err}"); server = null; Enabled = false; return; }
        }
        if (server.IsConnectionAvailable())
        {
            var tcp = server.TakeConnection();
            if (peer != null) { peer.Close(); if (open) { open = false; app.Music.StudioEnd(); } }  // one panel at a time: the newest
            peer = new WebSocketPeer { InboundBufferSize = 1 << 20, OutboundBufferSize = 4 << 20, MaxQueuedPackets = 8192 };
            trusted = false;
            if (peer.AcceptStream(tcp) != Error.Ok) peer = null;
        }
        for (int i = closing.Count - 1; i >= 0; i--)
        {
            closing[i].Poll();
            if (closing[i].GetReadyState() == WebSocketPeer.State.Closed) closing.RemoveAt(i);
        }
        if (peer == null) return;
        peer.Poll();
        var st = peer.GetReadyState();
        if (st == WebSocketPeer.State.Open)
        {
            int n = 0;
            while (peer != null && peer.GetAvailablePacketCount() > 0 && n++ < 200)
            {
                string text = Encoding.UTF8.GetString(peer.GetPacket());
                foreach (var line in text.Split('\n'))
                {
                    if (peer == null) break;
                    if (trusted) Handle(line.TrimEnd('\r'));
                    else Hello(line.TrimEnd('\r'));
                }
            }
            if (open) Send(AmeliaLib.OutputAll());
        }
        else if (st == WebSocketPeer.State.Closed)
        {
            peer = null;
            if (open) { open = false; app.Music.StudioEnd(); }
        }
    }

    /// <summary>The first thing a panel says is the token the app wrote into the page it opened. Any other page
    /// (a website trying localhost, say) gets nothing and is closed.</summary>
    void Hello(string line)
    {
        if (line == "desk hello " + Token)
        {
            trusted = true;
            if (!open) { open = true; app.Music.StudioBegin(); }
            Reply("ok hello from Desktop Pests");
            return;
        }
        Main.Event("sound studio: a page without the token was turned away");
        peer.Close(4003, "open the studio from the Pest Den");
        closing.Add(peer);          // polled until the goodbye has gone out
        peer = null;
    }

    /// <summary>A random word saved with the settings, written into every copy of the panel the app opens.</summary>
    public static string Token
    {
        get
        {
            string t = Settings.Str("studio_token");
            if (t.Length < 16)
            {
                var b = new byte[16];
                System.Security.Cryptography.RandomNumberGenerator.Fill(b);
                t = Convert.ToHexString(b).ToLowerInvariant();
                Settings.Set("studio_token", t);
                Settings.Save();
            }
            return t;
        }
    }

    /// <summary>Writes the panel (with this app's token) next to the settings and opens it in the browser.</summary>
    public static string OpenPanel(bool show = true)
    {
        using var s = typeof(Studio).Assembly.GetManifestResourceStream("DesktopPests.studio.AMELIA_Studio.html");
        if (s == null) { Log.Error("sound studio: the panel isn't in this build"); return null; }
        string html = new System.IO.StreamReader(s).ReadToEnd().Replace("__DESK_TOKEN__", Token);
        string path = System.IO.Path.Combine(Settings.Dir, "AMELIA_Studio.html");
        System.IO.File.WriteAllText(path, html);
        if (show) OS.ShellOpen(new Uri(path).AbsoluteUri);
        Main.Event("sound studio panel opened");
        return path;
    }

    void Send(string text)
    {
        if (peer == null || string.IsNullOrEmpty(text)) return;
        // in pieces: the settings list alone is tens of kilobytes
        const int chunk = 32 * 1024;
        for (int i = 0; i < text.Length; i += chunk)
        {
            int end = Math.Min(text.Length, i + chunk);
            int nl = text.LastIndexOf('\n', end - 1, end - i);
            if (end < text.Length && nl > i) end = nl + 1;
            peer.SendText(text[i..end]);
            i = end - chunk;
        }
    }

    void Reply(string line) => Send(line + "\n");

    void Handle(string line)
    {
        if (!line.StartsWith("desk", StringComparison.OrdinalIgnoreCase)) { AmeliaLib.amelia_exec(line); return; }
        var parts = line.Split(' ', 3, StringSplitOptions.RemoveEmptyEntries);
        string cmd = parts.Length > 1 ? parts[1].ToLowerInvariant() : "list";
        string arg = parts.Length > 2 ? parts[2].Trim() : "";
        try
        {
            switch (cmd)
            {
                case "list": List(); break;
                case "save": Save(arg); break;
                case "use": Use(arg); break;
                case "delete": Delete(arg); break;
                case "revert": DeskPalettes.Revert(); app.Music.PalettesChanged(); Reply("ok back to the palettes the app ships"); List(); break;
                default: Reply("? desk list | desk save NAME | desk use NAME | desk delete NAME | desk revert"); break;
            }
        }
        catch (Exception e) { Reply("? desk " + cmd + ": " + e.Message); Log.Error("studio: " + e); }
    }

    /// <summary>@D lines for the panel: each palette, then where they're saved.</summary>
    void List()
    {
        var all = DeskPalettes.All;
        var sb = new StringBuilder();
        for (int i = 0; i < all.Count; i++)
            sb.Append("@D ").Append(new JsonObject { ["i"] = i, ["name"] = all[i].Name, ["base"] = all[i].Base, ["n"] = all[i].Count }.ToJsonString()).Append('\n');
        sb.Append("@D file ").Append(DeskPalettes.UsingUserCopy ? DeskPalettes.UserPath : "(the app's own: nothing saved yet)").Append('\n');
        sb.Append("@D end\n");
        Send(sb.ToString());
    }

    int Find(string arg) => int.TryParse(arg, out var i) && i >= 0 && i < DeskPalettes.All.Count ? i : DeskPalettes.IndexOf(arg);

    void Use(string arg)
    {
        int i = Find(arg);
        if (i < 0) { Reply("? no palette called " + arg); return; }
        var e = DeskPalettes.All[i];
        AmeliaLib.amelia_exec($"palette {e.Base}");
        foreach (var (k, v) in e.Settings()) AmeliaLib.amelia_exec($"set {k} {v}");
        Reply($"ok playing {e.Name} ({AmeliaLib.PaletteName(e.Base)} with {e.Count} changes)");
    }

    void Delete(string arg)
    {
        int i = Find(arg);
        if (i < 0) { Reply("? no palette called " + arg); return; }
        if (DeskPalettes.All.Count <= 1) { Reply("? that's the last one"); return; }
        string name = DeskPalettes.All[i].Name;
        DeskPalettes.All.RemoveAt(i);
        string path = DeskPalettes.Save();
        app.Music.PalettesChanged();
        Reply($"ok deleted {name} ({path})");
        List();
    }

    // what a saved palette leaves out: the app sets these itself, they belong to the room or the moment, or a
    // modulation route drives them (route 1 pad.cut, 2 arp.cut, 3 arp.dens, 4 rev.lvl, 5 bell.dens, 6 tempo,
    // 7 air.lvl, 8 energy)
    static readonly HashSet<string> NotSaved = new() { "vol", "vol.max", "limit", "mute", "key", "mode", "tempo.all", "texture.lvl", "melody.lvl",
        "rhythm.lvl", "energy", "tempo", "pad.cut", "arp.cut", "arp.dens", "bell.dens", "rev.lvl", "air.lvl" };
    static bool Skip(string name) => NotSaved.Contains(name) || name.StartsWith("room.") || name.StartsWith("auto.");

    // where the app starts these (different from AMELIA's defaults); the rest start at AMELIA's
    static readonly Dictionary<string, float> DeskStart = new() { ["eq.lo"] = 0, ["eq.mid"] = 0, ["eq.hi"] = 0 };

    /// <summary>Saves what's playing as a palette: the AMELIA palette underneath, and every setting that differs
    /// from what that palette alone would give.</summary>
    void Save(string name)
    {
        if (name.Length == 0) { Reply("? desk save NAME"); return; }
        int fw = app.Music.FirmwarePaletteNow;
        // which settings a palette owns (resets to default when chosen): from AMELIA's palette list
        AmeliaLib.amelia_exec("palettes");
        string listing = AmeliaLib.OutputAll();
        Send(listing);                                                  // the panel asked nothing, but it's harmless
        var owned = new HashSet<string>();
        foreach (var l in listing.Split('\n'))
            if (l.StartsWith("@L owned ")) foreach (var n in l[9..].Split(',')) owned.Add(n.Trim());
        var paletteSays = AmeliaLib.PaletteSettings(fw).ToDictionary(kv => kv.name, kv => kv.value);

        var changes = new List<string>();
        int count = AmeliaLib.amelia_param_count();
        for (int i = 0; i < count; i++)
        {
            string p = AmeliaLib.ParamName(i);
            if (p == null || Skip(p)) continue;
            var info = AmeliaLib.ParamInfo(p);
            if (info == null) continue;
            float now = AmeliaLib.amelia_param_base(p);
            if (float.IsNaN(now)) continue;
            float expected = paletteSays.TryGetValue(p, out var sv) && float.TryParse(sv, NumberStyles.Float, CultureInfo.InvariantCulture, out var pv) ? pv
                : owned.Contains(p) ? info.Value.def
                : DeskStart.TryGetValue(p, out var ds) ? ds : info.Value.def;
            float tol = Math.Max(1e-4f, Math.Abs(info.Value.max - info.Value.min) * 1e-4f);
            if (Math.Abs(now - expected) > tol) changes.Add($"{p} {now.ToString("0.####", CultureInfo.InvariantCulture)}");
        }
        var entry = new DeskPalettes.Entry { Name = name, Base = fw, Set = string.Join(";", changes) };
        int at = DeskPalettes.IndexOf(name);
        if (at >= 0) DeskPalettes.All[at] = entry; else DeskPalettes.All.Add(entry);
        string path = DeskPalettes.Save();
        app.Music.PalettesChanged();
        Reply($"ok saved {name}: {AmeliaLib.PaletteName(fw)} with {changes.Count} changes -> {path}");
        if (changes.Count > 0) Reply("# " + entry.Set);
        List();
        Main.Event($"studio saved {name} ({changes.Count} changes)");
    }

    public object Status() => new Dictionary<string, object> { ["enabled"] = Enabled, ["state"] = State, ["palettes"] = DeskPalettes.All.Count, ["user_copy"] = DeskPalettes.UsingUserCopy };
}
