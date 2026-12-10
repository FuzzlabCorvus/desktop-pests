"""Copy the art the Godot build uses from the shared pets/ folder (the Python build's art pipeline makes it).

    python godot/tools/sync_art.py          -> godot/art/pests/<id>/{pet.json, frames/*.png}

Painted style at zoom 3 for now; more styles and pests get added here as the port grows."""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(REPO, "pets")
DST = os.path.join(os.path.dirname(HERE), "art", "pests")
PESTS = ["jimothy"]
STYLE, ZOOM = "painted", "3"


def main():
    for pid in PESTS:
        out = os.path.join(DST, pid)
        frames = os.path.join(out, "frames")
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(frames)
        meta = json.load(open(os.path.join(SRC, pid, "pet.json"), encoding="utf-8"))
        json.dump(meta, open(os.path.join(out, "pet.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        src = os.path.join(SRC, pid, "styles", STYLE, "frames", ZOOM)
        n = 0
        for f in sorted(os.listdir(src)):
            if f.endswith(".png") and not f.startswith(("bin_", "dumpster_")):
                shutil.copy2(os.path.join(src, f), os.path.join(frames, f))
                n += 1
        print(pid, n, "frames")


if __name__ == "__main__":
    main()
