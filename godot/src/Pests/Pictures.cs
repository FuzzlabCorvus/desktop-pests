using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Godot;

namespace DesktopPests;

/// <summary>Pets made from a single picture. Pick any picture (a drawing, a sticker, your own pixel art) and it
/// becomes a pest: the picture is cut out, sized like the other pests, and given idle, walk, run, hop, sleep,
/// startle and drag animations by squashing, stretching, tilting and bobbing it. Birds also get flying and
/// pecking. Small pictures (64 px or less) are treated as pixel art: kept crisp and zoomed like the built-in
/// pixel pests. Bigger pictures are resampled smoothly at every size the app uses. The same folders as the
/// Python version (%APPDATA%\DesktopPests\pets), so pets made in either work in both.</summary>
public static class PictureWizard
{
    static readonly int[] Scales = { 2, 3, 4 };
    static readonly byte[] Outline = { 34, 28, 38 };
    const int PixelArtMax = 64, TargetH = 26, MaxW = 46, ReadMax = 512;

    sealed record Pose(float Sx = 1, float Sy = 1, float Rot = 0, float Dx = 0, float Dy = 0, string Pivot = "feet");

    static readonly Dictionary<string, Pose> GroundPoses = new()
    {
        ["idle_0"] = new(), ["idle_1"] = new(1.02f, 0.97f), ["idle_blink"] = new(1.01f, 0.985f),
        ["walk_0"] = new(1, 1, 3), ["walk_1"] = new(1, 1, 0, 0, -1), ["walk_2"] = new(1, 1, -3), ["walk_3"] = new(1, 1, 0, 0, -1),
        ["happy_0"] = new(1.07f, 0.92f), ["happy_1"] = new(0.96f, 1.06f, 0, 0, -2.5f),
        ["alert"] = new(0.96f, 1.06f), ["stand_0"] = new(), ["stand_1"] = new(0.99f, 1, -2),
        ["hold_0"] = new(), ["hold_1"] = new(1.02f, 0.97f, 0, 0, 0.3f),
        ["sleep_0"] = new(1.1f, 0.82f), ["sleep_1"] = new(1.11f, 0.8f),
        ["dangle_0"] = new(1, 1.02f, 8, 0, 0, "top"), ["dangle_1"] = new(1, 1.02f, -8, 0, 0, "top"),
    };
    static Dictionary<string, Pose> BirdPoses => new(GroundPoses)
    {
        ["fly_0"] = new(1.04f, 0.95f, -6, 0, -1), ["fly_1"] = new(0.98f, 1.03f, -2, 0, -2),
        ["peck_0"] = new(1, 1, 14), ["peck_1"] = new(1, 0.98f, 24),
    };

    const string AnimsJson = """
    {"idle": {"fps": 2, "frames": ["idle_0", "idle_1", "idle_0", "idle_1", "idle_blink"]},
     "walk": {"fps": 8, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
     "run": {"fps": 14, "frames": ["walk_0", "walk_1", "walk_2", "walk_3"]},
     "happy": {"fps": 4, "frames": ["happy_0", "happy_1"]}, "alert": {"fps": 1, "frames": ["alert"]},
     "stand": {"fps": 1.2, "frames": ["stand_0", "stand_0", "stand_1", "stand_0"]},
     "hold": {"fps": 2, "frames": ["hold_0", "hold_0", "hold_1"]}, "dangle": {"fps": 4, "frames": ["dangle_0", "dangle_1"]},
     "sleep": {"fps": 0.8, "frames": ["sleep_0", "sleep_1"]}}
    """;
    const string LinesJson = """
    {"hello": ["hi!", "*happy noises*", "hello hello", "I live here now"], "pet": ["♥", "hehe", "*wiggle*", "again!"],
     "spook": ["!", "eep"], "grabbed": ["whoa!", "put me down!", "wheee"], "land": ["oof"], "wake": ["...five more minutes", "*yawn*"],
     "back": ["is it safe?", "*peeks*"], "bye": ["bye bye!"], "water": ["drink some water! I'll wait.", "hydration check!"],
     "move": ["stretch break! up you get"]}
    """;

    // ---------------------------------------------------------------- pixels
    sealed class Px
    {
        public int W, H;
        public float[] D;           // RGBA, 0..255
        public Px(int w, int h) { W = w; H = h; D = new float[w * h * 4]; }
        public float A(int x, int y) => D[(y * W + x) * 4 + 3];
    }

