# Mirabella Short exterior v3 (frames 0-659): tweezers build everything, moving camera.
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
S0, S1 = 0, 659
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

# ------------------------------------------------------------------ hidden for the whole shot (character, cats)
hide_names = []
for o in OB:
    n = o.name
    if n.startswith("Mira_Char") or n.startswith("Mira_Cat"):
        always_hide(o); hide_names.append(n)
cc = bpy.data.collections.get("Mira_Character")
if cc:
    for o in cc.all_objects: always_hide(o); hide_names.append(o.name)
for root in ("Mira_CatGrey_ROOT", "Mira_CatWhite_ROOT", "Mira_Char_rig"):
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
                                          "Mira_Fascia_-1-1")]      # v3: eave boards and ridge cap are carried whole, not cut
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


# ==================================================================== v3: tweezers carry every piece, camera moves
from mathutils import Euler
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
FR = list(range(-2, 664))
Z = V((0, 0, 1))

def ease(kind, u):
    u = max(0.0, min(1.0, u))
    if kind == 'lin': return u
    if kind == 'in': return u * u * u
    if kind == 'in2': return u * u
    if kind == 'out': return 1 - (1 - u) ** 3
    if kind == 'out2': return 1 - (1 - u) ** 2
    if kind == 'io': return u * u * (3 - 2 * u)
    if kind == 'back':
        c1 = 0.7; c3 = c1 + 1
        return 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2
    return u

def bake(obj, path, n, frames, vals, interp=1):
    """vals: list of tuples (len n) per frame. interp 0 const, 1 linear"""
    if not obj.animation_data: obj.animation_data_create()
    if not obj.animation_data.action: obj.animation_data.action = bpy.data.actions.new(obj.name + "_v3")
    act = obj.animation_data.action
    for i in range(n):
        fc = act.fcurves.find(path, index=i)
        if fc: act.fcurves.remove(fc)
        fc = act.fcurves.new(path, index=i)
        fc.keyframe_points.add(len(frames))
        fc.keyframe_points.foreach_set("co", [x for f, v in zip(frames, vals) for x in (f, v[i])])
        fc.keyframe_points.foreach_set("interpolation", [interp] * len(frames))
        fc.update()

