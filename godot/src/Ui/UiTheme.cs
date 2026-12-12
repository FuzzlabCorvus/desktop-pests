using Godot;

namespace DesktopPests;

/// <summary>A Godot theme built from the current palette (Cozy / Warm, light / dark), for menus and windows.</summary>
public static class UiTheme
{
    static Theme cached;
    static string cachedKey;

    public static StyleBoxFlat Box(Color bg, float radius = 10, Color? border = null, int bw = 0, float pad = 0)
    {
        var s = new StyleBoxFlat { BgColor = bg };
        s.SetCornerRadiusAll((int)radius);
        if (border is { } b) { s.BorderColor = b; s.SetBorderWidthAll(bw); }
        s.ContentMarginLeft = s.ContentMarginRight = s.ContentMarginTop = s.ContentMarginBottom = pad;
        s.AntiAliasing = true;
        return s;
    }

    public static Theme Get()
    {
        var T = Look.T;
        string key = T.Name + T.Dark + App.Dpi;
        if (cached != null && cachedKey == key) return cached;
        cachedKey = key;
        float d = App.Dpi;
        var th = new Theme();
        th.DefaultFont = Look.UiFont;
        th.DefaultFontSize = Look.Pt(10);
        // menus
        var panel = Box(T.Card, 10 * d, T.Line, 1, 6 * d);
        th.SetStylebox("panel", "PopupMenu", panel);
        th.SetStylebox("hover", "PopupMenu", Box(T.Soft, 6 * d));
        var sep = new StyleBoxLine { Color = T.Line, Thickness = 1, GrowBegin = -8 * d, GrowEnd = -8 * d };
        th.SetStylebox("separator", "PopupMenu", sep);
        th.SetStylebox("labeled_separator_left", "PopupMenu", sep);
        th.SetStylebox("labeled_separator_right", "PopupMenu", sep);
        th.SetColor("font_color", "PopupMenu", T.Ink);
        th.SetColor("font_hover_color", "PopupMenu", T.Ink);
        th.SetColor("font_disabled_color", "PopupMenu", T.Muted);
        th.SetColor("font_separator_color", "PopupMenu", T.Muted);
        th.SetColor("font_accelerator_color", "PopupMenu", T.Muted);
        th.SetFont("font", "PopupMenu", Look.UiFont);
        th.SetFont("font_separator", "PopupMenu", Look.Bold);
        th.SetFontSize("font_size", "PopupMenu", Look.Pt(10));
        th.SetFontSize("font_separator_size", "PopupMenu", Look.Pt(9));
        th.SetConstant("v_separation", "PopupMenu", (int)(9 * d));
        th.SetConstant("h_separation", "PopupMenu", (int)(8 * d));
        th.SetConstant("item_start_padding", "PopupMenu", (int)(10 * d));
        th.SetConstant("item_end_padding", "PopupMenu", (int)(14 * d));
        th.SetIcon("checked", "PopupMenu", Dot(T.Accent, true, d));
        th.SetIcon("unchecked", "PopupMenu", Dot(T.Line, true, d, hollow: true));
        th.SetIcon("radio_checked", "PopupMenu", Dot(T.Accent, false, d));
        th.SetIcon("radio_unchecked", "PopupMenu", Dot(T.Line, false, d, hollow: true));
        th.SetIcon("submenu", "PopupMenu", Arrow(T.Muted, d));
        // windows and controls
        th.SetStylebox("panel", "Panel", Box(T.Bg, 0));
        th.SetStylebox("panel", "PanelContainer", Box(T.Card, 14 * d, T.Line, 1, 14 * d));
        th.SetColor("font_color", "Label", T.Ink);
        th.SetColor("font_color", "CheckBox", T.Ink);
        th.SetColor("font_hover_color", "CheckBox", T.Ink);
        th.SetColor("font_pressed_color", "CheckBox", T.Ink);
        th.SetColor("font_hover_pressed_color", "CheckBox", T.Ink);
        th.SetColor("font_focus_color", "CheckBox", T.Ink);
        foreach (var t in new[] { "CheckBox", "CheckButton" })
        {
            th.SetStylebox("normal", t, Box(Colors.Transparent, 6 * d, null, 0, 4 * d));
            th.SetStylebox("hover", t, Box(T.Card2, 6 * d, null, 0, 4 * d));
            th.SetStylebox("pressed", t, Box(Colors.Transparent, 6 * d, null, 0, 4 * d));
            th.SetStylebox("hover_pressed", t, Box(T.Card2, 6 * d, null, 0, 4 * d));
            th.SetStylebox("focus", t, new StyleBoxEmpty());
        }
        th.SetColor("font_color", "CheckButton", T.Ink);
        th.SetColor("font_hover_color", "CheckButton", T.Ink);
        th.SetColor("font_pressed_color", "CheckButton", T.Ink);
        th.SetColor("font_hover_pressed_color", "CheckButton", T.Ink);
        th.SetIcon("checked", "CheckBox", Dot(T.Accent, true, d));
        th.SetIcon("unchecked", "CheckBox", Dot(T.Line, true, d, hollow: true));
        th.SetIcon("radio_checked", "CheckBox", Dot(T.Accent, false, d));
        th.SetIcon("radio_unchecked", "CheckBox", Dot(T.Line, false, d, hollow: true));
        th.SetIcon("checked", "CheckButton", Switch(T.Accent, T.AccentInk, true, d));
        th.SetIcon("unchecked", "CheckButton", Switch(T.Track, T.Card, false, d));
        // buttons (soft by default; "Primary" and "Ghost" variations)
        Btn(th, "Button", T.Card2, Look.Shade(T.Card2, T.Dark ? 0.08f : -0.05f), T.Ink, d);
        th.SetTypeVariation("Primary", "Button");
        Btn(th, "Primary", T.Accent, Look.Shade(T.Accent, T.Dark ? 0.18f : -0.16f), T.AccentInk, d);
        th.SetTypeVariation("Ghost", "Button");
        Btn(th, "Ghost", Colors.Transparent, T.Card2, T.Muted, d);
        th.SetFont("font", "Button", Look.Bold);
        th.SetFont("font", "Primary", Look.Bold);
        th.SetFont("font", "Ghost", Look.Bold);
        // text fields
        foreach (var t in new[] { "LineEdit", "TextEdit", "SpinBox" })
        {
            th.SetStylebox("normal", t, Box(T.Card2, 8 * d, T.Line, 1, 8 * d));
            th.SetStylebox("focus", t, Box(T.Card2, 8 * d, T.Accent, 2, 8 * d));
            th.SetStylebox("read_only", t, Box(T.Card2, 8 * d, T.Line, 1, 8 * d));
            th.SetColor("font_color", t, T.Ink);
            th.SetColor("font_placeholder_color", t, T.Muted);
            th.SetColor("caret_color", t, T.Accent);
            th.SetColor("selection_color", t, T.Soft);
            th.SetColor("font_selected_color", t, T.Ink);
        }
        th.SetStylebox("background", "TextEdit", Box(T.Card2, 8 * d));
        // sliders
        th.SetStylebox("slider", "HSlider", Box(T.Track, 4 * d, null, 0, 2 * d));
        th.SetStylebox("grabber_area", "HSlider", Box(T.Accent, 4 * d, null, 0, 2 * d));
        th.SetStylebox("grabber_area_highlight", "HSlider", Box(T.Accent, 4 * d, null, 0, 2 * d));
        th.SetIcon("grabber", "HSlider", Knob(T.Accent, T.Card, d));
        th.SetIcon("grabber_highlight", "HSlider", Knob(T.Accent, T.Card, d));
        // option buttons
        Btn(th, "OptionButton", T.Card2, Look.Shade(T.Card2, T.Dark ? 0.08f : -0.05f), T.Ink, d);
        th.SetIcon("arrow", "OptionButton", Arrow(T.Muted, d, down: true));
        // scrolling
        th.SetStylebox("panel", "ScrollContainer", new StyleBoxEmpty());
        th.SetStylebox("scroll", "VScrollBar", Box(Colors.Transparent, 4 * d, null, 0, 2 * d));
        th.SetStylebox("grabber", "VScrollBar", Box(T.Line, 4 * d, null, 0, 3 * d));
        th.SetStylebox("grabber_highlight", "VScrollBar", Box(T.Muted, 4 * d, null, 0, 3 * d));
        th.SetStylebox("grabber_pressed", "VScrollBar", Box(T.Muted, 4 * d, null, 0, 3 * d));
        // tabs
        th.SetStylebox("tab_selected", "TabBar", Box(T.Card, 8 * d, null, 0, 10 * d));
        th.SetStylebox("tab_unselected", "TabBar", Box(Colors.Transparent, 8 * d, null, 0, 10 * d));
        th.SetStylebox("tab_hovered", "TabBar", Box(T.Card2, 8 * d, null, 0, 10 * d));
        th.SetColor("font_selected_color", "TabBar", T.Ink);
        th.SetColor("font_unselected_color", "TabBar", T.Muted);
        th.SetColor("font_hovered_color", "TabBar", T.Ink);
        th.SetFont("font", "TabBar", Look.Bold);
        th.SetStylebox("panel", "ItemList", Box(T.Card2, 8 * d, T.Line, 1, 6 * d));
        th.SetStylebox("focus", "ItemList", new StyleBoxEmpty());
        th.SetStylebox("selected", "ItemList", Box(T.Soft, 6 * d));
        th.SetStylebox("selected_focus", "ItemList", Box(T.Soft, 6 * d));
        th.SetColor("font_color", "ItemList", T.Ink);
        th.SetColor("font_selected_color", "ItemList", T.Ink);
        // tooltips: Godot 4 draws them as a PopupPanel ("panel" of TooltipPanel) holding a TooltipLabel
        var tip = Box(T.Card, 3 * d, T.Line, 1, 0);     // small corners: the popup behind them is square
        tip.ContentMarginLeft = tip.ContentMarginRight = 8 * d;
        tip.ContentMarginTop = tip.ContentMarginBottom = 5 * d;
        th.SetStylebox("panel", "TooltipPanel", tip);
        th.SetColor("font_color", "TooltipLabel", T.Ink);
        th.SetColor("font_shadow_color", "TooltipLabel", Colors.Transparent);
        th.SetFont("font", "TooltipLabel", Look.UiFont);
        th.SetFontSize("font_size", "TooltipLabel", Look.Pt(9));
        cached = th;
        return th;
    }

