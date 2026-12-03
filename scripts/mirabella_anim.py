# Mirabella Short exterior, frames 0-659: A1 hook (0-149), B build (150-419), A2 roof + bow + sign (420-659).
#   blender -b mirabella_house_plot_v2.blend --python shotb_anim.py -- <outdir> <start> <end> <step> <pct> <spp> [render=1]
import bpy, bmesh, sys, os, math, json
from mathutils import Vector as V, Matrix
from bpy_extras.object_utils import world_to_camera_view

a = sys.argv[sys.argv.index("--") + 1:]
OUT, F0, F1, STEP, PCT, SPP = a[0], int(a[1]), int(a[2]), int(a[3]), int(a[4]), int(a[5])
DO_RENDER = (a[6] != "0") if len(a) > 6 else True
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
OB = bpy.data.objects
def upd(): bpy.context.view_layer.update()
REP = {}
ORIG_HIDDEN = {o.name for o in bpy.data.objects if o.hide_render}
HITS = []          # (frame, text)

# ------------------------------------------------------------------ constants
S0, S1 = 150, 419
CAM = OB["Cam_Mira_Front34"]
sc.camera = CAM; CAM.data.dof.use_dof = False
PLOT = OB["MIRA_Plot_ROOT"]; LIFT = OB["MIRA_Roof_LIFT"]
REP["plot_mw"] = [list(r) for r in PLOT.matrix_world]; REP["lift_mw"] = [list(r) for r in LIFT.matrix_world]

def wbb(objs):
    pts = []
    for o in objs:
        pts += [o.matrix_world @ V(c) for c in o.bound_box]
    return V([min(p[i] for p in pts) for i in range(3)]), V([max(p[i] for p in pts) for i in range(3)])

def key_hide(o, show_from, hide_from=None):
    """hidden before show_from, shown from it (and hidden again from hide_from)."""
    if o.name in ORIG_HIDDEN: return
    o.hide_render = True; o.keyframe_insert("hide_render", frame=-100)
    o.hide_render = False; o.keyframe_insert("hide_render", frame=show_from)
    if hide_from is not None:
        o.hide_render = True; o.keyframe_insert("hide_render", frame=hide_from)
    o.hide_render = (show_from > S0)

def always_hide(o):
    o.hide_render = True; o.hide_viewport = True

def set_interp(o, kind='CONSTANT', path=None):
    ad = o.animation_data
    if not ad or not ad.action: return
    for fc in ad.action.fcurves:
        if path is None or fc.data_path == path:
            for k in fc.keyframe_points: k.interpolation = kind

def keys(o, path, idx, pts, interp=None):
    """pts: list of (frame, value[, interpolation for the segment leaving this key, easing])"""
    for p in pts:
        f, v = p[0], p[1]
        arr = getattr(o, path); arr[idx] = v
        o.keyframe_insert(path, index=idx, frame=f)
    fc = o.animation_data.action.fcurves.find(path, index=idx)
    for p in pts:
        for k in fc.keyframe_points:
            if abs(k.co[0] - p[0]) < 1e-3:
                k.interpolation = p[2] if len(p) > 2 else (interp or 'BEZIER')
                if len(p) > 3: k.easing = p[3]
                if k.interpolation == 'BEZIER': k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'

def make_pivot(name, objs, pivot):
    e = OB.new(name, None); sc.collection.objects.link(e)
    e.location = pivot; upd()
    for o in objs:
        mw = o.matrix_world.copy(); o.parent = e; o.matrix_parent_inverse = Matrix(); o.matrix_world = mw; upd()
    return e

# ------------------------------------------------------------------ hidden for the whole shot
hide_names = []
for o in OB:
    n = o.name
    if n.startswith("Mira_Char") or n.startswith("Mira_Cat") or n.startswith("Mira_Bow") or n == "MIRA_Bow" \
       or n.startswith("Mira_Sign_"):
        always_hide(o); hide_names.append(n)
cc = bpy.data.collections.get("Mira_Character")
if cc:
    for o in cc.all_objects: always_hide(o); hide_names.append(o.name)
for root in ("MIRA_Bow", "Mira_CatGrey_ROOT", "Mira_CatWhite_ROOT", "Mira_Char_rig"):
    r = OB.get(root)
    if r:
        for o in r.children_recursive: always_hide(o); hide_names.append(o.name)
REP["hidden_always"] = sorted(set(hide_names))

# ------------------------------------------------------------------ cutter helper (boolean)
def cutter(name, lo, hi):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
    c = OB.new(name, me); sc.collection.objects.link(c)
    c.location = (V(lo) + V(hi)) / 2; c.scale = V(hi) - V(lo)
    c.display_type = 'BOUNDS'; c.hide_render = True; upd()
    return c

def baked_copy(src, name):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src.evaluated_get(dg))
    o = OB.new(name, me); sc.collection.objects.link(o)
    o.parent = src.parent; o.matrix_parent_inverse = src.matrix_parent_inverse.copy(); o.matrix_world = src.matrix_world.copy()
    upd(); return o

def bool_slice(src, name, zlo, zhi):
    o = baked_copy(src, name)
    c = cutter("CUT_" + name, (-20, -20, zlo), (20, 20, zhi))
    m = o.modifiers.new("cut", 'BOOLEAN'); m.operation = 'INTERSECT'; m.object = c; m.solver = 'EXACT'
    upd()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.remove(m); old = o.data; o.data = me; bpy.data.meshes.remove(old)
    bpy.data.objects.remove(c); upd()
    return o