# ------------------------------------------------------------------ pieces (pivots)
PIV = {}       # name -> dict(e=empty, rest=V, corners=[world corners at rest])
def piece(name, objs, mode='bottom'):
    lo, hi = wbb(objs)
    pv = V(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)) if mode == 'bottom' else (lo + hi) / 2
    e = make_pivot(name, objs, pv)
    PIV[name] = dict(e=e, rest=pv.copy(), objs=objs, lo=lo, hi=hi,
                     corners=[V((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)])
    return name

piece("PV_Found", [found]); piece("PV_Floor", [floor])
for k in range(NROW): piece(f"PV_Row{k}", rows[k])
for o in [walls] + corners: always_hide(o)
piece("PV_Cap", [cap])
for w in WIN: piece(f"PV_Win{w}", WIN[w], 'center')
piece("PV_Door", DOOR, 'center'); piece("PV_FBL", FBL); piece("PV_FBR", FBR)
# chimney + hidden support stack (as shot B)
me = bpy.data.meshes.new("B_ChimneyStack"); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
stack = OB.new("B_ChimneyStack", me); sc.collection.objects.link(stack)
c_lo, c_hi = wbb([OB["Mira_Chimney"]])
STK_LO = V((c_lo.x + 0.03, c_lo.y + 0.03, 1.80)); STK_HI = V((c_hi.x - 0.03, c_hi.y - 0.03, c_lo.z + 0.10))
stack.location = (STK_LO + STK_HI) / 2; stack.scale = STK_HI - STK_LO
me.materials.append(OB["Mira_Chimney"].material_slots[0].material)
bv = stack.modifiers.new("bevel", 'BEVEL'); bv.width = 0.01; bv.segments = 2
upd(); mw = stack.matrix_world.copy(); stack.parent = LIFT; stack.matrix_world = mw; upd()
piece("PV_Chimney", CHIM + [stack])
EAVE = [OB["Mira_EaveBoard_+1"], OB["Mira_EaveBoard_-1"]]
for o in EAVE: o.animation_data_clear()
piece("PV_Eaves", EAVE)
eave_front = min(EAVE, key=lambda o: wbb([o])[0].y)
for side in ("Front", "Back"):
    for i, rr in enumerate(TROWS[side]): piece(f"PV_T{side}{i}", [rr["obj"]], 'center')
for t in TILES: always_hide(t)
RIDGE = OB["Mira_Roof_RidgeCap"]; piece("PV_Ridge", [RIDGE])
# bow
BOW_ROOT = OB["MIRA_Bow"]
BOW_MESH = [o for o in [BOW_ROOT] + list(BOW_ROOT.children_recursive) if o.type == 'MESH'] + [OB["Mira_Bow_Tail+1"], OB["Mira_Bow_Tail-1"]]
upd(); dg = bpy.context.evaluated_depsgraph_get()
pts = []
for o in BOW_MESH:
    oe = o.evaluated_get(dg); pts += [oe.matrix_world @ V(c) for c in oe.bound_box]
bw_lo = V([min(p[i] for p in pts) for i in range(3)]); bw_hi = V([max(p[i] for p in pts) for i in range(3)])
BOW_REST = V(((bw_lo.x + bw_hi.x) / 2, (bw_lo.y + bw_hi.y) / 2, bw_lo.z))
e = make_pivot("PV_Bow", [BOW_ROOT, OB["Mira_Bow_Tail+1"], OB["Mira_Bow_Tail-1"]], BOW_REST)
PIV["PV_Bow"] = dict(e=e, rest=BOW_REST.copy(), objs=BOW_MESH, lo=bw_lo, hi=bw_hi,
                     corners=[V((x, y, z)) for x in (bw_lo.x, bw_hi.x) for y in (bw_lo.y, bw_hi.y) for z in (bw_lo.z, bw_hi.z)])
kn = OB["Mira_Bow_Knot"].evaluated_get(dg); kpts = [kn.matrix_world @ V(c) for c in kn.bound_box]
KNOT_TOP = V((sum(p.x for p in kpts) / 8, sum(p.y for p in kpts) / 8, max(p.z for p in kpts))) - BOW_REST
SIGN = [OB[n] for n in ("Mira_Sign_Board", "Mira_Sign_PostL", "Mira_Sign_PostR", "Mira_Sign_Text")]
for o in SIGN: o.animation_data_clear()
piece("PV_Sign", SIGN)
REP["bow_rest"] = list(BOW_REST); REP["knot_top"] = list(KNOT_TOP)

# ------------------------------------------------------------------ schedule (landing frames)
G = V((-0.9, 0.2, 0.0))                     # bow on the grass in the hook
L_TAP, L_GRIP, L_YANK = 9, 28, 50
L_FOUND, L_FLOOR = 84, 102
L_ROWS = [120, 135, 149, 162, 174, 185, 196, 206]
L_CAP = 218
L_WIN = {"FrontL": 231, "FrontR": 243, "RightB": 255, "LeftA": 267, "LeftB": 279}
L_DOOR = 292; L_FBL, L_FBR = 304, 316
L_CHIM = 329; L_EAVE = 342
nr = len([r for r in TROWS["Front"] if r["h"] <= 0.4 + 1e-6])          # 6 rows up to r=0.4
L_T1 = [354, 365, 375, 385, 395, 405][:nr]
SL0, SL_CATCH, SL_BACK = 414, 428, 446
NT = len(TROWS["Front"])
L_T2 = [460, 473, 485, 496, 507, 518, 529, 540, 551][:NT - nr]
L_RIDGE = 564; L_BOW = 604; L_SIGN = 626
REP["schedule_v3"] = dict(tap=L_TAP, grip=L_GRIP, found=L_FOUND, floor=L_FLOOR, rows=L_ROWS, cap=L_CAP, win=L_WIN, door=L_DOOR,
                          fb=[L_FBL, L_FBR], chimney=L_CHIM, eaves=L_EAVE, tiles1=L_T1, setback=[SL0, SL_CATCH, SL_BACK],
                          tiles2=L_T2, ridge=L_RIDGE, bow=L_BOW, sign=L_SIGN)

# key points
def P(name): return PIV[name]
dl_, dh_ = P("PV_Door")["lo"], P("PV_Door")["hi"]
DOOR_C = (dl_ + dh_) / 2
row6 = TROWS["Front"][nr - 1]; ROW6_C = row6["cen"].copy()
sl_, sh_ = P("PV_Sign")["lo"], P("PV_Sign")["hi"]; SIGN_C = (sl_ + sh_) / 2
BOW_C = BOW_REST + V((0, 0, (bw_hi.z - bw_lo.z) * 0.5))

# ------------------------------------------------------------------ camera
if CAM.animation_data: CAM.animation_data_clear()
if CAM.parent:
    mw = CAM.matrix_world.copy(); CAM.parent = None; CAM.matrix_world = mw
CAM.rotation_mode = 'XYZ'
CAM0 = CAM.matrix_world.copy()
C0 = CAM0.translation.copy(); R0 = CAM0.to_3x3().normalized()
FWD0 = (R0 @ V((0, 0, -1))).normalized()
hl, hh = wbb([found] + [p for r in rows for p in r] + TILES + CHIM)
HC = (hl + hh) / 2
D0 = (HC - C0).dot(FWD0); T0 = C0 + FWD0 * D0
u0 = (C0 - T0).normalized(); AZ0 = math.atan2(u0.y, u0.x); EL0 = math.asin(u0.z)
def look_rot(pos, tgt): return (tgt - pos).to_track_quat('-Z', 'Y').to_matrix()
RCORR = look_rot(C0, T0).inverted() @ R0
REP["cam0"] = dict(C0=list(C0), T0=list(T0), D0=D0, az0=math.degrees(AZ0), el0=math.degrees(EL0), house_bb=[list(hl), list(hh)])
def tv(v): return (v.x, v.y, v.z)
# (frame, yaw deg, pitch deg (more top-down = +), target, k = distance / D0); negative yaw = camera swings to the house's left side
HCB = V((0, HC.y, 0))
CAMK = [
    (0,      0.0,  0.0, T0, 1.0),
    (12,    -5.0,  8.0, G + V((0, 0, 0.55)), 0.50),
    (34,    -8.0, 10.0, G + V((0, 0, 0.75)), 0.56),
    (58,   -11.0, 14.0, V((0, 3.5, 1.4)), 0.74),
    (L_FOUND, -10.0, 19.0, HCB + V((0, 0, 0.5)), 0.66),
    (150,   -6.0, 19.0, HCB + V((0, 0, 1.0)), 0.74),
    (L_ROWS[-1], -3.0, 17.0, HCB + V((0, 0, 1.5)), 0.80),
    (270,   -7.0, 13.0, V((0, (HC.y + DOOR_C.y) / 2, 1.6)), 0.78),
    (L_DOOR, -9.0, 8.0, DOOR_C + V((0, 0, 0.1)), 0.50),
    (313,  -11.0, 14.0, HCB + V((0, -0.6, 1.8)), 0.78),
    (L_EAVE + 6, -15.0, 19.0, HCB + V((0, 0, 2.3)), 0.84),
    (L_T1[-1], -18.0, 20.0, HCB + V((0, 0, 2.6)), 0.80),
    (SL_CATCH, -20.0, 20.0, ROW6_C, 0.55),
    (SL_BACK, -21.0, 20.0, ROW6_C, 0.50),
    (472,  -23.0, 19.0, HCB + V((0, 0, 2.8)), 0.80),
    (L_T2[-1], -29.0, 17.0, HCB + V((0, 0, 3.0)), 0.84),
    (576,  -31.0, 13.0, HCB + V((0, 0, 3.4)), 0.90),
    (L_BOW + 2, -29.0, 15.0, BOW_C, 0.62),
    (L_SIGN - 8, -20.0, 24.0, SIGN_C * 0.65 + BOW_C * 0.35, 0.70),
    (L_SIGN + 4, -17.0, 25.0, SIGN_C * 0.85 + BOW_C * 0.15, 0.58),
    (659,    0.0,  0.0, T0, 1.0),
]
CK = [(f, [y, p, t.x, t.y, t.z, k]) for f, y, p, t, k in CAMK]
TAN = {0: [2.0 * (CK[1][1][c] - CK[0][1][c]) / (CK[1][0] - CK[0][0]) for c in range(6)]}
def cam_param(f):
    if f <= CK[0][0]: return CK[0][1]
    if f >= CK[-1][0]: return CK[-1][1]
    i = max(j for j in range(len(CK) - 1) if CK[j][0] <= f)
    f0, p0 = CK[i]; f1, p1 = CK[i + 1]
    def tan(j):
        if j in TAN: return TAN[j]
        if j == 0 or j == len(CK) - 1: return [0.0] * 6
        fa, pa = CK[j - 1]; fb, pb = CK[j + 1]
        return [(pb[c] - pa[c]) / (fb - fa) for c in range(6)]
    m0, m1 = tan(i), tan(i + 1); h = f1 - f0; u = (f - f0) / h
    h00 = 2 * u ** 3 - 3 * u ** 2 + 1; h10 = u ** 3 - 2 * u ** 2 + u; h01 = -2 * u ** 3 + 3 * u ** 2; h11 = u ** 3 - u ** 2
    return [h00 * p0[c] + h10 * h * m0[c] + h01 * p1[c] + h11 * h * m1[c] for c in range(6)]
def nz(f, s):
    t = f / 30.0
    return (math.sin(2 * math.pi * 0.29 * t + s) + 0.6 * math.sin(2 * math.pi * 0.67 * t + 2.1 * s) + 0.3 * math.sin(2 * math.pi * 1.31 * t + 3.7 * s)) / 1.9
def cam_mw(f):
    yaw, pitch, tx, ty, tz, k = cam_param(f)
    T = V((tx, ty, tz)); az = AZ0 + math.radians(yaw); el = EL0 + math.radians(pitch); d = D0 * k
    pos = T + V((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * d
    R = look_rot(pos, T) @ RCORR
    w = max(0.0, min(1.0, f / 15.0, (659 - f) / 15.0))
    Rn = Euler((math.radians(0.30 * nz(f, 1.3)) * w, math.radians(0.35 * nz(f, 4.1)) * w, math.radians(0.25 * nz(f, 7.7)) * w)).to_matrix()
    R = R @ Rn
    pos = pos + V((nz(f, 2.2), nz(f, 5.5), nz(f, 8.8))) * (0.0025 * d) * w
    return Matrix.Translation(pos) @ R.to_4x4()
CAMM = {f: cam_mw(f) for f in FR}
def ndc_f(f, p):
    CAM.matrix_world = CAMM[f]
    return world_to_camera_view(sc, CAM, V(p))
def offscreen(f, pts, m=0.05):
    CAM.matrix_world = CAMM[f]
    for p in pts:
        c = world_to_camera_view(sc, CAM, p)
        if c.z > 0 and -m < c.x < 1 + m and -m < c.y < 1 + m: return False
    return True
TW_TILT = math.radians(33)
def axis(f):
    M = CAMM[f].to_3x3()
    r = (M @ V((1, 0, 0))).normalized(); fwd = (M @ V((0, 0, -1))).normalized()
    return (r * math.sin(TW_TILT) + Z * math.cos(TW_TILT) - fwd * 0.22).normalized(), fwd
def find_s(f, pts, a):
    s = 0.0
    while s < 80:
        if offscreen(f, [p + a * s for p in pts]): return s + 0.8
        s += 0.2
    return 80.0

# ------------------------------------------------------------------ tweezer waypoints and carried pieces
HOLD, OPEN = 2.0, 9.0
WP = []                 # (frame, tip, angle, easing into this waypoint)
ATT = []                # (pivot, f0, f1, ref_frame, ref_pos)  pos(f) = ref_pos + tip(f) - tip(ref_frame)
EXTRA = {}              # pivot -> {frame: extra offset V}
HIDE_TW = []            # (f0, f1) inclusive hidden ranges
SHOW_FROM = {}          # pivot -> first visible frame
HITS = []
LAND_NDC = []
def wp(f, p, ang, e='lin'): WP.append((f, V(p), ang, e))

# hook: bow lowered to the grass (moving at frame 0), tap, release, re-grip, yanked out of frame
tipG = G + KNOT_TOP
a0, _ = axis(0)
wp(0, tipG + a0 * 1.1, HOLD); wp(L_TAP, tipG, HOLD, 'in2')
ATT.append(("PV_Bow", 0, L_TAP, L_TAP, G))
HITS.append((L_TAP, "bow taps the grass"))
wp(L_TAP + 2, tipG, OPEN, 'lin'); wp(L_TAP + 7, tipG + Z * 0.45, OPEN, 'out')
wp(L_TAP + 13, tipG + Z * 0.55 + V((0.12, 0, 0)), 7.0, 'io'); wp(L_GRIP - 3, tipG + Z * 0.18, 7.0, 'io'); wp(L_GRIP, tipG, HOLD, 'in2')
HITS.append((L_GRIP, "tweezers grip the bow"))
wp(L_GRIP + 4, tipG - Z * 0.05, HOLD, 'io')
aY, _ = axis(L_YANK)
bow_pts = [c - BOW_REST + G for c in P("PV_Bow")["corners"]]
sY = find_s(L_YANK, bow_pts + [tipG], aY)
wp(L_YANK, tipG + aY * sY, HOLD, 'in')
ATT.append(("PV_Bow", L_GRIP, L_YANK, L_GRIP, G))
HITS.append((L_GRIP + 5, "bow yanked up (whoosh)"))
SHOW_FROM["PV_Bow"] = -100
prev = dict(R=L_GRIP + 4, fX=L_YANK, fixed=True)    # exit already placed

def grip_top(name, x=None, face='front', dz=-0.02):
    lo, hi = P(name)["lo"], P(name)["hi"]
    cx = (lo.x + hi.x) / 2 if x is None else x
    if face == 'front': return V((cx, lo.y + 0.06, hi.z + dz))
    if face == '+x': return V((hi.x, (lo.y + hi.y) / 2, hi.z + dz))
    if face == '-x': return V((lo.x, (lo.y + hi.y) / 2, hi.z + dz))
    return V((cx, (lo.y + hi.y) / 2, hi.z + dz))

JOBS = []
def job(L, pivots, grip, label, app='down', hov=0.6, squash=None, **kw):
    d = dict(L=L, pivots=pivots, grip=V(grip), label=label, app=app, hov=hov, squash=squash); d.update(kw); JOBS.append(d)
xs = [-2.2, 2.2, -0.8, 1.0, -2.4, 2.4, -0.3, 1.5]
job(L_FOUND, ["PV_Found"], grip_top("PV_Found", -1.3), "foundation lands", hov=0.9, squash='z')
job(L_FLOOR, ["PV_Floor"], grip_top("PV_Floor", 1.1), "wood floor clicks in", hov=0.7, squash='z')
for k in range(NROW):
    job(L_ROWS[k], [f"PV_Row{k}"], grip_top(f"PV_Row{k}", xs[k]), f"wall row {k+1}/{NROW} lands", hov=0.55, squash='z')
job(L_CAP, ["PV_Cap"], grip_top("PV_Cap", 0.6), "white wall cap clicks on", hov=0.5, squash='z')
WIN_FACE = {"FrontL": ('front', (0, -1, 0)), "FrontR": ('front', (0, -1, 0)), "RightB": ('+x', (1, 0, 0)),
            "LeftA": ('-x', (-1, 0, 0)), "LeftB": ('-x', (-1, 0, 0))}
for w in ("FrontL", "FrontR", "RightB", "LeftA", "LeftB"):
    face, n = WIN_FACE[w]
    lo = P(f"PV_Win{w}")["lo"]
    g = grip_top(f"PV_Win{w}", face=face)
    if face == 'front': g.y = lo.y
    job(L_WIN[w], [f"PV_Win{w}"], g, f"window {w} pressed in", app=n, hov=0.25, squash='pop')
g = grip_top("PV_Door"); g.y = P("PV_Door")["lo"].y
job(L_DOOR, ["PV_Door"], g, "door pressed in", app=(0, -1, 0), hov=0.25, squash='pop')
for nm, L in (("PV_FBL", L_FBL), ("PV_FBR", L_FBR)):
    g = grip_top(nm); g.y = P(nm)["lo"].y + 0.03
    job(L, [nm], g, f"{'left' if nm.endswith('L') else 'right'} flower box clicks on", app=(0, -1, 0), hov=0.2, squash='pop')
pipe_top = wbb([OB["Mira_Chimney_CurlPipe"]])[1]
cl_, ch_ = P("PV_Chimney")["lo"], P("PV_Chimney")["hi"]
job(L_CHIM, ["PV_Chimney"], V(((cl_.x + ch_.x) / 2, (cl_.y + ch_.y) / 2, ch_.z - 0.02)), "chimney lands", hov=0.9, squash='z')
el_, eh_ = wbb([eave_front])
job(L_EAVE, ["PV_Eaves"], V((-1.0, (el_.y + eh_.y) / 2, eh_.z)), "eave boards land (roof r=0)", hov=0.45)
tip_xs = [1.6, -1.4, 0.4, -2.2, 2.2, -0.6, 1.2, -1.9, 0.0, 2.0, -1.0, 0.8, -0.3, 1.5, -1.2]
def tile_job(i, L):
    fr_i = TROWS["Front"][i]
    job(L, [f"PV_TFront{i}", f"PV_TBack{i}"], V((tip_xs[i], fr_i["cen"].y, fr_i["cen"].z + 0.06)),
        f"roof tile row {i+1} lands", hov=0.35, tile=i)
for i in range(nr): tile_job(i, L_T1[i])
# setback catch (no carried piece): the slipping top row is caught at SL_CATCH and held until SL_BACK
SLIDE = SLOPE_DOWN * 0.62 + NORMAL_OUT * 0.045
def slip(f):
    if f <= SL0: return V((0, 0, 0))
    if f <= SL0 + 3: return NORMAL_OUT * (0.045 * ease('io', (f - SL0) / 3))
    if f <= SL_CATCH: return NORMAL_OUT * 0.045 + SLOPE_DOWN * (0.55 * ease('in2', (f - SL0 - 3) / (SL_CATCH - SL0 - 3)))
    if f <= SL_CATCH + 3: return NORMAL_OUT * 0.045 + SLOPE_DOWN * (0.55 + 0.07 * ease('out', (f - SL_CATCH) / 3))
    if f <= SL_BACK - 6: return SLIDE + Z * (0.012 * math.sin((f - SL_CATCH - 3) / 3.0))
    if f <= SL_BACK - 4: return SLIDE + SLOPE_DOWN * (0.05 * ease('out', (f - SL_BACK + 6) / 2))
    if f <= SL_BACK: return (SLIDE + SLOPE_DOWN * 0.05) * (1 - ease('in2', (f - SL_BACK + 4) / 4))
    return V((0, 0, 0))
GRIP6 = V((0.2, ROW6_C.y, ROW6_C.z + 0.06))
job(SL_CATCH, [], GRIP6 + slip(SL_CATCH), "tweezers catch the slipping row", hov=0.5, nf=7, hold_until=SL_BACK, follow=True)
for f in range(SL0, SL_BACK + 1): EXTRA.setdefault(f"PV_TFront{nr-1}", {})[f] = slip(f)
HITS.append((SL0, "setback: top tile row starts slipping"))
HITS.append((SL_BACK, "row clicks back into place"))
for n_, i in enumerate(range(nr, NT)): tile_job(i, L_T2[n_])
rl_, rh_ = P("PV_Ridge")["lo"], P("PV_Ridge")["hi"]
job(L_RIDGE, ["PV_Ridge"], V((0.9, (rl_.y + rh_.y) / 2, rh_.z - 0.01)), "ridge cap clicks on", hov=0.5, squash='z')
job(L_BOW, ["PV_Bow"], BOW_REST + KNOT_TOP, "bow lands on the roof", hov=0.7, squash='z', nf=24, n_low=6, in_ease='io')
job(L_SIGN, ["PV_Sign"], V((SIGN_C.x, SIGN_C.y, sh_.z - 0.02)), "Mirabella sign lands", hov=0.6, squash='z')

def exit_for(Q, fX):
    a, _ = axis(fX); return Q + a * find_s(fX, [Q], a)
for j, J in enumerate(JOBS):
    L, grip = J["L"], J["grip"]
    app = J["app"]
    n_low = J.get("n_low", 3 if app == 'down' else 4)
    if app == 'down':
        Pp = None; H = grip + Z * J["hov"]
    else:
        n = V(app); Pp = grip + n * 0.45; H = Pp + Z * J["hov"]
    fH = L - n_low
    # previous job's exit
    if not prev.get("fixed"):
        gap = L - prev["R"]
        out_pref = max(3, min(8, round(gap * 0.3)))
        fX = max(prev["R"] + 5, min(prev["R"] + 3 + out_pref, fH - 3))
        prev["fX"] = fX
    fX = prev["fX"]
    nf = J.get("nf") or max(3, min(14, fH - fX))
    fE = fH - nf
    merge = fE - fX < 2
    if merge: fE = fX; nf = fH - fE
    a, _ = axis(fE)
    pts = [H]
    for pvn in J["pivots"]: pts += [c + (H - grip) for c in P(pvn)["corners"]]
    E = H + a * find_s(fE, pts, a)
    if not prev.get("fixed"):
        if merge:
            wp(fX, E, HOLD, 'in')
        else:
            X = exit_for(prev["Q"], fX); wp(fX, X, OPEN, 'in')
            wp(fX + 1, X, OPEN, 'lin'); wp(fE - 1, E, HOLD, 'lin'); wp(fE, E, HOLD, 'lin')
            HIDE_TW.append((fX + 1, fE - 1))
    else:
        if merge: WP[-1] = (WP[-1][0], E, HOLD, WP[-1][3])
        else:
            X = WP[-1][1]
            wp(fX + 1, X, OPEN, 'lin'); wp(fE - 1, E, HOLD, 'lin'); wp(fE, E, HOLD, 'lin')
            HIDE_TW.append((fX + 1, fE - 1))
    # entry
    wp(fH, H, HOLD, J.get("in_ease", 'back'))
    if Pp is not None:
        wp(L - 2, Pp, HOLD, 'io'); wp(L, grip, HOLD, 'in2')
    else:
        wp(L, grip, HOLD, 'in2')
    for pvn in J["pivots"]:
        ATT.append((pvn, fE, L, L, P(pvn)["rest"]))
        SHOW_FROM[pvn] = fE if pvn != "PV_Bow" else SHOW_FROM.get(pvn)
        if pvn == "PV_Bow": J["bow_fE"] = fE
    if J.get("pivots"): HITS.append((L, J["label"]))
    else: HITS.append((L, J["label"]))
    if J.get("tile") is not None:
        h = max(TROWS["Front"][J["tile"]]["h"], TROWS["Back"][J["tile"]]["h"])
        J["r"] = 1.0 if J["tile"] == NT - 1 else min(h, 0.4) if J["tile"] == nr - 1 else h
    J["fE"], J["fH"] = fE, fH
    R = L
    if J.get("follow"):
        for f in range(L + 1, J["hold_until"] + 1): wp(f, GRIP6 + slip(f), HOLD, 'lin')
        R = J["hold_until"]
    # release and lift
    lift = Z * 0.3 + (V(app) * 0.2 if app != 'down' else V((0, 0, 0)))
    wp(R + 1, grip + (slip(R) if J.get("follow") else V((0, 0, 0))), OPEN, 'lin')
    Q = grip + lift
    wp(R + 3, Q, OPEN, 'out')
    LAND_NDC.append((L, J["label"], [round(x, 3) for x in ndc_f(L, grip)]))
    prev = dict(L=L, R=R, Q=Q)
# final exit
fX = prev["R"] + 3 + 7
X = exit_for(prev["Q"], fX); wp(fX, X, OPEN, 'in'); HIDE_TW.append((fX + 1, 700))
WP.sort(key=lambda t: t[0])
# dedupe same frame (keep last)
W2 = []
for t in WP:
    if W2 and t[0] == W2[-1][0]: W2[-1] = t
    else: W2.append(t)
WP = W2
def tw_at(f):
    if f <= WP[0][0]: return WP[0][1], WP[0][2]
    if f >= WP[-1][0]: return WP[-1][1], WP[-1][2]
    for i in range(len(WP) - 1):
        if WP[i][0] <= f <= WP[i + 1][0]:
            f0, p0, a0_, _ = WP[i]; f1, p1, a1_, e1 = WP[i + 1]
            u = (f - f0) / (f1 - f0); w = ease(e1, u)
            return p0.lerp(p1, w), a0_ + (a1_ - a0_) * ease('io', u)
TIP = {f: tw_at(f) for f in FR}

# ------------------------------------------------------------------ bake pieces
def pos_of(pvn, f):
    for (pn, f0, f1, fr, rp) in ATT:
        if pn == pvn and f0 <= f <= f1: return rp + TIP[f][0] - TIP[fr][0], True
    return None, False
for pvn, d in PIV.items():
    vals = []; last = d["rest"].copy()
    atts = sorted([a for a in ATT if a[0] == pvn], key=lambda a: a[1])
    seq = {}
    for f in FR:
        p, ok = pos_of(pvn, f)
        if ok: last = p
        else:
            # one frame before the next attachment: already at its start (no motion-blur streak while hidden)
            nxt = [a for a in atts if a[1] == f + 1]
            if nxt: last = nxt[0][4] + TIP[f + 1][0] - TIP[nxt[0][3]][0]
            elif not atts: last = d["rest"]
        ex = EXTRA.get(pvn, {}).get(f, V((0, 0, 0)))
        seq[f] = last + ex
    bake(d["e"], "location", 3, FR, [tuple(seq[f]) for f in FR])
# landing squash / bounce
for J in JOBS:
    L = J["L"]
    for pvn in J["pivots"]:
        e = PIV[pvn]["e"]
        if J["squash"] == 'z':
            pts_ = [(L - 1, 1.0), (L, 0.90), (L + 2, 1.05), (L + 4, 0.985), (L + 6, 1.0)]
            for f_, s_ in pts_:
                e.scale = (1 / math.sqrt(s_), 1 / math.sqrt(s_), s_); e.keyframe_insert("scale", frame=f_)
        elif J["squash"] == 'pop':
            for f_, s_ in [(L - 1, 1.0), (L, 0.94), (L + 2, 1.06), (L + 4, 1.0)]:
                e.scale = (s_, s_, s_); e.keyframe_insert("scale", frame=f_)
        else:     # tile rows etc: tiny bounce on z
            fc = e.animation_data.action.fcurves.find("location", index=2)
            for f_, dz in ((L + 2, 0.022), (L + 4, 0.0)):
                k = [kp for kp in fc.keyframe_points if abs(kp.co[0] - f_) < 1e-3]
                if k: k[0].co[1] += dz
            fc.update()
# hook bow squash at the tap and the anticipation before the yank
eb = PIV["PV_Bow"]["e"]
for f_, s_ in [(L_TAP - 1, 1.0), (L_TAP, 0.9), (L_TAP + 3, 1.04), (L_TAP + 6, 1.0), (L_GRIP, 1.0), (L_GRIP + 4, 0.95), (L_GRIP + 7, 1.03), (L_GRIP + 10, 1.0)]:
    eb.scale = (1 / math.sqrt(s_), 1 / math.sqrt(s_), s_); eb.keyframe_insert("scale", frame=f_)
for pvn in PIV:
    ad = PIV[pvn]["e"].animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            if fc.data_path == "scale":
                for k in fc.keyframe_points: k.interpolation = 'BEZIER'; k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'

# ------------------------------------------------------------------ visibility
for pvn, d in PIV.items():
    if pvn == "PV_Bow": continue
    for o in d["objs"]: key_hide(o, SHOW_FROM.get(pvn, 100000))
bow_job = [J for J in JOBS if "PV_Bow" in J["pivots"]][0]
for o in BOW_MESH:
    o.hide_viewport = False
    o.hide_render = False; o.keyframe_insert("hide_render", frame=-100)
    o.hide_render = True; o.keyframe_insert("hide_render", frame=L_YANK + 1)
    o.hide_render = False; o.keyframe_insert("hide_render", frame=bow_job["fE"])
for o in SIGN: o.hide_viewport = False
PIECE_OBJS = {o.name for d in PIV.values() for o in d['objs']}
interior = [o for o in interior if o.name not in PIECE_OBJS]
for o in interior: key_hide(o, L_CAP)
# roof slabs / gables / fascia: boolean cut by r, shown from the eave landing
RCUT = cutter("B_RoofCut", (-6, 0, zcut(0) - 12), (6, 13, zcut(0)))
for o in ROOF_CUT_OBJS:
    m = o.modifiers.new("r_cut", 'BOOLEAN'); m.operation = 'INTERSECT'; m.object = RCUT; m.solver = 'EXACT'
    key_hide(o, L_EAVE)
RKEYS = []
def set_r(f, r):
    RKEYS.append((f, r))
    RCUT.location.z = (zcut(r) - 6.0) if r < 1.0 else 20.0; RCUT.keyframe_insert("location", index=2, frame=f)
set_r(-100, 0.0)
for J in JOBS:
    if "r" in J: set_r(J["L"], J["r"])
for fc in RCUT.animation_data.action.fcurves:
    for k in fc.keyframe_points: k.interpolation = 'CONSTANT'

# ------------------------------------------------------------------ tweezers: long pink arms, entering diagonally from the top right
def hex_lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
TM = bpy.data.materials.new("Tweezers_Pink"); TM.use_nodes = True
pb = next(n for n in TM.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
pb.inputs["Base Color"].default_value = hex_lin("FF8FB3") + [1.0]
pb.inputs["Metallic"].default_value = 0.3; pb.inputs["Roughness"].default_value = 0.25
ARM_LEN, W0, W1, TH = 3.0, 0.15, 0.042, 0.065
def arm(name, side):
    vs = []
    for z, w in ((0.0, W0), (-ARM_LEN, W1)):
        for x in (0.0, side * w):
            for y in (-TH / 2, TH / 2): vs.append((x, y, z))
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new(name); me.from_pydata(vs, [], fs); me.update()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    me.materials.append(TM)
    o = OB.new(name, me); sc.collection.objects.link(o)
    b = o.modifiers.new("bevel", 'BEVEL'); b.width = 0.007; b.segments = 2; b.limit_method = 'ANGLE'
    return o
TWR = OB.new("TWEEZERS", None); sc.collection.objects.link(TWR)
A1 = arm("Tweezers_ArmR", +1); A2 = arm("Tweezers_ArmL", -1)
me = bpy.data.meshes.new("Tweezers_Joint"); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free(); me.materials.append(TM)
J_ = OB.new("Tweezers_Joint", me); sc.collection.objects.link(J_); J_.scale = (0.24, 0.05, 0.07); J_.location = (0, 0, -0.035)
bj = J_.modifiers.new("bevel", 'BEVEL'); bj.width = 0.01; bj.segments = 2
for o in (A1, A2, J_): o.parent = TWR
TWR.rotation_mode = 'XYZ'
locs, rots, angR, angL = [], [], [], []
prev_e = None
for f in FR:
    tip, ang = TIP[f]
    a, fwd = axis(f)
    Xl = fwd.cross(a).normalized(); Yl = a.cross(Xl).normalized()
    Rm = Matrix((Xl, Yl, a)).transposed()
    eu = Rm.to_euler('XYZ', prev_e) if prev_e else Rm.to_euler('XYZ'); prev_e = eu
    locs.append(tuple(tip + a * ARM_LEN)); rots.append(tuple(eu))
    angR.append((0.0, -math.radians(ang / 2), 0.0)); angL.append((0.0, math.radians(ang / 2), 0.0))
bake(TWR, "location", 3, FR, locs); bake(TWR, "rotation_euler", 3, FR, rots)
bake(A1, "rotation_euler", 3, FR, angR); bake(A2, "rotation_euler", 3, FR, angL)
hid = set()
for a_, b_ in HIDE_TW: hid.update(range(a_, b_ + 1))
for o in (A1, A2, J_):
    bake(o, "hide_render", 1, FR, [(1.0 if f in hid else 0.0,) for f in FR], interp=0)
# camera
cl, cr = [], []; prev_e = None
for f in FR:
    M = CAMM[f]; eu = M.to_3x3().to_euler('XYZ', prev_e) if prev_e else M.to_3x3().to_euler('XYZ'); prev_e = eu
    cl.append(tuple(M.translation)); cr.append(tuple(eu))
CAM.matrix_world = CAMM[0]
bake(CAM, "location", 3, FR, cl); bake(CAM, "rotation_euler", 3, FR, cr)
sc.camera = CAM; CAM.data.dof.use_dof = False

# ------------------------------------------------------------------ checks for the report
chk = []
for f in range(0, 660):
    vis = f not in hid
    c = ndc_f(f, TIP[f][0])
    chk.append((f, vis, round(c.x, 3), round(c.y, 3), round(TIP[f][1], 1)))
REP["tweezer_tip_ndc"] = chk
REP["landing_ndc"] = LAND_NDC
REP["low_landings"] = [x for x in LAND_NDC if x[2][1] < 0.2 or x[2][0] < 0.03 or x[2][0] > 0.97]
REP["jobs"] = [(J["label"], J["fE"], J["fH"], J["L"]) for J in JOBS]
REP["hidden_tw"] = HIDE_TW
REP["r_keys"] = RKEYS
# pieces first visible frame: must be off screen
offc = []
for J in JOBS:
    for pvn in J["pivots"]:
        f = J["fE"]; pts_ = [c + (TIP[f][0] - TIP[J["L"]][0]) for c in P(pvn)["corners"]]
        offc.append((pvn, f, offscreen(f, pts_, 0.0)))
REP["pieces_enter_offscreen"] = offc
REP["cam_params"] = {f: [round(x, 3) for x in cam_param(f)] for f in range(0, 660, 15)}
CAM.matrix_world = CAMM[0]

# ------------------------------------------------------------------ render settings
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
sc.frame_start, sc.frame_end = 0, 659

HITS.sort()
with open(os.path.join(OUT, "hits_v3.csv"), "w") as fh:
    fh.write("frame,event\n")
    for f, t in HITS: fh.write(f"{f},{t}\n")
json.dump(REP, open(os.path.join(OUT, "anim_v3_report.json"), "w"), indent=0, default=str)
print("SETUP_DONE", json.dumps(REP["schedule_v3"]), "LOW", REP["low_landings"], "OFF", [x for x in offc if not x[2]])

if DO_RENDER:
    import time
    for f in range(F0, F1 + 1, STEP):
        sc.frame_set(f)
        sc.render.filepath = os.path.join(OUT, "frame_%04d.png" % f)
        t = time.time(); bpy.ops.render.render(write_still=True)
        print("FRAME_DONE", f, round(time.time() - t, 1), flush=True)
