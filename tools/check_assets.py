"""
Checks every pest's art so broken frames are caught before they're merged.

  python tools/check_assets.py          (needs Pillow)

For each pets/<pest>/pet.json, and each art style under pets/<pest>/styles/<style>/:
  - every frame the animations use exists, facing right (_r) and left (_l)
  - frames are the right size (frame_size x scale)
  - pixels are fully opaque or fully transparent (the desktop window can't do partial transparency)
  - no opaque pixel is pure magenta #FF00FF (that colour is see-through on the desktop)
  - the animations each kind of pest needs are all there (ground pests: dig + peek for every trash container)
Exits with status 1 if anything is wrong (that's what makes the GitHub check fail).
"""
import json
import os
import sys

from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pets")
REQUIRED = {
    "ground": ["idle", "walk", "run", "happy", "alert", "stand", "hold", "dangle", "sleep", "can_dig", "can_peek"],
    "bird": ["idle", "walk", "run", "fly", "peck", "happy", "alert", "stand", "hold", "dangle", "sleep"],
}
errors, warnings = [], []


def check_png(path, size):
    try:
        im = Image.open(path)
    except Exception as e:
        errors.append(f"{path}: can't open ({e})")
        return
    if im.size != size:
        errors.append(f"{path}: is {im.size[0]}x{im.size[1]}, expected {size[0]}x{size[1]}")
    im = im.convert("RGBA")
    if set(im.getchannel("A").tobytes()) - {0, 255}:
        errors.append(f"{path}: has semi-transparent pixels (use fully opaque or fully transparent only)")
    raw = im.tobytes()
    i = raw.find(b"\xff\x00\xff\xff")
    while i != -1:
        if i % 4 == 0:
            errors.append(f"{path}: uses pure magenta #FF00FF, which shows up as a hole on the desktop")
            break
        i = raw.find(b"\xff\x00\xff\xff", i + 1)


def check_weather(folder, meta):
    """Weather sprites: each one in the pixel style (at its listed size) and at every painted scale."""
    sprites = meta.get("sprites", {})
    if not sprites:
        errors.append("_weather/pet.json: no sprites listed")
    big = set(meta.get("big", []))
    for name, (w, h) in sprites.items():
        p = os.path.join(folder, "frames", f"{name}.png")
        if not os.path.exists(p):
            errors.append(f"_weather: missing {p}")
        else:
            check_png(p, (w, h))
    sroot = os.path.join(folder, "styles")
    for st in (sorted(os.listdir(sroot)) if os.path.isdir(sroot) else []):
        try:
            with open(os.path.join(sroot, st, "style.json"), encoding="utf-8") as f:
                sj = json.load(f)
        except (OSError, ValueError):
            errors.append(f"_weather/styles/{st}: missing or broken style.json")
            continue
        for name in sprites:
            for sc in (sj.get("big_scales", []) if name in big else sj.get("scales", [])):
                p = os.path.join(sroot, st, "frames", str(sc), f"{name}.png")
                if not os.path.exists(p):
                    errors.append(f"_weather: missing {p}")
                else:
                    check_png(p, Image.open(p).size)


def main():
    pests = sorted(d for d in os.listdir(ROOT) if os.path.exists(os.path.join(ROOT, d, "pet.json")))
    with open(os.path.join(ROOT, "_trashcan", "pet.json"), encoding="utf-8") as f:
        containers = json.load(f).get("containers") or {"can": {}}
    for k in containers:
        if k != "can":
            REQUIRED["ground"] += [f"{k}_dig", f"{k}_peek"]
    for pid in pests:
        folder = os.path.join(ROOT, pid)
        with open(os.path.join(folder, "pet.json"), encoding="utf-8") as f:
            meta = json.load(f)
        if pid == "_weather":
            check_weather(folder, meta)
            continue
        fw, fh = meta.get("frame_size", [40, 32])
        anims = meta.get("animations", {})
        names = sorted({n for a in anims.values() for n in a.get("frames", [])})
        if pid == "_trashcan":
            for k, info in containers.items():
                for a in (f"{k}_idle", f"{k}_rattle") + (("dumpster_fire", "dumpster_smoke") if info.get("fire") else ()):
                    if a not in anims:
                        errors.append(f"_trashcan/pet.json: missing the '{a}' animation")
        if not pid.startswith("_"):
            need = list(REQUIRED.get(meta.get("kind", "ground"), []))
            if meta.get("spook") == "play_dead":
                need.append("dead")
            for a in need:
                if a not in anims:
                    errors.append(f"{pid}/pet.json: missing the '{a}' animation")
            for key in ("name", "kind", "speeds", "lines"):
                if key not in meta:
                    errors.append(f"{pid}/pet.json: missing '{key}'")
        for a, spec in anims.items():
            if not spec.get("frames") or not spec.get("fps"):
                errors.append(f"{pid}/pet.json: animation '{a}' needs 'frames' and 'fps'")
        def size_of(n):
            """Frames showing a container that has its own frame size (the big dumpster) use that size."""
            kind = n.split("_")[0]
            return containers.get(kind, {}).get("frame_size") or (fw, fh)

        for n in names:
            for d in "rl":
                p = os.path.join(folder, "frames", f"{n}_{d}.png")
                if os.path.exists(p):
                    check_png(p, tuple(size_of(n)))
                else:
                    errors.append(f"{pid}: missing pixel-art frame frames/{n}_{d}.png")
        styles = os.path.join(folder, "styles")
        if os.path.isdir(styles):
            for st in sorted(os.listdir(styles)):
                sj = os.path.join(styles, st, "style.json")
                if not os.path.exists(sj):
                    errors.append(f"{pid}/styles/{st}: missing style.json")
                    continue
                with open(sj, encoding="utf-8") as f:
                    scales = json.load(f).get("scales", [])
                if not scales:
                    errors.append(f"{pid}/styles/{st}/style.json: 'scales' is empty")
                for sc in scales:
                    for n in names:
                        one_way = n.startswith(("can_", "dumpster_", "bin_"))
                        for d in ("r" if one_way else "rl"):
                            p = os.path.join(styles, st, "frames", str(sc), f"{n}_{d}.png")
                            if os.path.exists(p):
                                bw, bh = size_of(n)
                                check_png(p, (bw * sc, bh * sc))
                            else:
                                warnings.append(f"{pid}/styles/{st}: no size-{sc} {n}_{d}.png (pixel art will be used)")
    for w in warnings[:40]:
        print("warning:", w)
    if len(warnings) > 40:
        print(f"warning: ...and {len(warnings) - 40} more")
    for e in errors:
        print("ERROR:", e)
    print(f"\nchecked {len(pests)} folders: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