# ------------------------------------------------------------------ house pieces
walls = OB["Mira_Walls_PinkPlaster"]
corners = [OB[n] for n in ("Mira_Corner_+1_3", "Mira_Corner_+1_8", "Mira_Corner_-1_3", "Mira_Corner_-1_8")]
found = OB["Mira_Foundation"]; floor = OB["Mira_Floor_Wood"]; cap = OB["Mira_WallCap_WhiteTrim"]
ZW0, ZW1, NROW = 0.30, 2.75, 8
zr = [ZW0 + (ZW1 - ZW0) * i / NROW for i in range(NROW + 1)]
rows = []
for k in range(NROW):
    lo = zr[k] - (0.05 if k == 0 else 0.0); hi = zr[k + 1] + (0.05 if k == NROW - 1 else 0.0)
    pieces = [bool_slice(walls, f"B_WallRow{k}", lo, hi)] + [bool_slice(c, f"B_CornerRow{k}_{i}", lo, hi) for i, c in enumerate(corners)]
    rows.append(pieces)
    REP[f"row{k}_nverts"] = [len(p.data.vertices) for p in pieces]
for o in [walls] + corners: always_hide(o)

# window / door / flower-box groups
def group(prefix): return [o for o in OB if o.name.startswith(prefix) and o.type in ('MESH', 'CURVE')]
WIN = {w: group(f"Mira_Win_{w}_") for w in ("FrontL", "FrontR", "RightB", "LeftA", "LeftB")}
DOOR = group("Mira_Door_")
FBL = group("Mira_FlowerBox_L") + group("Mira_FB_L_"); FBR = group("Mira_FlowerBox_R") + group("Mira_FB_R_")

# interior (minus character and cats): appears when the walls are done
interior = []
ic = bpy.data.collections.get("Mira_Interior")
if ic:
    interior = [o for o in ic.all_objects if o.name not in REP["hidden_always"]]

# roof
TILES = [OB["Mira_RoofTiles_Front"], OB["Mira_RoofTiles_Back"]]
SLABS = [OB["Mira_Roof_Front"], OB["Mira_Roof_Back"]]
ROOF_CUT_OBJS = SLABS + [OB[n] for n in ("Mira_Gable_L", "Mira_Gable_R", "Mira_Fascia_+1+1", "Mira_Fascia_+1-1", "Mira_Fascia_-1+1",
                                          "Mira_Fascia_-1-1", "Mira_EaveBoard_+1", "Mira_EaveBoard_-1", "Mira_Roof_RidgeCap")]
CHIM = [OB["Mira_Chimney"], OB["Mira_Chimney_Cap"], OB["Mira_Chimney_CurlPipe"]]
tb_lo, tb_hi = wbb(TILES)
Z0, Z1 = 2.595, 4.62      # r=0 eaves (lowest tile point), r=1 ridge (highest tile point); world/plot z with the roof not lifted
REP["tiles_bb"] = [list(tb_lo), list(tb_hi)]
def zcut(r): return Z0 + r * (Z1 - Z0)

# split tiles into rows (islands clustered by centre height)
def split_rows(src, side):
    me = src.data; mw = src.matrix_world
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    seen = set(); islands = []
    for f in bm.faces:
        if f.index in seen: continue
        stack = [f]; isl = []; seen.add(f.index)
        while stack:
            g = stack.pop(); isl.append(g.index)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen: seen.add(h.index); stack.append(h)
        vs = {v.index for i in isl for v in bm.faces[i].verts}
        c = sum((mw @ bm.verts[v].co for v in vs), V()) / len(vs) if False else None
        islands.append((isl, vs))
    bm.verts.ensure_lookup_table()
    info = []
    for isl, vs in islands:
        pts = [mw @ bm.verts[v].co for v in vs]
        c = sum(pts, V()) / len(pts)
        info.append((c.z, isl, c))
    info.sort(key=lambda t: t[0])
    groups = []; 
    for t in info:
        if groups and t[0] - groups[-1][-1][0] < 0.04: groups[-1].append(t)
        else: groups.append([t])
    out = []
    for gi, g in enumerate(groups):
        keep = {i for t in g for i in t[1]}
        b2 = bm.copy(); b2.faces.ensure_lookup_table()
        bmesh.ops.delete(b2, geom=[f for f in b2.faces if f.index not in keep], context='FACES')
        m2 = bpy.data.meshes.new(f"B_Tiles{side}_{gi}"); b2.to_mesh(m2); b2.free()
        for mat in me.materials: m2.materials.append(mat)
        o = OB.new(f"B_Tiles{side}_{gi}", m2); sc.collection.objects.link(o)
        o.parent = src.parent; o.matrix_parent_inverse = src.matrix_parent_inverse.copy(); o.matrix_world = src.matrix_world.copy()
        zc = sum(t[0] for t in g) / len(g)
        cen = sum((t[2] for t in g), V()) / len(g)
        out.append(dict(obj=o, zc=zc, h=(zc - Z0) / (Z1 - Z0), n=len(g), cen=cen))
    bm.free(); upd()
    return out
TROWS = {"Front": split_rows(TILES[0], "Front"), "Back": split_rows(TILES[1], "Back")}
for t in TILES: always_hide(t)
REP["tile_rows"] = {s: [(round(r["zc"], 3), round(r["h"], 3), r["n"]) for r in v] for s, v in TROWS.items()}

# roof slope direction (front) from the row centres
fr = TROWS["Front"]; d = (fr[0]["cen"] - fr[-1]["cen"]); d.x = 0; SLOPE_DOWN = d.normalized()
NORMAL_OUT = V((0, SLOPE_DOWN.z, -SLOPE_DOWN.y)) if SLOPE_DOWN.z < 0 else V((0, -SLOPE_DOWN.z, SLOPE_DOWN.y))
if NORMAL_OUT.z < 0: NORMAL_OUT = -NORMAL_OUT
REP["slope_down"] = list(SLOPE_DOWN); REP["normal_out"] = list(NORMAL_OUT)

# ------------------------------------------------------------------ camera-frame helpers
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
def ndc(p): return world_to_camera_view(sc, CAM, V(p))
def z_at_ndc_y(x, y, target):
    lo, hi = -5.0, 40.0
    for _ in range(60):
        m = (lo + hi) / 2
        if ndc((x, y, m)).y < target: lo = m
        else: hi = m
    return (lo + hi) / 2

# ------------------------------------------------------------------ animation primitives
TW = []   # tweezer tip keys: (frame, (x,y,z), open_deg)
def tw(f, p, ang=3.0): TW.append((f, V(p), ang))

