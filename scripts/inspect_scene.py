import bpy, sys, json
from mathutils import Vector as V
a = sys.argv[sys.argv.index("--") + 1:]
out, saw = a[0], a[1]
def bb(o):
    try:
        pts = [o.matrix_world @ V(c) for c in o.bound_box]
        return [round(min(p[i] for p in pts), 3) for i in range(3)] + [round(max(p[i] for p in pts), 3) for i in range(3)]
    except Exception: return None
D = {"objects": {}}
for o in bpy.data.objects:
    D["objects"][o.name] = dict(t=o.type, col=[c.name for c in o.users_collection], par=o.parent.name if o.parent else None,
        bb=bb(o) if o.type in ('MESH', 'CURVE', 'FONT') else None, loc=[round(x, 3) for x in o.location], hr=o.hide_render,
        mats=[s.material.name for s in o.material_slots if s.material], mods=[(m.type, m.name, m.node_group.name if m.type == 'NODES' and m.node_group else None) for m in o.modifiers])
# lawn modifier details
for o in bpy.data.objects:
    for m in o.modifiers:
        if m.type == 'NODES' and m.node_group:
            d = {"obj": o.name, "ng": m.node_group.name, "inputs": {}}
            for it in m.node_group.interface.items_tree:
                if getattr(it, 'in_out', '') == 'INPUT' and it.identifier in m.keys():
                    v = m[it.identifier]
                    try: v = list(v)
                    except Exception: pass
                    d["inputs"][it.name] = str(v)
            d["nodes"] = [(n.bl_idname, n.name) for n in m.node_group.nodes]
            if o.type == 'MESH': d["nfaces"] = len(o.data.polygons); d["attrs"] = [x.name for x in o.data.attributes]
            D.setdefault("gn", []).append(d)
D["cams"] = {o.name: dict(loc=list(o.location), rot=list(o.rotation_euler), lens=o.data.lens, type=o.data.type) for o in bpy.data.objects if o.type == 'CAMERA'}
D["scene"] = dict(world=bpy.context.scene.world.name, view_transform=bpy.context.scene.view_settings.view_transform, look=bpy.context.scene.view_settings.look)
m = bpy.data.materials.get("Mira_Strawberry")
if m: D["straw_mat"] = [(n.bl_idname, n.name) for n in m.node_tree.nodes]
# SaW blend
with bpy.data.libraries.load(saw) as (src, dst):
    D["saw_lib"] = dict(objects=list(src.objects), materials=list(src.materials), collections=list(src.collections), meshes=list(src.meshes), node_groups=list(src.node_groups), images=list(src.images))
json.dump(D, open(out, "w"), indent=0)
print("INSPECT_DONE")
