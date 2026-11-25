"""Костя-скелет — 3D-маскот, собранный кодом в Blender (bpy).

Модель целиком процедурная: никаких внешних ассетов, поэтому её можно
пересобрать, поменять пропорции или цвета прямо в коде.

    import kostya_model as km
    km.reset_scene()
    rig = km.build()          # словарь управляющих объектов (кости-«пустышки»)

Управление (все — Empty-объекты, вращение Euler XYZ, радианы):
    root      — весь персонаж (подпрыгивание, поворот)
    hips      — таз и всё, что выше (покачивание корпуса)
    chest     — грудная клетка (наклон)
    neck/head — шея и голова (кивок X, наклон Y, поворот Z)
    jaw       — нижняя челюсть (открытие: +X)
    shoulder_A/B, elbow_A/B — руки. A — справа на экране (+X), B — слева.
    eye_A/B   — зрачки (scale.z → моргание, location → взгляд)
"""
import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# ------------------------------------------------------------------ helpers
COLL = None


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def reset_scene():
    global COLL
    bpy.ops.wm.read_factory_settings(use_empty=True)
    COLL = bpy.context.scene.collection


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.06
    COLL.objects.link(e)
    e.parent = parent
    e.location = loc
    e.rotation_mode = "XYZ"
    return e


def obj_from_bm(name, bm, mats, parent=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    COLL.objects.link(ob)
    ob.parent = parent
    return ob


def _tag(bm, before, mat):
    for f in bm.faces:
        if f not in before:
            f.material_index = mat


def add_sphere(bm, center, radii, mat=0, seg=28, rings=14, rot=(0, 0, 0)):
    before = set(bm.faces)
    M = (Matrix.Translation(Vector(center)) @ Euler(rot).to_matrix().to_4x4()
         @ Matrix.Diagonal((*radii, 1.0)))
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0, matrix=M)
    _tag(bm, before, mat)


def add_cyl(bm, p0, p1, r, mat=0, seg=20):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    before = set(bm.faces)
    q = d.normalized().to_track_quat("Z", "X" if abs(d.normalized().x) < 0.9 else "Y")
    M = Matrix.Translation((p0 + p1) / 2) @ q.to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                          radius1=r, radius2=r, depth=d.length, matrix=M)
    _tag(bm, before, mat)


def add_capsule(bm, p0, p1, r, mat=0):
    add_cyl(bm, p0, p1, r, mat, 16)
    add_sphere(bm, p0, (r, r, r), mat, 16, 8)
    add_sphere(bm, p1, (r, r, r), mat, 16, 8)


def add_bone(bm, p0, p1, r, knob, mat=0, side=Vector((1, 0, 0))):
    """Мультяшная кость: цилиндр + по две «шишки» на концах."""
    p0, p1 = Vector(p0), Vector(p1)
    add_cyl(bm, p0, p1, r, mat)
    d = (p1 - p0).normalized()
    s = side - d * side.dot(d)
    s.normalize()
    for p in (p0, p1):
        for sgn in (-1, 1):
            add_sphere(bm, p + s * sgn * knob * 0.6, (knob,) * 3, mat, 18, 10)


def add_torus(bm, center, rx, ry, r, mat=0, seg=56, mseg=12, rot=(0, 0, 0),
              arc=None, caps=True):
    """Эллиптический тор (или его дуга arc=(u0,u1)) в плоскости XY."""
    M = Matrix.Translation(Vector(center)) @ Euler(rot).to_matrix().to_4x4()
    closed = arc is None
    u0, u1 = (0.0, 2 * math.pi) if closed else arc
    n_u = seg if closed else seg + 1
    rings = []
    for i in range(n_u):
        u = u0 + (u1 - u0) * i / seg
        c = Vector((rx * math.cos(u), ry * math.sin(u), 0))
        t = Vector((-rx * math.sin(u), ry * math.cos(u), 0)).normalized()
        n = Vector((t.y, -t.x, 0))
        if n.dot(c) < 0:
            n = -n
        ring = []
        for j in range(mseg):
            v = 2 * math.pi * j / mseg
            p = c + r * (math.cos(v) * n + math.sin(v) * Vector((0, 0, 1)))
            ring.append(bm.verts.new(M @ p))
        rings.append(ring)
    for i in range(n_u if closed else n_u - 1):
        a, b = rings[i], rings[(i + 1) % n_u]
        for j in range(mseg):
            f = bm.faces.new((a[j], b[j], b[(j + 1) % mseg], a[(j + 1) % mseg]))
            f.material_index = mat
    if not closed and caps:
        for u in (u0, u1):
            c = Vector((rx * math.cos(u), ry * math.sin(u), 0))
            add_sphere(bm, M @ c, (r, r, r), mat, 14, 8)


