"""Turn OUTDIR/*.rgba screenshots into one PNG contact sheet (x2)."""
import glob, os, sys
from PIL import Image
d = sys.argv[1]
files = sorted(glob.glob(os.path.join(d, "f*.rgba")))
if len(sys.argv) > 3:
    files = files[::int(sys.argv[3])]
cols = min(4, len(files))
rows = (len(files) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 164 * 2, rows * 148 * 2), (40, 0, 60))
for i, f in enumerate(files):
    im = Image.frombytes("RGBA", (160, 144), open(f, "rb").read()).convert("RGB").resize((320, 288), Image.NEAREST)
    sheet.paste(im, ((i % cols) * 328 + 4, (i // cols) * 296 + 4))
sheet.save(sys.argv[2])
