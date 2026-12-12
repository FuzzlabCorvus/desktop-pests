using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.Json;
using Godot;

namespace DesktopPests;

/// <summary>Starts the app. The main Godot window is only an anchor (1x1, off screen, never shown in the
/// taskbar); everything you see lives in one overlay window per monitor.
///
/// Test switches (after "--"): --status=path.json (a JSON report every half second), --quit-after=seconds,
/// --no-splash, --no-intro, --weather=rain|snow|..., --fake-window=x,y,w,h (a window the weather lands on,
/// for machines without real windows), --shot=path.png (save the first overlay after 4 s),
/// --pests=jimothy,crow (who comes out).</summary>
public partial class Main : Node2D
{
    public static readonly Dictionary<string, string> Args = new();
    App app;
    string statusPath, shotPath;
    double statusT, quitAfter = -1, life;
    bool shotDone;
    readonly List<string> events = new();
    public static Main I;

    public override void _Ready()
    {
        I = this;
        Tips.Init(GetTree());
        var cl = OS.GetCmdlineUserArgs();
        if (!cl.Any(a => a.StartsWith("--status")) || cl.Contains("--crash-reports")) Crash.Start();     // tests leave no reports (unless testing them)
        foreach (var a in OS.GetCmdlineUserArgs())
        {
            var kv = a.TrimStart('-').Split('=', 2);
            Args[kv[0]] = kv.Length > 1 ? kv[1] : "1";
        }
        statusPath = Args.GetValueOrDefault("status");
        shotPath = Args.GetValueOrDefault("shot");
        if (Args.TryGetValue("film", out var fd))           // tests: --film=DIR,from,seconds (run Godot with --fixed-fps)
        {
            var fp = fd.Split(',');
            filmDir = fp[0];
            filmFrom = double.Parse(fp[1], CultureInfo.InvariantCulture);
            filmFor = double.Parse(fp[2], CultureInfo.InvariantCulture);
            System.IO.Directory.CreateDirectory(filmDir);
            Clock.Film = 0;
        }
        if (Args.TryGetValue("quit-after", out var q)) quitAfter = double.Parse(q, CultureInfo.InvariantCulture);
        if (Tray.AlreadyRunning() && !Args.ContainsKey("status")) { GetTree().Quit(); return; }   // the running copy wakes up instead
        HideAnchor();
        if (Args.ContainsKey("no-intro")) App.StartupShow = false;
        if (Args.TryGetValue("fake-window", out var fw))
        {
            SkyLayer.FakeWindows = new();                     // "x,y,w,h;x,y,w,h": front to back
            int id = 1;
            foreach (var one in fw.Split(';'))
            {
                var p = one.Split(',').Select(v => float.Parse(v, CultureInfo.InvariantCulture)).ToArray();
                SkyLayer.FakeWindows.Add(((IntPtr)id++, p[0], p[1], p[0] + p[2], p[1] + p[3]));
            }
            Ledges.Fake = SkyLayer.FakeWindows;               // the birds perch on the same pretend windows
        }
        app = new App(this);
        if (Args.ContainsKey("no-splash") && app.Splash != null) app.Splash.Release();
        if (Args.TryGetValue("weather", out var wx)) { Settings.Set("weather", wx); app.Sky.Rebuild(); }
        if (Args.TryGetValue("music", out var mu)) { Settings.Set("music", mu != "0"); app.Music.Apply(); }
        if (Args.TryGetValue("music-style", out var ms)) { Settings.Set("music_style", ms); app.Music.Apply(); }
        if (Args.ContainsKey("music-advanced")) PestDen.advOpen = true;
        if (Args.TryGetValue("music-page", out var mp)) PestDen.musicPage = mp;
        if (Args.ContainsKey("studio")) app.Studio.SetEnabled(true);
        if (Args.ContainsKey("show-landing")) SkyLayer.ShowLanding = true;
        if (Args.TryGetValue("music-wav-at", out var mwa) && Args.ContainsKey("music-wav"))     // tests: record the music for N s
            app.After(double.Parse(mwa, CultureInfo.InvariantCulture), () => { app.Music.SaveRecording(Args["music-wav"]); Event("recorded"); });
        if (Args.ContainsKey("studio-write")) Studio.OpenPanel(false);       // tests: the panel file, not the browser
        if (Args.TryGetValue("pests", out var ps))
        {
            foreach (var id in app.Critters.Keys.ToList()) app.RemoveCritter(id);
            foreach (var id in ps.Split(',')) app.AddCritter(id, false);
        }
        GetWindow().CloseRequested += () => app.Quit();
        if (Args.TryGetValue("ui-audit", out var auditDir)) UiAudit.Run(app, this, auditDir);   // tests: every Den page, shot and checked
        if (Args.TryGetValue("open", out var what))          // tests: open a window straight away
            app.After(1.0, () =>
            {
                var parts = what.Split(':');
                switch (parts[0])
                {
                    case "den":
                        if (Args.TryGetValue("music-page", out var mp)) PestDen.musicPage = mp;      // tests: which Music sub-page
                        app.Den.Open(parts.Length > 1 ? parts[1] : null);
                        if (parts.Length > 2)                  // tests: scroll the page down (den:music:900)
                            app.After(1.5, () =>
                            {
                                foreach (var sc in GetTree().Root.FindChildren("*", "ScrollContainer", true, false).Cast<ScrollContainer>())
                                    sc.ScrollVertical = int.Parse(parts[2]);
                            });
                        break;
                    case "menu": app.OpenMenu(app.Primary.Cx > 0 ? new Vector2(app.Primary.Cx, app.Primary.B - 100) : Vector2.Zero, app.AnyCritter()); break;
                    case "about": AboutWindow.Open(app); break;
                    case "crash": app.After(2, () => throw new InvalidOperationException("test crash")); break;   // tests: an unhandled error
                    case "freeze": app.After(3, () => System.Threading.Thread.Sleep(25000)); break;      // tests: the main thread stops for a while
                    case "schedule":              // tests: the Tools page and the schedule's pop-up for the first entry
                        app.Den.Open("tools");
                        app.After(2, () => { if (app.Schedule.Items.Count > 0) app.Schedule.Alert(app.Schedule.Items[0], "heads up! {what} in {n} min".Replace("{n}", "5"), "in 5 min"); });
                        break;
                    case "stack":                 // tests: drop each pest onto the first one's head, one after another
                    {
                        var cs = app.Critters.Values.Where(c => !c.IsBird).ToList();
                        for (int k = 1; k < cs.Count; k++)
                        {
                            var top = cs[k];
                            app.After(4 + k * 1.2, () => { var b = cs[0]; top.Recall(); top.X = b.X; top.Y = b.Y - 260; top.Vx = top.Vy = 0; top.Anim.Play("dangle"); top.Go("fall"); });
                        }
                        break;
                    }
                    case "decor-sizes":           // tests: a few of each growing thing (they vary in size), the birdhouse and a bench
                        app.After(0.5, () =>
                        {
                            app.Decor.Clear();
                            foreach (var k in new[] { "tree", "tree", "tree", "pine", "pine", "bush", "bush", "sunflower", "sunflower", "sunflower", "mushrooms", "mushrooms", "birdhouse", "bench" }) app.Decor.Add(k);
                            float x = 40;
                            foreach (var pc in app.Decor.Pieces) { pc.X = x; pc.Win.Move(pc.X, pc.Win.Y); x += pc.Win.W * 0.78f; }
                            app.Decor.Reground();
                        });
                        break;
                    case "decor":                 // tests: one of every decoration along the taskbar
                        app.After(0.5, () =>
                        {
                            app.Decor.Clear();
                            foreach (var kv in app.Decor.Kinds) app.Decor.Add(kv.Key, kv.Key == "sign" ? "Pest Crossing" : "");
                            if (parts.Length > 1)       // decor:stack - three overlapping, the last sent to the back, the first in front of the pests
                            {
                                var ps = app.Decor.Pieces;
                                float x = 900;
                                for (int k = 0; k < 3; k++) { ps[k].X = x - 40 + k * 45; ps[k].Win.Move(ps[k].X, ps[k].Win.Y); }
                                app.Decor.ToBack(ps[2]);
                                ps[1].Front = true; app.Decor.ToFront(ps[1]);
                            }
                        });
                        break;
                    case "bag": app.After(0.5, app.Den.PopBag); break;
                    case "popouts":               // tests: the to-do list and the sticky note in their own windows
                        app.Den.Open("tools");
                        app.After(0.5, () => { app.Den.PopTodo(); app.Den.PopNote(); });
                        if (parts.Length > 1) app.After(1.5, () => app.Den.EditTodoForTest(int.Parse(parts[1])));
                        break;
                    case "place": PlaceWindow.Open(app); break;
                    case "special":               // tests: every pest's special move (--open=special[:id,id[@seconds]])
                    {
                        var spec = parts.Length > 1 ? parts[1].Split('@') : null;
                        var ids = spec != null && spec[0] != "" ? spec[0].Split(',') : null;
                        double t = spec is { Length: > 1 } ? double.Parse(spec[1], CultureInfo.InvariantCulture) : 1;
                        foreach (var c in app.Critters.Values.ToList())
                            if (ids == null || ids.Contains(c.Id)) { var cc = c; app.After(t, () => { if (cc.Id == "crow") app.CommitMurder(cc); else Specials.Do(app, cc); }); t += 0.3; }
                        break;
                    }
                    case "shuffle": app.After(2, () => app.Music.SetShuffle(true)); break;     // tests: the Shuffle button
                    case "diag": app.After(2, () => System.IO.File.WriteAllText("/tmp/diag.txt", Diag.Text(app))); break;   // tests
                    case "perch":                 // tests: every bird goes and sits on a window
                        app.After(2, () => { foreach (var c in app.Critters.Values.Where(c => c.IsBird)) app.Order(c, c.PerchOnWindow); });
                        break;
                    case "climb":                 // tests: the spider climbs and spins a web (--open=climb[:seconds])
                    {
                        double t = parts.Length > 1 ? double.Parse(parts[1], CultureInfo.InvariantCulture) : 1;
                        app.After(t, () => { if (app.Critters.TryGetValue("spider", out var sp)) app.Order(sp, () => { if (parts.Length > 2) sp.X = parts[2] == "left" ? 300 : app.Primary.R - 400; Climbing.Start(app, sp, asked: true); }); });
                        break;
                    }
                    case "segment-test":        // tests: press "Changes" on the Music tab, then measure "Sound" (it used to clip)
                    {
                        app.Den.Open("music");
                        app.After(2, () =>
                        {
                            var btns = GetTree().Root.FindChildren("*", "Button", true, false).Cast<Button>().ToList();
                            var changes = btns.FirstOrDefault(b => b.Text == "Changes" && b.ToggleMode);
                            var sound = btns.FirstOrDefault(b => b.Text == "Sound" && b.ToggleMode);
                            if (changes == null || sound == null) { Event("segment-test: buttons not found"); return; }
                            float before = sound.Size.X;
                            changes.ButtonPressed = true;
                            changes.EmitSignal(BaseButton.SignalName.Pressed);
                            app.After(1, () =>
                            {
                                var font = sound.GetThemeFont("font"); int fs = sound.GetThemeFontSize("font_size");
                                var sb = sound.GetThemeStylebox("normal");
                                float need = font.GetStringSize(sound.Text, HorizontalAlignment.Left, -1, fs).X + sb.ContentMarginLeft + sb.ContentMarginRight;
                                Event($"segment-test: Sound pressed={sound.ButtonPressed} width {before:0} -> {sound.Size.X:0}, needs {need:0}");
                            });
                        });
                        break;
                    }
                    case "chat-test":           // tests: chat commands as if from Twitch (no network), cooldowns included
                    {
                        app.After(2, () => app.Stream.OnChat("viewer1", "!pet"));
                        app.After(2.5, () => app.Stream.OnChat("viewer1", "!pet"));          // same viewer again: cooldown
                        app.After(3, () => app.Stream.OnChat("viewer2", "!feed"));
                        app.After(3.5, () => app.Stream.OnChat("viewer3", "!vibe"));
                        app.After(4, () => app.Stream.OnChat("viewer4", "!crows"));
                        app.After(4.5, () => app.Stream.OnChat("viewer5", "!vibe"));         // too soon after the last !vibe
                        app.After(5, () => app.Stream.OnChat("viewer6", "hello there"));     // not a command
                        app.After(5.5, () => { Settings.Obj("twitch_commands")["pet"] = false; app.Stream.OnChat("viewer7", "!pet"); });   // switched off
                        break;
                    }
                    case "vibes-test":          // tests: the shuffle, a time rule, taking over by hand, a focus rule, a preset's settings put back
                    {
                        string Snap() => $"style={Settings.Str("music_style")} playing={app.Music.ShortName()} reason={app.Music.Reason} pad.cut={Music.VoiceValue("pad", "cut")}";
                        Settings.Set("music_style", "1"); Settings.Set("music_shuffle", "10"); Settings.Set("music_shuffle_pool", "ambient");
                        app.Music.SetVoice("pad", "cut", 0.6);                     // your own setting, to see it come back after a preset
                        Settings.SetNode("music_presets", new System.Text.Json.Nodes.JsonArray { new System.Text.Json.Nodes.JsonObject { ["name"] = "Bright", ["style"] = "3", ["compose"] = "palette",
                            ["voice"] = new System.Text.Json.Nodes.JsonObject { ["pad"] = new System.Text.Json.Nodes.JsonObject { ["cut"] = 2.5 } }, ["tempo"] = 1.0, ["space"] = 0.5 } });
                        app.Music.Apply();
                        app.After(1, () => Event("start: " + Snap()));
                        app.After(10, () =>
                        {
                            var now = DateTime.Now;
                            Music.Rules().Add(new System.Text.Json.Nodes.JsonObject { ["when"] = "time", ["from"] = $"{now.AddHours(-1):HH}:00", ["to"] = $"{now.AddHours(2):HH}:00", ["days"] = "all", ["vibe"] = "u:0" });
                            app.Music.RulesChanged();
                        });
                        app.After(13, () => Event("time rule (preset): " + Snap()));
                        app.After(14, () => { app.Music.SetStyle("8"); Event("picked Epic by hand: " + Snap()); });
                        app.After(17, () => Event("still by hand: " + Snap()));
                        app.After(18, () => { Music.Rules().Clear(); Music.Rules().Add(new System.Text.Json.Nodes.JsonObject { ["when"] = "focus", ["vibe"] = "2" }); app.Music.RulesChanged(); app.Pomo.Start("focus"); });
                        app.After(21, () => Event("focus rule: " + Snap()));
                        app.After(22, () => { app.Pomo.Stop(); });
                        app.After(25, () => Event("focus over: " + Snap()));
                        break;
                    }
                    case "follow-test":         // tests: the one Follow the weather switch, the Style menu, the mixer's steps
                    {
                        string Snap() => $"style={Settings.Str("music_style")} follows={app.Music.FollowsWeather} shown={app.Music.StyleShown()} " +
                                         $"menu has weather: {app.Music.StyleChoices().Any(c => c.id == "weather")} | {app.Music.ShortName()}";
                        app.After(1, () => Event("start: " + Snap()));
                        app.After(2, () => { app.Music.SetStyle("8"); Event("picked Epic: " + Snap()); });
                        app.After(3, () => { app.Music.SetFollowWeather(true); Event("follow on: " + Snap()); });
                        app.After(4, () => { app.Music.StepStyle(+1); Event("mixer next: " + Snap()); });
                        app.After(5, () => { app.Music.SetFollowWeather(true); app.After(0.5, () => { app.Music.SetFollowWeather(false); Event("follow off again: " + Snap()); }); });
                        break;
                    }
                    case "preset-test":         // tests: save a preset, wander off, come back, delete it
                    {
                        string Snap() => $"style={Settings.Str("music_style")} compose={Settings.Str("music_compose")} tempo={Settings.Num("music_tempo", 1):0.##} " +
                                         $"pad.cut={Music.VoiceValue("pad", "cut")} arp.snd={Music.VoiceValue("arp", "snd")} | {app.Music.NowPlaying()}";
                        app.After(1, () =>
                        {
                            Settings.Set("music_style", "2"); Settings.Set("music_compose", "1"); Settings.Set("music_tempo", 1.2);
                            app.Music.Apply(); app.Music.SetVoice("pad", "cut", 0.5); app.Music.SetVoice("arp", "snd", 7);
                            Event("set up: " + Snap());
                        });
                        app.After(3, () => { app.Music.SavePreset("Dusk groove"); Event("saved: " + Snap() + " | menu has " + string.Join(", ", app.Music.StyleChoices().Select(c => c.label).Skip(11))); });
                        app.After(5, () =>
                        {
                            Settings.Set("music_style", "4"); Settings.Set("music_compose", "palette"); Settings.Set("music_tempo", 1.0);
                            app.Music.ResetVoices(); app.Music.Apply();
                            Event("wandered off: " + Snap());
                        });
                        app.After(8, () => { Settings.Set("music_style", "u:0"); app.Music.Apply(); Event("chose the preset: " + Snap()); });
                        app.After(10, () => { app.Music.DeletePreset(0); app.Music.Apply(); Event("deleted: " + Snap() + " | presets left " + Music.Presets().Count); });
                        break;
                    }
                    case "music-tour":          // tests: one palette change per transition, then a composition swap and shaping; recorded
                    {
                        Settings.Set("music", true); Settings.Set("music_style", "0"); Settings.Set("music_compose", "palette");
                        Settings.Set("music_space", 0.5); app.Music.Apply();
                        var steps = new (double at, string what, Action act)[]
                        {
                            (8, "crossfade to Organ", () => { Settings.Set("music_transition", "crossfade"); Settings.Set("music_style", "3"); app.Music.Apply(); }),
                            (16, "tape stop to Adventure", () => { Settings.Set("music_transition", "tape"); Settings.Set("music_style", "6"); app.Music.Apply(); }),
                            (24, "filter sweep to Dusk", () => { Settings.Set("music_transition", "filter"); Settings.Set("music_style", "2"); app.Music.Apply(); }),
                            (32, "fade to Lo-Fi", () => { Settings.Set("music_transition", "fade"); Settings.Set("music_style", "10"); app.Music.Apply(); }),
                            (40, "Glass sounds playing Groove", () => { Settings.Set("music_transition", "crossfade"); Settings.Set("music_style", "0"); Settings.Set("music_compose", "1"); app.Music.Apply(); }),
                            (48, "pad: slow attack, dark filter", () => { app.Music.SetVoice("pad", "atk", 3); app.Music.SetVoice("pad", "cut", 0.35); app.Music.SetVoice("arp", "snd", 7); }),
                            (54, "muted", () => app.Music.SetMuted(true)),
                            (56, "unmuted", () => app.Music.SetMuted(false)),
                        };
                        foreach (var st in steps) { var s2 = st; app.After(s2.at, () => { s2.act(); Event("tour: " + s2.what + " | " + app.Music.NowPlaying()); }); }
                        app.After(60, () => { app.Music.SaveRecording(Args["music-wav"]); Event("recorded"); });
                        break;
                    }
                    case "weather-tour":        // tests: drizzle, rain, storm, windy, snow, clear; 8 s each, recorded
                    {
                        var kinds = new[] { "drizzle", "rain", "storm", "windy", "snow", "clear" };
                        for (int i = 0; i < kinds.Length; i++)
                        {
                            string k = kinds[i];
                            app.After(i * 8.0, () => { Settings.Set("weather", k); app.SettingsChanged(); app.Sky.Rebuild(); Event("weather " + k); });
                        }
                        app.After(kinds.Length * 8.0, () => { app.Sfx.SaveRecording(Args["sfx-wav"]); Event("recorded"); });
                        break;
                    }
                    case "churn":               // flip through Den tabs and settings quickly, like someone trying everything
                    {
                        var tabs = new[] { "pests", "snacks", "tools", "weather", "music", "stats", "settings" };
                        var acts = new List<Action>
                        {
                            () => app.Den.Open(Rng.Pick(tabs)),
                            () => { Settings.Set("music", !Settings.Bool("music")); app.SettingsChanged(); },
                            () => { Settings.Set("music", true); app.SettingsChanged(); },
                            () => { Settings.Set("music_style", Rng.Pick(new[] { "weather", "0", "3", "5", "8", "10" })); app.Music.Apply(); },
                            () => { Settings.Set("music_rhythm", Rng.Chance(0.5)); app.Music.Apply(); },
                            () => { Settings.Set("music_space", Rng.U(0, 1)); app.Music.Apply(); },
                            () => { Settings.Set("music_tempo", Rng.U(0.5, 1.5)); app.Music.Apply(); },
                            () => app.Music.NewPiece(),
                            () => { Settings.Set("weather", Rng.Pick(new[] { "rain", "snow", "storm", "fog", "clear" })); app.SettingsChanged(); app.Sky.Rebuild(); },
                            () => { Settings.Set("moss", !Settings.Bool("moss")); app.SettingsChanged(); app.Sky.Rebuild(); },
                            () => { Settings.Set("monitors", Rng.Pick(new[] { "all", "primary" })); app.SettingsChanged(); },
                            () => { Settings.Set("sfx", Rng.Chance(0.7)); app.SettingsChanged(); },
                            () => { var a = app.Primary; app.Ovs.Build(new List<Area> { new Area(a.L, a.T, a.R - 40, a.B) }); app.After(0.2, app.ApplyMonitorMode); },   // like a monitor change
                        };
                        double t = 0;
                        Settings.Set("ground", true);
                        for (int i = 0; i < 60; i++) { t += 0.3; app.After(t, () => { try { Rng.Pick(acts.ToArray())(); } catch (Exception e) { Event("churn threw: " + e.GetType().Name + " " + e.Message); } }); }
                        app.After(t + 0.5, () => { Settings.Set("music", true); Settings.Set("weather", "rain"); app.SettingsChanged(); app.Sky.Rebuild(); Event("churn done"); });
                        break;
                    }
                    case "den-reopen":          // open, close, open again (twice), from the menu's code path
                        app.Den.Open();
                        app.After(1.0, () => { app.Den.CloseForTest(); Event("den closed, open=" + app.Den.IsOpen); });
                        app.After(2.0, () => { app.Den.Open(); Event("den reopened, open=" + app.Den.IsOpen); });
                        app.After(3.0, () => { app.Den.CloseForTest(); });
                        app.After(4.0, () => { app.Den.Open("snacks"); Event("den reopened again, open=" + app.Den.IsOpen); });
                        break;
                }
            });
    }

