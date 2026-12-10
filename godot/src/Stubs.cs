using System;
using System.Collections.Generic;
using Godot;

namespace DesktopPests;

// Temporary stand-ins while the port is in progress; each is replaced by the real thing.
public sealed class WeatherFx
{
    public WeatherFx(App app) { }
    public float? DrySpot(Area a, float ground, int w, int h, float cx) => null;
    public void Clear() { }
    public void Step(double dt) { }
    public void Sync() { }
    public void Rebuild() { }
    public void Restack() { }
    public void Lift() { }
    public IEnumerable<IntPtr> BackWindows() => Array.Empty<IntPtr>();
    public void RaiseFor(Thing t) { }
    public object Status() => null;
}
public sealed class PestDen
{
    public PestDen(App app) { }
    public void Open(string page = null) { }
    public void Refresh() { }
    public void Rebuild(string page) { }
    public void RefreshTodo() { }
    public void Tick() { }
    public bool IsOpen => false;
}
public sealed class Music
{
    public Music(App app) { }
    public void Apply() { }
    public void Tick(double dt) { }
    public void Stop() { }
    public void WeatherChanged() { }
    public object Status() => null;
}
public sealed class Splash
{
    readonly Action rel; bool done;
    public Splash(App app, Action release, Action cancel) { rel = release; }
    public void Release() { if (!done) { done = true; rel(); } }
    public void Tick() { }
    public void Lift() { }
}
public sealed class SetupWindow { public SetupWindow(App app, Action done) { Settings.Set("setup_done", true); done(); } }
public static class PlaceWindow { public static void Open(App app) { } }
public static class AboutWindow { public static void Open(App app) { } }
