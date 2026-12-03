# Mirabella house v2 edit (Blender 4.3.2, headless)
#   blender -b mirabella_house_plot.blend --python edit_mira.py -- <scene_dir> <out_v2.blend>
# Adds the Mirabella figure (built from the SaW soft figure: same rig, proportions and materials,
# restyled to the character concept), seats her on sofa B holding the white cat, moves the grey cat
# next to her, fills the cut lawn in front of the door, makes the strawberries read red.
import bpy, bmesh, sys, os, math, json, random
from mathutils import Vector as V, Matrix, Euler
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
SCENE_DIR, OUT = a[0], a[1]
SAW = os.path.join(SCENE_DIR, "style_reference", "saw_soft_v2b.blend")
REPORT = {}
sc = bpy.context.scene
dg = lambda: bpy.context.evaluated_depsgraph_get()
def upd(): bpy.context.view_layer.update()
P = json.loads(os.environ.get("MIRA_PARAMS", "{}"))
def prm(k, d): return P.get(k, d)

# ---------------------------------------------------------------- helpers
def world_mesh(o, apply_mods=True):
    """world-space verts + polys of the evaluated object"""
    oe = o.evaluated_get(dg()) if apply_mods else o
    me = oe.to_mesh()
    mw = o.matrix_world
    vs = [mw @ v.co for v in me.vertices]; ps = [tuple(p.vertices) for p in me.polygons]
    oe.to_mesh_clear(); return vs, ps
def bvh(objs):
    VS, PS = [], []
    for o in objs:
        vs, ps = world_mesh(o); off = len(VS); VS += vs; PS += [tuple(i + off for i in p) for p in ps]
    return BVHTree.FromPolygons(VS, PS) if PS else None
def wbb(objs):
    VS = []
    for o in objs: VS += world_mesh(o)[0]
    return [min(v[i] for v in VS) for i in range(3)], [max(v[i] for v in VS) for i in range(3)]
def mat_copy(m, name):
    n = m.copy(); n.name = name; return n
