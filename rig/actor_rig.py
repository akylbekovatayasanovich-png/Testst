"""Artist-calibrated Blender rig, two-link pose baking and geometry metrics.

No assets, rendering, reference pixels, inferred character proportions or animation
timings are embedded here. Coordinates: metres, +Z up, -Y forward, +X actor left.
"""
import math
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
import bpy
from mathutils import Matrix, Vector, Quaternion

EPS = 1.0e-7


def _point(value):
    v = Vector(value)
    if len(v) != 3 or not all(math.isfinite(x) for x in v):
        raise ValueError(f"Expected a finite XYZ coordinate, received: {value}")
    return v


def _unit(v):
    if v.length < EPS:
        raise ValueError("Undefined direction; check collapsed segment or pole.")
    return v.normalized()


def _quat(value):
    q = Quaternion(value)
    if not all(math.isfinite(x) for x in q) or q.magnitude < EPS:
        raise ValueError("Invalid WXYZ quaternion")
    return q.normalized()


def _rigid(M):
    gram = M.to_3x3().transposed() @ M.to_3x3()
    if M.to_3x3().determinant() <= 0 or any(
            abs(gram[i][j] - int(i == j)) > 1e-5
            for i in range(3) for j in range(3)):
        raise ValueError("Apply object scale and remove shear before rigging / IK.")


@dataclass(frozen=True)
class Link:
    name: str
    start: str
    end: str
    parent: str
    deform: bool = True


def biped(joints):
    """Standard connectivity, not proportions. Optional digits, jaw, eye pivots."""
    links = [
        Link("pelvis", "pelvis", "waist", "root"),
        Link("spine", "waist", "chest", "pelvis"),
        Link("thorax", "chest", "neck", "spine"),
        Link("neck", "neck", "skull", "thorax"),
        Link("head", "skull", "crown", "neck"),
    ]
    if "jaw" in joints or "chin" in joints:
        links.append(Link("jaw", "jaw", "chin", "head"))
    for s in (".L", ".R"):
        if "eye" + s in joints or "pupil" + s in joints:
            links.append(Link("eye" + s, "eye" + s, "pupil" + s, "head"))
        links.extend([
            Link("clavicle"+s, "collar"+s, "shoulder"+s, "thorax"),
            Link("upper_arm"+s, "shoulder"+s, "elbow"+s, "clavicle"+s),
            Link("forearm"+s, "elbow"+s, "wrist"+s, "upper_arm"+s),
            Link("hand"+s, "wrist"+s, "palm"+s, "forearm"+s),
            Link("thigh"+s, "hip"+s, "knee"+s, "pelvis"),
            Link("shin"+s, "knee"+s, "ankle"+s, "thigh"+s),
            Link("foot"+s, "ankle"+s, "ball"+s, "shin"+s),
            Link("toe"+s, "ball"+s, "toe"+s, "foot"+s),
        ])
        for finger in ("thumb", "index", "middle", "ring", "pinky"):
            keys = [f"{finger}.{i:02d}{s}" for i in range(1, 5)]
            if not any(k in joints for k in keys):
                continue
            parent = "hand" + s
            for a, b in zip(keys, keys[1:]):
                links.append(Link(a, a, b, parent))
                parent = a
    return links


