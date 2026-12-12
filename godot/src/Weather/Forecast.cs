using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using System.Text.Json.Nodes;
using System.Threading.Tasks;

namespace DesktopPests;

public sealed class WeatherNow
{
    public string Kind = "clear";
    public float Intensity;
    public bool Windy, Hot, Cold, Night, Hail, Petals;
    public double? Temp;
    public float? WindX;              // from the forecast: -1 (blowing west, hard) .. 1 (blowing east, hard)
    public string Text = "";

    public bool Wet => Kind == "rain" || Kind == "storm";

    /// <summary>The one thing worth remarking on, most dramatic first.</summary>
    public string Key()
    {
        if (Hail) return "hail";
        if (Kind == "storm") return "storm";
        if (Kind == "snow") return "snow";
        if (Kind == "rain") return "rain";
        if (Kind == "fog") return "fog";
        if (Petals) return "petals";
        if (Windy) return "windy";
        if (Hot) return "hot";
        if (Cold) return "cold";
        if (Night) return "night";
        return Kind;
    }

    public float Speed() => Kind == "snow" ? 0.75f : Hot ? 0.8f : 1f;
}

/// <summary>Where the weather comes from: off, your town (Open-Meteo, fetched in the background about every
/// 30 minutes), or a fixed mood picked from the menu.</summary>
public sealed class Forecast
{
    public const string Api = "https://api.open-meteo.com/v1/forecast";
    public const string Geo = "https://geocoding-api.open-meteo.com/v1/search";
    const double Every = 30 * 60;

    public static readonly (string id, string label)[] Modes = {
        ("clear", "Always sunny"), ("cloudy", "Always cloudy"), ("drizzle", "Always drizzly"), ("rain", "Always rainy"),
        ("storm", "Always stormy (no flashes)"), ("hail", "Always hailing"), ("snow", "Always snowy"),
        ("blizzard", "Always a blizzard"), ("fog", "Always foggy"), ("windy", "Always windy"), ("hot", "Always a heatwave"),
        ("petals", "Always cherry blossom season") };

    static readonly Dictionary<int, (string kind, float inten, string text)> Wmo = new()
    {
        [0] = ("clear", 0, "Clear"), [1] = ("clear", 0, "Mainly clear"), [2] = ("cloudy", 0, "Partly cloudy"), [3] = ("cloudy", 0, "Overcast"),
        [45] = ("fog", 0.8f, "Fog"), [48] = ("fog", 0.9f, "Freezing fog"), [51] = ("rain", 0.3f, "Light drizzle"), [53] = ("rain", 0.4f, "Drizzle"),
        [55] = ("rain", 0.5f, "Heavy drizzle"), [56] = ("rain", 0.4f, "Freezing drizzle"), [57] = ("rain", 0.5f, "Freezing drizzle"),
        [61] = ("rain", 0.45f, "Light rain"), [63] = ("rain", 0.7f, "Rain"), [65] = ("rain", 1.0f, "Heavy rain"),
        [66] = ("rain", 0.5f, "Freezing rain"), [67] = ("rain", 0.9f, "Freezing rain"), [71] = ("snow", 0.35f, "Light snow"),
        [73] = ("snow", 0.6f, "Snow"), [75] = ("snow", 1.0f, "Heavy snow"), [77] = ("snow", 0.3f, "Snow grains"),
        [80] = ("rain", 0.5f, "Rain showers"), [81] = ("rain", 0.75f, "Rain showers"), [82] = ("rain", 1.0f, "Violent rain showers"),
        [85] = ("snow", 0.5f, "Snow showers"), [86] = ("snow", 0.9f, "Snow showers"), [95] = ("storm", 0.9f, "Thunderstorm"),
        [96] = ("storm", 1.0f, "Thunderstorm with hail"), [97] = ("storm", 1.0f, "Heavy thunderstorm"), [99] = ("storm", 1.0f, "Thunderstorm with hail"),
    };

