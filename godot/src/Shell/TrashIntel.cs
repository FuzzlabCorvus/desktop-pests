using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading.Tasks;

namespace DesktopPests;

/// <summary>Original file names of items in your own Recycle Bin, refreshed in the background. Read-only:
/// only the small "$I" index files Windows keeps in X:\$Recycle.Bin\&lt;your SID&gt;\ are read, for the names.
/// Nothing is opened, restored or deleted, and other users' folders are skipped.</summary>
public sealed class TrashIntel
{
    List<string> names = new();
    double last;
    volatile bool busy;

    public void Refresh(bool force = false)
    {
        if (!OperatingSystem.IsWindows() || busy || (!force && Clock.Wall - last < 120)) return;
        busy = true;
        Task.Run(() =>
        {
            try { names = Read(); }
            catch (Exception e) { Log.Error("recycle bin: " + e.Message); }
            finally { last = Clock.Wall; busy = false; }
        });
    }

    public string Pick() { var n = names; return n.Count > 0 ? Rng.Pick(n) : null; }

    public static List<string> Read(int limit = 2000)
    {
        var o = new List<string>();
        foreach (var drive in DriveInfo.GetDrives())
        {
            if (drive.DriveType != DriveType.Fixed) continue;
            string root = Path.Combine(drive.RootDirectory.FullName, "$Recycle.Bin");
            string[] sids;
            try { sids = Directory.GetDirectories(root); } catch { continue; }
            foreach (var folder in sids)
            {
                string[] entries;
                try { entries = Directory.GetFiles(folder, "$I*"); } catch { continue; }     // another user's bin
                foreach (var entry in entries)
                {
                    try
                    {
                        var data = new byte[4096];
                        int n;
                        using (var f = File.OpenRead(entry)) n = f.Read(data, 0, data.Length);
                        long version = BitConverter.ToInt64(data, 0);
                        string path;
                        if (version == 2)               // Windows 10/11
                        {
                            int len = BitConverter.ToInt32(data, 24);
                            path = Encoding.Unicode.GetString(data, 28, Math.Min(len * 2, n - 28));
                        }
                        else path = Encoding.Unicode.GetString(data, 24, Math.Min(520, n - 24));     // Vista/7/8
                        path = path.Split('\0')[0].TrimEnd('\\', '/');
                        string name = path.Replace('/', '\\').Split('\\')[^1];
                        if (name.Length > 0) o.Add(name);
                    }
                    catch { }
                    if (o.Count >= limit) return o;
                }
            }
        }
        return o;
    }
}
