"""
Release helper for Desktop Pests.

  python tools/package.py version-file   -> writes build/version_info.txt (Windows file properties for the .exe)
  python tools/package.py zip            -> writes release/DesktopPests-<version>-windows.zip (from dist/DesktopPests)
                                            and release/DesktopPests-<version>-source.zip
  python tools/package.py source         -> just the source zip

build_exe.bat runs these for you.
"""
import os
import re
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = os.path.join(ROOT, "pestkit", "core.py")      # VERSION lives here
DOCS = ["README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "CHANGELOG.md"]
SOURCE_FILES = ["desktop_pests.pyw", "run.bat", "build_exe.bat", "RELEASE_CHECKLIST.md", "CONTRIBUTING.md",
                "ART_GUIDE.md", "CODE_OF_CONDUCT.md", "CREDITS.md"] + DOCS
SKIP = {"__pycache__", "build", "dist", "release"}


def version():
    with open(APP, encoding="utf-8") as f:
        m = re.search(r'^VERSION = "([^"]+)"', f.read(), re.M)
    return m.group(1) if m else "0.0.0"


def version_file():
    v = version()
    nums = [int(n) for n in re.findall(r"\d+", v.split("-")[0])][:3]
    nums += [0] * (4 - len(nums))
    t = tuple(nums)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', ''),
      StringStruct('FileDescription', 'Desktop Pests'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'DesktopPests'),
      StringStruct('LegalCopyright', ''),
      StringStruct('OriginalFilename', 'DesktopPests.exe'),
      StringStruct('ProductName', 'Desktop Pests'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    path = os.path.join(ROOT, "build", "version_info.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("wrote", path)


def runtime_licenses():
    """License texts for the Python runtime and Tcl/Tk that PyInstaller bundles into the .exe."""
    base = sys.base_prefix
    found = []
    for rel, name in (("LICENSE.txt", "Python-LICENSE.txt"),
                      (os.path.join("tcl", "tcl8.6", "license.terms"), "Tcl-license.terms"),
                      (os.path.join("tcl", "tk8.6", "license.terms"), "Tk-license.terms")):
        p = os.path.join(base, rel)
        if os.path.exists(p):
            found.append((p, name))
        else:
            print(f"  note: couldn't find {p} -- copy that license text into the zip by hand")
    return found


def zip_source(v):
    out = os.path.join(ROOT, "release", f"DesktopPests-{v}-source.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    top = f"DesktopPests-{v}-source"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in SOURCE_FILES:
            p = os.path.join(ROOT, name)
            if os.path.exists(p):
                z.write(p, f"{top}/{name}")
        for folder in ("pestkit", "pets", "tools"):
            for root, dirs, files in os.walk(os.path.join(ROOT, folder)):
                dirs[:] = [d for d in dirs if d not in SKIP]
                for fn in files:
                    p = os.path.join(root, fn)
                    z.write(p, f"{top}/{os.path.relpath(p, ROOT)}")
    print("wrote", out)


def zip_windows(v):
    dist = os.path.join(ROOT, "dist", "DesktopPests")
    if not os.path.isdir(dist):
        print("no dist/DesktopPests folder -- run build_exe.bat first (skipping the Windows zip)")
        return
    out = os.path.join(ROOT, "release", f"DesktopPests-{v}-windows.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    top = f"DesktopPests-{v}"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(dist):
            for fn in files:
                p = os.path.join(root, fn)
                z.write(p, f"{top}/{os.path.relpath(p, dist)}")
        for name in DOCS:
            p = os.path.join(ROOT, name)
            if os.path.exists(p):
                z.write(p, f"{top}/{name}")
        for p, name in runtime_licenses():
            z.write(p, f"{top}/licenses/{name}")
    print("wrote", out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "zip"
    if cmd == "version-file":
        version_file()
    elif cmd == "source":
        zip_source(version())
    else:
        zip_windows(version())
        zip_source(version())
