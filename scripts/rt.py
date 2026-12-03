# test wrapper around render_hq.py: rt.py -- VIEW out samples lawn pct
# VIEW may be a render_hq view or "cam:x,y,z:tx,ty,tz:lens[:ortho][:noroof]"
import bpy, sys, os
a = sys.argv[sys.argv.index("--") + 1:]
view, out, spp, lawn, pct = a[0], a[1], a[2], a[3], int(a[4])
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "render_hq.py")).read()
src = src.replace("sc.render.resolution_percentage = 1080, 1920, 100", "sc.render.resolution_percentage = 1080, 1920, %d" % pct)
extra = ""
if view.startswith("cam:"):
    p = view.split(":")
    loc = tuple(float(x) for x in p[1].split(",")); tgt = tuple(float(x) for x in p[2].split(",")); lens = float(p[3])
    ortho = float(p[4]) if len(p) > 4 and p[4] not in ("", "noroof") else None
    if "noroof" in p:
        lift = bpy.data.objects.get("MIRA_Roof_LIFT")
        for o in [lift] + list(lift.children_recursive): o.hide_render = True
    src = src.replace("TMP = {", "TMP = {%r: (%r, %r, %r, %r)," % (view, loc, tgt, lens, ortho), 1)
sys.argv = [sys.argv[0], "--", view, out, spp, lawn]
exec(compile(src, "render_hq.py", "exec"))
