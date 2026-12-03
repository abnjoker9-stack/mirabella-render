import bpy, sys, json
from mathutils import Vector as V
out = sys.argv[sys.argv.index("--") + 1:][0]
def bb(o):
    pts = [o.matrix_world @ V(c) for c in o.bound_box]
    return [round(min(p[i] for p in pts), 3) for i in range(3)] + [round(max(p[i] for p in pts), 3) for i in range(3)]
D = {"objects": {}, "bones": {}, "mats": {}}
for o in bpy.data.objects:
    d = dict(t=o.type, col=[c.name for c in o.users_collection], par=o.parent.name if o.parent else None, ptype=o.parent_type, pbone=o.parent_bone,
             loc=[round(x, 4) for x in o.location], rot=[round(x, 4) for x in o.rotation_euler], scl=[round(x, 4) for x in o.scale], hide=o.hide_render,
             mods=[(m.type, m.name, getattr(m, 'object', None) and m.object.name, getattr(m, 'levels', None)) for m in o.modifiers],
             mats=[s.material.name for s in o.material_slots if s.material])
    if o.type == 'MESH':
        d["bb"] = bb(o); d["nv"] = len(o.data.vertices); d["vg"] = [g.name for g in o.vertex_groups][:40]
        d["shapekeys"] = [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []
    if o.type == 'ARMATURE':
        for b in o.data.bones:
            D["bones"][b.name] = dict(h=[round(x, 3) for x in (o.matrix_world @ b.head_local)], t=[round(x, 3) for x in (o.matrix_world @ b.tail_local)], p=b.parent.name if b.parent else None)
        d["pose"] = {pb.name: [round(x, 3) for x in pb.rotation_quaternion] + [pb.rotation_mode] for pb in o.pose.bones}
    D["objects"][o.name] = d
for m in bpy.data.materials:
    if not m.use_nodes: continue
    nd = []
    for n in m.node_tree.nodes:
        e = [n.bl_idname, n.name]
        if n.bl_idname == 'ShaderNodeTexImage' and n.image: e.append(n.image.name)
        if n.bl_idname == 'ShaderNodeBsdfPrincipled':
            e.append({k: (list(n.inputs[k].default_value) if hasattr(n.inputs[k].default_value, '__len__') else n.inputs[k].default_value) for k in ('Base Color', 'Roughness', 'Sheen Weight', 'Subsurface Weight', 'Coat Weight') if not n.inputs[k].is_linked})
        if n.bl_idname == 'ShaderNodeValToRGB': e.append([list(el.color) for el in n.color_ramp.elements])
        if n.bl_idname == 'ShaderNodeRGB': e.append(list(n.outputs[0].default_value))
        nd.append(e)
    D["mats"][m.name] = nd
D["scene"] = dict(cam=bpy.context.scene.camera.name if bpy.context.scene.camera else None, frame=bpy.context.scene.frame_current)
json.dump(D, open(out, "w"), indent=0, default=str)
print("SAW_DONE")
