# Render one horizontal strip of a render_hq.py view (border + crop), with overlap for seamless stitching.
#   blender -b scene.blend --python strip.py -- <render_hq.py> <VIEW> <out.png> <samples> <lawn> <part> <parts> <overlap_px>
import sys
a = sys.argv[sys.argv.index("--") + 1:]
rq, view, out, spp, lawn, part, parts, ov = a[0], a[1], a[2], a[3], a[4], int(a[5]), int(a[6]), int(a[7])
H = 1920
lo = max(0, round(H * part / parts) - ov); hi = min(H, round(H * (part + 1) / parts) + ov)   # pixel rows from the bottom
src = open(rq).read()
inj = ("sc.render.use_border = True; sc.render.use_crop_to_border = True\n"
       "sc.render.border_min_x, sc.render.border_max_x = 0.0, 1.0\n"
       "sc.render.border_min_y, sc.render.border_max_y = %r, %r\n" % (lo / H, hi / H))
assert "sc.render.film_transparent = False" in src
src = src.replace("sc.render.film_transparent = False", "sc.render.film_transparent = False\n" + inj, 1)
print("STRIP", view, part, "rows_from_bottom", lo, hi)
sys.argv = [sys.argv[0], "--", view, out, spp, lawn]
exec(compile(src, "render_hq.py", "exec"))