    /// <summary>The main window is only an anchor: tiny, off screen, see-through and out of the taskbar.</summary>
    void HideAnchor()
    {
        var w = GetWindow();
        w.Size = new Vector2I(1, 1);
        w.Unfocusable = true;
        var mons = Win32.Monitors();
        if (mons.Count > 0) w.Position = new Vector2I(-200, -200) + Overlays.GodotPos(new Vector2(mons.Min(m => m.mon.Left), mons.Min(m => m.mon.Top)));
        var hwnd = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, w.GetWindowId());
        if (Win32.IsWindows && hwnd != IntPtr.Zero)
        {
            long ex = Win32.GetExStyle(hwnd) | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_TRANSPARENT | Win32.WS_EX_LAYERED | Win32.WS_EX_NOACTIVATE;
            Win32.SetExStyle(hwnd, ex & ~Win32.WS_EX_APPWINDOW);
            Win32.SetLayeredWindowAttributes(hwnd, 0, 0, Win32.LWA_ALPHA);
        }
    }

    public override void _Process(double delta)
    {
        if (app == null) return;
        if (Clock.Film != null) Clock.Film += delta;
        life += delta;
        try { app.Tick(delta); }
        catch (Exception e) { Log.Error(e.ToString()); }
        if (filmDir != null && life >= filmFrom && life < filmFrom + filmFor && app.Ovs.List.Count > 0)
            SaveShots(System.IO.Path.Combine(filmDir, $"f{filmN++:00000}.png"));      // tests: every frame of a stretch
        if (shotPath != null && !shotDone && life > double.Parse(Args.GetValueOrDefault("shot-at", "4"), CultureInfo.InvariantCulture) + seriesN * seriesEvery && app.Ovs.List.Count > 0)
        {
            shotDone = true;
            if (Args.TryGetValue("shot-series", out var ser))          // tests: N shots, every T seconds (shot.png, shot-s1.png, ...)
            {
                var sp = ser.Split(',');
                seriesEvery = double.Parse(sp[1], CultureInfo.InvariantCulture);
                if (seriesN == 0) baseShot = shotPath;
                seriesN++;
                if (seriesN < int.Parse(sp[0])) shotDone = false;
                shotPath = baseShot.Replace(".png", $"-s{seriesN}.png");
                var cur = seriesN == 1 ? baseShot : baseShot.Replace(".png", $"-s{seriesN - 1}.png");
                SaveShots(cur);
            }
            else SaveShots(shotPath);
        }
        if (statusPath != null && life - statusT > 0.5) { statusT = life; WriteStatus(); }
        if (quitAfter > 0 && life > quitAfter) { WriteStatus(); app.Shutdown(); }
    }

    int seriesN, filmN;
    string filmDir;
    double filmFrom, filmFor;
    double seriesEvery;
    string baseShot;

    void SaveShots(string shotPath)
    {
        {
            try
            {
                app.Ovs.List[0].Win.GetTexture().GetImage().SavePng(shotPath);
                int i = 0;     // every other window too (shot.1-Title.png, ...), and where each one was (shot.json)
                var where = new List<object> { new { file = System.IO.Path.GetFileName(shotPath), x = app.Ovs.List[0].Win.Position.X, y = app.Ovs.List[0].Win.Position.Y } };
                foreach (var w in GetTree().Root.FindChildren("*", "Window", true, false).Cast<Window>())
                    if (w.Visible && w != app.Ovs.List[0].Win)
                    {
                        string t = new string(w.Title.Where(char.IsLetterOrDigit).ToArray());
                        string f = shotPath.Replace(".png", $".{i++}-{t}.png");
                        w.GetTexture().GetImage().SavePng(f);
                        where.Add(new { file = System.IO.Path.GetFileName(f), x = w.Position.X, y = w.Position.Y });
                    }
                System.IO.File.WriteAllText(shotPath.Replace(".png", ".json"), System.Text.Json.JsonSerializer.Serialize(where));
            }
            catch (Exception e) { GD.PrintErr(e.Message); }
        }
    }

    public static void Event(string e) => I?.events.Add($"{I.life:0.0} {e}");

    void WriteStatus()
    {
        try
        {
            var o = new Dictionary<string, object>
            {
                ["t"] = Math.Round(life, 2),
                ["fps"] = Engine.GetFramesPerSecond(),
                ["renderer"] = RenderingServer.GetCurrentRenderingDriverName() + "/" + RenderingServer.GetCurrentRenderingMethod(),
                ["released"] = app.Released,
                ["distribution"] = App.Distribution, ["version"] = App.Version,
                ["update"] = new Dictionary<string, object> { ["status"] = app.Updater?.Status, ["ready"] = app.Updater?.Ready?["version"]?.ToString(), ["off"] = Updater.Unavailable() },
                ["scale"] = app.Scale,
                ["monitors"] = app.Monitors.Select(a => new[] { a.L, a.T, a.R, a.B }).ToList(),
                ["dpi"] = Win32.DpiInfo(app.Ovs.List.Count > 0 ? app.Ovs.List[0].Hwnd : IntPtr.Zero),
                ["overlays"] = app.Ovs.List.Select(ov => new Dictionary<string, object>
                {
                    ["size"] = new[] { ov.Win.Size.X, ov.Win.Size.Y },
                    ["rect"] = Win32.IsWindows && Win32.WindowRect(ov.Hwnd, out var rr) ? new[] { rr.Left, rr.Top, rr.Right, rr.Bottom } : null,
                    ["area"] = new[] { ov.Area.L, ov.Area.T, ov.Area.R, ov.Area.B },
                    ["origin"] = new[] { ov.Origin.X, ov.Origin.Y },
                    ["content_scale"] = ov.Win.ContentScaleFactor, ["godot_pos"] = new[] { ov.Win.Position.X, ov.Win.Position.Y },
                    ["screen"] = ov.Win.CurrentScreen, ["screen_scale"] = DisplayServer.ScreenGetScale(ov.Win.CurrentScreen), ["screen_dpi"] = DisplayServer.ScreenGetDpi(ov.Win.CurrentScreen),
                    ["clickable"] = ov.Clickable, ["touch"] = ov.Touch == null ? null : ov.Touch.HasShape,
                    ["exstyle"] = Win32.IsWindows ? Win32.GetExStyle(ov.Hwnd) : 0,
                    ["hwnd"] = (long)ov.Hwnd,
                }).ToList(),
                ["pests"] = app.Critters.Values.Select(c => new Dictionary<string, object>
                {
                    ["id"] = c.Id, ["state"] = c.State, ["x"] = Math.Round(c.X), ["y"] = Math.Round(c.Y), ["w"] = c.W, ["h"] = c.H,
                    ["hidden"] = c.Hidden, ["visible"] = c.Win.Visible, ["bubble"] = c.Bubble.Shown,
                    ["area"] = new[] { c.Area.L, c.Area.T, c.Area.R, c.Area.B },
                }).ToList(),
                ["flock"] = app.Flock.Count,
                ["can"] = new Dictionary<string, object> { ["x"] = app.Can.X, ["y"] = app.Can.Y, ["w"] = app.Can.Win.W, ["h"] = app.Can.Win.H, ["kind"] = app.Can.Kind, ["visible"] = app.Can.Win.Visible },
                ["snacks"] = app.Snacks.Count,
                ["menu"] = app.Menu.OpenRect is { } r ? new[] { r.Position.X, r.Position.Y, r.Size.X, r.Size.Y } : null,
                ["weather"] = Settings.Str("weather"),
                ["sky"] = app.Sky.Status(),
                ["den"] = app.Den.IsOpen,
                ["tray"] = app.Tray.Ok,
                ["topmost"] = Settings.Bool("topmost"),
                ["windows"] = GetTree().Root.FindChildren("*", "Window", true, false).Cast<Window>().Where(w => w.Visible).Select(w => w.Title).ToList(),
                ["music"] = app.Music.Status(),
                ["streaming"] = app.Stream.Status(),
                ["studio"] = app.Studio.Status(),
                ["dock"] = app.Dock.Visible ? new[] { app.Dock.X, app.Dock.Y, app.Dock.W, app.Dock.H } : null,
                ["events"] = events.TakeLast(30).ToList(),
            };
            System.IO.File.WriteAllText(statusPath, JsonSerializer.Serialize(o));
        }
        catch (Exception ex) { GD.PrintErr("status: " + ex.Message); }
    }
}
