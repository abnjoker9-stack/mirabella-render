# Stitch strips back to full 1080x1920 frames; cross-fade inside the overlap (outer edge pixels of each strip dropped).
#   python3 stitch.py <strips_dir> <out_dir> <parts> <overlap_px>
import sys, glob, os
import numpy as np
from PIL import Image
d, outd, parts, ov = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
H, W = 1920, 1080
os.makedirs(outd, exist_ok=True)
views = sorted({os.path.basename(f).split("__")[0] for f in glob.glob(os.path.join(d, "**", "*__p*.png"), recursive=True)})
for v in views:
    acc = np.zeros((H, W, 4), np.float64); wsum = np.zeros((H, 1, 1), np.float64)
    for p in range(parts):
        f = glob.glob(os.path.join(d, "**", f"{v}__p{p}.png"), recursive=True)[0]
        im = np.asarray(Image.open(f).convert("RGBA")).astype(np.float64)
        lo = max(0, round(H * p / parts) - ov); hi = min(H, round(H * (p + 1) / parts) + ov)
        top, bot = H - hi, H - lo                         # rows from the top
        assert im.shape[0] == bot - top and im.shape[1] == W, (f, im.shape, top, bot)
        rows = np.arange(top, bot, dtype=np.float64)
        w = np.ones_like(rows)
        e = ov / 2.0                                      # ignore the outer half of the overlap, ramp over the inner part
        for seam in [r for r in (H - round(H * p / parts), H - round(H * (p + 1) / parts)) if 0 < r < H]:
            dist = (seam - rows) if seam == bot - ov else (rows - seam)  # >0 towards the strip interior
            ramp = np.clip((dist + e) / (2 * e), 0, 1)
            w = np.minimum(w, ramp)
        acc[top:bot] += im * w[:, None, None]; wsum[top:bot] += w[:, None, None]
    img = (acc / np.maximum(wsum, 1e-9)).round().clip(0, 255).astype(np.uint8)
    Image.fromarray(img[:, :, :3]).save(os.path.join(outd, f"{v}.png"))
    print("stitched", v)
