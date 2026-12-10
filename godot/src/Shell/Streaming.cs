using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Godot;

namespace DesktopPests;

/// <summary>For streaming and sharing your screen.
/// <para>Streamer mode: your to-do text stays out of the speech bubbles, and the Den and the other windows with
/// your settings and lists in them are left out of captures (OBS, screen sharing, screenshots) while you still
/// see them.</para>
/// <para>Hide from screen sharing: nothing, only those private windows, or everything (only you see the pests).</para>
/// <para>During calls: while the camera or microphone is in use (a call or meeting), the music and sounds fade,
/// or the pests settle down too. Windows notes which apps are using them; only "in use now or not" is read, and
/// streaming apps (OBS and the like) don't count as a call.</para>
/// <para>Twitch chat: viewers can type !pet, !feed, !crows and !vibe. Chat is read anonymously (no sign-in, nothing
/// is posted), with cooldowns so a busy chat can't take over.</para></summary>
public sealed class Streaming
{
    readonly App app;
    double captureAt, callAt;
    public bool InCall { get; private set; }

    public Streaming(App app) { this.app = app; }

    public static bool StreamerMode => Settings.Bool("streamer_mode");

    /// <summary>What a speech bubble may say about one of your tasks.</summary>
    public static string Task(string task) => StreamerMode ? "that task" : task;

    /// <summary>"off", "sound" (music and sounds fade) or "all" (the pests settle down too).</summary>
    static string CallMode => Settings.Str("calls_calm", "sound");
    public bool CallQuietSound => InCall && CallMode != "off";
    public bool CallQuietAll => InCall && CallMode == "all";

    /// <summary>"none", "private" (the Den and dialogs) or "all" (every window of ours).</summary>
    public static string CapturePolicy => StreamerMode && Settings.Str("capture_hide", "none") == "none" ? "private" : Settings.Str("capture_hide", "none");

    public void Tick(double now)
    {
        if (now >= captureAt) { captureAt = now + 1.5; ApplyCapture(); }
        if (now >= callAt)
        {
            callAt = now + 3;
            bool was = InCall;
            InCall = CallMode != "off" && Win32.CameraOrMicInUse();
            if (InCall != was)
            {
                Main.Event(InCall ? "call started: quiet" : "call over");
                if (InCall && CallQuietAll) foreach (var c in app.Critters.Values) c.Bubble.Hush();
            }
        }
        Chat?.Drain(this);
        if (Chat == null && Settings.Bool("twitch_on") && Settings.Str("twitch_channel", "").Trim().Length > 0) StartChat();
        else if (Chat != null && (!Settings.Bool("twitch_on") || Chat.Channel != Settings.Str("twitch_channel", "").Trim().TrimStart('#').ToLowerInvariant())) StopChat();
    }

    /// <summary>Leaves our windows out of captures, or puts them back, by the setting. Checked every couple of
    /// seconds so new windows (a dialog just opened) follow it too.</summary>
    void ApplyCapture()
    {
        if (!Win32.IsWindows) return;
        string policy = CapturePolicy;
        foreach (var h in Win32.OwnTopWindows(app.OwnPid))
        {
            bool isPrivate = (Win32.GetExStyle(h) & Win32.WS_EX_APPWINDOW) != 0;        // the Den and dialogs have a taskbar button
            bool hide = policy == "all" || (policy == "private" && isPrivate);
            Win32.SetExcludedFromCapture(h, hide);
        }
    }

    public object Status() => new Dictionary<string, object>
    {
        ["streamer_mode"] = StreamerMode, ["capture"] = CapturePolicy, ["in_call"] = InCall,
        ["excluded"] = Win32.OwnTopWindows(app.OwnPid).Count(Win32.ExcludedFromCapture),
        ["chat"] = Chat == null ? null : new Dictionary<string, object> { ["channel"] = Chat.Channel, ["state"] = Chat.State, ["seen"] = Chat.Seen, ["commands"] = Chat.Commands },
    };

    // ---------------------------------------------------------------- Twitch chat
    public TwitchChat Chat { get; private set; }
    readonly Dictionary<string, double> userCooldown = new(), cmdCooldown = new();

    void StartChat()
    {
        Chat = new TwitchChat(Settings.Str("twitch_channel", ""));
        Chat.Start();
    }

    void StopChat()
    {
        Chat?.Stop();
        Chat = null;
    }

    public void Stop() => StopChat();

    static readonly Dictionary<string, double> CommandGap = new() { ["pet"] = 4, ["feed"] = 20, ["crows"] = 300, ["vibe"] = 60 };

    /// <summary>A chat message (main thread): a command we know, if it's switched on and off cooldown.</summary>
    internal void OnChat(string user, string text)
    {
        if (!text.StartsWith('!')) return;
        string cmd = text[1..].Split(' ', 2)[0].ToLowerInvariant();
        if (!CommandGap.ContainsKey(cmd) || !(Settings.Obj("twitch_commands")[cmd]?.GetValue<bool>() ?? true)) return;
        if (app.Snoozed() || app.Quitting) return;
        double now = Clock.Now;
        if (userCooldown.TryGetValue(user, out var u) && now < u) return;
        if (cmdCooldown.TryGetValue(cmd, out var c) && now < c) return;
        if (!Run(cmd, user)) return;
        userCooldown[user] = now + 15;
        cmdCooldown[cmd] = now + CommandGap[cmd];
        if (Chat != null) Chat.Commands++;
        Main.Event($"chat !{cmd} from {user}");
    }

