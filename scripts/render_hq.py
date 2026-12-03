# Mirabella house - HQ still renderer (Blender 4.3.2, Cycles CPU or GPU)
# Usage:
#   blender -b mirabella_house_plot.blend --python render_hq.py -- <VIEW> <out.png> [samples=256] [lawn=1.0]
# VIEW: Front34 | Interior | LivingClose | Front | Back | Left | Right | Aerial | Top
# Plot-local coordinates: plot 20x20 m centred at origin, street/front = -Y, house x -3.3..3.3, y 3.6..8.8.
import bpy, sys, time
from mathutils import Vector as V
a = sys.argv[sys.argv.index("--") + 1:]
view, out = a[0], a[1]
spp = int(a[2]) if len(a) > 2 else 256
lawn = float(a[3]) if len(a) > 3 else 1.0
sc = bpy.context.scene
TMP = {  # name: (location, target, lens, ortho_scale or None)  - framed for 1080x1920 portrait (whole plot + house)
    "Front":  ((0.0, -38.0, 24.0), (0.0, 0.5, 1.0), 31.9, None),
    "Back":   ((0.0, 39.0, 24.0), (0.0, 0.5, 1.0), 32.7, None),
    "Left":   ((-38.5, 0.5, 24.0), (0.0, 0.5, 1.0), 30.8, None),
    "Right":  ((38.5, 0.5, 24.0), (0.0, 0.5, 1.0), 30.8, None),
    "Aerial": ((26.0, -27.0, 30.0), (0.0, 0.5, 0.0), 29.2, None),
    "Top":    ((0.0, -1.5, 60.0), (0.0, -1.49, 0.0), 50, 40.0),
}
CAMS = {"Front34": "Cam_Mira_Front34", "Interior": "Cam_Mira_Interior", "LivingClose": "Cam_Mira_LivingClose"}
if view in CAMS:
    sc.camera = bpy.data.objects[CAMS[view]]
else:
    loc, tgt, lens, ortho = TMP[view]
    cd = bpy.data.cameras.new("CAM_" + view); cd.lens = lens; cd.clip_end = 3000
    if ortho: cd.type = 'ORTHO'; cd.ortho_scale = ortho
    c = bpy.data.objects.new("CAM_" + view, cd); sc.collection.objects.link(c)
    c.location = V(loc); c.rotation_euler = (V(tgt) - V(loc)).to_track_quat('-Z', 'Y').to_euler(); sc.camera = c
sc.camera.data.dof.use_dof = False
# roof off for interior views
lift = bpy.data.objects.get("MIRA_Roof_LIFT")
if lift and view in ("Interior", "LivingClose"):
    for o in [lift] + list(lift.children_recursive): o.hide_render = True
# lawn density
for o in sc.objects:
    for m in o.modifiers:
        if m.type == 'NODES' and m.node_group and m.node_group.name.startswith('VillageLawn'):
            for it in m.node_group.interface.items_tree:
                if getattr(it, 'in_out', '') == 'INPUT' and it.name == 'Density':
                    m[it.identifier] = m[it.identifier] * lawn
sc.render.engine = 'CYCLES'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, 100
sc.cycles.samples = spp
sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.01
sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.device = 'CPU'
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = out
t = time.time(); bpy.ops.render.render(write_still=True)
print("RENDER_TIME", view, round(time.time() - t, 1), out)