# ------------------------------------------------------------------ materials
def principled(name, color, rough=0.45, metal=0.0, coat=0.0, emission=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.12
    if emission:
        b.inputs["Emission Color"].default_value = emission
        b.inputs["Emission Strength"].default_value = strength
    return m


def masked_bone(name, bone_color):
    """Кость с атрибутом 'mask': 0 — кость, 1 — тёмная глазница/нос."""
    m = principled(name, bone_color, 0.42, coat=0.25)
    nt = m.node_tree
    out = nt.nodes.get("Material Output")
    bone = nt.nodes.get("Principled BSDF")
    void = nt.nodes.new("ShaderNodeBsdfPrincipled")
    void.inputs["Base Color"].default_value = (0.003, 0.002, 0.004, 1)
    void.inputs["Roughness"].default_value = 1.0
    void.inputs["Specular IOR Level"].default_value = 0.0
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "mask"
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(attr.outputs["Fac"], mix.inputs[0])
    nt.links.new(bone.outputs["BSDF"], mix.inputs[1])
    nt.links.new(void.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return m


# ------------------------------------------------------------------ skull
SKULL_C = Vector((0, 0, 0.38))   # центр черепа относительно шарнира головы
SKULL_R = 0.42
EYE_DIRS = [Vector((s * 0.40, -0.92, 0.03)).normalized() for s in (1, -1)]  # A(+X), B(-X)
NOSE_DIR = Vector((0, -0.93, -0.37)).normalized()
EYE_AU, EYE_AV, EYE_DEPTH = 0.33, 0.37, 0.24


def _basis(d):
    h = Vector((0, 0, 1)).cross(d).normalized()
    v = d.cross(h).normalized()
    return h, v


def skull_shape(n):
    """unit-sphere point -> (point relative to SKULL_C, mask)."""
    x, y, z = n
    s_low = smoothstep(0.1, -0.85, z)
    x *= 1 - 0.27 * s_low
    y *= 1 - 0.10 * s_low
    if z < -0.70:
        z = -0.70 + (z + 0.70) * 0.35
    if y < 0:
        y *= 1 - 0.07 * smoothstep(0.0, -1.0, y)
    # скулы: лёгкое расширение на уровне глаз
    x *= 1 + 0.05 * math.exp(-((n.z + 0.15) / 0.25) ** 2) * smoothstep(0.2, -0.6, n.y)
    p = Vector((x, y, z))
    depth, mask = 0.0, 0.0
    for d in EYE_DIRS:
        h, v = _basis(d)
        if n.dot(d) <= 0:
            continue
        e = math.hypot(n.dot(h) / EYE_AU, n.dot(v) / EYE_AV)
        depth = max(depth, EYE_DEPTH * smoothstep(1.0, 0.55, e))
    # нос — треугольник вершиной вверх
    h, v = _basis(NOSE_DIR)
    if n.dot(NOSE_DIR) > 0:
        bn, an = 0.085, 0.085
        du, dv = n.dot(h), n.dot(v)
        tv = (dv + bn) / (2 * bn)
        hw = an * max(0.05, 1.05 - tv)
        e = max(abs(du) / hw, abs(dv) / bn)
        depth = max(depth, 0.13 * smoothstep(1.0, 0.7, e))
        mask = max(mask, smoothstep(0.95, 0.78, e))
    return p * (1 - depth), mask


def build_skull(parent, mat_skull, mat_teeth):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=220, v_segments=140, radius=1.0)
    # маска пишется прямо в слой BMesh: порядок вершин при to_mesh() не важен
    layer = bm.verts.layers.float.new("mask")
    for vert in bm.verts:
        n = vert.co.normalized()
        p, m = skull_shape(n)
        vert.co = SKULL_C + p * SKULL_R
        vert[layer] = m
    for f in bm.faces:
        f.material_index = 0
    # верхние зубы
    for phi in (-50, -30, -10, 10, 30, 50):
        a = math.radians(phi)
        c = Vector((0.15 * math.sin(a), -0.07 - 0.15 * math.cos(a), 0.072))
        add_tooth(bm, c, a, 1)
    return obj_from_bm("Kostya_skull", bm, [mat_skull, mat_teeth], parent)


def add_tooth(bm, c, a, mat):
    before = set(bm.faces)
    M = (Matrix.Translation(c) @ Euler((0, 0, a)).to_matrix().to_4x4()
         @ Matrix.Diagonal((0.044, 0.034, 0.068, 1)))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    try:
        bmesh.ops.bevel(bm, geom=verts + edges, offset=0.009, offset_type="OFFSET",
                        segments=3, profile=0.5, affect="EDGES")
    except Exception:
        pass
    _tag(bm, before, mat)


# ------------------------------------------------------------------ build
def build(glasses=True, stethoscope=True, bone_color=(0.87, 0.80, 0.62, 1)):
    M_SKULL = masked_bone("Kostya_skull_mat", bone_color)
    M_BONE = principled("Kostya_bone", bone_color, 0.42, coat=0.25)
    M_TEETH = principled("Kostya_teeth", (0.93, 0.91, 0.84, 1), 0.3, coat=0.4)
    M_VOID = principled("Kostya_void", (0.003, 0.002, 0.004, 1), 1.0)
    M_VOID.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.0
    M_PUPIL = principled("Kostya_pupil", (0.6, 0.95, 1.0, 1), 0.3,
                         emission=(0.55, 0.95, 1.0, 1), strength=4.5)
    M_GLASS = principled("Kostya_glasses", (0.015, 0.015, 0.018, 1), 0.18, coat=1.0)
    M_TUBE = principled("Kostya_tube", (0.75, 0.03, 0.05, 1), 0.35, coat=0.5)
    M_METAL = principled("Kostya_metal", (0.92, 0.92, 0.95, 1), 0.18, metal=1.0)

    rig = {}
    root = rig["root"] = empty("root")
    hips = rig["hips"] = empty("hips", (0, 0, 0.62), root)
    chest = rig["chest"] = empty("chest", (0, 0, 0.33), hips)
    neck = rig["neck"] = empty("neck", (0, 0.02, 0.26), chest)
    head = rig["head"] = empty("head", (0, 0, 0.08), neck)
    jaw = rig["jaw"] = empty("jaw", (0, -0.02, 0.05), head)

    # --- череп, челюсть, рот
    build_skull(head, M_SKULL, M_TEETH)
    bm = bmesh.new()
    add_sphere(bm, (0, -0.11, 0.045), (0.118, 0.075, 0.042), 0, 24, 12)
    obj_from_bm("Kostya_mouth", bm, [M_VOID], head)

    bm = bmesh.new()
    add_sphere(bm, (0, -0.112, -0.108), (0.162, 0.112, 0.07), 0, 40, 20)
    for phi in (-48, -29, -10, 10, 29, 48):
        a = math.radians(phi)
        c = Vector((0.135 * math.sin(a), -0.062 - 0.135 * math.cos(a), -0.047))
        add_tooth(bm, c, a, 1)
    obj_from_bm("Kostya_jaw", bm, [M_BONE, M_TEETH], jaw)

    # --- зрачки (каждый на своей «пустышке» для моргания)
    bm = bmesh.new()
    for d in EYE_DIRS:
        q = d.to_track_quat("Z", "Y").to_euler()
        add_sphere(bm, SKULL_C + d * SKULL_R * 0.80, (0.122, 0.138, 0.06), 0, 40, 20, rot=q)
    obj_from_bm("Kostya_sockets", bm, [M_VOID], head)
    for key, d in zip(("eye_A", "eye_B"), EYE_DIRS):
        e = rig[key] = empty(key, SKULL_C + d * SKULL_R * 0.92, head)
        bm = bmesh.new()
        add_sphere(bm, (0, 0, 0), (0.031, 0.022, 0.037), 0, 20, 12)
        obj_from_bm("Kostya_" + key + "_pupil", bm, [M_PUPIL], e)

    # --- очки
    if glasses:
        bm = bmesh.new()
        rim_pts = []
        for d in EYE_DIRS:
            c = SKULL_C + d * SKULL_R * 1.06
            q = d.to_track_quat("Z", "Y")
            add_torus_q(bm, c, q, 0.145, 0.013, 0)
            rim_pts.append((c, d))
        (ca, da), (cb, db) = rim_pts
        add_capsule(bm, ca + Vector((-0.137, 0.005, 0.04)), cb + Vector((0.137, 0.005, 0.04)), 0.011)
        for c, d in rim_pts:
            side = 1 if c.x > 0 else -1
            p0 = c + Vector((side * 0.143, 0.0, 0.02))
            add_capsule(bm, p0, p0 + Vector((side * 0.04, 0.3, 0.01)), 0.011)
        obj_from_bm("Kostya_glasses", bm, [M_GLASS], head)

    # --- шея
    bm = bmesh.new()
    for z in (0.0, 0.045, 0.09):
        add_sphere(bm, (0, 0, z - 0.03), (0.045, 0.04, 0.02), 0, 20, 10)
    obj_from_bm("Kostya_neck", bm, [M_BONE], neck)

    # --- грудная клетка
    bm = bmesh.new()
    levels = [(0.12, 0.205, 0.150), (0.045, 0.222, 0.160), (-0.03, 0.214, 0.156), (-0.10, 0.19, 0.142)]
    for z, rx, ry in levels:
        for arc in ((math.pi / 2 - 0.05, -math.pi / 2 + 0.38),
                    (math.pi / 2 + 0.05, 3 * math.pi / 2 - 0.38)):
            add_torus(bm, (0, 0, z), rx, ry, 0.021, 0, 40, 10,
                      rot=(math.radians(14), 0, 0), arc=arc)
    add_capsule(bm, (0, -0.158, 0.13), (0, -0.152, -0.07), 0.026)
    # ключицы
    for s in (1, -1):
        add_bone(bm, (s * 0.04, -0.05, 0.19), (s * 0.24, -0.01, 0.17), 0.017, 0.024)
    obj_from_bm("Kostya_ribs", bm, [M_BONE], chest)

    # --- позвоночник + таз
    bm = bmesh.new()
    for i in range(13):
        z = 0.03 + i * 0.042
        add_sphere(bm, (0, 0.065, z), (0.045, 0.036, 0.018), 0, 20, 10)
    add_torus(bm, (0, 0.0, -0.01), 0.15, 0.10, 0.03, 0, 48, 12, rot=(math.radians(22), 0, 0))
    for s in (1, -1):
        add_sphere(bm, (s * 0.135, 0.015, 0.05), (0.08, 0.026, 0.085), 0, 24, 12,
                   rot=(0, s * -0.35, s * 0.4))
    add_sphere(bm, (0, 0.08, 0.0), (0.05, 0.03, 0.06), 0, 18, 10)
    obj_from_bm("Kostya_spine_pelvis", bm, [M_BONE], hips)

    # --- ноги (привязаны к root: стоят на месте)
    bm = bmesh.new()
    for s in (1, -1):
        x = s * 0.12
        add_bone(bm, (x, 0, 0.585), (x, -0.01, 0.335), 0.027, 0.038)
        add_sphere(bm, (x, -0.045, 0.325), (0.034, 0.03, 0.034), 0, 18, 10)
        add_bone(bm, (x, -0.01, 0.31), (x, 0.0, 0.085), 0.025, 0.035)
        add_sphere(bm, (s * 0.125, -0.06, 0.04), (0.066, 0.118, 0.042), 0, 28, 14)
    obj_from_bm("Kostya_legs", bm, [M_BONE], root)

    # --- руки
    for side, key in ((1, "A"), (-1, "B")):
        sh = rig["shoulder_" + key] = empty("shoulder_" + key, (side * 0.27, 0, 0.17), chest)
        el = rig["elbow_" + key] = empty("elbow_" + key, (0, 0, -0.25), sh)
        bm = bmesh.new()
        add_bone(bm, (0, 0, 0), (0, 0, -0.235), 0.024, 0.034)
        obj_from_bm("Kostya_upperarm_" + key, bm, [M_BONE], sh)
        bm = bmesh.new()
        add_bone(bm, (0, 0, 0), (0, 0, -0.215), 0.022, 0.031)
        add_sphere(bm, (0, 0, -0.275), (0.052, 0.024, 0.056), 0, 22, 12)
        for fx in (-0.03, -0.01, 0.01, 0.03):
            add_capsule(bm, (fx, 0, -0.31), (fx * 1.25, 0, -0.36), 0.0115)
        add_capsule(bm, (side * 0.045, 0, -0.27), (side * 0.085, -0.01, -0.31), 0.0125)
        obj_from_bm("Kostya_forearm_" + key, bm, [M_BONE], el)

    # --- стетоскоп
    if stethoscope:
        tube = [(-0.10, -0.225, -0.115), (-0.115, -0.215, 0.03), (-0.125, -0.175, 0.15),
                (-0.115, -0.07, 0.235), (-0.075, 0.07, 0.27), (0.0, 0.12, 0.28),
                (0.075, 0.07, 0.27), (0.115, -0.07, 0.235), (0.125, -0.175, 0.15),
                (0.115, -0.215, 0.04), (0.10, -0.225, -0.02)]
        cu = bpy.data.curves.new("Kostya_stetho_curve", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.016
        cu.bevel_resolution = 4
        cu.use_fill_caps = True
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(len(tube) - 1)
        for bp, co in zip(sp.bezier_points, tube):
            bp.co = co
            bp.handle_left_type = bp.handle_right_type = "AUTO"
        cu.materials.append(M_TUBE)
        ob = bpy.data.objects.new("Kostya_stethoscope", cu)
        COLL.objects.link(ob)
        ob.parent = chest
        bm = bmesh.new()
        add_cyl(bm, (-0.10, -0.215, -0.165), (-0.10, -0.25, -0.165), 0.048, 0, 32)
        add_torus_q(bm, Vector((-0.10, -0.25, -0.165)), Vector((0, -1, 0)).to_track_quat("Z", "Y"),
                    0.046, 0.007, 0)
        add_sphere(bm, (0.10, -0.225, -0.025), (0.022, 0.022, 0.022), 0, 16, 8)
        obj_from_bm("Kostya_chestpiece", bm, [M_METAL], chest)

    return rig


def add_torus_q(bm, center, quat, R, r, mat, seg=48, mseg=10):
    M = Matrix.Translation(Vector(center)) @ quat.to_matrix().to_4x4()
    rings = []
    for i in range(seg):
        u = 2 * math.pi * i / seg
        c = Vector((R * math.cos(u), R * math.sin(u), 0))
        n = c.normalized()
        rings.append([bm.verts.new(M @ (c + r * (math.cos(v) * n + math.sin(v) * Vector((0, 0, 1)))))
                      for v in (2 * math.pi * j / mseg for j in range(mseg))])
    for i in range(seg):
        a, b = rings[i], rings[(i + 1) % seg]
        for j in range(mseg):
            f = bm.faces.new((a[j], b[j], b[(j + 1) % mseg], a[(j + 1) % mseg]))
            f.material_index = mat


# ------------------------------------------------------------------ stage
def setup_stage(width=1080, height=1920, samples=24):
    """Камера 9:16, трёхточечный свет с цветным контровым, ловец теней."""
    sc = bpy.context.scene
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 35
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = 24
    frame_h = 3.9
    dist = (frame_h / 2) / (12 / 35)
    cam_z, center_z = 1.2, 0.80
    cam_data.shift_y = (center_z - cam_z) / frame_h
    cam = bpy.data.objects.new("cam", cam_data)
    COLL.objects.link(cam)
    cam.location = (0, -dist, cam_z)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.camera = cam

    def area(name, loc, energy, color, size):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy, ld.color, ld.size = energy, color, size
        ob = bpy.data.objects.new(name, ld)
        COLL.objects.link(ob)
        ob.location = loc
        target = Vector((0, 0, 1.2))
        ob.rotation_euler = (target - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return ob

    area("key", (-2.2, -3.0, 3.3), 900, (1.0, 0.93, 0.84), 2.2)
    area("fill", (2.6, -2.6, 1.4), 260, (0.82, 0.9, 1.0), 3.0)
    area("rim_cyan", (1.8, 2.4, 2.6), 2800, (0.45, 0.85, 1.0), 1.4)
    area("rim_pink", (-1.9, 2.2, 2.1), 2000, (1.0, 0.45, 0.75), 1.4)

    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.03, 0.035, 0.045, 1)
    sc.world = world

    me = bpy.data.meshes.new("ground")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.8,
                          matrix=Matrix.Translation((0.15, 0.25, 0)))
    bm.to_mesh(me)
    bm.free()
    ground = bpy.data.objects.new("ground", me)
    COLL.objects.link(ground)
    ground.is_shadow_catcher = True

    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.04
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transmission_bounces = 0
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.film_transparent = True
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.compression = 15
    try:
        sc.view_settings.view_transform = "AgX"
        for look in ("AgX - Punchy", "Punchy"):
            try:
                sc.view_settings.look = look
                break
            except TypeError:
                pass
    except TypeError:
        pass
    return cam