    public static readonly Dictionary<string, string[]> Lines = new()
    {
        ["rain"] = new[] { "ugh. wet.", "*shakes off*", "the trash is getting soggy", "rain! hide the snacks", "drip. drip. drip." },
        ["storm"] = new[] { "*rumble* nope. nope.", "big storm. staying in the bin.", "the sky is yelling again", "this is a lid-down kind of day" },
        ["snow"] = new[] { "snow!! *pounces on a flake*", "cold paws. cold paws.", "winter trash wonderland", "*catches a snowflake*" },
        ["fog"] = new[] { "who's there? ...oh. me.", "can't see the trash. can smell it though", "spooky out", "*squints*" },
        ["windy"] = new[] { "*fur goes sideways*", "hold onto your snacks!", "the wind took my napkin", "WHOOSH" },
        ["hot"] = new[] { "too hot. melting.", "*sprawls flat*", "is the trash can shady? asking for me", "need a cold puddle" },
        ["cold"] = new[] { "brr.", "*fluffs up*", "cold. need a warm bin.", "my nose is an ice cube" },
        ["night"] = new[] { "night shift begins", "*yawns*", "dark out. good trash weather." },
        ["clear"] = new[] { "nice day for trash.", "sunshine on my rump", "*basks*", "good day to be a pest" },
        ["cloudy"] = new[] { "grey day. cosy day.", "clouds are just sky trash", "*looks up* hm." },
        ["hail"] = new[] { "OW. ow. sky rocks!", "*hides under the lid*", "ice pebbles?! from the SKY?", "hail no." },
        ["petals"] = new[] { "*achoo*", "pretty sky confetti", "*wears a petal hat*", "spring trash is the best trash" },
    };
    public static readonly Dictionary<string, Dictionary<string, string[]>> Species = new()
    {
        ["cat"] = new() { ["rain"] = new[] { "absolutely not going out in that.", "*glares at the rain*" }, ["snow"] = new[] { "cold floor. disgusting.", "*shakes each paw*" } },
        ["crow"] = new() { ["rain"] = new[] { "wet feathers. rude.", "caw. (soggy)" }, ["windy"] = new[] { "wheee- *tumbles*" } },
        ["magpie"] = new() { ["rain"] = new[] { "my shiny things will rust!" } },
        ["seagull"] = new() { ["windy"] = new[] { "MINE! (the wind)", "*hovers in place, smug*" }, ["rain"] = new[] { "just like home" } },
        ["dog"] = new() { ["rain"] = new[] { "wet dog smell incoming", "rain is just nature's hi-hats" }, ["snow"] = new[] { "SNOW! *zoomies*" }, ["hot"] = new[] { "*pants to the beat*" } },
        ["spider"] = new() { ["rain"] = new[] { "staying up here where it's dry", "*checks the web for leaks*" }, ["windy"] = new[] { "hold on, web. hold on." } },
        ["possum"] = new() { ["cold"] = new[] { "*plays dead to save energy*" }, ["storm"] = new[] { "*faints dramatically*" } },
        ["jimothy"] = new() { ["rain"] = new[] { "Jimothy does not do wet.", "*round and damp*" }, ["snow"] = new[] { "*makes a jimothy-shaped snow angel*" } },
        ["rat"] = new() { ["rain"] = new[] { "*squeak* soggy whiskers" }, ["cold"] = new[] { "*squeak* brrr" } },
    };

    readonly App app;
    readonly ConcurrentQueue<(bool ok, string payload)> q = new();
    public WeatherNow Data;
    double fetchedAt, nextFetch;
    bool busy;
    public string Error;
    string lastKey;
    public static readonly HttpClient Http = MakeHttp();

    static HttpClient MakeHttp()
    {
        var h = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
        h.DefaultRequestHeaders.UserAgent.ParseAdd($"DesktopPests/{App.Version}");
        return h;
    }

    public Forecast(App app) { this.app = app; }

    // ---- Random: one of the moods above, a new one every so often (never the same twice in a row)
    public static readonly (string id, string label)[] RandomEvery = {
        ("10", "Every 10 minutes"), ("20", "Every 20 minutes"), ("30", "Every 30 minutes"), ("60", "Every hour"), ("120", "Every 2 hours"), ("240", "Every 4 hours") };
    string randomMode;
    double randomUntil;

    public string RandomPick()
    {
        double now = Clock.Wall;
        if (randomMode == null || now >= randomUntil)
        {
            var pool = Modes.Select(x => x.id).Where(id => id != randomMode).ToList();
            randomMode = pool[Rng.R.Next(pool.Count)];
            double mins = double.TryParse(Settings.Str("weather_random_every", "30"), NumberStyles.Float, CultureInfo.InvariantCulture, out var m) ? m : 30;
            if (Main.Args.TryGetValue("random-weather-seconds", out var ss)) mins = double.Parse(ss, CultureInfo.InvariantCulture) / 60;    // tests
            randomUntil = now + Math.Max(1, mins * 60);
        }
        return randomMode;
    }

    /// <summary>A new random mood now (picking Random again, or changing how often).</summary>
    public void Reroll() => randomUntil = 0;

    public string RandomStatus()
    {
        if (Mode != "random" || randomMode == null) return null;
        string label = Modes.FirstOrDefault(x => x.id == randomMode).label ?? randomMode;
        label = label.StartsWith("Always ") ? label[7..] : label;
        int left = Math.Max(1, (int)Math.Ceiling((randomUntil - Clock.Wall) / 60));
        return $"Random: {label} for now (next change in {(left >= 60 ? $"{left / 60} h {left % 60} min" : $"{left} min")})";
    }

    public string Mode => Settings.Str("weather", "off");