    static void Btn(Theme th, string type, Color bg, Color hover, Color ink, float d)
    {
        th.SetStylebox("normal", type, Box(bg, 16 * d, null, 0, 0) is var n ? Pad(n, 16 * d, 7 * d) : null);
        th.SetStylebox("hover", type, Pad(Box(hover, 16 * d), 16 * d, 7 * d));
        th.SetStylebox("pressed", type, Pad(Box(hover, 16 * d), 16 * d, 7 * d));
        th.SetStylebox("disabled", type, Pad(Box(Look.T.Card2, 16 * d), 16 * d, 7 * d));
        th.SetStylebox("focus", type, new StyleBoxEmpty());
        th.SetColor("font_color", type, ink);
        th.SetColor("font_hover_color", type, ink);
        th.SetColor("font_pressed_color", type, ink);
        th.SetColor("font_focus_color", type, ink);
        th.SetColor("font_disabled_color", type, Look.T.Muted);
    }

    /// <summary>The look of a chosen segment (an accent pill), padded like an ordinary button so a segment keeps
    /// its width whether it's chosen or not (a narrower pressed style clipped the label once it was deselected).</summary>
    public static StyleBoxFlat Chosen() => Pad(Box(Look.T.Accent, Kit.Px(14), null, 0, 0), Kit.Px(16), Kit.Px(7));