    static Px Read(string path)
    {
        var img = Image.LoadFromFile(path) ?? throw new Exception("Desktop Pests can't read that picture.");
        img.Convert(Image.Format.Rgba8);
        int k = (int)Math.Max(1, Math.Ceiling(Math.Max(img.GetWidth(), img.GetHeight()) / (double)ReadMax));
        if (k > 1) img.Resize(img.GetWidth() / k, img.GetHeight() / k, Image.Interpolation.Bilinear);
        var p = new Px(img.GetWidth(), img.GetHeight());
        var bytes = img.GetData();
        for (int i = 0; i < bytes.Length; i++) p.D[i] = bytes[i];
        return p;
    }

    static void Write(string path, int w, int h, byte[] px)
    {
        var img = Image.CreateFromData(w, h, false, Image.Format.Rgba8, px);
        img.SavePng(path);
    }

    /// <summary>No transparency but a plain background (a white or green screen): flood-fill the background from
    /// the edges and make it see-through.</summary>
    static void RemoveFlatBackground(Px p, int tol = 40)
    {
        int w = p.W, h = p.H;
        int clearCount = 0;
        for (int i = 3; i < p.D.Length; i += 4) if (p.D[i] < 128) clearCount++;
        if (clearCount > 0.01 * w * h) return;
        var corners = new[] { (0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1) }.Select(c => ((int)p.D[(c.Item2 * w + c.Item1) * 4], (int)p.D[(c.Item2 * w + c.Item1) * 4 + 1], (int)p.D[(c.Item2 * w + c.Item1) * 4 + 2])).ToList();
        var bg = corners.GroupBy(c => c).OrderByDescending(g => g.Count()).First();
        if (bg.Count() < 2) return;
        var (br, bgc, bb) = bg.Key;
        bool Close(int j) => Math.Abs(p.D[j * 4] - br) + Math.Abs(p.D[j * 4 + 1] - bgc) + Math.Abs(p.D[j * 4 + 2] - bb) <= tol;
        var seen = new bool[w * h];
        var stack = new Stack<(int, int)>();
        for (int x = 0; x < w; x++) { stack.Push((x, 0)); stack.Push((x, h - 1)); }
        for (int y = 0; y < h; y++) { stack.Push((0, y)); stack.Push((w - 1, y)); }
        while (stack.Count > 0)
        {
            var (x, y) = stack.Pop();
            int j = y * w + x;
            if (seen[j]) continue;
            seen[j] = true;
            if (!Close(j)) continue;
            p.D[j * 4 + 3] = 0;
            if (x > 0) stack.Push((x - 1, y));
            if (x < w - 1) stack.Push((x + 1, y));
            if (y > 0) stack.Push((x, y - 1));
            if (y < h - 1) stack.Push((x, y + 1));
        }
    }

    static Px Trim(Px p)
    {
        int x0 = p.W, x1 = -1, y0 = p.H, y1 = -1;
        for (int y = 0; y < p.H; y++)
            for (int x = 0; x < p.W; x++)
                if (p.A(x, y) >= 128) { x0 = Math.Min(x0, x); x1 = Math.Max(x1, x); y0 = Math.Min(y0, y); y1 = Math.Max(y1, y); }
        if (x1 < 0) throw new Exception("The picture is completely see-through.");
        var o = new Px(x1 - x0 + 1, y1 - y0 + 1);
        for (int y = 0; y < o.H; y++) Array.Copy(p.D, ((y + y0) * p.W + x0) * 4, o.D, y * o.W * 4, o.W * 4);
        return o;
    }

    static Px Flip(Px p)
    {
        var o = new Px(p.W, p.H);
        for (int y = 0; y < p.H; y++)
            for (int x = 0; x < p.W; x++)
                Array.Copy(p.D, (y * p.W + x) * 4, o.D, (y * p.W + (p.W - 1 - x)) * 4, 4);
        return o;
    }