def rise(objs, name, zlo, L, tip=None, label=None, dur=5):
    """piece grows up from its bottom (scale z 0 -> 1.10), pressed to 1.0 by the tweezers at L, settles."""
    bl, bh = wbb(objs)
    e = make_pivot(name, objs, V(((bl.x + bh.x) / 2, (bl.y + bh.y) / 2, zlo)))
    for o in objs: key_hide(o, L - dur)
    keys(e, "scale", 2, [(L - dur - 1, 0.001, 'CONSTANT'), (L - dur, 0.02, 'SINE', 'EASE_OUT'), (L - 1, 1.10, 'QUAD', 'EASE_IN'),
                         (L, 0.96, 'SINE', 'EASE_OUT'), (L + 2, 1.015, 'SINE', 'EASE_IN_OUT'), (L + 4, 1.0, 'CONSTANT')])
    if tip is not None:
        top = bh.z
        tw(L - 1, (tip[0], tip[1], zlo + (top - zlo) * 1.10), 2.5)
        tw(L, (tip[0], tip[1], top), 2.5)
        tw(L + 3, (tip[0], tip[1], top + 0.45), 5.0)
    HITS.append((L, label or name))
    return e

def pop(objs, name, L, tip=None, label=None):
    bl, bh = wbb(objs)
    e = make_pivot(name, objs, (bl + bh) / 2)
    for o in objs: key_hide(o, L - 4)
    for i in range(3):
        keys(e, "scale", i, [(L - 5, 0.001, 'CONSTANT'), (L - 4, 0.05, 'BACK', 'EASE_OUT'), (L - 1, 1.15, 'SINE', 'EASE_IN_OUT'),
                             (L + 1, 0.95, 'SINE', 'EASE_IN_OUT'), (L + 3, 1.0, 'CONSTANT')])
    if tip is not None:
        tw(L - 2, (tip[0], tip[1], tip[2] + 0.35), 3.0)
        tw(L, tip, 2.0)
        tw(L + 2, (tip[0], tip[1], tip[2] + 0.4), 5.0)
    HITS.append((L, label or name))
    return e

def drop(o, L, h, D, label, bounce=0.03):
    """drop by delta_location z (parent space == world z here), lands at L with a small bounce."""
    key_hide(o, L - D)
    keys(o, "delta_location", 2, [(L - D, h, 'QUAD', 'EASE_IN'), (L, 0.0, 'SINE', 'EASE_OUT'), (L + 2, bounce, 'SINE', 'EASE_IN'), (L + 4, 0.0, 'CONSTANT')])
    if label: HITS.append((L, label))

# ------------------------------------------------------------------ schedule
FRONT_Y = 3.53     # front face of the walls / cap
# 150: tweezers just entering from the top edge above the plot centre
p_enter = (0.0, 3.6, 0.0); p_enter = (0.0, 3.6, z_at_ndc_y(0.0, 3.6, 0.985))
tw(150, p_enter, 4.0)
L_FOUND, L_FLOOR = 164, 176
rise([found], "PV_Found", 0.0, L_FOUND, tip=(-1.4, 3.6), label="foundation lands")
fl_parts = [floor]
rise(fl_parts, "PV_Floor", 0.27, L_FLOOR, tip=(1.2, 4.0), label="wood floor clicks in")
# wall rows: intervals shrink (build speeds up)
L = 190; gaps = [15, 13, 12, 11, 10, 9, 8, 7]
xs = [-2.4, 2.4, -0.9, 1.0, -2.6, 2.6, -0.3, 1.6]
L_ROWS = []
for k in range(NROW):
    rise(rows[k], f"PV_Row{k}", zr[k] - (0.05 if k == 0 else 0.0), L, tip=(xs[k], 3.71), label=f"wall row {k+1}/{NROW} lands")
    L_ROWS.append(L); L += gaps[k]
L_CAP = L
rise([cap], "PV_Cap", 2.65, L_CAP, tip=(0.6, FRONT_Y + 0.06), label="white wall cap clicks on", dur=4)
for o in interior: key_hide(o, L_CAP)
# windows / door / flower boxes pop in
L = L_CAP + 7
win_order = [("FrontL", (-1.85, 3.52, 2.105)), ("FrontR", (1.85, 3.52, 2.105)), ("RightB", (3.39, 7.75, 2.105)),
             ("LeftA", (-3.39, 5.0, 2.105)), ("LeftB", (-3.39, 7.75, 2.105))]
for i, (w, tip) in enumerate(win_order):
    pop(WIN[w], f"PV_Win{w}", L, tip=tip if i < 3 else None, label=f"window {w} pops in")
    L += [5, 5, 4, 3, 3][i]
L_DOOR = L + 1
pop(DOOR, "PV_Door", L_DOOR, tip=(0.0, 3.5, 2.48), label="door pops in")
L_FB = L_DOOR + 5
pop(FBL, "PV_FBL", L_FB, label="left flower box pops in"); pop(FBR, "PV_FBR", L_FB + 3, label="right flower box pops in")
# chimney: carried in from above the top edge, lands with a bounce
L_CHIM = L_FB + 13
cl, ch = wbb(CHIM)
# hidden support under the chimney so it does not float above the unfinished roof (inside the attic once r>=~0.75)
me = bpy.data.meshes.new("B_ChimneyStack"); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
stack = OB.new("B_ChimneyStack", me); sc.collection.objects.link(stack)
c_lo, c_hi = wbb([OB["Mira_Chimney"]])
STK_LO = V((c_lo.x + 0.03, c_lo.y + 0.03, 1.80)); STK_HI = V((c_hi.x - 0.03, c_hi.y - 0.03, c_lo.z + 0.10))
stack.location = (STK_LO + STK_HI) / 2; stack.scale = STK_HI - STK_LO
me.materials.append(OB["Mira_Chimney"].material_slots[0].material)
bv = stack.modifiers.new("bevel", 'BEVEL'); bv.width = 0.01; bv.segments = 2
upd(); mw = stack.matrix_world.copy(); stack.parent = LIFT; stack.matrix_world = mw; upd()
REP["chimney_stack_bb"] = [list(STK_LO), list(STK_HI)]
chim_e = make_pivot("PV_Chimney", CHIM + [stack], V(((cl.x + ch.x) / 2, (cl.y + ch.y) / 2, cl.z)))
pipe_top = wbb([OB["Mira_Chimney_CurlPipe"]])[1]
tip_ch = V(((cl.x + ch.x) / 2, (cl.y + ch.y) / 2, ch.z))
z_off = z_at_ndc_y(tip_ch.x, tip_ch.y, 1.04) + 1.4 - cl.z    # whole chimney above the top edge
D = 12
for o in CHIM + [stack]: key_hide(o, L_CHIM - D - 1)
keys(chim_e, "location", 2, [(L_CHIM - D - 1, cl.z + z_off, 'CUBIC', 'EASE_IN_OUT'), (L_CHIM - 3, cl.z + 0.25, 'QUAD', 'EASE_IN'), (L_CHIM, cl.z, 'SINE', 'EASE_OUT'),
                             (L_CHIM + 2, cl.z + 0.04, 'SINE', 'EASE_IN'), (L_CHIM + 4, cl.z, 'CONSTANT')])
