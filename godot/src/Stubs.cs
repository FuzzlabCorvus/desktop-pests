using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

// Temporary stand-ins while the port is in progress; each is replaced by the real thing.
public sealed class Music
{
    public Music(App app) { }
    public void Apply() { }
    public void Tick(double dt) { }
    public void Stop() { }
    public void WeatherChanged() { }
    public object Status() => null;
    public static readonly string[] Palettes = { "Dawn" };
}
