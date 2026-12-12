using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace DesktopPests;

/// <summary>Tooltips for everything you can click, slide or type into, in one place. Any button, switch, menu,
/// slider or text box that doesn't already have one gets it as it appears, looked up by what it's labelled (a
/// button by its text, a menu or slider by the label beside it, a text box by its placeholder). Switches with an
/// explanation underneath already use that explanation (Kit.Toggle).</summary>
public static class Tips
{
    public static void Init(SceneTree tree)
    {
        tree.NodeAdded += n =>
        {
            if (n is Control c && Wants(c)) Callable.From(() => Fill(c)).CallDeferred();       // once its neighbours are in
        };
    }

    public static bool Wants(Control c) => c is BaseButton or Godot.Range or LineEdit or TextEdit && c is not ScrollBar;

    static void Fill(Control c)
    {
        if (!GodotObject.IsInstanceValid(c) || !string.IsNullOrEmpty(c.TooltipText)) return;
        var tip = Lookup(c);
        if (tip != null) c.TooltipText = tip;
    }

    /// <summary>What a control is called, for looking up its tooltip (and for the UI audit's list of misses).</summary>
    public static string Key(Control c) => c switch
    {
        OptionButton => "menu:" + Context(c),
        CheckButton cb => cb.Text,
        Button b => b.Text.Trim(),
        Godot.Range => "slider:" + Context(c),
        LineEdit le => "entry:" + (le.PlaceholderText.Length > 0 ? le.PlaceholderText : Context(c)),
        TextEdit te => "text:" + (te.PlaceholderText.Length > 0 ? te.PlaceholderText : Context(c)),
        _ => c.GetClass(),
    };

    /// <summary>The nearest label before a control (its own row's, or the one above its row).</summary>
    public static string Context(Control c)
    {
        Node p = c;
        for (int up = 0; up < 3 && p != null; up++, p = p.GetParent())
        {
            var parent = p.GetParent();
            if (parent == null) break;
            for (int i = p.GetIndex(true) - 1; i >= 0; i--)
            {
                var l = parent.GetChild(i, true) as Label ?? FirstLabel(parent.GetChild(i, true));
                if (l != null && l.Text.Trim().Length > 0) return l.Text.Trim();
            }
        }
        return "";
    }

    static Label FirstLabel(Node n)
    {
        if (n is Label l) return l;
        if (n is not Container) return null;
        foreach (var ch in n.GetChildren()) if (FirstLabel(ch) is { } f) return f;
        return null;
    }

