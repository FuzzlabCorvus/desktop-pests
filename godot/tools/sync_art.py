"""Copy the art the Godot build uses from the shared pets/ folder (the Python build's art pipeline makes it).

    python godot/tools/sync_art.py

  godot/art/<folder>/pet.json           (pests, _trashcan, _items, _ground, _weather)
  godot/art/<folder>/pixel/*.png        pixel-art frames at 1x (drawn scaled up, crisp)
  godot/art/<folder>/painted/<z>/*.png  painted frames, pre-rendered at each zoom
  godot/art/_brand/*.png                splash pictures
  godot/art/app.ico

The Cyberpunk style isn't carried over (it's being redesigned)."""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(REPO, "pets")
DST = os.path.join(os.path.dirname(HERE), "art")
STYLES = ["painted"]


def copy_pngs(src, dst):
    n = 0
    if not os.path.isdir(src):
        return 0
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(src)):
        if f.endswith(".png"):
            shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
            n += 1
    return n


def main():
    shutil.rmtree(DST, ignore_errors=True)
    os.makedirs(DST)
    total = 0
    for folder in sorted(os.listdir(SRC)):
        sp = os.path.join(SRC, folder)
        if not os.path.exists(os.path.join(sp, "pet.json")):
            continue
        out = os.path.join(DST, folder)
        os.makedirs(out)
        meta = json.load(open(os.path.join(sp, "pet.json"), encoding="utf-8"))
        json.dump(meta, open(os.path.join(out, "pet.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        n = copy_pngs(os.path.join(sp, "frames"), os.path.join(out, "pixel"))
        for st in STYLES:
            sd = os.path.join(sp, "styles", st)
            if not os.path.isdir(sd):
                continue
            os.makedirs(os.path.join(out, st), exist_ok=True)
            if os.path.exists(os.path.join(sd, "style.json")):
                shutil.copy2(os.path.join(sd, "style.json"), os.path.join(out, st, "style.json"))
            fr = os.path.join(sd, "frames")
            for z in sorted(os.listdir(fr)) if os.path.isdir(fr) else []:
                if os.path.isdir(os.path.join(fr, z)):
                    n += copy_pngs(os.path.join(fr, z), os.path.join(out, st, z))
            n += copy_pngs(fr, os.path.join(out, st, "1")) if any(f.endswith(".png") for f in os.listdir(fr)) else 0
        total += n
        print(f"{folder:12s} {n} frames")
    os.makedirs(os.path.join(DST, "_brand"))
    for f in os.listdir(os.path.join(SRC, "_brand")):
        if f.endswith(".png") and "cyber" not in f:
            shutil.copy2(os.path.join(SRC, "_brand", f), os.path.join(DST, "_brand", f))
    shutil.copy2(os.path.join(SRC, "_trashcan", "app.ico"), os.path.join(DST, "app.ico"))
    print("total", total)


if __name__ == "__main__":
    main()