def build_rig(name, joints, links=None, *, collection=None, roll_refs=None):
    """Build an editable armature. Provide any ordered Link list for other anatomy."""
    ctx = bpy.context
    if ctx.mode != "OBJECT" or bpy.data.objects.get(name):
        raise ValueError("Object mode and a fresh object name are required")
    points = {k: _point(v) for k, v in joints.items()}
    links = list(links if links is not None else biped(points))
    missing = {k for link in links for k in (link.start, link.end)} - points.keys()
    if missing or not links:
        raise ValueError(f"Empty skeleton or missing landmarks: {sorted(missing)}")
    known = {"root"}
    for link in links:
        if (not link.name or len(link.name.encode()) > 63 or link.name in known or
                link.parent not in known or
                (points[link.end] - points[link.start]).length < 1e-5):
            raise ValueError(f"Invalid, collapsed or out-of-order link: {link}")
        known.add(link.name)
    data = bpy.data.armatures.new(name + "_Skeleton")
    rig = bpy.data.objects.new(name, data)
    (collection or ctx.collection).objects.link(rig)
    saved = ctx.view_layer.objects.active
    selection = list(ctx.selected_objects)
    for obj in selection:
        obj.select_set(False)
    ctx.view_layer.objects.active = rig
    rig.select_set(True)
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        root = data.edit_bones.new("root")
        root.head = (0, 0, 0)
        root.tail = (0, 0, 0.12)  # display handle, not anatomy
        root.use_deform = False
        for link in links:
            b = data.edit_bones.new(link.name)
            b.head = points[link.start]
            b.tail = points[link.end]
            b.parent = data.edit_bones[link.parent]
            b.use_connect = (link.parent != "root" and
                             (b.head - b.parent.tail).length < EPS)
            b.use_deform = link.deform
            z = _point((roll_refs or {}).get(link.name, (0, -1, 0)))
            if _unit(b.tail - b.head).cross(_unit(z)).length < 1e-4:
                z = Vector((0, 0, 1)) if abs((b.tail-b.head).normalized().z) < .9 else Vector((1,0,0))
            b.align_roll(z)
        bpy.ops.object.mode_set(mode="OBJECT")
        for pb in rig.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.lock_scale = (True,) * 3
            pb.lock_location = (pb.name != "root",) * 3
        rig.show_in_front = True
        data.display_type = "STICK"
        ctx.view_layer.update()
    except Exception:
        if ctx.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.data.objects.remove(rig, do_unlink=True)
        bpy.data.armatures.remove(data)
        raise
    finally:
        if ctx.view_layer.objects.get(name) is not None:
            rig.select_set(False)
        for obj in selection:
            obj.select_set(True)
        ctx.view_layer.objects.active = saved
    return rig


def smooth_pair(a, b, t):
    """Cubic C1 weight ramp across artist-selected deformation loops."""
    if not math.isfinite(t) or a == b:
        raise ValueError("Two distinct bones and a finite ramp parameter are required")
    t = min(1., max(0., t))
    w = t*t*(3. - 2.*t)
    return {a: 1. - w, b: w}


def _deform_names(rig):
    return {b.name for b in rig.data.bones if b.use_deform}


def bind_mesh(mesh, rig, weights, *, preserve_volume=True):
    """Install explicit artist weights; never silently overwrite skinning."""
    if mesh.type != "MESH" or mesh.mode != "OBJECT" or mesh.data.users != 1:
        raise ValueError("A single-user mesh in object mode is required")
    _rigid(rig.matrix_world)
    _rigid(mesh.matrix_world)
    if (not mesh.data.vertices or len(weights) != len(mesh.data.vertices) or
            any(m.type == "ARMATURE" for m in mesh.modifiers)):
        raise ValueError("Need one weight dict per vertex and no existing armature")
    names = _deform_names(rig)
    if {g.name for g in mesh.vertex_groups} & names:
        raise ValueError("Existing deform groups: review weights instead of rebinding")
    batches = defaultdict(list)
    for i, row in enumerate(weights):
        if not row or not row.keys() <= names:
            raise ValueError(f"Missing or unknown deform group at vertex {i}")
        if any(not math.isfinite(w) or not 0 <= w <= 1 for w in row.values()):
            raise ValueError(f"Invalid weight at vertex {i}")
        if not math.isclose(sum(row.values()), 1., abs_tol=1e-5):
            raise ValueError(f"Non-unit weights at vertex {i}")
        for name, weight in row.items():
            if weight > 0:
                batches[(name, float(weight))].append(i)
    groups = {name: mesh.vertex_groups.new(name=name)
              for name in sorted({n for n, _ in batches})}
    for (name, w), indices in batches.items():
        groups[name].add(indices, w, "REPLACE")
    mod = mesh.modifiers.new("Anatomical deformation", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_bone_envelopes = False
    mod.use_deform_preserve_volume = preserve_volume
    bpy.context.view_layer.update()
    return mod


def validate_mesh(mesh, rig, *, closed=False, max_influences=4, epsilon=1e-6):
    """Return failure counts on the actual rest mesh; open clothing may have rims."""
    bpy.context.view_layer.update()
    m = mesh.data
    issues = Counter()
    if not m.polygons or not m.vertices:
        issues["empty_mesh"] += 1
    modifiers = [md for md in mesh.modifiers if md.type == "ARMATURE"]
    if (len(modifiers) != 1 or modifiers[0].object != rig or
            not modifiers[0].use_vertex_groups or not modifiers[0].show_render or
            not modifiers[0].show_viewport):
        issues["wrong_armature_modifier"] += 1
    names = _deform_names(rig)
    ids = {g.index for g in mesh.vertex_groups if g.name in names}
    in_faces = set()
    halves = Counter()
    for face in m.polygons:
        if face.area <= epsilon*epsilon or not math.isfinite(face.area):
            issues["degenerate_face"] += 1
        vs = list(face.vertices)
        in_faces.update(vs)
        halves.update(zip(vs, vs[1:] + vs[:1]))
    for v in m.vertices:
        if v.index not in in_faces:
            issues["loose_vertex"] += 1
        if not all(math.isfinite(f) for f in v.co):
            issues["nonfinite_vertex"] += 1
        ws = [g.weight for g in v.groups if g.group in ids and g.weight > 0]
        if not ws:
            issues["unweighted_vertex"] += 1
        elif not math.isclose(sum(ws), 1., abs_tol=1e-4):
            issues["bad_weight_sum"] += 1
        if len(ws) > max_influences:
            issues["too_many_influences"] += 1
    borders = 0
    for edge in m.edges:
        a, b = edge.vertices
        if (m.vertices[a].co-m.vertices[b].co).length < epsilon:
            issues["collapsed_edge"] += 1
        n = halves[a, b]+halves[b, a]
        if n == 1:
            borders += 1
            if closed:
                issues["open_edge"] += 1
        elif n != 2:
            issues["wire_or_nonmanifold"] += 1
        elif halves[a, b] != 1:
            issues["inconsistent_winding"] += 1
    return {"ok": not issues, "vertices": len(m.vertices), "faces": len(m.polygons),
            "boundary_edges": borders, "issues": dict(issues)}


def _axes(direction, normal):
    y = _unit(direction)
    z = _unit(normal.cross(y))
    return Matrix((y.cross(z), y, z)).transposed()


def _key(pb, frame, previous):
    if previous is not None:
        q = pb.rotation_quaternion.copy()
        k = (pb.id_data.name, pb.name)
        if k in previous and q.dot(previous[k]) < 0:
            q.negate()
            pb.rotation_quaternion = q
        previous[k] = q
    if frame is not None:
        pb.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=pb.name)