tw(L_CHIM - D - 1, tip_ch + V((0, 0, z_off)), 2.0); tw(L_CHIM - 3, tip_ch + V((0, 0, 0.25)), 2.0); tw(L_CHIM, tip_ch, 2.0)
tw(L_CHIM + 4, tip_ch + V((0, 0, 0.5)), 6.0)
HITS.append((L_CHIM, "chimney lands"))

# ------------------------------------------------------------------ roof: r technique
R_START = L_CHIM + 7          # roof begins (r = 0)
RCUT = cutter("B_RoofCut", (-6, 0, zcut(0) - 12), (6, 13, zcut(0)))
for o in ROOF_CUT_OBJS:
    m = o.modifiers.new("r_cut", 'BOOLEAN'); m.operation = 'INTERSECT'; m.object = RCUT; m.solver = 'EXACT'
    key_hide(o, R_START)
RKEYS = []   # (frame, r)
def set_r(f, r):
    RKEYS.append((f, r))
    RCUT.location.z = zcut(r) - 6.0; RCUT.keyframe_insert("location", index=2, frame=f)
set_r(S0, 0.0)
eave = [OB["Mira_EaveBoard_+1"], OB["Mira_EaveBoard_-1"]]
for o in eave:
    o.animation_data_clear(); key_hide(o, R_START - 4)
    keys(o, "delta_location", 2, [(R_START - 4, 0.30, 'QUAD', 'EASE_IN'), (R_START, 0.0, 'SINE', 'EASE_OUT'), (R_START + 2, 0.02, 'SINE', 'EASE_IN'), (R_START + 4, 0.0, 'CONSTANT')])
HITS.append((R_START, "eave boards land (roof r=0)"))
tw(R_START, (-1.0, 3.19, 2.56), 2.5); tw(R_START + 3, (-1.0, 3.19, 3.0), 5.0)
RT = 0.4
nr = max(len([r for r in TROWS["Front"] if r["h"] <= RT + 1e-6]), len([r for r in TROWS["Back"] if r["h"] <= RT + 1e-6]))
REP["rows_to_r04"] = nr
# landing frames: start R_START+6, gaps shrinking, last landing <= 360
gaps = []; g = 6.0
for i in range(max(nr - 1, 0)): gaps.append(g); g = max(4.0, g - 0.5)
span = sum(gaps); scale = min(1.0, (360 - (R_START + 6)) / span) if span else 1.0
Ls = [R_START + 6]
for gp in gaps: Ls.append(Ls[-1] + max(4, round(gp * scale)))
REP["roof_row_landings"] = Ls
tip_xs = [1.6, -1.4, 0.4, -2.4, 2.4, -0.6, 1.2, -1.9, 0.0, 2.0, -1.0]
L_last_row = Ls[-1] if Ls else R_START
for i in range(nr):
    Li = Ls[i]
    hmax = 0
    for side in ("Front", "Back"):
        if i < len(TROWS[side]) and TROWS[side][i]["h"] <= RT + 1e-6:
            rr = TROWS[side][i]; hmax = max(hmax, rr["h"])
            drop(rr["obj"], Li, 0.35, 3, None, bounce=0.02)
    set_r(Li, min(hmax, RT))
    fr_i = TROWS["Front"][i]
    tip = V((tip_xs[i % len(tip_xs)], fr_i["cen"].y, fr_i["cen"].z + 0.08))
    tw(Li - 1, tip + V((0, 0, 0.30)), 2.5); tw(Li, tip, 2.5); tw(Li + 2, tip + V((0, 0, 0.25)), 4.0)
    HITS.append((Li, f"roof tile row {i+1} lands (r={min(hmax, RT):.3f})"))
for side in ("Front", "Back"):
    for rr in TROWS[side]:
        if rr["h"] > RT + 1e-6: always_hide(rr["obj"])     # rows above r=0.4: hidden in shot B (keyed visible in A2)
set_r(L_last_row, RT)    # r=0.4 exactly from the last row on (no further tile row has h<=0.4)
for fc in RCUT.animation_data.action.fcurves:
    for k in fc.keyframe_points: k.interpolation = 'CONSTANT'
# ------------------------------------------------------------------ setback: top front row slides, caught, put back
top = TROWS["Front"][nr - 1]["obj"]
SL0, SL_CATCH, SL_BACK = max(L_last_row + 6, 362), 380, 402
slide = SLOPE_DOWN * 0.70 + NORMAL_OUT * 0.045
def dl(o, f, vec, interp='BEZIER', easing=None):
    for i in range(3):
        o.delta_location[i] = vec[i]; o.keyframe_insert("delta_location", index=i, frame=f)
    fcs = [o.animation_data.action.fcurves.find("delta_location", index=i) for i in range(3)]
    for fc in fcs:
        for k in fc.keyframe_points:
            if abs(k.co[0] - f) < 1e-3:
                k.interpolation = interp
                if easing: k.easing = easing