    static StyleBoxFlat Pad(StyleBoxFlat s, float h, float v)
    {
        s.ContentMarginLeft = s.ContentMarginRight = h;
        s.ContentMarginTop = s.ContentMarginBottom = v;
        return s;
    }

    static ImageTexture Dot(Color c, bool square, float d, bool hollow = false)
    {
        int n = (int)(16 * d);
        var img = Image.CreateEmpty(n, n, false, Image.Format.Rgba8);
        float r = n * 0.36f, cx = n / 2f - 0.5f;
        for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float dx = x - cx, dy = y - cx;
                float dist = square ? System.Math.Max(System.Math.Abs(dx), System.Math.Abs(dy)) * 0.92f + System.MathF.Sqrt(dx * dx + dy * dy) * 0.08f
                                    : System.MathF.Sqrt(dx * dx + dy * dy);
                float a = System.Math.Clamp(r - dist + 0.5f, 0, 1);
                if (hollow) a *= System.Math.Clamp(dist - (r - 1.6f * d) + 0.5f, 0, 1);
                if (a > 0) img.SetPixel(x, y, new Color(c, a));
            }
        if (!hollow && square)                 // a tick
            for (int i = 0; i < n; i++)
            {
                float t = i / (float)n;
                int x = (int)(n * (0.3f + t * 0.42f));
                int y = t < 0.35f ? (int)(n * (0.5f + t * 0.5f)) : (int)(n * (0.67f - (t - 0.35f) * 0.6f));
                for (int k = -1; k <= 0; k++)
                    if (x >= 0 && x < n && y + k >= 0 && y + k < n) img.SetPixel(x, y + k, Look.T.AccentInk);
            }
        else if (!hollow)
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float dx = x - cx, dy = y - cx;
                    if (dx * dx + dy * dy < r * r * 0.18f) img.SetPixel(x, y, Look.T.AccentInk);
                }
        return ImageTexture.CreateFromImage(img);
    }

    static ImageTexture Switch(Color track, Color knob, bool on, float d)
    {
        int w = (int)(34 * d), h = (int)(20 * d);
        var img = Image.CreateEmpty(w, h, false, Image.Format.Rgba8);
        float r = h / 2f;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
            {
                float cx = System.Math.Clamp(x + 0.5f, r, w - r), dx = x + 0.5f - cx, dy = y + 0.5f - r;
                float a = System.Math.Clamp(r - System.MathF.Sqrt(dx * dx + dy * dy), 0, 1);
                if (a > 0) img.SetPixel(x, y, new Color(track, a));
                float kx = on ? w - r : r, kdx = x + 0.5f - kx;
                float ka = System.Math.Clamp(r - 2.5f * d - System.MathF.Sqrt(kdx * kdx + dy * dy), 0, 1);
                if (ka > 0) img.SetPixel(x, y, img.GetPixel(x, y).Lerp(knob, ka) with { A = 1 });
            }
        return ImageTexture.CreateFromImage(img);
    }

    static ImageTexture Knob(Color c, Color inner, float d)
    {
        int n = (int)(18 * d);
        var img = Image.CreateEmpty(n, n, false, Image.Format.Rgba8);
        float r = n / 2f;
        for (int y = 0; y < n; y++)
            for (int x = 0; x < n; x++)
            {
                float dx = x + 0.5f - r, dy = y + 0.5f - r, dist = System.MathF.Sqrt(dx * dx + dy * dy);
                float a = System.Math.Clamp(r - 0.5f - dist, 0, 1);
                if (a > 0) img.SetPixel(x, y, new Color(dist < r - 4 * d ? inner : c, a));
            }
        return ImageTexture.CreateFromImage(img);
    }

    static ImageTexture Arrow(Color c, float d, bool down = false)
    {
        int n = (int)(12 * d);
        var img = Image.CreateEmpty(n, n, false, Image.Format.Rgba8);
        for (int i = 0; i < n / 3; i++)
            for (int k = -1; k <= 0; k++)
            {
                int a = n / 3 + i, b1 = n / 2 - n / 3 + i, b2 = n / 2 + n / 3 - i;
                if (!down) { Set(img, a, b1 + k, c); Set(img, a, b2 + k - 1, c); }
                else { Set(img, b1 + k, a, c); Set(img, b2 + k - 1, a, c); }
            }
        return ImageTexture.CreateFromImage(img);
    }

    static void Set(Image img, int x, int y, Color c)
    {
        if (x >= 0 && y >= 0 && x < img.GetWidth() && y < img.GetHeight()) img.SetPixel(x, y, c);
    }
}