def principled(m): return next(n for n in m.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
def flat_mat(name, col, rough=0.45, coat=0.0, sheen=0.15, sss=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = principled(m)
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat; b.inputs['Sheen Weight'].default_value = sheen
    b.inputs['Subsurface Weight'].default_value = sss
    return m

# ---------------------------------------------------------------- collections
plot_col = bpy.data.collections["Mirabella_Plot"]
CC = bpy.data.collections.new("Mira_Character"); plot_col.children.link(CC)
PLOT_ROOT = bpy.data.objects["MIRA_Plot_ROOT"]

# ---------------------------------------------------------------- 1. append SaW soft figure
with bpy.data.libraries.load(SAW, link=False) as (src, dst):
    dst.objects = [n for n in src.objects if n.startswith("SaW_")]
objs = [o for o in dst.objects if o is not None]
for o in objs: CC.objects.link(o)
rig = next(o for o in objs if o.type == 'ARMATURE')
rig.data.pose_position = 'REST'; upd()
by = {o.name: o for o in objs}
# drop pieces that do not exist on Mirabella (zip jacket hardware, belt, shorts, boot laces)
drop = [n for n in by if any(k in n for k in ("SaW_Zip", "SaW_Belt", "SaW_Buckle", "SaW_Shorts", "SaW_Lace", "SaW_BootCollar", "SaW_HeartPin"))]
for n in drop: bpy.data.objects.remove(by.pop(n), do_unlink=True)
# rename figure + materials (own copies so SaW's are never touched when appended into the village)
matmap = {}
for o in list(by.values()):
    o.name = o.name.replace("SaW_", "Mira_Char_")
    for s in o.material_slots:
        if s.material and s.material.name not in matmap and s.material.name.startswith("SaW_"):
            matmap[s.material.name] = mat_copy(s.material, s.material.name.replace("SaW_soft_", "Mira_Char_"))
        if s.material and s.material.name in matmap: s.material = matmap[s.material.name]
rig.name = "Mira_Char_rig"; rig.data.name = "Mira_Char_rig"
by = {o.name: o for o in CC.objects}
M = {k.replace("SaW_soft_", ""): v for k, v in matmap.items()}

# ---------------------------------------------------------------- 2. restyle materials to the concept
def ramp_cols(m, c0, c1):
    for n in m.node_tree.nodes:
        if n.bl_idname == 'ShaderNodeValToRGB':
            n.color_ramp.elements[0].color = (*c0, 1); n.color_ramp.elements[-1].color = (*c1, 1)
# long dark-brown hair (same soft hair shader, new colours)
ramp_cols(M["hair"], (0.034, 0.016, 0.009), (0.105, 0.052, 0.030))
ramp_cols(M["hair_inside"], (0.030, 0.014, 0.008), (0.085, 0.042, 0.024))
ramp_cols(M["hair_base"], (0.026, 0.012, 0.007), (0.060, 0.030, 0.017))
# brown eyes: hue-shift the iris texture (whites + highlights untouched)
em = M["eye"]; nt = em.node_tree
img = next(n for n in nt.nodes if n.bl_idname == 'ShaderNodeTexImage' and n.image and "eye_col" in n.image.name)
for l in list(nt.links):
    if l.from_node == img and l.from_socket.name == 'Color':
        hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Hue'].default_value = prm("eye_hue", 0.985)
        hs.inputs['Saturation'].default_value = prm("eye_sat", 1.15); hs.inputs['Value'].default_value = prm("eye_val", 0.62)
        to = l.to_socket; nt.links.remove(l); nt.links.new(img.outputs['Color'], hs.inputs['Color']); nt.links.new(hs.outputs['Color'], to)
        break
# pink tweed jacket: soft pastel pink with white/rose flecks, low bump, rough >= 0.42, sheen
def tweed(m, base, fleck, dark):
    nt = m.node_tree; b = principled(m)
    for n in list(nt.nodes):
        if n.bl_idname in ('ShaderNodeTexNoise', 'ShaderNodeBump', 'ShaderNodeTexCoord'): nt.nodes.remove(n)
    tc = nt.nodes.new('ShaderNodeTexCoord')
    w1 = nt.nodes.new('ShaderNodeTexWave'); w1.wave_type = 'BANDS'; w1.bands_direction = 'X'; w1.inputs['Scale'].default_value = 90; w1.inputs['Distortion'].default_value = 3
    w2 = nt.nodes.new('ShaderNodeTexWave'); w2.wave_type = 'BANDS'; w2.bands_direction = 'Z'; w2.inputs['Scale'].default_value = 90; w2.inputs['Distortion'].default_value = 3
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 260; nz.inputs['Detail'].default_value = 4
    nt.links.new(tc.outputs['Object'], w1.inputs['Vector']); nt.links.new(tc.outputs['Object'], w2.inputs['Vector']); nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MULTIPLY'
    nt.links.new(w1.outputs['Fac'], mx.inputs[0]); nt.links.new(w2.outputs['Fac'], mx.inputs[1])
    ad = nt.nodes.new('ShaderNodeMath'); ad.operation = 'ADD'; nt.links.new(mx.outputs[0], ad.inputs[0]); nt.links.new(nz.outputs['Fac'], ad.inputs[1])
    r = nt.nodes.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position = 0.45; r.color_ramp.elements[1].position = 1.05
    r.color_ramp.elements[0].color = (*dark, 1); r.color_ramp.elements[1].color = (*fleck, 1)
    e = r.color_ramp.elements.new(0.7); e.color = (*base, 1)
    nt.links.new(ad.outputs[0], r.inputs['Fac']); nt.links.new(r.outputs['Color'], b.inputs['Base Color'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.12; bp.inputs['Distance'].default_value = 0.002
    nt.links.new(ad.outputs[0], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    b.inputs['Roughness'].default_value = 0.62; b.inputs['Sheen Weight'].default_value = 0.35; b.inputs['Coat Weight'].default_value = 0.0
    b.inputs['Sheen Tint'].default_value = (1, 0.9, 0.95, 1)
tweed(M["jacket"], (0.86, 0.56, 0.64), (0.97, 0.90, 0.92), (0.74, 0.42, 0.52))
tweed(M["top"], (0.86, 0.56, 0.64), (0.97, 0.90, 0.92), (0.74, 0.42, 0.52))
for k in ("rib",):  # hem / trims: cream-white braid
    b = principled(M[k]); b.inputs['Base Color'].default_value = (0.93, 0.89, 0.86, 1); b.inputs['Roughness'].default_value = 0.6
# bare legs: SaW soft skin
legs_mat = mat_copy(M["skin_plain"], "Mira_Char_skin_legs")
SHOE = flat_mat("Mira_Char_shoe", (0.93, 0.74, 0.77), rough=0.30, coat=0.6, sheen=0.1)
SOLE = flat_mat("Mira_Char_sole", (0.90, 0.82, 0.82), rough=0.55)
PEARL = flat_mat("Mira_Char_pearl", (0.95, 0.93, 0.89), rough=0.22, coat=1.0, sheen=0.2)
SKIRT = flat_mat("Mira_Char_skirt", (0.93, 0.89, 0.88), rough=0.55, sheen=0.3)
TRIM = flat_mat("Mira_Char_trim", (0.95, 0.92, 0.90), rough=0.6, sheen=0.3)
SATIN = bpy.data.materials["Mira_SatinHotPink"].copy(); SATIN.name = "Mira_Char_SatinBow"
try:
    bs = principled(SATIN); c = bs.inputs['Base Color']
    if not c.is_linked: c.default_value = (0.96, 0.62, 0.72, 1)
    else:
        for n in SATIN.node_tree.nodes:
            if n.bl_idname == 'ShaderNodeRGB': n.outputs[0].default_value = (0.96, 0.62, 0.72, 1)
            if n.bl_idname == 'ShaderNodeValToRGB':
                for e in n.color_ramp.elements: e.color = (min(1, e.color[0] * 1.0 + 0.05), e.color[1] * 1.9 + 0.12, e.color[2] * 1.6 + 0.12, 1)
except Exception as ex: print("satin", ex)
for o in by.values():
    for s in o.material_slots:
        if s.material is M.get("tights"): s.material = legs_mat
    if "Cuff" in o.name or "JacketCollar" in o.name:
        o.data.materials.clear(); o.data.materials.append(TRIM)

# ---------------------------------------------------------------- 3. rest-pose geometry edits
def bone_parent(o, bone):
    mw = o.matrix_world.copy(); o.parent = rig; o.parent_type = 'BONE'; o.parent_bone = bone; upd(); o.matrix_world = mw
# shoes: SaW soft boot cut down to a low Mary-Jane, opening capped with skin, strap over the instep
for sd in ("L", "R"):
    boot = by.pop(f"Mira_Char_Boot_{sd}"); sole = by.pop(f"Mira_Char_BootSole_{sd}")
    for src_o, nm, mat in ((boot, f"Mira_Char_Shoe_{sd}", SHOE), (sole, f"Mira_Char_ShoeSole_{sd}", SOLE)):
        oe = src_o.evaluated_get(dg()); me = bpy.data.meshes.new_from_object(oe)
        bm = bmesh.new(); bm.from_mesh(me)
        if src_o is boot:
            cut = prm("shoe_cut", 0.088)
            r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, cut), plane_no=(0, 0, 1), clear_outer=True)
            edges = [e for e in r['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
            f = bmesh.ops.contextual_create(bm, geom=edges)
            for fc in f.get('faces', []): fc.material_index = 1
            # sink the cap a little so the shoe reads as an opening
            for fc in f.get('faces', []):
                for v in fc.verts: pass
        bm.to_mesh(me); bm.free()
        me.materials.clear(); me.materials.append(mat); me.materials.append(legs_mat)
        for p in me.polygons: p.use_smooth = True
        ob = bpy.data.objects.new(nm, me); CC.objects.link(ob); ob.matrix_world = Matrix()
        bone_parent(ob, f"foot.{sd}")
        bpy.data.objects.remove(src_o, do_unlink=True)
    # strap: thin rounded band across the instep + one pearl button
    sx_ = 1 if sd == "L" else -1; x0 = 0.108 * sx_
    bpy.ops.mesh.primitive_torus_add(major_radius=0.050, minor_radius=0.0065, major_segments=32, minor_segments=8, location=(x0, -0.030, prm("strap_z", 0.045)), rotation=(math.radians(90), 0, 0))
    st = bpy.context.active_object; st.name = f"Mira_Char_ShoeStrap_{sd}"
    for c in st.users_collection: c.objects.unlink(st)
    CC.objects.link(st); st.data.materials.append(SHOE)
    bm = bmesh.new(); bm.from_mesh(st.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if (st.matrix_world @ v.co).z < 0.07], context='VERTS'); bm.to_mesh(st.data); bm.free()
    for p in st.data.polygons: p.use_smooth = True
    bone_parent(st, f"foot.{sd}")
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.0075, segments=12, ring_count=8, location=(x0 + sx_ * 0.040, -0.030, 0.080))
    bt = bpy.context.active_object; bt.name = f"Mira_Char_ShoeButton_{sd}"
    for c in bt.users_collection: c.objects.unlink(bt)
    CC.objects.link(bt); bt.data.materials.append(PEARL); bone_parent(bt, f"foot.{sd}")
by = {o.name: o for o in CC.objects}

# long hair: lengthen the back curtain (bob / inner / under) to mid-back like the concept
HZ = prm("hair_pivot", 1.40); K = prm("hair_k", 2.25)
for o in list(by.values()):
    if any(k in o.name for k in ("HairBob", "HairInner", "HairUnder")):
        for v in o.data.vertices:
            z = v.co.z
            if z < HZ:
                extra = (HZ - z) * (K - 1)
                v.co.z = HZ - (HZ - z) * K
                if v.co.y > -0.03: v.co.y += extra * prm("hair_back", 0.22)
                v.co.x *= 1 + extra * prm("hair_wide", 0.35)
        o.data.update()

# pearl buttons down the jacket front (concept) - raycast onto the rest jacket
jk = by["Mira_Char_Jacket"]
jb = bvh([jk])
for i, z in enumerate((1.17, 1.12, 1.07, 1.02, 0.975)):
    hit = jb.ray_cast(V((0.028, -0.5, z)), V((0, 1, 0)))
    if hit[0] is None: continue
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.0085, segments=14, ring_count=10, location=hit[0] + V((0, -0.004, 0)))
    pb_ = bpy.context.active_object; pb_.name = f"Mira_Char_Pearl{i}"
    for c in pb_.users_collection: c.objects.unlink(pb_)
    CC.objects.link(pb_); pb_.data.materials.append(PEARL); bone_parent(pb_, "chest" if z > 1.06 else "spine")
# white trim down the front edge
bpy.ops.mesh.primitive_cylinder_add(radius=0.006, depth=0.24, vertices=10, location=(0.012, 0, 1.08))
tr = bpy.context.active_object; tr.name = "Mira_Char_FrontTrim"
for c in tr.users_collection: c.objects.unlink(tr)
CC.objects.link(tr); tr.data.materials.append(TRIM)
# conform trim verts to jacket surface
for v in tr.data.vertices:
    w = tr.matrix_world @ v.co
    hit = jb.ray_cast(V((w.x, -0.5, w.z)), V((0, 1, 0)))
    if hit[0] is not None: v.co = tr.matrix_world.inverted() @ (hit[0] + V((0, -0.004 + (w.y), 0)))
bone_parent(tr, "spine")

# big pastel satin bow on the back of the head (built from the house's own bow pieces)
src_bow = [bpy.data.objects[n] for n in ("Mira_MirrorBow_Knot", "Mira_MirrorBow_Loop_+1", "Mira_MirrorBow_Loop_-1")]
lo, hi = wbb(src_bow); ctr = (V(lo) + V(hi)) / 2; width = hi[0] - lo[0]
s = prm("bow_w", 0.34) / width
T = Matrix.Translation(V((0, prm("bow_y", 0.150), prm("bow_z", 1.52)))) @ Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Rotation(math.radians(prm("bow_tilt", -12)), 4, 'X') @ Matrix.Scale(s, 4) @ Matrix.Translation(-ctr)
for so in src_bow:
    oe = so.evaluated_get(dg()); me = bpy.data.meshes.new_from_object(oe)
    me.transform(T @ so.matrix_world); me.materials.clear(); me.materials.append(SATIN)
    ob = bpy.data.objects.new(so.name.replace("Mira_MirrorBow", "Mira_Char_HairBow"), me); CC.objects.link(ob)
    for p in me.polygons: p.use_smooth = True
    bone_parent(ob, "head")

# pleated skirt (rest shape, skinned to hips / thighs)
R_, NP, SUB = 14, 24, 4
NV = NP * SUB
bm = bmesh.new(); rows = []
for r in range(R_ + 1):
    t = r / R_
    z = 0.958 - t * prm("skirt_len", 0.36)
    A = 0.126 + t * 0.080; B = 0.090 + t * 0.064
    row = []
    for k in range(NV):
        th = 2 * math.pi * k / NV
        tri = abs(((k % SUB) / SUB) * 2 - 1)  # 1 at pleat crease, 0 at fold
        off = (0.003 + 0.013 * t) * tri
        x = (A + off) * math.sin(th); y = 0.012 - (B + off) * math.cos(th)
        row.append(bm.verts.new((x, y, z)))
    rows.append(row)
for r in range(R_):
    for k in range(NV):
        bm.faces.new((rows[r][k], rows[r][(k + 1) % NV], rows[r + 1][(k + 1) % NV], rows[r + 1][k]))
sme = bpy.data.meshes.new("Mira_Char_Skirt"); bm.to_mesh(sme); bm.free()
for p in sme.polygons: p.use_smooth = True
sk = bpy.data.objects.new("Mira_Char_Skirt", sme); CC.objects.link(sk); sme.materials.append(SKIRT)
gH = sk.vertex_groups.new(name="hips"); gL = sk.vertex_groups.new(name="thigh.L"); gR = sk.vertex_groups.new(name="thigh.R")
def ss(e0, e1, x): x = max(0, min(1, (x - e0) / (e1 - e0))); return x * x * (3 - 2 * x)
LAPW = []
for v in sme.vertices:
    r = round((0.958 - v.co.z) / prm("skirt_len", 0.36) * R_) / R_
    th = math.atan2(v.co.x, -(v.co.y - 0.012)); fr = max(0.0, math.cos(th))
    w = ss(0.05, 0.75, r) * (fr ** 0.6)
    (gL if v.co.x >= 0 else gR).add([v.index], w, 'REPLACE'); gH.add([v.index], 1 - w, 'REPLACE')
    LAPW.append((r, fr))
sk.parent = rig; md = sk.modifiers.new("Armature", 'ARMATURE'); md.object = rig
by = {o.name: o for o in CC.objects}

# ---------------------------------------------------------------- 4. seated pose
rig.data.pose_position = 'POSE'
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
upd()
PB = rig.pose.bones
def rot_about_head(pb, R3):
    upd(); Mx = pb.matrix.copy(); h = Mx.translation.copy()
    pb.matrix = Matrix.Translation(h) @ R3.to_4x4() @ Matrix.Translation(-h) @ Mx; upd()
def aim(pb, d):
    upd(); cur = (pb.tail - pb.head); q = cur.rotation_difference(V(d).normalized()); rot_about_head(pb, q.to_matrix())
def twist(pb, ang):
    upd(); ax = (pb.tail - pb.head).normalized(); rot_about_head(pb, Matrix.Rotation(ang, 3, ax))
def ik2(Hd, Tg, L1, L2, pole):
    Hd, Tg, pole = V(Hd), V(Tg), V(pole)
    d = Tg - Hd; dist = min(d.length, (L1 + L2) * 0.999); dn = d.normalized()
    a_ = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist); h = math.sqrt(max(0, L1 * L1 - a_ * a_))
    pn = (pole - dn * pole.dot(dn)).normalized()
    return Hd + dn * a_ + pn * h, Hd + dn * dist

# armature placement: local forward -Y -> world +X, local +X (her left) -> world +Y
SEAT_X, SEAT_Y = prm("hip_x", -2.40), prm("hip_y", 4.95)
FLOOR = 0.32
def place(z0):
    rig.matrix_world = Matrix.Translation(V((SEAT_X + 0.01, SEAT_Y, z0))) @ Matrix.Rotation(math.radians(90), 4, 'Z'); upd()
def to_local(w): return rig.matrix_world.inverted() @ V(w)
def pose(z0):
    place(z0)
    for pb in PB: pb.rotation_quaternion = (1, 0, 0, 0)
    upd()
    # torso: lean back a little, head tilted forward / toward camera
    rot_about_head(PB["hips"], Matrix.Rotation(math.radians(prm("lean", -7)), 3, 'X'))
    rot_about_head(PB["chest"], Matrix.Rotation(math.radians(prm("chest", 3)), 3, 'X'))
    rot_about_head(PB["neck"], Matrix.Rotation(math.radians(prm("neck", 6)), 3, 'X'))
    rot_about_head(PB["head"], Matrix.Rotation(math.radians(prm("head", 4)), 3, 'X'))
    rot_about_head(PB["head"], Matrix.Rotation(math.radians(prm("head_turn", -10)), 3, 'Z'))
    rot_about_head(PB["head"], Matrix.Rotation(math.radians(prm("head_tilt", 6)), 3, 'Y'))
    # legs: 2-bone IK to feet flat on the floor in front of the sofa
    for sd, sx in (("L", 1), ("R", -1)):
        th, sh, ft, to = PB[f"thigh.{sd}"], PB[f"shin.{sd}"], PB[f"foot.{sd}"], PB[f"toe.{sd}"]
        foot_rest = (rig.data.bones[f"foot.{sd}"].tail_local - rig.data.bones[f"foot.{sd}"].head_local)
        toe_rest = (rig.data.bones[f"toe.{sd}"].tail_local - rig.data.bones[f"toe.{sd}"].head_local)
        L1 = rig.data.bones[f"thigh.{sd}"].length; L2 = rig.data.bones[f"shin.{sd}"].length
        floor_l = FLOOR - z0
        ank = V((sx * prm("ankle_x", 0.105), prm("ankle_y", -0.43), floor_l + 0.08 + prm("foot_lift", 0.004)))
        upd(); hd = th.head.copy()
        knee, ank2 = ik2(hd, ank, L1, L2, (sx * 0.15, -1, 0.6))
        aim(th, knee - hd); upd(); aim(sh, ank2 - sh.head); upd()
        aim(ft, foot_rest); aim(to, toe_rest)
    # arms: hold the white cat against her chest (cat sits on her lap, on her left)
    for sd, sx in (("L", 1), ("R", -1)):
        ua, fa, hd_ = PB[f"upper_arm.{sd}"], PB[f"forearm.{sd}"], PB[f"hand.{sd}"]
        L1 = rig.data.bones[f"upper_arm.{sd}"].length; L2 = rig.data.bones[f"forearm.{sd}"].length
        wt = V(prm(f"wrist_{sd}", (0.198, -0.195, 0.98) if sd == "L" else (-0.075, -0.175, 0.965)))
        upd(); s_ = ua.head.copy()
        el, w2 = ik2(s_, wt, L1, L2, prm(f"pole_{sd}", (sx * 1.0, 0.5, -1.0)))
        aim(ua, el - s_); upd(); aim(fa, w2 - fa.head); upd()
        aim(hd_, V(prm(f"hand_{sd}", (-0.5, -0.85, -0.1) if sd == "L" else (0.35, -0.93, -0.1))))
        twist(hd_, math.radians(prm(f"hand_twist_{sd}", 60 if sd == "L" else -60)))
    upd()

legs = [by["Mira_Char_Leg_L"], by["Mira_Char_Leg_R"]]
seat_objs = [bpy.data.objects[n] for n in ("Mira_SofaB_Seat0", "Mira_SofaB_Seat1")]
seat_bvh = bvh(seat_objs)
def seat_z_at(x, y):
    h = seat_bvh.ray_cast(V((x, y, 2.0)), V((0, 0, -1)))
    return h[0].z if h[0] else None
z0 = 0.0
for it in range(8):
    pose(z0)
    # lowest point of the legs (buttocks / thighs) over the seat cushion
    low = 9
    for o in legs:
        for w in world_mesh(o)[0]:
            if -2.75 < w.x < -2.15 and abs(w.y - SEAT_Y) < 0.25:
                sz = seat_z_at(w.x, w.y)
                if sz is not None: low = min(low, w.z - sz)
    REPORT[f"seat_gap_it{it}"] = round(low, 4)
    z0 -= low + prm("sink", 0.005)
pose(z0)
REPORT["rig_z"] = z0

# ---------------------------------------------------------------- 5. bake the skirt onto the seated body
upd()
body_bvh = bvh(legs + [by["Mira_Char_Top"]])
oe = sk.evaluated_get(dg()); me = oe.to_mesh(); mw = sk.matrix_world
P0 = [mw @ v.co for v in me.vertices]; oe.to_mesh_clear()
SEGS = [(rig.matrix_world @ PB[b].head, rig.matrix_world @ PB[b].tail) for b in ("thigh.L", "thigh.R", "shin.L", "shin.R", "hips", "spine", "chest")]
def seg_pt(p):
    best = None
    for a_, b_ in SEGS:
        ab = b_ - a_; t = max(0, min(1, (p - a_).dot(ab) / ab.length_squared)); q = a_ + ab * t
        if best is None or (p - q).length < (p - best).length: best = q
    return best
def nearest_out(p):
    loc, n, idx, d = body_bvh.find_nearest(p)
    if loc is None: return None, None, False
    c = seg_pt(loc); r = loc - c
    if n.dot(r) < 0: n = -n
    inside = (p - seg_pt(p)).length < (loc - seg_pt(loc)).length * 0.999 and (p - loc).dot(n) < 0
    return loc, n, inside
REPORT["skirt_P0_bb"] = [[min(v[i] for v in P0) for i in range(3)], [max(v[i] for v in P0) for i in range(3)]]
REPORT["skirt_rest_bb"] = [[min(v.co[i] for v in sme.vertices) for i in range(3)], [max(v.co[i] for v in sme.vertices) for i in range(3)]]
REPORT["sk_mw"] = [list(r) for r in sk.matrix_world]
P1 = []
for i, p in enumerate(P0):
    r, fr = LAPW[i]; lap = ss(0.1, 0.9, r) * (fr ** 0.8)
    q = p.copy()
    loc, n, _ins = nearest_out(p)
    if loc is not None and lap > 0:
        tgt = loc + n * prm("skirt_off", 0.014)
        if n.z > -0.2: q = p.lerp(tgt, lap * prm("lap_pull", 1.0))
    P1.append(q)
# smooth the displacement field a few times (rows/cols neighbours)
def nb(i):
    r, k = divmod(i, NV); out = [r * NV + (k - 1) % NV, r * NV + (k + 1) % NV]
    if r > 0: out.append((r - 1) * NV + k)
    if r < R_: out.append((r + 1) * NV + k)
    return out
D_ = [P1[i] - P0[i] for i in range(len(P0))]
for _ in range(3):
    D_ = [(D_[i] * 2 + sum((D_[j] for j in nb(i)), V()) ) / (2 + len(nb(i))) if i >= NV else D_[i] for i in range(len(D_))]
P2 = [P0[i] + D_[i] for i in range(len(P0))]
# collisions: body (push out), cushion (fabric rests on top and spreads)
sofa_b = [o for o in bpy.data.objects if o.name.startswith("Mira_SofaB_") and o.type == 'MESH']
for it in range(2):
    for i, p in enumerate(P2):
        loc, n, ins = nearest_out(P2[i])
        if loc is not None and (ins or (P2[i] - loc).dot(n) < 0.008):
            P2[i] = loc + n * 0.010
        sz = seat_z_at(P2[i].x, P2[i].y)
        if sz is not None and P2[i].z < sz + 0.006:
            dz = sz + 0.006 - P2[i].z
            hip = rig.matrix_world @ PB["hips"].head
            rad = V((P2[i].x - hip.x, P2[i].y - hip.y, 0))
            if rad.length > 1e-4: P2[i] = P2[i] + rad.normalized() * dz * 0.6
            P2[i].z = sz + 0.006
REPORT["skirt_P2_bb"] = [[min(v[i] for v in P2) for i in range(3)], [max(v[i] for v in P2) for i in range(3)]]
inv = sk.matrix_world.inverted()
sk.modifiers.clear(); sk.vertex_groups.clear()
for i, v in enumerate(sme.vertices): v.co = inv @ P2[i]
mw0 = sk.matrix_world.copy(); sk.parent = rig; sk.parent_type = 'OBJECT'; upd()
sm = sk.modifiers.new("smooth", 'CORRECTIVE_SMOOTH') if False else None
so_ = sk.modifiers.new("thick", 'SOLIDIFY'); so_.thickness = 0.004; so_.offset = -1
sb_ = sk.modifiers.new("sub", 'SUBSURF'); sb_.levels = 1; sb_.render_levels = 2
REPORT["skirt_verts"] = len(sme.vertices)

# ---------------------------------------------------------------- 6. the cats
def cat_parts(root): return [c for c in root.children_recursive if c.type == 'MESH']
def place_cat(root, target_bottom_center, yaw_world_deg, height):
    parts = cat_parts(root)
    lo, hi = wbb(parts)
    s_old = root.matrix_world.to_scale()[0]
    hgt = hi[2] - lo[2]
    k = height / hgt
    # geometry relative to root, in root-local units
    Rinv = root.matrix_world.inverted()
    bc = Rinv @ V(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
    loc_rot = root.matrix_world.to_euler()
    new_s = s_old * k
    R = Matrix.Rotation(math.radians(yaw_world_deg), 4, 'Z')
    Mw = Matrix.Translation(V(target_bottom_center)) @ R @ Matrix.Scale(new_s, 4) @ Matrix.Translation(-bc)
    # keep the root's own local orientation relative to its geometry: we build from root-local coords
    root.matrix_world = Mw; upd()
    lo2, hi2 = wbb(parts)
    return lo2, hi2
cw = bpy.data.objects["Mira_CatWhite_ROOT"]; cg = bpy.data.objects["Mira_CatGrey_ROOT"]
# root local frame: cat faces root-local -Y (built that way); world yaw +90 => faces +X (same as Mirabella)
cat_l = rig.matrix_world @ V(prm("cat_w_pos", (0.085, -0.205, 0.0)))
lap_z = None
lo_c, hi_c = place_cat(cw, (cat_l.x, cat_l.y, 1.0), 90 + prm("cat_w_yaw", -12), prm("cat_w_h", 0.28))
# rest it on her thighs: drop until it touches the legs, then lift 4 mm
leg_bvh = bvh(legs + [by["Mira_Char_Skirt"]])
low = 9
for o in cat_parts(cw):
    for w in world_mesh(o)[0]:
        h = leg_bvh.ray_cast(w, V((0, 0, -1)))
        if h[0] is not None: low = min(low, w.z - h[0].z)
if low < 5:
    cw.location.z -= low - prm("cat_w_gap", 0.004); upd()
REPORT["cat_w_drop"] = low
# grey cat lies beside her on sofa B (her left, towards the heart pillow)
gp = V(prm("cat_g_pos", (-2.40, 5.43)))
sz = seat_z_at(gp.x, gp.y)
lo_g, hi_g = place_cat(cg, (gp.x, gp.y, sz + 0.002), prm("cat_g_yaw", 125), prm("cat_g_h", 0.20))
REPORT["cat_g_bb"] = [lo_g, hi_g]; REPORT["cat_g_seat"] = sz

# ---------------------------------------------------------------- 7. strawberries: clearly red, small leaf caps
st = bpy.data.materials["Mira_Strawberry"]; b = principled(st)
b.inputs['Base Color'].default_value = (0.56, 0.002, 0.014, 1); b.inputs['Roughness'].default_value = 0.38
for o in bpy.data.objects:
    if o.name.startswith(("Mira_Strawberry", "Mira_Poster_Strawberry")) and o.name.endswith("_Leaves"):
        o.scale = (o.scale[0] * prm("leaf_s", 0.28), o.scale[1] * prm("leaf_s", 0.28), o.scale[2] * 0.8)

# ---------------------------------------------------------------- 8. fill the cut lawn in front of the door
lawn = bpy.data.objects["Mira_Preview_Lawn"]
stones = [o for o in bpy.data.objects if o.name.startswith("Mira_PathStone_")]
sbb = [wbb([o]) for o in stones]
step_lo, step_hi = wbb([bpy.data.objects["Mira_Door_Step"]])
found_lo, found_hi = wbb([bpy.data.objects["Mira_Foundation"]])
CELL = 0.1
def blocked(x, y):
    m = prm("stone_margin", 0.12)
    for lo, hi in sbb:
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2; rx, ry = (hi[0] - lo[0]) / 2 + m, (hi[1] - lo[1]) / 2 + m
        if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1: return True
    if step_lo[0] - m < x < step_hi[0] + m and step_lo[1] - m < y < step_hi[1] + m: return True
    if found_lo[0] - 0.02 < x < found_hi[0] + 0.02 and y > found_lo[1] - 0.02: return True
    return False
# which cells of the old lawn are missing in front of the house: path strip + strip along the front wall
lvs, lps = world_mesh(lawn, apply_mods=False)
lawn_bvh = BVHTree.FromPolygons(lvs, lps)
bm = bmesh.new(); nf = 0
xs = [-3.6 + CELL * i for i in range(int(7.2 / CELL))]
ys = [-10.0 + CELL * j for j in range(int((3.6 + 10.0) / CELL))]
for x in xs:
    for y in ys:
        cx, cy = x + CELL / 2, y + CELL / 2
        if blocked(cx, cy): continue
        h = lawn_bvh.ray_cast(V((cx, cy, 1)), V((0, 0, -1)), 2)
        if h[0] is not None: continue          # lawn already there
        if not (abs(cx) < 0.65 or cy > 2.9): continue   # only the cut areas in front of the door/house
        vv = [bm.verts.new((x, y, 0)), bm.verts.new((x + CELL, y, 0)), bm.verts.new((x + CELL, y + CELL, 0)), bm.verts.new((x, y + CELL, 0))]
        bm.faces.new(vv); nf += 1
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
fme = bpy.data.meshes.new("Mira_Lawn_Fill"); bm.to_mesh(fme); bm.free()
fill = bpy.data.objects.new("Mira_Lawn_Fill", fme)
for c in lawn.users_collection: c.objects.link(fill)
fill.matrix_world = lawn.matrix_world.copy() if False else Matrix()
for m in lawn.modifiers:
    if m.type == 'NODES':
        nm_ = fill.modifiers.new(m.name, 'NODES'); nm_.node_group = m.node_group
        for k in m.keys():
            try: nm_[k] = m[k]
            except Exception: pass
for s in lawn.material_slots:
    if s.material: fme.materials.append(s.material)
REPORT["lawn_fill_faces"] = nf

# ---------------------------------------------------------------- 9. parent figure to the plot root, LivingClose camera
mw = rig.matrix_world.copy(); rig.parent = PLOT_ROOT; upd(); rig.matrix_world = mw
lc = bpy.data.objects["Cam_Mira_LivingClose"]
LC = prm("lc", [[-1.0, 4.15, 2.05], [-2.35, 5.05, 0.92], 26])
lc.location = V(LC[0]); lc.rotation_euler = (V(LC[1]) - V(LC[0])).to_track_quat('-Z', 'Y').to_euler(); lc.data.lens = LC[2]
upd()

# ---------------------------------------------------------------- 10. clipping report
char_parts = {o.name: o for o in CC.objects if o.type == 'MESH' and not o.hide_render}
sofa_parts = [o for o in bpy.data.objects if o.type == 'MESH' and (o.name.startswith("Mira_SofaB_") or o.name.startswith("Mira_SofaA_"))]
others = {"sofaB+pillows": [o for o in sofa_parts if "SofaB" in o.name], "catWhite": cat_parts(cw), "catGrey": cat_parts(cg),
          "wall/floor": [bpy.data.objects[n] for n in ("Mira_Walls_PinkPlaster", "Mira_Floor_Wood")]}
ob = {k: bvh(v) for k, v in others.items()}
CL = {}
for n, o in char_parts.items():
    t = bvh([o])
    if t is None: continue
    for k, tb in ob.items():
        c = len(t.overlap(tb))
        if c: CL[f"{n} x {k}"] = c
for k1 in ("catWhite", "catGrey"):
    for k2, tb in ob.items():
        if k1 != k2:
            c = len(ob[k1].overlap(tb))
            if c: CL[f"{k1} x {k2}"] = c
# within figure: hands/sleeves vs body+skirt, hair vs jacket
grp = lambda keys: [o for n, o in char_parts.items() if any(k in n for k in keys)]
pairs = [("Hand", ("Jacket", "Top", "Skirt", "Leg_")), ("Sleeve", ("Skirt", "Leg_")), ("Cuff", ("Skirt", "Leg_", "Jacket")), ("Hair", ("Jacket", "Sleeve", "Top")), ("Skirt", ("Leg_", "Hand"))]
for a_, bs in pairs:
    ta = bvh(grp((a_,))); tb = bvh(grp(bs))
    if ta and tb:
        c = len(ta.overlap(tb))
        if c: CL[f"fig {a_} x {bs}"] = c
REPORT["clip"] = CL
lo, hi = wbb(list(char_parts.values())); REPORT["fig_bb"] = [lo, hi]
REPORT["head_top"] = hi[2]
REPORT["hands"] = {sd: list(rig.matrix_world @ PB[f"hand.{sd}"].tail) for sd in "LR"}
lo, hi = wbb(cat_parts(cw)); REPORT["cat_w_bb"] = [lo, hi]
print("REPORT", json.dumps(REPORT, default=lambda x: [round(c, 3) for c in x]))
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
json.dump(REPORT, open(os.path.join(os.path.dirname(os.path.abspath(OUT)), "edit_report.json"), "w"), default=lambda x: [round(c, 3) for c in x], indent=1)

# ---------------------------------------------------------------- save (everything packed)
bpy.ops.file.pack_all()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
print("SAVED", OUT)