dl(top, SL0, V((0, 0, 0)), 'QUAD', 'EASE_IN')
dl(top, SL0 + 3, NORMAL_OUT * 0.045, 'QUAD', 'EASE_IN')
dl(top, SL_CATCH, slide, 'SINE', 'EASE_OUT')                 # caught here
dl(top, SL_CATCH + 3, slide + V((0, 0, 0.012)), 'SINE', 'EASE_IN_OUT')
dl(top, SL_BACK - 3, NORMAL_OUT * 0.06, 'QUAD', 'EASE_IN')
dl(top, SL_BACK, V((0, 0, 0)), 'SINE', 'EASE_OUT')
dl(top, SL_BACK + 2, V((0, 0, 0.015)), 'SINE', 'EASE_IN')
dl(top, SL_BACK + 4, V((0, 0, 0)), 'CONSTANT')
# small tilt while it slips
keys(top, "delta_rotation_euler", 1, [(SL0, 0.0, 'SINE', 'EASE_IN'), (SL_CATCH - 4, math.radians(1.6), 'SINE', 'EASE_IN_OUT'), (SL_CATCH + 2, math.radians(-0.8), 'SINE', 'EASE_IN_OUT'),
                                       (SL_BACK, 0.0, 'CONSTANT')])
HITS.append((SL0, "setback: top tile row starts slipping"))
HITS.append((SL_CATCH, "tweezers catch the slipping row"))
HITS.append((SL_BACK, "row clicks back into place"))
tc = TROWS["Front"][nr - 1]["cen"]; tipc = V((0.2, tc.y, tc.z + 0.08))
tw(SL0 + 2, tipc + V((0.6, 0, 1.6)), 6.0)
tw(SL_CATCH - 4, tipc + slide + V((0, 0, 0.30)), 7.0)
tw(SL_CATCH, tipc + slide, 2.0)
tw(SL_BACK - 3, tipc + NORMAL_OUT * 0.06, 2.0)
tw(SL_BACK, tipc, 2.0)
tw(SL_BACK + 3, tipc + V((0, 0, 0.35)), 6.0)
p_exit = V((0.6, tc.y, 0)); p_exit.z = z_at_ndc_y(p_exit.x, p_exit.y, 1.03)
tw(S1, p_exit, 4.0)
REP["tweezer_exit_tip_419"] = list(p_exit)