    /// <summary>Area-average resize with premultiplied alpha (good for shrinking).</summary>
    static Px BoxResize(Px p, int nw, int nh)
    {
        var o = new Px(nw, nh);
        double fx = p.W / (double)nw, fy = p.H / (double)nh;
        for (int oy = 0; oy < nh; oy++)
        {
            double y0 = oy * fy, y1 = (oy + 1) * fy;
            for (int ox = 0; ox < nw; ox++)
            {
                double x0 = ox * fx, x1 = (ox + 1) * fx, r = 0, g = 0, b = 0, a = 0, wt = 0;
                for (int sy = (int)y0; sy < Math.Min(p.H, Math.Ceiling(y1)); sy++)
                {
                    double wy = Math.Min(y1, sy + 1) - Math.Max(y0, sy);
                    for (int sx = (int)x0; sx < Math.Min(p.W, Math.Ceiling(x1)); sx++)
                    {
                        double k = wy * (Math.Min(x1, sx + 1) - Math.Max(x0, sx));
                        int i = (sy * p.W + sx) * 4;
                        double al = p.D[i + 3] * k;
                        r += p.D[i] * al; g += p.D[i + 1] * al; b += p.D[i + 2] * al; a += al; wt += k;
                    }
                }
                int j = (oy * nw + ox) * 4;
                if (a > 0) { o.D[j] = (float)(r / a); o.D[j + 1] = (float)(g / a); o.D[j + 2] = (float)(b / a); o.D[j + 3] = (float)(a / wt); }
            }
        }
        return o;
    }

    sealed class Layout
    {
        public float Cw, Ch, Back = 2, Fw, Fh, Ax;
        public Layout(int cw, int ch) { Cw = cw; Ch = ch; Fw = cw + Back + 9; Fh = ch + 4; Ax = Back + cw / 2f; }
        public (float, float) Pivot(string kind) => kind == "feet" ? (Ax, Fh) : (Ax, Fh - Ch);
    }

    /// <summary>One frame at s px per logical pixel; alpha 0 or 255.</summary>
    static (int W, int H, byte[] px) Render(Px m, Layout lay, Pose pose, int s, bool smooth)
    {
        int W = (int)(lay.Fw * s), H = (int)(lay.Fh * s);
        var (px0, py0) = lay.Pivot(pose.Pivot);
        double cr = Math.Cos(-pose.Rot * Math.PI / 180), sr = Math.Sin(-pose.Rot * Math.PI / 180);
        float left = lay.Ax - lay.Cw / 2, top = lay.Fh - lay.Ch;
        double k = m.W / lay.Cw;
        var o = new byte[W * H * 4];
        for (int oy = 0; oy < H; oy++)
        {
            double v = (oy + 0.5) / s - pose.Dy;
            for (int ox = 0; ox < W; ox++)
            {
                double u = (ox + 0.5) / s - pose.Dx;
                double ru = px0 + (u - px0) * cr - (v - py0) * sr, rv = py0 + (u - px0) * sr + (v - py0) * cr;
                double x = lay.Ax + (ru - lay.Ax) / pose.Sx, y = lay.Fh + (rv - lay.Fh) / pose.Sy;
                double mx = (x - left) * k, my = (y - top) * k;
                if (!(mx >= 0 && mx < m.W && my >= 0 && my < m.H)) continue;
                int j = (oy * W + ox) * 4;
                if (smooth)
                {
                    double fx = mx - 0.5, fy = my - 0.5;
                    int x0 = (int)Math.Floor(fx), y0 = (int)Math.Floor(fy);
                    double tx = fx - x0, ty = fy - y0, a0 = 0, a1 = 0, a2 = 0, a3 = 0;
                    foreach (var (sx, sy, wgt) in new[] { (x0, y0, (1 - tx) * (1 - ty)), (x0 + 1, y0, tx * (1 - ty)), (x0, y0 + 1, (1 - tx) * ty), (x0 + 1, y0 + 1, tx * ty) })
                    {
                        if (sx < 0 || sx >= m.W || sy < 0 || sy >= m.H || wgt <= 0) continue;
                        int i = (sy * m.W + sx) * 4;
                        double al = m.D[i + 3] * wgt;
                        a0 += m.D[i] * al; a1 += m.D[i + 1] * al; a2 += m.D[i + 2] * al; a3 += al;
                    }
                    if (a3 < 128) continue;
                    o[j] = (byte)(a0 / a3); o[j + 1] = (byte)(a1 / a3); o[j + 2] = (byte)(a2 / a3); o[j + 3] = 255;
                }
                else
                {
                    int i = ((int)my * m.W + (int)mx) * 4;
                    if (m.D[i + 3] < 128) continue;
                    o[j] = (byte)m.D[i]; o[j + 1] = (byte)m.D[i + 1]; o[j + 2] = (byte)m.D[i + 2]; o[j + 3] = 255;
                }
            }
        }
        return (W, H, o);
    }

