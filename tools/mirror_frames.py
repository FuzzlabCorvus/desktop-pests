"""
Make the left-facing frames from the right-facing ones, for hand-made art.

  python tools/mirror_frames.py pets/rat/frames
  python tools/mirror_frames.py pets/rat/styles/painted/frames/3 pets/rat/styles/painted/frames/4

For every <name>_r.png in each folder, writes <name>_l.png (a horizontal mirror), replacing any existing
one. Draw only the _r frames (facing right) unless a pose really needs a hand-made left version
(e.g. an asymmetric marking); in that case, don't run this on that folder.

Needs Pillow (pip install pillow).
"""
import os
import sys

from PIL import Image


def main(folders):
    if not folders:
        print(__doc__)
        return 1
    count = 0
    for folder in folders:
        for name in sorted(os.listdir(folder)):
            if name.endswith("_r.png"):
                src = os.path.join(folder, name)
                dst = os.path.join(folder, name[:-6] + "_l.png")
                Image.open(src).transpose(Image.FLIP_LEFT_RIGHT).save(dst)
                count += 1
    print(f"mirrored {count} frame(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
