using System;
using Godot;

namespace DesktopPests;

/// <summary>The schedule's pop-up: a small card over every window, bottom right above the taskbar, with the pest
/// who's telling you, what it is and when, and Got it / Snooze. A warning closes itself after a minute.</summary>
public sealed class ScheduleCard : Dialog
{
    static ScheduleCard open;

    ScheduleCard() : base("Desktop Pests", borderless: true, pad: 14) { }

    public static void Show(App app, Schedule.Entry e, string said, string when, string pid) =>
        ShowCard(app, e.Text, $"{e.When}  ·  {when}", said, pid, new (string, Action, string)[]
        {
            ("Snooze 5 min", () => app.After(300, () => app.Schedule.Alert(e, "still on: {what}!", "snoozed")), "ghost"),
            ("Got it", null, "primary"),
        }, when != "now" && when != "snoozed" ? 60 : 0);

    /// <summary>The pop-up card: the pest's picture, a title, a line under it, what the pest said, and buttons
    /// (each closes the card, then runs its action). autoClose: seconds, 0 to stay until answered.</summary>
    public static void ShowCard(App app, string title, string sub, string said, string pid, (string label, Action act, string kind)[] buttons, double autoClose = 0)
    {
        open?.Close();
        var d = open = new ScheduleCard();
        var row = Kit.Row(d.Body, 12);
        pid ??= app.Critters.Keys.FirstOrDefaultSafe() ?? "jimothy";
        try
        {
            var f = new Sprites(pid, 2, Settings.Str("style", "painted")).Get("idle_0", 'r');
            var box = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(84), Kit.Px(70)) };
            box.AddThemeStyleboxOverride("panel", UiTheme.Box(Look.T.Card2, Kit.Px(12)));
            row.AddChild(box);
            var pic = Kit.Picture(box, f.Tex, f.Draw * App.Dpi);
            pic.SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter; pic.SizeFlagsVertical = Control.SizeFlags.ShrinkEnd;
        }
        catch { }
        var col = Kit.Col(row, 4);
        col.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        Kit.Text(col, title, 12, true, wrap: 220);
        Kit.Text(col, sub, 9, muted: true);
        Kit.Text(col, $"\"{said}\"", 9, wrap: 220, color: Look.T.Accent);
        var btns = Kit.Row(d.Body, 6);
        Kit.Spacer(btns);
        foreach (var (label, act, kind) in buttons)
        {
            var a = act;
            Kit.Pill(btns, label, () => { d.Close(); a?.Invoke(); }, kind, small: true);
        }
        d.Show();
        d.Win.ResetSize();
        var sz = d.Win.Size;
        var ar = app.Primary;
        d.Win.Position = Overlays.GodotPos(new Vector2(ar.R - sz.X - Kit.Px(18), ar.B - sz.Y - Kit.Px(18)));
        if (autoClose > 0) app.After(autoClose, () => { if (open == d) d.Close(); });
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
