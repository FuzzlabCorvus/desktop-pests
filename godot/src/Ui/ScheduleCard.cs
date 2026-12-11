using System;
using Godot;

namespace DesktopPests;

/// <summary>The schedule's pop-up: a small card over every window, bottom right above the taskbar, with the pest
/// who's telling you, what it is and when, and Got it / Snooze. A warning closes itself after a minute.</summary>
public sealed class ScheduleCard : Dialog
{
    static ScheduleCard open;

    ScheduleCard() : base("Desktop Pests", borderless: true, pad: 14) { }

    public static void Show(App app, Schedule.Entry e, string said, string when, string pid)
    {
        open?.Close();
        var d = open = new ScheduleCard();
        var row = Kit.Row(d.Body, 12);
        pid ??= app.Critters.Keys.FirstOrDefaultSafe() ?? "jimothy";
        try
        {
            var f = new Sprites(pid, 2, Settings.Str("style", "pixel")).Get("idle_0", 'r');
            var box = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(84), Kit.Px(70)) };
            box.AddThemeStyleboxOverride("panel", UiTheme.Box(Look.T.Card2, Kit.Px(12)));
            row.AddChild(box);
            var pic = Kit.Picture(box, f.Tex, f.Draw * App.Dpi);
            pic.SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter; pic.SizeFlagsVertical = Control.SizeFlags.ShrinkEnd;
        }
        catch { }
        var col = Kit.Col(row, 4);
        col.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        Kit.Text(col, e.Text, 12, true, wrap: 220);
        Kit.Text(col, $"{e.When}  ·  {when}", 9, muted: true);
        Kit.Text(col, $"\"{said}\"", 9, wrap: 220, color: Look.T.Accent);
        var btns = Kit.Row(d.Body, 6);
        Kit.Spacer(btns);
        Kit.Pill(btns, "Snooze 5 min", () => { d.Close(); app.After(300, () => app.Schedule.Alert(e, "still on: {what}!", "snoozed")); }, "ghost", small: true);
        Kit.Pill(btns, "Got it", d.Close, "primary", small: true);
        d.Show();
        d.Win.ResetSize();
        var sz = d.Win.Size;
        var a = app.Primary;
        d.Win.Position = Overlays.GodotPos(new Vector2(a.R - sz.X / App.Dpi * App.Dpi - Kit.Px(18), a.B - sz.Y - Kit.Px(18)));
        if (when != "now" && when != "snoozed") app.After(60, () => { if (open == d) d.Close(); });
    }

    public override void Close()
    {
        if (open == this) open = null;
        base.Close();
    }
}

static class DictExt
{
    public static string FirstOrDefaultSafe(this System.Collections.Generic.IEnumerable<string> s) { foreach (var x in s) return x; return null; }
}