# ------------------------------------------------------------------ tweezers (common spec)
def hex_lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
TM = bpy.data.materials.new("Tweezers_Pink"); TM.use_nodes = True
pb = next(n for n in TM.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
pb.inputs["Base Color"].default_value = hex_lin("FF8FB3") + [1.0]
pb.inputs["Metallic"].default_value = 0.3; pb.inputs["Roughness"].default_value = 0.25
def arm(name, side):
    # side=+1 right arm, -1 left; inner edge at x=0 (closed), top at z=0, tip at z=-1.2
    W0, W1, T, LEN = 0.06, 0.015, 0.03, 1.2
    vs = []
    for z, w in ((0.0, W0), (-LEN, W1)):
        for x in (0.0, side * w):
            for y in (-T / 2, T / 2): vs.append((x, y, z))
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.from_pydata if False else None
    me = bpy.data.meshes.new(name); me.from_pydata(vs, [], fs); me.update()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    me.materials.append(TM)
    o = OB.new(name, me); sc.collection.objects.link(o)
    b = o.modifiers.new("bevel", 'BEVEL'); b.width = 0.004; b.segments = 2; b.limit_method = 'ANGLE'
    return o
TWR = OB.new("TWEEZERS", None); sc.collection.objects.link(TWR)
A1 = arm("Tweezers_ArmR", +1); A2 = arm("Tweezers_ArmL", -1)
# joint block at the top end
me = bpy.data.meshes.new("Tweezers_Joint"); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free(); me.materials.append(TM)
J = OB.new("Tweezers_Joint", me); sc.collection.objects.link(J); J.scale = (0.12, 0.03, 0.04); J.location = (0, 0, -0.02)
bj = J.modifiers.new("bevel", 'BEVEL'); bj.width = 0.006; bj.segments = 2
for o in (A1, A2, J): o.parent = TWR
TWR.rotation_euler = (0, 0, CAM.rotation_euler.z)     # opening plane faces the camera
TW.sort(key=lambda t: t[0])
# collapse keys closer than 1 frame (keep the later)
TWK = []
for t in TW:
    if TWK and t[0] - TWK[-1][0] < 1: TWK[-1] = t
    else: TWK.append(t)
for f, p, ang in TWK:
    TWR.location = p + V((0, 0, 1.2)); TWR.keyframe_insert("location", frame=f)
    A1.rotation_euler = (0, -math.radians(ang / 2), 0); A1.keyframe_insert("rotation_euler", index=1, frame=f)
    A2.rotation_euler = (0, math.radians(ang / 2), 0); A2.keyframe_insert("rotation_euler", index=1, frame=f)
for o in (TWR, A1, A2):
    for fc in o.animation_data.action.fcurves:
        for k in fc.keyframe_points: k.interpolation = 'BEZIER'; k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
REP["tweezer_keys"] = [(f, [round(x, 3) for x in p], ang) for f, p, ang in TWK]

# ==================================================================== shots A1 (0-149) and A2 (420-659)
# Everything above is shot B exactly; this block only adds keys outside 150-419 (and separate tweezers per shot),
# so frames 150-419 are unchanged.
def tw_mesh_hide(meshes, vis_from, vis_to):
    """meshes visible for vis_from <= f < vis_to"""
    for o in meshes:
        o.hide_render = vis_from > -100; o.keyframe_insert("hide_render", frame=-100)
        o.hide_render = False; o.keyframe_insert("hide_render", frame=vis_from)
        o.hide_render = True; o.keyframe_insert("hide_render", frame=vis_to)
def make_tweezers(tag, keylist):
    root = OB.new(f"TWEEZERS_{tag}", None); sc.collection.objects.link(root)
    a1 = arm(f"Tweezers{tag}_ArmR", +1); a2 = arm(f"Tweezers{tag}_ArmL", -1)
    jm = bpy.data.meshes.new(f"Tweezers{tag}_Joint"); b_ = bmesh.new(); bmesh.ops.create_cube(b_, size=1.0); b_.to_mesh(jm); b_.free(); jm.materials.append(TM)
    j = OB.new(f"Tweezers{tag}_Joint", jm); sc.collection.objects.link(j); j.scale = (0.12, 0.03, 0.04); j.location = (0, 0, -0.02)
    bj_ = j.modifiers.new("bevel", 'BEVEL'); bj_.width = 0.006; bj_.segments = 2
    for o in (a1, a2, j): o.parent = root
    root.rotation_euler = (0, 0, CAM.rotation_euler.z)
    keylist = sorted(keylist, key=lambda t: t[0]); kk = []
    for t in keylist:
        if kk and t[0] - kk[-1][0] < 1: kk[-1] = t
        else: kk.append(t)
    for f, p, ang in kk:
        root.location = V(p) + V((0, 0, 1.2)); root.keyframe_insert("location", frame=f)
        a1.rotation_euler = (0, -math.radians(ang / 2), 0); a1.keyframe_insert("rotation_euler", index=1, frame=f)
        a2.rotation_euler = (0, math.radians(ang / 2), 0); a2.keyframe_insert("rotation_euler", index=1, frame=f)
    for o in (root, a1, a2):
        for fc in o.animation_data.action.fcurves:
            for k in fc.keyframe_points: k.interpolation = 'BEZIER'; k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
    REP[f"tweezer_keys_{tag}"] = [(f, [round(x, 3) for x in V(p)], ang) for f, p, ang in kk]
    return root, [a1, a2, j]
# shot B tweezers only render inside 150-419
tw_mesh_hide([A1, A2, J], 150, 420)

# ---- bow pieces as one unit on a pivot at the bottom centre of its rest pose on the roof
BOW_ROOT = OB["MIRA_Bow"]
BOW_MESH = [o for o in [BOW_ROOT] + list(BOW_ROOT.children_recursive) if o.type == 'MESH'] + [OB["Mira_Bow_Tail+1"], OB["Mira_Bow_Tail-1"]]
upd()
dg = bpy.context.evaluated_depsgraph_get()
pts = []
for o in BOW_MESH:
    oe = o.evaluated_get(dg); pts += [oe.matrix_world @ V(c) for c in oe.bound_box]
bw_lo = V([min(p[i] for p in pts) for i in range(3)]); bw_hi = V([max(p[i] for p in pts) for i in range(3)])
BOW_REST = V(((bw_lo.x + bw_hi.x) / 2, (bw_lo.y + bw_hi.y) / 2, bw_lo.z))
BOW_CORNERS = [V((x, y, z)) - BOW_REST for x in (bw_lo.x, bw_hi.x) for y in (bw_lo.y, bw_hi.y) for z in (bw_lo.z, bw_hi.z)]
REP["bow_bb_rest"] = [list(bw_lo), list(bw_hi)]
bowp = make_pivot("PV_Bow", [BOW_ROOT, OB["Mira_Bow_Tail+1"], OB["Mira_Bow_Tail-1"]], BOW_REST)
for o in BOW_MESH: o.hide_viewport = False
tw_mesh_hide(BOW_MESH, -100, 150)        # visible 0-149 ...
for o in BOW_MESH:                       # ... and again from 572 (A2)
    o.hide_render = False; o.keyframe_insert("hide_render", frame=578)
kn = OB["Mira_Bow_Knot"].evaluated_get(dg); kpts = [kn.matrix_world @ V(c) for c in kn.bound_box]
KNOT_TOP = V((sum(p.x for p in kpts) / 8, sum(p.y for p in kpts) / 8, max(p.z for p in kpts))) - BOW_REST   # tweezer grip, rel. to pivot
def bow_out_z(base):
    """pivot z (at pivot xy = base.xy) where every bow corner is above the top edge"""
    lo, hi = base.z, base.z + 40
    for _ in range(50):
        m = (lo + hi) / 2
        if min(ndc(V((base.x, base.y, m)) + c).y for c in BOW_CORNERS) > 1.02: hi = m
        else: lo = m
    return hi
def kv(o, path, idx, f, v, interp='BEZIER', easing=None):
    arr = getattr(o, path); arr[idx] = v; o.keyframe_insert(path, index=idx, frame=f)
    fc = o.animation_data.action.fcurves.find(path, index=idx)
    for k in fc.keyframe_points:
        if abs(k.co[0] - f) < 1e-3:
            k.interpolation = interp
            if easing: k.easing = easing
            if interp == 'BEZIER': k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
def bow_at(f, p, interp='BEZIER', easing=None):
    for i in range(3): kv(bowp, "location", i, f, p[i], interp, easing)

# ---- A1 (0-149): bow lowered onto the empty plot, touches the grass at 9, lifted out of the top by 149
G = V((-0.9, 0.0, 0.0))                  # bow pivot on the grass (left of centre: right third stays calm)
HITS_A1 = []
TWA1 = []
bow_at(-8, G + V((0, 0, 2.6)), 'SINE', 'EASE_OUT')
bow_at(9, G, 'SINE', 'EASE_IN_OUT')
for f_, s_ in ((-8, 1.0), (9, 0.94), (12, 1.025), (15, 1.0)):
    kv(bowp, "scale", 2, f_, s_, 'SINE', 'EASE_IN_OUT')
HITS_A1.append((9, "bow touches the grass"))
TWA1 += [(-8, G + V((0, 0, 2.6)) + KNOT_TOP, 2.0), (9, G + KNOT_TOP * 0.94, 2.0), (13, G + KNOT_TOP + V((0, 0, 0.08)), 7.0),
         (22, G + KNOT_TOP + V((0.25, 0, 0.7)), 6.0), (40, G + KNOT_TOP + V((0.1, 0, 0.55)), 5.0),
         (52, G + KNOT_TOP + V((0, 0, 0.25)), 7.0), (58, G + KNOT_TOP, 2.0)]
HITS_A1.append((58, "tweezers grip the bow"))
bow_at(62, G, 'SINE', 'EASE_IN_OUT')
zout = bow_out_z(G)
bow_at(146, V((G.x, G.y, zout)), 'QUAD', 'EASE_IN')
bow_at(149, V((G.x, G.y, zout + 1.5)), 'CONSTANT')
TWA1 += [(62, G + KNOT_TOP, 2.0), (146, V((G.x, G.y, zout)) + KNOT_TOP, 2.0), (149, V((G.x, G.y, zout + 1.5)) + KNOT_TOP, 2.0)]
REP["A1_bow_out_z"] = zout
twA1_root, twA1_m = make_tweezers("A1", TWA1)
tw_mesh_hide(twA1_m, -100, 150)
# bow pivot motion for 62-146 is eased in-out so the lift starts gently
fc = bowp.animation_data.action.fcurves.find("location", index=2)
for k in fc.keyframe_points:
    if abs(k.co[0] - 62) < 1e-3: k.interpolation = 'SINE'; k.easing = 'EASE_IN_OUT'

# ---- A2 (420-659): roof rows 7-15 (r 0.4 -> 1), ridge cap, bow lands 620, sign 640
HITS_A2 = []; TWA2 = []
TWA2.append((420, V(REP["tweezer_exit_tip_419"]), 4.0))
nrows = len(TROWS["Front"])
idx = list(range(nr, nrows))             # rows 7..15 (0-based 6..14)
L = 434; g = 22.0; LsA2 = []
for i in idx:
    LsA2.append(L); L += round(g); g = max(6.0, g - 2.0)
REP["A2_row_landings"] = LsA2
tip_xs2 = [-1.2, 1.4, -0.2, 2.2, -2.2, 0.8, -1.0, 1.8, 0.2]
for n_, i in enumerate(idx):
    Li = LsA2[n_]
    gap = (LsA2[n_ + 1] - Li) if n_ + 1 < len(LsA2) else 8
    D = max(3, min(6, gap // 3)); hdrop = 0.25 + 0.05 * D
    hmax = 0
    for side in ("Front", "Back"):
        rr = TROWS[side][i]; hmax = max(hmax, rr["h"])
        drop(rr["obj"], Li, hdrop, D, None, bounce=0.02)
    fr_i = TROWS["Front"][i]
    tip = V((tip_xs2[n_ % len(tip_xs2)], fr_i["cen"].y, fr_i["cen"].z + 0.08))
    ap = max(1, min(4, gap // 4))
    TWA2 += [(Li - D, tip + V((0, 0, hdrop + 0.05)), 2.5), (Li, tip, 2.5), (Li + ap, tip + V((0, 0, 0.3)), 4.5)]
    if n_ + 1 == len(idx):
        RKEYS.append((Li, 1.0)); RCUT.location.z = 20.0; RCUT.keyframe_insert("location", index=2, frame=Li)   # r=1: nothing cut
        HITS_A2.append((Li, f"roof tile row {i+1} lands (r=1.0, roof complete)"))
    else:
        set_r(Li, hmax)
        HITS_A2.append((Li, f"roof tile row {i+1} lands (r={hmax:.3f})"))
for fc in RCUT.animation_data.action.fcurves:
    for k in fc.keyframe_points: k.interpolation = 'CONSTANT'
# ridge cap: hidden from 420, drops on at L_RIDGE
ridge = OB["Mira_Roof_RidgeCap"]; L_RIDGE = LsA2[-1] + 9
ridge.hide_render = True; ridge.keyframe_insert("hide_render", frame=420)
ridge.hide_render = False; ridge.keyframe_insert("hide_render", frame=L_RIDGE - 4)
for f_, v_, it in ((L_RIDGE - 4, 0.45, 'QUAD'), (L_RIDGE, 0.0, 'SINE'), (L_RIDGE + 2, 0.03, 'SINE'), (L_RIDGE + 4, 0.0, 'CONSTANT')):
    kv(ridge, "delta_location", 2, f_, v_, it, 'EASE_IN' if it == 'QUAD' else 'EASE_OUT')
rc_lo, rc_hi = wbb([ridge])
tip_r = V((0.9, (rc_lo.y + rc_hi.y) / 2, rc_hi.z))
TWA2 += [(L_RIDGE - 4, tip_r + V((0, 0, 0.5)), 2.5), (L_RIDGE, tip_r, 2.5), (L_RIDGE + 3, tip_r + V((0, 0, 0.6)), 5.0)]
HITS_A2.append((L_RIDGE, "ridge cap clicks on"))
# bow: carried down from above the frame at about half speed, lands 620
L_BOW = 620; zab = bow_out_z(BOW_REST)
bow_at(577, V((BOW_REST.x, BOW_REST.y, zab + 0.5)), 'CONSTANT')
bow_at(578, V((BOW_REST.x, BOW_REST.y, zab + 0.5)), 'SINE', 'EASE_IN_OUT')
bow_at(L_BOW, BOW_REST, 'SINE', 'EASE_OUT')
bow_at(L_BOW + 8, BOW_REST, 'CONSTANT')
for f_, s_ in ((L_BOW - 1, 1.0), (L_BOW + 1, 0.95), (L_BOW + 5, 1.02), (L_BOW + 9, 1.0)):
    kv(bowp, "scale", 2, f_, s_, 'SINE', 'EASE_IN_OUT')
kv(bowp, "scale", 2, 577, 1.0, 'CONSTANT'); kv(bowp, "scale", 2, 149, 1.0, 'CONSTANT')
TWA2 += [(576, V((BOW_REST.x, BOW_REST.y, zab + 0.5)) + KNOT_TOP, 2.0),
         (578, V((BOW_REST.x, BOW_REST.y, zab + 0.5)) + KNOT_TOP, 2.0), (L_BOW, BOW_REST + KNOT_TOP, 2.0),
         (L_BOW + 3, BOW_REST + KNOT_TOP + V((0, 0, 0.05)), 7.0), (L_BOW + 9, BOW_REST + KNOT_TOP + V((0.2, 0, 0.8)), 6.0)]
HITS_A2.append((L_BOW, "bow lands on the roof"))
p_out = V((BOW_REST.x + 0.6, BOW_REST.y, 0)); p_out.z = z_at_ndc_y(p_out.x, p_out.y, 1.03)
TWA2 += [(648, p_out, 4.0), (659, p_out + V((0, 0, 0.5)), 4.0)]
REP["A2_tweezer_out_tip_648"] = list(p_out)
# sign: falls from above the top edge, lands 640 with a small bounce
SIGN = [OB[n] for n in ("Mira_Sign_Board", "Mira_Sign_PostL", "Mira_Sign_PostR", "Mira_Sign_Text")]
s_lo, s_hi = wbb(SIGN)
zsign = z_at_ndc_y((s_lo.x + s_hi.x) / 2, (s_lo.y + s_hi.y) / 2, 1.03) + 0.3 - s_lo.z
L_SIGN = 640
for o in SIGN:
    o.hide_viewport = False
    o.hide_render = True; o.keyframe_insert("hide_render", frame=-100)
    o.hide_render = False; o.keyframe_insert("hide_render", frame=L_SIGN - 11)
    for f_, v_, it, ea in ((L_SIGN - 11, zsign, 'QUAD', 'EASE_IN'), (L_SIGN, 0.0, 'SINE', 'EASE_OUT'), (L_SIGN + 3, 0.09, 'SINE', 'EASE_IN'),
                           (L_SIGN + 6, 0.0, 'SINE', 'EASE_OUT'), (L_SIGN + 8, 0.02, 'SINE', 'EASE_IN'), (L_SIGN + 10, 0.0, 'CONSTANT', None)):
        kv(o, "delta_location", 2, f_, v_, it, ea)
HITS_A2.append((L_SIGN, "Mirabella sign lands"))
HITS_A2.append((L_SIGN + 6, "sign small bounce settles"))
twA2_root, twA2_m = make_tweezers("A2", TWA2)
tw_mesh_hide(twA2_m, 420, 100000)
def follow_bow(root, f0, f1):
    """tweezers root follows the carried bow exactly (per-frame keys) for f0..f1, so the grip never drifts."""
    ad = bowp.animation_data.action
    def ev(path, i, f, dflt):
        fc = ad.fcurves.find(path, index=i)
        return fc.evaluate(f) if fc else dflt
    rf = [root.animation_data.action.fcurves.find("location", index=i) for i in range(3)]
    for fc in rf:
        for k in [k for k in fc.keyframe_points if f0 - 1e-3 < k.co[0] < f1 + 1e-3][::-1]:
            fc.keyframe_points.remove(k)
    for f in range(f0, f1 + 1):
        sz = ev("scale", 2, f, 1.0)
        p = V((ev("location", 0, f, bowp.location.x), ev("location", 1, f, bowp.location.y), ev("location", 2, f, bowp.location.z)))
        tip = p + V((KNOT_TOP.x, KNOT_TOP.y, KNOT_TOP.z * sz))
        for i in range(3):
            k = rf[i].keyframe_points.insert(f, (tip + V((0, 0, 1.2)))[i])
            k.interpolation = 'LINEAR' if f < f1 else 'BEZIER'
            if f == f1: k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
    for fc in rf: fc.update()
follow_bow(twA1_root, 58, 149)
follow_bow(twA2_root, 578, 620)
HITS += HITS_A1 + HITS_A2
REP["A2_schedule"] = dict(rows=LsA2, ridge=L_RIDGE, bow=L_BOW, sign=L_SIGN)

# ------------------------------------------------------------------ render settings (as render_hq.py, plus animation)
sc.render.engine = 'CYCLES'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, PCT
sc.render.fps = 30; sc.render.fps_base = 1.0
sc.cycles.samples = SPP
sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.01
sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.device = 'CPU'
sc.render.film_transparent = False
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
sc.render.image_settings.file_format = 'PNG'
sc.render.use_persistent_data = True
sc.frame_start, sc.frame_end = S0, S1

HITS.sort()
with open(os.path.join(OUT, "hits.csv"), "w") as fh:
    fh.write("frame,event\n")
    SH = (0, 149) if F0 < 150 else ((150, 419) if F0 < 420 else (420, 659))
    for f, t in HITS:
        if SH[0] <= f <= SH[1]: fh.write(f"{f},{t}\n")
REP["r_keys"] = RKEYS; REP["Z0"] = Z0; REP["Z1"] = Z1
REP["schedule"] = dict(found=L_FOUND, floor=L_FLOOR, rows=L_ROWS, cap=L_CAP, door=L_DOOR, chimney=L_CHIM, roof_start=R_START,
                       roof_rows=Ls, setback=[SL0, SL_CATCH, SL_BACK])
# end-state checks at 419
sc.frame_set(S1)
REP["end_ndc_tip"] = list(ndc(TWR.matrix_world.translation - V((0, 0, 1.2))))
REP["end_rcut_top"] = RCUT.location.z + 6.0
REP["end_hidden_roof_rows"] = {s: [i for i, r in enumerate(v) if r["obj"].hide_render] for s, v in TROWS.items()}
sc.frame_set(659); REP["end659_rcut_top"] = RCUT.location.z + 6.0
json.dump(REP, open(os.path.join(OUT, "anim_report.json"), "w"), indent=1, default=str)
print("SETUP_DONE", json.dumps(REP["schedule"]), "rows", REP["tile_rows"])

if DO_RENDER:
    import time
    for f in range(F0, F1 + 1, STEP):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(OUT, "frame_%04d.png" % f)
        t = time.time(); bpy.ops.render.render(write_still=True)
        print("FRAME_DONE", f, round(time.time() - t, 1), flush=True)