def solve_limb(rig, chain, target, pole, *, frame=None, terminal_world_q=None,
               rest_pole=None, previous=None):
    """Analytic 2-link IK into FK keys. World end joint, world pole; no stretching.

    chain: 'leg.L', 'leg.R', 'arm.L', 'arm.R', or 3 bone names.
    terminal_world_q optionally locks foot or palm. For a straight bind pose give
    an off-axis rest_pole in actor space. A continuous previous={} cache must be
    shared across chronological calls for quaternion hemisphere continuity.
    """
    bpy.context.view_layer.update()
    if isinstance(chain, str):
        kind, side = chain.split(".")
        names = {"leg": ("thigh", "shin", "foot"),
                 "arm": ("upper_arm", "forearm", "hand")}[kind]
        chain = tuple(n+"."+side for n in names)
    upper, lower, end = [rig.pose.bones[n] for n in chain]
    if (lower.parent != upper or end.parent != lower or
            not lower.bone.use_connect or not end.bone.use_connect):
        raise ValueError("IK requires two connected links and a terminal bone")
    world = rig.matrix_world.copy()
    _rigid(world)
    inv = world.inverted()
    a = upper.head.copy()
    c = inv @ _point(target)
    p = inv @ _point(pole)
    a0, b0, c0 = upper.bone.head_local, lower.bone.head_local, end.bone.head_local
    l1, l2 = (b0-a0).length, (c0-b0).length
    d = (c-a).length
    if not abs(l1-l2) + EPS < d < l1+l2-EPS:
        raise ValueError(f"Unreachable or singular IK at {frame}: {d:.6f} m for links {l1:.6f}, {l2:.6f}")
    direction = _unit(c-a)
    normal = _unit(direction.cross(p-a))
    bend = normal.cross(direction)
    offset = (l1*l1 + d*d - l2*l2)/(2*d)
    b = a + offset*direction + math.sqrt(max(0., l1*l1-offset*offset))*bend
    n0 = _unit((c0-a0).cross((_point(rest_pole) if rest_pole is not None else b0)-a0))
    for pose, before, after, head in (
            (upper, b0-a0, b-a, a), (lower, c0-b0, c-b, b)):
        delta = _axes(after, normal) @ _axes(before, n0).transposed()
        M = (delta @ pose.bone.matrix_local.to_3x3()).to_4x4()
        M.translation = head
        pose.matrix = M
        _key(pose, frame, previous)
        bpy.context.view_layer.update()
    if terminal_world_q is not None:
        q = world.to_quaternion().inverted() @ _quat(terminal_world_q)
        M = q.to_matrix().to_4x4()
        M.translation = c
        end.matrix = M
        _key(end, frame, previous)
        bpy.context.view_layer.update()
    residual = (world @ end.head - _point(target)).length
    if residual > 1e-5:
        raise ValueError(f"IK residual {residual:.7f} m; inspect constraints/scale or active frame")
    return residual