    bool Run(string cmd, string user)
    {
        var pests = app.Critters.Values.Where(p => p.Departing == null && !p.Hidden && p.ShySince == null).ToList();
        string who = user.Length > 20 ? user[..20] : user;
        switch (cmd)
        {
            case "pet":
            {
                if (pests.Count == 0) return false;
                var p = Rng.Pick(pests.ToArray());
                p.Petted();
                p.Say($"thanks, {who}! ♥", 3, force: true);
                return true;
            }
            case "feed":
            {
                if (pests.Count == 0 || app.ItemMeta.Count == 0) return false;
                var p = Rng.Pick(pests.ToArray());
                string item = Rng.Pick(app.ItemMeta.Select(kv => kv.Key).ToArray());
                var a = p.Area;
                float x = Math.Clamp(p.Center().X + Rng.U(-180, 180), a.L + 40, a.R - 80);
                if (app.DropSnack(item, x, a.T + a.H * 0.45f, gift: true) == null) return false;
                p.Say($"{who} brought {app.ItemLabel(item)}!", 3, force: true);
                return true;
            }
            case "crows":
            {
                var crow = pests.FirstOrDefault(p => p.Id == "crow");
                if (crow == null) return false;
                app.CommitMurder(crow);
                return true;
            }
            case "vibe":
            {
                if (!app.Music.Playing) return false;
                string name = app.Music.StepStyle(+1);
                if (pests.Count > 0) Rng.Pick(pests.ToArray()).Say($"{who} picked {name}", 3, force: true);
                return true;
            }
        }
        return false;
    }
}

/// <summary>Reads one Twitch channel's chat, anonymously (Twitch lets anyone read public chat as a "justinfan"
/// guest), on a background thread; messages are handed to the main thread. Reconnects on its own.</summary>
public sealed class TwitchChat
{
    public readonly string Channel;
    public string State = "starting";
    public long Seen;
    public int Commands;
    readonly ConcurrentQueue<(string user, string text)> inbox = new();
    readonly CancellationTokenSource stop = new();

    public TwitchChat(string channel) { Channel = channel.Trim().TrimStart('#').ToLowerInvariant(); }

    public void Start() => Task.Run(Loop);
    public void Stop() { stop.Cancel(); }

    internal void Drain(Streaming s)
    {
        int n = 0;
        while (n++ < 20 && inbox.TryDequeue(out var m)) s.OnChat(m.user, m.text);
    }

    async Task Loop()
    {
        int backoff = 2;
        while (!stop.IsCancellationRequested)
        {
            try
            {
                using var ws = new ClientWebSocket();
                State = "connecting";
                await ws.ConnectAsync(new Uri("wss://irc-ws.chat.twitch.tv:443"), stop.Token);
                await Send(ws, "CAP REQ :twitch.tv/tags");
                await Send(ws, $"NICK justinfan{Random.Shared.Next(10000, 99999)}");
                await Send(ws, $"JOIN #{Channel}");
                State = "joining";
                backoff = 2;
                var buf = new byte[16384];
                var sb = new StringBuilder();
                while (ws.State == WebSocketState.Open && !stop.IsCancellationRequested)
                {
                    var r = await ws.ReceiveAsync(buf, stop.Token);
                    if (r.MessageType == WebSocketMessageType.Close) break;
                    sb.Append(Encoding.UTF8.GetString(buf, 0, r.Count));
                    if (!r.EndOfMessage) continue;
                    foreach (var line in sb.ToString().Split("\r\n", StringSplitOptions.RemoveEmptyEntries)) await Handle(ws, line);
                    sb.Clear();
                }
            }
            catch (OperationCanceledException) { break; }
            catch (Exception e) { State = "offline: " + e.GetType().Name; }
            if (stop.IsCancellationRequested) break;
            State = "reconnecting";
            try { await Task.Delay(TimeSpan.FromSeconds(backoff), stop.Token); } catch { break; }
            backoff = Math.Min(60, backoff * 2);
        }
        State = "stopped";
    }

    async Task Handle(ClientWebSocket ws, string line)
    {
        if (line.StartsWith("PING")) { await Send(ws, "PONG" + line[4..]); return; }
        // @tags :user!user@user.tmi.twitch.tv PRIVMSG #channel :text
        string rest = line, tags = "";
        if (rest.StartsWith('@')) { int sp = rest.IndexOf(' '); tags = rest[1..sp]; rest = rest[(sp + 1)..]; }
        var parts = rest.Split(' ', 4);
        if (parts.Length >= 3 && parts[1] == "JOIN") { State = "connected"; return; }
        if (parts.Length >= 3 && parts[1] == "366") { State = "connected"; return; }      // end of the names list: joined
        if (parts.Length < 4 || parts[1] != "PRIVMSG") return;
        Seen++;
        string text = parts[3].StartsWith(':') ? parts[3][1..] : parts[3];
        string user = parts[0].TrimStart(':').Split('!')[0];
        foreach (var t in tags.Split(';'))
            if (t.StartsWith("display-name=") && t.Length > 13) user = t[13..];
        if (text.StartsWith('!')) inbox.Enqueue((user, text.Trim()));
    }

    static Task Send(ClientWebSocket ws, string line) =>
        ws.SendAsync(Encoding.UTF8.GetBytes(line + "\r\n"), WebSocketMessageType.Text, true, CancellationToken.None);
}