    static void AddOutline(int W, int H, byte[] px, int width)
    {
        var on = new bool[W * H];
        for (int i = 0; i < W * H; i++) on[i] = px[i * 4 + 3] > 0;
        var grown = (bool[])on.Clone();
        for (int n = 0; n < width; n++)
        {
            var nxt = (bool[])grown.Clone();
            for (int i = 0; i < W * H; i++)
            {
                if (grown[i]) continue;
                int x = i % W, y = i / W;
                if ((x > 0 && grown[i - 1]) || (x < W - 1 && grown[i + 1]) || (y > 0 && grown[i - W]) || (y < H - 1 && grown[i + W])) nxt[i] = true;
            }
            grown = nxt;
        }
        for (int i = 0; i < W * H; i++)
            if (grown[i] && !on[i]) { px[i * 4] = Outline[0]; px[i * 4 + 1] = Outline[1]; px[i * 4 + 2] = Outline[2]; px[i * 4 + 3] = 255; }
    }

    static byte[] Mirror(int W, int H, byte[] px)
    {
        var o = new byte[px.Length];
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) Array.Copy(px, (y * W + x) * 4, o, (y * W + (W - 1 - x)) * 4, 4);
        return o;
    }

    static string Slug(string name)
    {
        var s = Regex.Replace(name.ToLowerInvariant(), "[^a-z0-9]+", "_").Trim('_');
        if (s.Length > 24) s = s[..24];
        return "custom_" + (s.Length > 0 ? s : "pet");
    }

    /// <summary>Make a pest from the picture at path. Returns its id (folder name in your pets folder).</summary>
    public static string Build(string path, string name, string kind = "ground", string faces = "right", bool outline = true, Action<double> progress = null)
    {
        var p = Read(path);
        RemoveFlatBackground(p);
        p = Trim(p);
        if (faces == "left") p = Flip(p);
        bool pixelArt = Math.Max(p.W, p.H) <= PixelArtMax;
        int cw, ch;
        if (pixelArt) { cw = p.W; ch = p.H; }
        else
        {
            ch = TargetH;
            cw = Math.Max(6, (int)Math.Round(p.W * ch / (double)p.H));
            if (cw > MaxW) { cw = MaxW; ch = Math.Max(8, (int)Math.Round(p.H * MaxW / (double)p.W)); }
        }
        var lay = new Layout(cw, ch);
        string pid = Slug(name);
        string folder = Path.Combine(Settings.UserPetsDir, pid);
        for (int n = 2; Directory.Exists(folder); n++) folder = Path.Combine(Settings.UserPetsDir, $"{pid}_{n}");
        pid = Path.GetFileName(folder);
        var poses = kind == "bird" ? BirdPoses : GroundPoses;
        string tmp = folder + ".part";
        if (Directory.Exists(tmp)) Directory.Delete(tmp, true);
        Directory.CreateDirectory(Path.Combine(tmp, "frames"));
        var jobs = new List<int?> { null };
        if (!pixelArt) jobs.AddRange(Scales.Select(s => (int?)s));
        int total = jobs.Count * poses.Count, done = 0;
        foreach (var sdir in jobs)
        {
            int s = sdir ?? 1;
            var master = pixelArt ? p : BoxResize(p, cw * s, ch * s);
            string outDir = sdir == null ? Path.Combine(tmp, "frames") : Path.Combine(tmp, "styles", "_all", "frames", s.ToString());
            Directory.CreateDirectory(outDir);
            foreach (var (fname, pose) in poses)
            {
                var (W, H, img) = Render(master, lay, pose, s, !pixelArt);
                if (outline && (pixelArt || sdir != null)) AddOutline(W, H, img, pixelArt ? 1 : Math.Max(1, (int)Math.Round(s * 0.45)));
                Write(Path.Combine(outDir, $"{fname}_r.png"), W, H, img);
                Write(Path.Combine(outDir, $"{fname}_l.png"), W, H, Mirror(W, H, img));
                progress?.Invoke(++done / (double)total);
            }
        }
        if (!pixelArt) File.WriteAllText(Path.Combine(tmp, "styles", "_all", "style.json"), "{\"name\": \"Picture\", \"scales\": [2, 3, 4]}");
        var anims = JsonNode.Parse(AnimsJson)!.AsObject();
        if (kind == "bird")
        {
            anims["fly"] = JsonNode.Parse("{\"fps\": 6, \"frames\": [\"fly_0\", \"fly_1\"]}");
            anims["peck"] = JsonNode.Parse("{\"fps\": 5, \"frames\": [\"idle_0\", \"peck_0\", \"peck_1\", \"peck_0\", \"peck_1\", \"idle_0\"]}");
        }
        var meta = new JsonObject
        {
            ["name"] = name, ["kind"] = kind, ["spook"] = kind == "bird" ? "fly_away" : "hide", ["can"] = "none", ["nocturnal"] = false, ["picture"] = true,
            ["frame_size"] = new JsonArray((int)lay.Fw, (int)lay.Fh), ["grab"] = new JsonArray(Math.Round(lay.Ax / lay.Fw, 3), Math.Round(2 / lay.Fh, 3)),
            ["top_row"] = 4, ["peek_cols"] = Math.Max(4, (int)Math.Round(cw * 0.6)),
            ["speeds"] = new JsonObject { ["walk"] = 50, ["run"] = 200, ["fly"] = 300 }, ["animations"] = anims, ["lines"] = JsonNode.Parse(LinesJson),
            ["typing"] = new JsonObject { ["frames"] = new JsonArray("hold_0", "hold_1"), ["laptop"] = new JsonArray(lay.Back + cw - 4, lay.Fh - 1) },
            ["created"] = DateTime.Now.ToString("yyyy-MM-dd"), ["source"] = Path.GetFileName(path),
        };
        File.WriteAllText(Path.Combine(tmp, "pet.json"), meta.ToJsonString(new JsonSerializerOptions { WriteIndented = true, TypeInfoResolver = new System.Text.Json.Serialization.Metadata.DefaultJsonTypeInfoResolver() }));
        Directory.Move(tmp, folder);
        return pid;
    }

    // ---------------------------------------------------------------- the windows
    public static void Open(App app)
    {
        var fd = new FileDialog
        {
            FileMode = FileDialog.FileModeEnum.OpenFile, Access = FileDialog.AccessEnum.Filesystem, UseNativeDialog = true, Title = "Choose a picture",
            Filters = new[] { "*.png, *.gif, *.jpg, *.jpeg, *.webp ; Pictures", "*.png ; PNG" },
        };
        fd.FileSelected += path => { fd.QueueFree(); Show(app, path); };
        fd.Canceled += () => fd.QueueFree();
        app.Root.AddChild(fd);
        fd.PopupCentered();
    }

    static void Show(App app, string path)
    {
        Texture2D src;
        try { var im = Image.LoadFromFile(path); src = ImageTexture.CreateFromImage(im); }
        catch { Message("Can't open that picture", "Desktop Pests can read PNG, GIF, JPG and WebP pictures."); return; }
        var d = new Dialog("New pet from a picture");
        var b = d.Body;
        Kit.Text(b, "New pet from a picture", 16, true);
        Kit.Text(b, Path.GetFileName(path), 9, muted: true);
        var body = Kit.Row(b, 12);
        var prev = Kit.Card(body, 10);
        var box = new PanelContainer { CustomMinimumSize = new Vector2(Kit.Px(200), Kit.Px(170)) };
        box.AddThemeStyleboxOverride("panel", UiTheme.Box(Look.T.Card2, Kit.Px(10)));
        prev.AddChild(box);
        float k = Math.Min(Kit.Px(180) / (float)src.GetWidth(), Kit.Px(150) / (float)src.GetHeight());
        if (k > 1) k = Math.Max(1, (float)Math.Floor(k));
        var pic = Kit.Picture(box, src, k, smooth: k < 1);
        pic.SizeFlagsVertical = Control.SizeFlags.ShrinkEnd;
        var form = Kit.Card(body, 14);
        ((Control)form.GetParent()).SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        Kit.Text(form, "Name", 9, muted: true);
        string baseName = Path.GetFileNameWithoutExtension(path).Replace('_', ' ').Replace('-', ' ').Trim();
        baseName = string.Join(' ', baseName.Split(' ', StringSplitOptions.RemoveEmptyEntries).Select(ArtFiles.Cap));
        var name = Kit.Entry(form, baseName.Length > 0 ? baseName[..Math.Min(24, baseName.Length)] : "My Pet", "", 220);
        string kind = "ground", faces = "right";
        bool outline = true;
        Kit.Text(form, "It...", 9, muted: true);
        var kr = Kit.Row(form, 4);
        var g1 = new ButtonGroup();
        foreach (var (id, lab) in new[] { ("ground", "Walks"), ("bird", "Flies") })
        {
            var btn = new Button { Text = lab, ToggleMode = true, ButtonGroup = g1, ButtonPressed = id == kind, FocusMode = Control.FocusModeEnum.None };
            btn.AddThemeStyleboxOverride("pressed", UiTheme.Box(Look.T.Accent, Kit.Px(14), null, 0, Kit.Px(6)));
            btn.AddThemeColorOverride("font_pressed_color", Look.T.AccentInk);
            string i2 = id; btn.Pressed += () => kind = i2;
            kr.AddChild(btn);
        }
        Kit.Text(form, "In the picture it faces", 9, muted: true);
        var fr = Kit.Row(form, 4);
        var g2 = new ButtonGroup();
        foreach (var (id, lab) in new[] { ("left", "Left"), ("right", "Right") })
        {
            var btn = new Button { Text = lab, ToggleMode = true, ButtonGroup = g2, ButtonPressed = id == faces, FocusMode = Control.FocusModeEnum.None };
            btn.AddThemeStyleboxOverride("pressed", UiTheme.Box(Look.T.Accent, Kit.Px(14), null, 0, Kit.Px(6)));
            btn.AddThemeColorOverride("font_pressed_color", Look.T.AccentInk);
            string i2 = id; btn.Pressed += () => faces = i2;
            fr.AddChild(btn);
        }
        Kit.Toggle(form, "Dark outline", true, v => outline = v, "Helps it stand out on any wallpaper.", 260);
        Kit.Text(b, "Tip: use a picture with a see-through background. A plain white or green background is removed automatically.", 8, muted: true, wrap: 460);
        var foot = Kit.Row(b);
        var status = Kit.Text(foot, "", 9, muted: true);
        status.SizeFlagsVertical = Control.SizeFlags.ShrinkCenter;
        Kit.Spacer(foot);
        Kit.Pill(foot, "Cancel", d.Close, "ghost");
        Button go = null;
        go = Kit.Pill(foot, "Make my pet", () =>
        {
            string nm = name.Text.Trim();
            if (nm.Length > 24) nm = nm[..24];
            if (nm.Length == 0) nm = "My Pet";
            go.Disabled = true;
            status.Text = "Making frames...";
            double prog = 0;
            var task = Task.Run(() => Build(path, nm, kind, faces, outline, f => prog = f));
            var t = new Timer { WaitTime = 0.1, Autostart = true };
            t.Timeout += () =>
            {
                if (!task.IsCompleted) { status.Text = $"Making frames... {(int)(prog * 100)}%"; return; }
                t.QueueFree();
                if (task.IsFaulted)
                {
                    var err = task.Exception?.InnerException?.Message ?? "Something went wrong.";
                    Log.Error("picture pet: " + err);
                    status.Text = "";
                    go.Disabled = false;
                    Message("Couldn't make a pet from that", err);
                    return;
                }
                d.Close();
                app.PestAdded(task.Result);
            };
            d.Win.AddChild(t);
        }, "primary");
        d.Show();
    }

    /// <summary>Remove a picture pet (only ones made here, in your pets folder).</summary>
    public static void Delete(App app, string pid)
    {
        string folder = Path.Combine(Settings.UserPetsDir, pid);
        if (!Directory.Exists(folder)) return;
        string name = app.Names.GetValueOrDefault(pid, pid);
        var d = new Dialog("Delete pet");
        Kit.Text(d.Body, $"Delete {name}?", 13, true);
        Kit.Text(d.Body, "This removes its frames from your settings folder and can't be undone.", 10, wrap: 360);
        var btns = d.Buttons();
        Kit.Pill(btns, "Keep", d.Close, "ghost");
        Kit.Pill(btns, "Delete", () =>
        {
            d.Close();
            app.PestRemoved(pid);
            try { Directory.Delete(folder, true); } catch (Exception e) { Log.Error("delete pet: " + e.Message); }
        }, "primary");
        d.Show();
    }

    public static void Message(string title, string text)
    {
        var d = new Dialog(title);
        Kit.Text(d.Body, title, 12, true);
        Kit.Text(d.Body, text, 10, wrap: 360);
        var btns = d.Buttons();
        Kit.Pill(btns, "OK", d.Close, "primary");
        d.Show();
    }
}