def joint_for_anchor(rig, terminal, anchor_rest, anchor_world, terminal_world_q):
    """World position of ankle/wrist to put an actor-space sole/palm on its target."""
    b = rig.data.bones[terminal]
    local = b.matrix_local.inverted() @ _point(anchor_rest)
    return _point(anchor_world) - _quat(terminal_world_q) @ local


@dataclass(frozen=True)
class Contact:
    """A fixed anchor, moving prop or compliant ball-surface check (metres)."""
    label: str
    bone: str
    anchor_rest: tuple
    start: float
    end: float
    target: tuple           # world if no prop, otherwise prop-local point
    tolerance: float
    prop: object = None
    radius: float = 0.0     # sphere radius in world metres; zero for point contact


@contextmanager
def _restore_time():
    scene = bpy.context.scene
    initial, sub = scene.frame_current, scene.frame_subframe
    try:
        yield scene
    finally:
        scene.frame_set(initial, subframe=sub)


def _at(scene, t):
    scene.frame_set(math.floor(t), subframe=t-math.floor(t))
    return bpy.context.evaluated_depsgraph_get()


def _sample_times(start, end, substeps):
    if not all(isinstance(x, int) for x in (start, end, substeps)) or end < start or substeps < 1:
        raise ValueError("Use integer frame boundaries and positive integer substeps")
    return [start+i/substeps for i in range((end-start)*substeps+1)]


def audit_motion(rig, contacts, start, end, *, substeps=1, stretch_tolerance=1e-4):
    """Evaluate post-animation anchors and stretch. No visual quality claim."""
    samples = _sample_times(start, end, substeps)
    stats, local = {}, {}
    contacts = list(contacts)
    for contact in contacts:
        c = contact
        if (c.label in stats or not start <= c.start <= c.end <= end or
                not math.isfinite(c.radius) or c.radius < 0 or
                not math.isfinite(c.tolerance) or c.tolerance <= 0):
            raise ValueError(f"Invalid contact label, window or scale: {c.label}")
        local[c.label] = rig.data.bones[c.bone].matrix_local.inverted() @ _point(c.anchor_rest)
        stats[c.label] = dict(samples=0, failed=0, max_error_m=0., worst_frame=None)
    report = dict(samples=len(samples), contacts=stats, max_stretch_ratio_error=0.,
                  worst_stretch=None, max_speed_deg_s={}, ok=True)
    prev = {}
    with _restore_time() as scene:
        hz = substeps*scene.render.fps/scene.render.fps_base
        for t in samples:
            deps = _at(scene, t)
            obj = rig.evaluated_get(deps)
            _rigid(obj.matrix_world)
            for pb in obj.pose.bones:
                if not pb.bone.use_deform:
                    continue
                stretch = abs((pb.tail-pb.head).length/pb.bone.length-1)
                if not math.isfinite(stretch):
                    raise ValueError(f"Nonfinite pose: {pb.name} frame {t}")
                if stretch > report["max_stretch_ratio_error"]:
                    report.update(max_stretch_ratio_error=stretch, worst_stretch=[pb.name, t])
                q = pb.matrix_basis.to_quaternion().normalized()
                if pb.name in prev:
                    diff = prev[pb.name].rotation_difference(q)
                    angle = min(diff.angle, abs(2*math.pi-diff.angle))
                    speeds = report["max_speed_deg_s"]
                    speeds[pb.name] = max(speeds.get(pb.name, 0.), math.degrees(angle)*hz)
                prev[pb.name] = q
            for c in contacts:
                if not c.start <= t <= c.end:
                    continue
                anchored = obj.matrix_world @ (obj.pose.bones[c.bone].matrix @ local[c.label])
                expected = _point(c.target)
                if c.prop is not None:
                    expected = c.prop.evaluated_get(deps).matrix_world @ expected
                error = abs((anchored-expected).length-c.radius)
                if not math.isfinite(error):
                    raise ValueError(f"Nonfinite contact: {c.label} frame {t}")
                row = stats[c.label]
                row["samples"] += 1
                row["failed"] += int(error > c.tolerance)
                if error >= row["max_error_m"]:
                    row.update(max_error_m=error, worst_frame=t)
    if any(v["samples"] == 0 for v in stats.values()):
        raise ValueError("Unsampled contact window; increase substeps")
    report["ok"] = (not any(row["failed"] for row in stats.values()) and
                    report["max_stretch_ratio_error"] <= stretch_tolerance)
    return report