    public static string Lookup(Control c)
    {
        string key = Key(c);
        if (key.Length == 0) return null;
        if (Map.TryGetValue(key, out var t)) return t;
        foreach (var (prefix, tip) in Prefixes) if (key.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)) return tip;
        return null;
    }

    static readonly (string prefix, string tip)[] Prefixes = {
        ("Delete \"", "Delete this preset (it's gone from the Style menu too)"),
        ("entry:My preset", "A name for the new preset (it joins the Style menu)"),
    };

    static readonly Dictionary<string, string> Map = new(StringComparer.OrdinalIgnoreCase)
    {
        // Pests
        ["Bring everyone out"] = "Everyone who's at home comes out onto the desktop",
        ["Send everyone home"] = "Everyone heads off screen to rest (you can bring them back any time)",
        ["Pet"] = "Give them a pat (they like it)",
        ["Bring out"] = "This one comes out onto the desktop",
        ["Send home"] = "This one heads off screen to rest",
        ["Choose a picture..."] = "Pick a PNG with a see-through background; it becomes a pest that walks, hops and sleeps",
        // Snacks
        ["Pop out the snack bag"] = "Open your stash in a small window you can keep beside your work",
        // Tools
        ["Pop out"] = "Open this in its own small window that stays on top",
        ["entry:Something to do..."] = "Type a task and press Enter (or Add)",
        ["Add"] = "Add it to the list",
        ["Clear done"] = "Remove the tasks you've ticked off",
        ["text:Sticky note"] = "Jot anything down; it's saved as you type",
        ["Start focus"] = "Start a focus session; the pests keep it down while it runs",
        ["Short break"] = "Start a short break",
        ["Long break"] = "Start a long break",
        ["Pause"] = "Pause the timer",
        ["Resume"] = "Carry on from where you paused",
        ["Stop"] = "Stop the timer and reset it",
        ["Skip"] = "Skip to the next session",
        ["Enabled"] = "Turn the focus timer on or off",
        ["slider:Focus for"] = "How long a focus session lasts",
        ["entry:Focus for"] = "How long a focus session lasts, in minutes",
        ["slider:Short break"] = "How long a short break lasts",
        ["entry:Short break"] = "How long a short break lasts, in minutes",
        ["slider:Long break"] = "How long a long break lasts",
        ["entry:Long break"] = "How long a long break lasts, in minutes",
        ["slider:Long break after every"] = "How many focus sessions before a long break",
        ["entry:Long break after every"] = "How many focus sessions before a long break",
        ["Start breaks automatically"] = "When a focus session ends, the break starts by itself",
        ["Start the next focus automatically"] = "When a break ends, the next focus session starts by itself",
        ["Pests stay quiet while you focus"] = "No chatter during a focus session (reminders still come through)",
        ["Show the timer badge"] = "A small timer on the desktop while a session runs; drag it anywhere",
        ["entry:Pizza in the oven..."] = "What the countdown is for (optional)",
        ["entry:12 or 5:40pm"] = "Minutes (12), hours and minutes (1h30, 1:30) or a time of day (5:40pm, 17:40)",
        ["Start"] = "Start the countdown",
        ["5 min"] = "A 5-minute countdown",
        ["10 min"] = "A 10-minute countdown",
        ["25 min"] = "A 25-minute countdown",
        ["1 hour"] = "A one-hour countdown",
        ["Show the soonest on a badge"] = "Keep the next countdown to finish on a small badge on the desktop",
        ["entry:12:30"] = "The time, like 9:15, 14:00 or 3:30pm",
        ["entry:Lunch, stand-up..."] = "What it's for",
        ["menu:Schedule"] = "How often it repeats",
        ["Hydration reminder"] = "A pest reminds you to drink some water now and then",
        ["slider:Every"] = "How often",
        ["entry:Every"] = "How often, in minutes",
        ["Movement reminder"] = "A pest reminds you to get up and stretch now and then",
        ["To-do list"] = "A pest nudges you about tasks that are still open",
        ["slider:Nudge me about open tasks every"] = "How often a pest nudges you about open tasks",
        ["entry:Nudge me about open tasks every"] = "How often a pest nudges you about open tasks, in minutes",
        ["slider:Pop up about urgent tasks (!) every"] = "How often a pest pops up about tasks marked urgent (!)",
        ["entry:Pop up about urgent tasks (!) every"] = "How often a pest pops up about tasks marked urgent (!), in minutes",
        ["!"] = "Mark as urgent: a pest pops up about it until it's done",
        ["✕"] = "Remove",
        ["Edit"] = "Change it",
        ["Save"] = "Keep the change",
        ["Cancel"] = "Never mind",
        ["Done!"] = "It's done",
        // Weather
        ["menu:Weather"] = "Where the weather comes from: live for your town, random, or one you pick",
        ["Set my location..."] = "Choose the town the live weather is for (only the town is saved, never your address)",
        ["Soft streaks"] = "Rain as soft streaks",
        ["Drops"] = "Rain as separate drops",
        ["slider:Amount"] = "How much rain or snow falls",
        ["slider:Falling speed"] = "How fast it falls",
        ["Flat"] = "Everything falls at one depth",
        ["Normal"] = "A little depth: some drops and flakes farther away",
        ["Deep"] = "Lots of small, far-away drops and flakes too",
        ["Show where the rain lands"] = "Outline the window edges the rain and snow land on, for a few seconds",
        ["Follow the forecast"] = "The wind comes from the live forecast",
        ["My own"] = "Set the wind yourself with the slider below",
        ["slider:Direction and strength"] = "Left or right, and how hard the wind blows",
        ["Wind"] = "Add a breeze whatever the weather",
        ["Blowing leaves"] = "Add leaves blowing across",
        ["Blossom petals"] = "Add drifting blossom petals",
        ["Drops running down the screen"] = "Raindrops run down your windows after they land",
        ["Snow piles up on the taskbar"] = "Snow settles along the taskbar and the tops of windows",
        ["Lighter on battery or Energy Saver"] = "Fewer drops and flakes when you're on battery or Energy Saver is on",
        ["Reset how the weather looks"] = "Put every weather look setting back to how it started",
        // Music
        ["Open the AMELIA panel"] = "Open AMELIA's full control panel in your browser, playing through this app",
        ["Go back to the built-in palettes"] = "Forget your saved palettes and use the ones the app comes with (your copy is kept as palettes.old.json)",
        ["Show the file"] = "Show your saved palettes file in its folder",
        ["Connect the panel"] = "Let the AMELIA panel connect to this app (on this computer only)",
        ["Music"] = "Turn the music on or off",
        ["New piece"] = "Start a fresh piece in the same style",
        ["Mute"] = "Silence the music without stopping it",
        ["Unmute"] = "Bring the music back",
        ["Ring a bell"] = "Add a bell to the music, in key",
        ["‹"] = "The previous palette",
        ["›"] = "The next palette",
        ["slider:Volume"] = "How loud",
        ["Sound"] = "Which parts play, the feel, the harmony and listening options",
        ["Changes"] = "How the music changes: transitions, shuffle, and rules for times and apps",
        ["Style & voices"] = "The palette, the composition and every voice's sound",
        ["Sound effects"] = "Sounds the pests and reminders make, and the weather sounds",
        ["slider:Tempo"] = "Faster or slower than the palette's own tempo",
        ["slider:Space"] = "More or less echo and room",
        ["slider:Brightness"] = "Brighter or darker tone",
        ["slider:Bass"] = "More or less bass",
        ["slider:Notes"] = "How often the arpeggio and the bells play",
        ["menu:Key"] = "The musical key (or let it move around by itself)",
        ["menu:Scale"] = "The scale: major, minor and the modes in between",
        ["menu:Chord changes"] = "How the chords move",
        ["menu:Swing (the beat styles)"] = "How much the beat swings",
        ["menu:Sleep timer"] = "Fade the music out after a while",
        ["Let it change by itself"] = "Every minute or two: a new chord colour, a part resting, a sound swapped",
        ["Busier while you type"] = "The beat styles pick up while you work and settle when you stop",
        ["Music controls by the trash can"] = "A small mixer by the can: mute, volume and the vibe",
        ["Texture"] = "The drone, the pad chords and the air",
        ["Melody"] = "The arpeggio and the bells",
        ["Rhythm"] = "Bass and drums, in the beat styles",
        ["menu:Changing palettes"] = "How one palette turns into the next",
        ["menu:Change the vibe by itself"] = "How often shuffle picks a new palette",
        ["Add a rule"] = "Play a vibe at certain times, during focus or breaks, or while an app is in front",
        ["menu:Style"] = "Which palette (or preset) plays",
        ["Follow the weather"] = "The sky picks the palette; warmth and damp shape the sound",
        ["menu:Composition"] = "What the sounds play: ambient, groove, lo-fi and more",
        ["Pad"] = "The pad: the soft held chords",
        ["Arpeggio"] = "The arpeggio: the rolling notes",
        ["Bells"] = "The bells",
        ["Drone"] = "The drone: the low held note",
        ["Bass"] = "The bass line",
        ["Air"] = "The air: wind and breath noise",
        ["Drums"] = "The drums",
        ["slider:Level"] = "How loud this voice is",
        ["menu:Sound"] = "Which instrument this voice uses",
        ["slider:Attack"] = "How quickly each note fades in",
        ["slider:Decay"] = "How quickly it drops after the start",
        ["slider:Sustain"] = "How loud it holds while the note lasts",
        ["slider:Release"] = "How long it rings after the note ends",
        ["slider:Cutoff"] = "The filter: brighter or more muffled",
        ["slider:Resonance"] = "A ring at the filter's edge",
        ["slider:Envelope amount"] = "How much each note opens the filter",
        ["Reset this voice"] = "Put this voice back how the palette designed it",
        ["Reset all voices"] = "Put every voice back how the palette designed it",
        ["Remember as new preset"] = "Save everything as it sounds now; it joins the Style menu",
        ["Play"] = "Play this one",
        ["Delete?"] = "Click again to delete it for good",
        ["Play sound effects"] = "Turn all sound effects on or off",
        ["slider:Volume (effects)"] = "How loud the sound effects are",
        ["Pests"] = "Sounds when you pet, pick up or drop a pest, and snacks being eaten",
        ["Try one"] = "Play a sample",
        ["Rain and wind"] = "Weather sounds that follow what's on screen",
        // Style
        ["Match Windows"] = "Light or dark, following Windows",
        ["Light"] = "Always light",
        ["Dark"] = "Always dark",
        ["Small"] = "Smaller pests and things",
        ["Medium"] = "The usual size",
        ["Large"] = "Bigger pests and things",
        ["None"] = "None at all",
        ["Classic can"] = "A metal trash can",
        ["Dumpster"] = "A dumpster (it can catch fire)",
        ["Wheelie bin"] = "A wheelie bin",
        ["Moss"] = "Moss with toadstools, ferns and stumps (brings the classic can)",
        ["Street"] = "A kerb with hydrants, cones and road works (brings the dumpster)",
        ["Grass"] = "A lawn with flowers and a picket fence (brings the wheelie bin)",
        ["Remove all"] = "Take every decoration off the taskbar",
        ["Sweep them away"] = "Sweep away every spider web",
        ["Let the spider climb and spin webs"] = "Up a screen edge and into a top corner",
        // Settings
        ["Speech bubbles"] = "Pests say things in little bubbles",
        ["Behind my windows"] = "Pests live behind your windows, on the desktop",
        ["In front of everything"] = "Pests stay on top of your windows",
        ["Main monitor"] = "Only on your main screen",
        ["All monitors"] = "On every screen",
        ["Open the folder"] = "Open the folder the crash reports are saved in",
        ["Copy the newest"] = "Copy the newest crash report, ready to paste into an email or bug report",
        ["Error log"] = "Open the error log",
        ["Clear them"] = "Delete the activity counts",
        ["menu:Hide from screen sharing and recording"] = "What's left out of screen sharing, recording and streams",
        ["menu:During calls (camera or mic in use)"] = "What the music and pests do while you're on a call",
        ["entry:your channel name"] = "Your Twitch channel, for chat commands (read-only: nothing is ever posted)",
        ["Check now"] = "Look for an update now",
        ["Restart to update"] = "Restart the app to install the update",
        // Small windows and cards
        ["Close"] = "Close this",
        ["OK"] = "OK",
        ["5 more minutes"] = "Remind me again in five minutes",
        ["Ask again in 15 min"] = "Remind me about it again in 15 minutes",
        ["Got it"] = "Dismiss",
        ["Finish"] = "Done: let them out",
        ["Release the pests"] = "Start the app and let the pests out",
        ["About"] = "Who made this, and the credits",
        ["text:"] = "Jot anything down; it's saved as you type",
        ["Open settings folder"] = "Open the folder your settings, presets and crash reports are kept in",
        ["entry:Town or city"] = "Type a town or city, then Search",
        ["Search"] = "Look the place up",
        ["Use this place"] = "Use this town for the live weather (only the town is saved)",
        ["Pomodoro focus timer"] = "Focus sessions with breaks; the pests keep it down while you focus",
        ["Let them loose!"] = "Done: let the pests out",
    };
}