    public WeatherNow Now()
    {
        string m = Mode;
        if (m == "off") return null;
        if (m == "local") return Data != null && Clock.Wall - fetchedAt < 3 * 3600 ? Data : null;
        if (m == "random") m = RandomPick();
        int hour = DateTime.Now.Hour;
        bool night = hour >= 20 || hour < 6;
        return m switch
        {
            "clear" => new WeatherNow { Kind = "clear", Night = night },
            "cloudy" => new WeatherNow { Kind = "cloudy", Intensity = 0.7f, Night = night },
            "drizzle" => new WeatherNow { Kind = "rain", Intensity = 0.3f, Night = night },
            "rain" => new WeatherNow { Kind = "rain", Intensity = 0.7f, Night = night },
            "storm" => new WeatherNow { Kind = "storm", Intensity = 1, Windy = true, Night = night },
            "hail" => new WeatherNow { Kind = "storm", Intensity = 0.9f, Night = night, Hail = true },
            "snow" => new WeatherNow { Kind = "snow", Intensity = 0.7f, Cold = true, Night = night },
            "blizzard" => new WeatherNow { Kind = "snow", Intensity = 1, Windy = true, Cold = true, Night = night },
            "fog" => new WeatherNow { Kind = "fog", Intensity = 0.85f, Night = night },
            "windy" => new WeatherNow { Kind = "clear", Windy = true, Night = night },
            "hot" => new WeatherNow { Kind = "clear", Hot = true, Night = night },
            "petals" => new WeatherNow { Kind = "clear", Night = night, Petals = true },
            _ => null,
        };
    }

    static double? D(JsonNode n) => n is JsonValue v && v.TryGetValue(out double d) ? d : null;

    public static WeatherNow Parse(JsonNode j)
    {
        var c = j["current"];
        int code = (int)(D(c["weather_code"]) ?? 0);
        var (kind, inten, text) = Wmo.TryGetValue(code, out var w) ? w : ("cloudy", 0f, "Cloudy");
        double? temp = D(c["temperature_2m"]);
        double wind = D(c["wind_speed_10m"]) ?? 0;
        double? heading = D(c["wind_direction_10m"]);       // where the wind comes FROM, in degrees
        float? windX = null;
        if (heading != null)
        {
            double east = -Math.Sin(heading.Value * Math.PI / 180) * wind;
            windX = (float)Math.Clamp(east / 45.0, -1, 1);
        }
        if (kind == "cloudy") inten = (float)Math.Clamp((D(c["cloud_cover"]) ?? 60) / 100, 0.3, 1.0);
        return new WeatherNow
        {
            Kind = kind, Intensity = inten, Windy = wind >= 30 || (kind == "storm" && code != 96 && code != 99),
            Hot = temp >= 30, Cold = temp <= -2, Night = (D(c["is_day"]) ?? 1) == 0, Temp = temp, Text = text,
            Hail = code == 96 || code == 99, WindX = windX,
        };
    }

    public void RefreshNow() { nextFetch = 0; Data = null; Error = null; }

    void Fetch()
    {
        busy = true;
        var ci = CultureInfo.InvariantCulture;
        string url = $"{Api}?latitude={Settings.Num("weather_lat").ToString("0.00", ci)}&longitude={Settings.Num("weather_lon").ToString("0.00", ci)}" +
                     "&current=temperature_2m,is_day,precipitation,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m&timezone=auto";
        Task.Run(async () =>
        {
            try { q.Enqueue((true, await Http.GetStringAsync(url))); }
            catch (Exception e) { q.Enqueue((false, e.Message)); }      // offline, timeout, bad reply: try again later
        });
    }

    public void Tick()
    {
        while (q.TryDequeue(out var item))
        {
            busy = false;
            if (item.ok)
            {
                try
                {
                    Data = Parse(JsonNode.Parse(item.payload));
                    fetchedAt = Clock.Wall;
                    Error = null;
                    nextFetch = Clock.Wall + Every;
                }
                catch (Exception e) { Error = $"unexpected reply ({e.Message})"; nextFetch = Clock.Wall + 600; }
            }
            else { Error = item.payload; nextFetch = Clock.Wall + 600; Log.Error("weather: " + item.payload); }
        }
        if (Mode == "local" && !Settings.IsNull("weather_lat") && !busy && Clock.Wall >= nextFetch) Fetch();
        var wx = Now();
        string key = wx?.Key();
        if (key != lastKey)
        {
            if (key != null && lastKey != null) app.WeatherChanged(wx);
            Main.Event("weather now " + (key ?? "none"));
            lastKey = key;
        }
    }

    public string Status()
    {
        if (Mode != "local") return null;
        if (Data != null)
        {
            string temp = Data.Temp is double t ? $", {t:0}°C / {t * 9 / 5 + 32:0}°F" : "";
            return $"Now: {Data.Text}{temp}";
        }
        if (Error != null) return "Couldn't reach the weather service (will retry)";
        return "Looking up the weather...";
    }
}
