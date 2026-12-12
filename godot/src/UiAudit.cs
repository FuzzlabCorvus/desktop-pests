using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using Godot;

namespace DesktopPests;

/// <summary>Tests only (--ui-audit=DIR): walks every Pest Den tab and Music page, and for each one saves
/// screenshots all the way down the page, then lists controls that spill past the window or are squeezed below
/// their natural size, and every button, switch, menu, slider and text box without a tooltip.</summary>
public static class UiAudit
{
    static readonly (string tab, string page)[] Steps = {
        ("pests", null), ("snacks", null), ("tools", null), ("weather", null),
        ("music", "sound"), ("music", "changes"), ("music", "voices"), ("music", "effects"),
        ("style", null), ("stats", null), ("settings", null) };

    public static async void Run(App app, Node host, string dir)
    {
        System.IO.Directory.CreateDirectory(dir);
        var report = new List<object>();
        async System.Threading.Tasks.Task Wait(double s) => await host.ToSignal(host.GetTree().CreateTimer(s), SceneTreeTimer.SignalName.Timeout);
        await Wait(1.0);
        await Tooltip(app, host, dir, Wait);
        foreach (var (tab, page) in Steps)
        {
            if (page != null) PestDen.musicPage = page;
            app.Den.Open(tab);
            await Wait(1.0);
            var win = host.GetTree().Root.FindChildren("*", "Window", true, false).Cast<Window>().FirstOrDefault(w => w.Visible && w.Title.Contains("Pest Den"));
            if (win == null) { report.Add(new { step = tab, error = "no Pest Den window" }); continue; }
            string name = page != null ? $"{tab}-{page}" : tab;
            var scrolls = win.FindChildren("*", "ScrollContainer", true, false).Cast<ScrollContainer>().Where(s => s.IsVisibleInTree()).ToList();
            int shots = 0;
            win.GetTexture().GetImage().SavePng(System.IO.Path.Combine(dir, $"{name}-{shots++}.png"));
            foreach (var scroll in scrolls)
            {
                var bar = scroll.GetVScrollBar();
                float max = (float)Math.Max(0, bar.MaxValue - bar.Page);
                if (max < 4) continue;
                for (float y = scroll.Size.Y * 0.85f; ; y += scroll.Size.Y * 0.85f)
                {
                    scroll.ScrollVertical = (int)Math.Min(y, max);
                    await Wait(0.25);
                    win.GetTexture().GetImage().SavePng(System.IO.Path.Combine(dir, $"{name}-{shots++}.png"));
                    if (y >= max || shots > 12) break;
                }
                scroll.ScrollVertical = 0;
                await Wait(0.2);
            }
            ScrollContainer scrollAll = null;
            report.Add(new { step = name, shots, problems = Check(win, scrollAll) });
        }
        // the other windows: pop-outs, About, the location picker, first run, a pop-up card
        app.Den.CloseForTest();
        await Wait(0.5);
        app.Den.PopTodo(); app.Den.PopNote(); app.Den.PopBag();
        AboutWindow.Open(app);
        PlaceWindow.Open(app);
        new SetupWindow(app, null);
        ScheduleCard.ShowCard(app, "A test card", "in 5 min", "heads up!", app.Critters.Keys.FirstOrDefault() ?? "jimothy",
            new (string, Action, string)[] { ("5 more minutes", () => { }, "primary"), ("Done!", () => { }, "ghost") });
        await Wait(1.5);
        int n = 0;
        foreach (var w in host.GetTree().Root.FindChildren("*", "Window", true, false).Cast<Window>().Where(w => w.Visible))
        {
            string t = new string(w.Title.Where(char.IsLetterOrDigit).ToArray());
            if (t.Length == 0) t = "window";
            w.GetTexture().GetImage().SavePng(System.IO.Path.Combine(dir, $"win-{n++}-{t}.png"));
            report.Add(new { step = "window: " + w.Title, shots = 1, problems = Check(w, null) });
        }
        System.IO.File.WriteAllText(System.IO.Path.Combine(dir, "report.json"), JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
        Main.Event("ui audit done");
    }

    /// <summary>Hover a control with a tooltip and save the tooltip as it's drawn (tooltip.png).</summary>
    static async System.Threading.Tasks.Task Tooltip(App app, Node host, string dir, Func<double, System.Threading.Tasks.Task> wait)
    {
        app.Den.Open("settings");
        await wait(1.0);
        var win = host.GetTree().Root.FindChildren("*", "Window", true, false).Cast<Window>().FirstOrDefault(w => w.Visible && w.Title.Contains("Pest Den"));
        var c = win?.FindChildren("*", "Control", true, false).Cast<Control>().FirstOrDefault(c => c.IsVisibleInTree() && c.TooltipText.Length > 20 && c.GetGlobalRect().Position.Y > 80);
        if (c == null) { Main.Event("tooltip: nothing to hover"); return; }
        var at = c.GetGlobalRect().GetCenter();
        for (int i = 0; i < 3; i++) { win.PushInput(new InputEventMouseMotion { Position = at + new Vector2(i, 0), GlobalPosition = at + new Vector2(i, 0) }); await wait(0.1); }
        await wait(1.5);
        var tip = host.GetTree().Root.FindChildren("*", "PopupPanel", true, false).Cast<PopupPanel>().FirstOrDefault(p => p.Visible);
        if (tip == null) { Main.Event("tooltip: none shown"); return; }
        tip.GetTexture().GetImage().SavePng(System.IO.Path.Combine(dir, "tooltip.png"));
        Main.Event($"tooltip shown: {c.TooltipText[..20]}");
    }

    static string Describe(Control c)
    {
        string own = c switch
        {
            OptionButton o => "menu: " + (o.Selected >= 0 ? o.GetItemText(o.Selected) : ""),
            CheckButton cb => "switch: " + cb.Text,
            Button b => "button: " + b.Text,
            Godot.Range => "slider",
            LineEdit le => "entry: " + (le.Text.Length > 0 ? le.Text : le.PlaceholderText),
            TextEdit => "text box",
            Label l => "label: " + l.Text,
            _ => c.GetClass(),
        };
        // the nearest words before it, for context
        Node p = c;
        for (int up = 0; up < 3 && p != null; up++, p = p.GetParent())
        {
            var parent = p.GetParent();
            if (parent == null) break;
            int idx = p.GetIndex(true);
            for (int i = idx - 1; i >= 0; i--)
                if (parent.GetChild(i, true) is Label l && l.Text.Length > 0) return $"{own}  (near \"{Trim(l.Text)}\")";
        }
        return own;
    }

    static string Trim(string s) => s.Length > 50 ? s[..50] + "…" : s;

    static List<string> Check(Window win, ScrollContainer scroll)
    {
        var o = new List<string>();
        float right = win.Size.X;
        foreach (var c in win.FindChildren("*", "Control", true, false).Cast<Control>())
        {
            if (!c.IsVisibleInTree()) continue;
            var r = c.GetGlobalRect();
            if (r.End.X > right + 1.5f && !(c is ScrollBar)) o.Add($"spills past the window edge by {r.End.X - right:0}px: {Describe(c)}");
            var min = c.GetCombinedMinimumSize();
            if (c is Button or Label && c.Size.X + 1 < min.X) o.Add($"squeezed ({c.Size.X:0} < {min.X:0}px): {Describe(c)}");
            bool needsTip = c is BaseButton or Godot.Range or LineEdit or TextEdit;
            if (c is ScrollBar || c.GetParent() is TabBar) needsTip = false;
            if (needsTip && string.IsNullOrWhiteSpace(c.TooltipText) && !c.IsAncestorOf(c) && c.MouseFilter != Control.MouseFilterEnum.Ignore)
                o.Add("no tooltip: " + Tips.Key(c));
        }
        return o;
    }
}