def _evaluated_geometry(obj, deps):
    """Metrics from the actual deformed topology (after modifiers)."""
    import numpy as np
    temp = obj.evaluated_get(deps)
    mesh = temp.to_mesh()
    try:
        if not mesh.polygons or not mesh.edges:
            raise ValueError("Expected a surface with edges and faces")
        xyz = np.empty(len(mesh.vertices)*3, dtype=np.float32)
        mesh.vertices.foreach_get("co", xyz)
        xyz = xyz.reshape(-1,3).astype(np.float64)
        W = np.array(temp.matrix_world)
        xyz = xyz @ W[:3,:3].T + W[:3,3]
        idx = np.empty(len(mesh.edges)*2, dtype=np.int32)
        mesh.edges.foreach_get("vertices", idx)
        idx = idx.reshape(-1, 2)
        lengths = np.linalg.norm(xyz[idx[:,0]] - xyz[idx[:,1]], axis=1)
        mesh.calc_loop_triangles()
        tri = np.empty(len(mesh.loop_triangles)*3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", tri)
        tri = tri.reshape(-1, 3)
        twice_area = np.linalg.norm(np.cross(xyz[tri[:,1]]-xyz[tri[:,0]],
                                             xyz[tri[:,2]]-xyz[tri[:,0]]), axis=1)
        face_ids = np.empty(len(mesh.loop_triangles), dtype=np.int32)
        mesh.loop_triangles.foreach_get("polygon_index", face_ids)
        areas = np.bincount(face_ids, .5*twice_area, minlength=len(mesh.polygons))
        loops = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loops)
        counts = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("loop_total", counts)
        if not (np.isfinite(lengths).all() and np.isfinite(areas).all()):
            raise ValueError("Nonfinite evaluated geometry")
        return lengths, areas, idx, loops, counts, float(xyz[:,2].min())
    finally:
        temp.to_mesh_clear()


def audit_deformation(mesh, baseline_frame, start, end, *, edge_range, area_range,
                      substeps=1, floor_min_z=None):
    """Check evaluated edge and polygon ratios against a chosen neutral pose.

    Surface area alone cannot identify all inversions, nor do these tests replace
    a self-intersection or visual silhouette check. Thresholds belong to the shot.
    """
    import numpy as np
    times = _sample_times(start, end, substeps)
    if not all(0 < bounds[0] <= 1 <= bounds[1] < math.inf for bounds in (edge_range, area_range)):
        raise ValueError("Ratio ranges must contain 1 and have a positive lower bound")
    out = dict(mesh=mesh.name, samples=len(times), baseline_frame=baseline_frame,
               min_z=None, bad_frames=[], peak={}, ok=True)
    with _restore_time() as scene:
        baseline = _evaluated_geometry(mesh, _at(scene, baseline_frame))
        if baseline[0].min() < EPS or baseline[1].min() < EPS*EPS:
            raise ValueError("Baseline has collapsed edges/faces; repair before analysis")
        for t in times:
            current = _evaluated_geometry(mesh, _at(scene, t))
            if any(not np.array_equal(baseline[i], current[i]) for i in (2,3,4)):
                raise ValueError(f"Topology changed at frame {t}; cannot compare indices")
            z = current[5]
            if out["min_z"] is None or z < out["min_z"]["m"]:
                out["min_z"] = {"m": z, "frame": t}
            failed = floor_min_z is not None and z < floor_min_z
            for i, name, band in ((0,"edge",edge_range), (1,"area",area_range)):
                ratios = current[i]/baseline[i]
                for typ, idx in (("min", int(ratios.argmin())), ("max", int(ratios.argmax()))):
                    v = float(ratios[idx])
                    key = f"{typ}_{name}"
                    old = out["peak"].get(key)
                    if old is None or (v < old["ratio"] if typ == "min" else v > old["ratio"]):
                        out["peak"][key] = dict(ratio=v, index=idx, frame=t)
                    if v < band[0] or v > band[1]:
                        failed = True
            if failed:
                out["bad_frames"].append(t)
    out["ok"] = not out["bad_frames"]
    return out
