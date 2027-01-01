"""Blender geometry helpers. +Z up, -Y toward the front camera."""
from math import atan2, cos, sin, tau, radians, degrees, isfinite
import bpy
from mathutils import Vector


def mesh(name, coords, faces, material=None, collection=None, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(coords, [], faces)
    data.update()
    if material:
        data.materials.append(material)
    if smooth:
        data.polygons.foreach_set("use_smooth", [True] * len(data.polygons))
    obj = bpy.data.objects.new(name, data)
    (collection if collection is not None else bpy.context.collection).objects.link(obj)
    return obj


def interpolate(rows, steps):
    """Shape-preserving cubic interpolation, no overrun at tips or local extrema."""
    values = [tuple(r) for r in rows]
    if len(values) < 2 or steps < 1 or len(set(map(len, values))) != 1:
        raise ValueError("同じ長さの制御データを少なくとも2行指定し、steps は1以上であること")
    slopes = [tuple(y - x for x, y in zip(a, b)) for a, b in zip(values, values[1:])]
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:]):
        tangents.append(tuple(2*x*y/(x+y) if x*y > 0 else 0 for x, y in zip(a, b)))
    tangents.append(slopes[-1])
    for i, (a, b) in enumerate(zip(values, values[1:])):
        for j in range(steps):
            u = j / steps
            t = u*u*(3-2*u)
            yield tuple(x+(y-x)*t+u*(1-u)*((1-u)*v-u*w)
                        for x, y, v, w in zip(a, b, tangents[i], tangents[i+1]))
    yield values[-1]


def _join_rows(name, rows, material, collection, *, wrap, caps):
    rows = [tuple(row) for row in rows]
    n = len(rows[0]) if rows else 0
    minimum = 3 if wrap else 2
    if len(rows) < 2 or n < minimum or any(len(r) != n for r in rows):
        raise ValueError(f"少なくとも2行が必要で、各行は同じ長さかつ {minimum} 点以上であること")
    points = [tuple(p) for row in rows for p in row]
    faces = []
    for base in range(0, len(points)-n, n):
        for k in range(n if wrap else n-1):
            i, j = base+k, base+(k+1) % n
            faces.append((i, j, j+n, i+n))
    if caps:
        faces.extend((tuple(reversed(range(n))), tuple(range(len(points)-n, len(points)))))
    return mesh(name, points, faces, material, collection)


def rings(name, rows, material=None, *, caps=True, collection=None):
    """Close each ring around its circumference. Caps only affect the two ends."""
    return _join_rows(name, rows, material, collection, wrap=True, caps=caps)


def panel(name, rows, material=None, *, collection=None):
    """Loft open rows of a cloth panel or ribbon. Keep both side edges free."""
    return _join_rows(name, rows, material, collection, wrap=False, caps=False)


def loft(name, sections, material=None, *, steps=4, sides=48, shape=None,
         caps=True, collection=None):
    """(z, half_width, front_depth, back_depth, center_y [, center_x]) bottom up.
    Optional shape(point, angle, row) -> point varies a ring at a specific angle.
    """
    def contours():
        for row in interpolate(sections, steps):
            z, width, front, back, cy, *cx = row
            ring = []
            for j in range(sides):
                a = tau*j/sides
                p = Vector(((cx[0] if cx else 0) + width*cos(a),
                            cy + (front if sin(a) < 0 else back)*sin(a), z))
                ring.append(shape(p, a, row) if shape else p)
            yield ring
    return rings(name, contours(), material, caps=caps, collection=collection)


def silhouette_volume(masks, box, lower, counts, step, *, observe=None):
    """Carve a local XYZ grid against registered square orthographic masks.

    Inputs use the same axes and box as preview. Arrays are top-down: -1
    unknown/occluded, 0 definitely outside, 1 inside the target silhouette.
    Return support[z,y,x]: -1 excluded, 0 unknown, positive = supporting views.
    Sample cell centres at lower + (index + 0.5) * step, in world units.
    Optional observe(view, z_index, sample) receives the projected mask slice.
    """
    import numpy as np
    from studio import axes

    box, lower = np.asarray(box, dtype=float), np.asarray(lower, dtype=float)
    if (box.shape != (4,) or lower.shape != (3,) or not np.isfinite(box).all()
            or not np.isfinite(lower).all() or box[3] <= 0 or not isfinite(step) or step <= 0):
        raise ValueError("有効な平行投影フレーム、グリッド起点、正のボクセル辺長が必要")
    if len(counts) != 3 or any(not isinstance(n, (int, np.integer)) or n < 1 for n in counts):
        raise ValueError("counts は X、Y、Z の順に3つの正の整数を指定すること")
    if len(masks) < 2:
        raise ValueError("マルチビュー切り出しには位置合わせ済みのカメラアングルが少なくとも2つ必要")
    views = []
    for name, data in masks.items():
        mask = np.asarray(data)
        if (mask.ndim != 2 or not mask.size or mask.shape[0] != mask.shape[1]
                or not np.isin(mask, (-1, 0, 1)).all()):
            raise ValueError(f"{name} には正方形マスク（不明 -1、外部 0、内部 1）が必要")
        right, up, _ = axes(name)
        views.append((name, mask, right, up))

    nx, ny, nz = counts
    x, y, z = [start + (np.arange(n) + .5) * step - centre
               for start, n, centre in zip(lower, counts, box[:3])]
    support = np.zeros((nz, ny, nx), dtype=np.int16)
    # Keep only one XY plane of projection scratch space per view.
    for name, mask, right, up in views:
        size = mask.shape[0]
        scale = size / box[3]
        u = size * .5 + scale * (right.x * x + right.y * y[:, None])
        v = size * .5 - scale * (up.x * x + up.y * y[:, None])
        for k, (dz, plane) in enumerate(zip(z, support)):
            col = np.floor(u + scale * right.z * dz).astype(np.intp)
            row = np.floor(v - scale * up.z * dz).astype(np.intp)
            valid = (col >= 0) & (col < size) & (row >= 0) & (row < size)
            sample = np.full(plane.shape, -1, dtype=np.int8)
            sample[valid] = mask[row[valid], col[valid]]
            plane[sample == 0] = -1
            plane[(plane >= 0) & (sample == 1)] += 1
            if observe is not None:
                observe(name, k, sample)
    return support


def strand_frames(name, path, steps=5, axis=(1, 0, 0)):
    """Share the centre, width and depth vectors between one lock and its details."""
    samples = list(interpolate(path, steps))
    points = [Vector(row[:3]) for row in samples]
    width_axis = Vector(axis).normalized()
    prev = None
    for i, (p, row) in enumerate(zip(points, samples)):
        tangent = (points[min(i+1, len(points)-1)] - points[max(0, i-1)]).normalized()
        if tangent.length_squared < 1e-10:
            raise ValueError(f"{name}: パス点が重複しているか逆方向に折り返している（位置 {i} を確認）")
        if prev is not None:
            width_axis = prev.rotation_difference(tangent) @ width_axis
        width_axis -= tangent * tangent.dot(width_axis)
        if width_axis.length_squared < 1e-10:
            width_axis = tangent.orthogonal()
        width_axis.normalize()
        depth_axis = tangent.cross(width_axis)
        roll = radians(row[5]) if len(row) > 5 else 0
        x = (width_axis*cos(roll) + depth_axis*sin(roll)) * row[3]
        y = (-width_axis*sin(roll) + depth_axis*cos(roll)) * row[4]
        yield p, x, y
        prev = tangent


def sweep(name, path, material=None, *, steps=5, sides=16, axis=(1, 0, 0),
          caps=True, collection=None):
    """(x, y, z, half_width, half_thickness [, roll_degrees]) from root to tip."""
    contours = [[p+x*cos(tau*j/sides)+y*sin(tau*j/sides) for j in range(sides)]
                for p,x,y in strand_frames(name, path, steps, axis)]
    return rings(name, contours, material, caps=caps, collection=collection)


def hair_lock(name, path, material=None, *, details=(), steps=5, sides=16,
              axis=(1, 0, 0), collection=None, uv=True):
    """Add a shaped lock, optional flow UV and surface-following strokes.

    Each detail is (suffix, polar angle in degrees, radius / local width, material).
    Return the main mesh and strokes. Angles follow section roll, including bends.
    """
    frames = list(strand_frames(name, path, steps, axis))
    if sides < 3 or any(min(x.length, y.length) <= 0 for _, x, y in frames):
        raise ValueError("髪束の断面幅・厚みは正の値で、各リングは3点以上必要")
    rows = [[p+x*cos(tau*j/sides)+y*sin(tau*j/sides) for j in range(sides)]
            for p, x, y in frames]
    body = rings(name, rows, material, collection=collection)
    if uv:
        mesh_data = body.data
        layer = mesh_data.uv_layers.new(name="Flow")
        dist = [0.]
        for i in range(1, len(frames)):
            dist.append(dist[-1]+(frames[i][0]-frames[i-1][0]).length)
        if dist[-1] <= 0:
            raise ValueError("髪束のパス長がゼロ")
        # Develop each section by its actual perimeter, so tapered tips don't
        # inherit the texture width of the fattest part of the lock.
        arcs = []
        for ring in rows:
            arc = [0.]
            for i, point in enumerate(ring):
                arc.append(arc[-1]+(point-ring[(i+1)%sides]).length)
            arcs.append(arc)
        scale = min(1/dist[-1], .78/max(a[-1] for a in arcs))
        # Separate end islands. Each face corner gets its own U at the wrap seam.
        for face in mesh_data.polygons:
            row, j = divmod(face.index, sides)
            if face.index < sides*(len(rows)-1):
                coords = [(.39+scale*(arcs[r][k]-.5*arcs[r][-1]), scale*dist[r])
                          for k,r in ((j,row),(j+1,row),(j+1,row+1),(j,row+1))]
            else:
                start = face.index == len(mesh_data.polygons)-2
                center = .25 if start else .75
                _, x, y = frames[0 if start else -1]
                cap = min(scale, .09/x.length, .22/y.length)
                coords = [(.89+cap*x.length*cos(tau*(v%sides)/sides),
                           center+cap*y.length*sin(tau*(v%sides)/sides))
                          for v in face.vertices]
            for i, pair in zip(face.loop_indices, coords):
                layer.uv[i].vector = pair
    strokes = []
    for label, angle, ratio, mat in details:
        if ratio <= 0:
            raise ValueError("付属ラインの幅は正の値であること")
        a = radians(angle)
        fine = []
        for p,x,y in frames:
            centre = p+x*cos(a)+y*sin(a)
            radius = min(x.length*ratio, y.length*.45)
            fine.append([centre+radius*(x.normalized()*cos(tau*j/8)+y.normalized()*sin(tau*j/8))
                         for j in range(8)])
        strokes.append(rings(name+"."+label, fine, mat, collection=collection))
    return body, strokes


def _bezier_rows(guide):
    """Control polygon in guide-local space, with independent width, thickness and roll."""
    if guide.type != "CURVE" or len(guide.data.splines) != 1:
        raise ValueError("ベジェガイドラインを1本指定すること")
    spline = guide.data.splines[0]
    pts = spline.bezier_points
    depth = guide["half_depth"]
    steps = guide["lock_steps"]
    if spline.type != "BEZIER" or spline.use_cyclic_u or len(pts) != len(depth) or len(pts) < 2:
        raise ValueError("単一の非閉合ベジェ曲線とし、各制御点に半厚値を1つずつ対応させること")
    if type(steps) != int or steps < 1:
        raise ValueError("各セグメントのサンプル数は1以上であること")
    dims = [(p.radius, d, degrees(p.tilt)) for p,d in zip(pts,depth)]
    if any(min(w,d) <= 0 or not all(map(isfinite,(w,d,r))) for w,d,r in dims):
        raise ValueError("髪束の半幅・半厚は正の値で、制御値は有限であること")
    rows = []
    for i, section in enumerate(interpolate(dims, steps)):
        k = min(i//steps,len(pts)-2)
        a,b = pts[k],pts[k+1]
        u = (i-k*steps)/steps
        v = 1-u
        p = (v**3*a.co + 3*v*v*u*a.handle_right + 3*v*u*u*b.handle_left + u**3*b.co)
        rows.append((*p,*section))
    coords = list(guide["lock_section"])
    if len(coords) < 6 or len(coords)%2 or not all(map(isfinite,coords)):
        raise ValueError("断面には有限な2次元点が少なくとも3点必要")
    profile = list(zip(coords[::2],coords[1::2]))
    # Ordered around the centre, so caps and sides keep the same winding.
    turns = [atan2(x*v-y*u, x*u+y*v) for (x,y),(u,v) in zip(profile,profile[1:]+profile[:1])]
    if min(turns) <= 0 or max(turns) >= tau/2 or abs(sum(turns)-tau) > 1e-6:
        raise ValueError("断面は原点周りに反時計回りで並べ、隣接点が重なったり中心を跨いだりしないこと")
    frames = strand_frames(guide.name, rows, 1, guide["lock_axis"])
    return [[p+x*u+y*v for u,v in profile] for p,x,y in frames]


def bezier_lock(name, path, material=None, *, profile=None, steps=10,
                axis=(1,0,0), collection=None):
    """Create an editable Bezier guide and one unbranched mesh. No background drivers."""
    path = list(path)
    if len(path) < 2 or any(len(r) not in (5,6) for r in path):
        raise ValueError("少なくとも2行の (x,y,z,半幅,半厚[,ひねり角]) が必要")
    if any(not all(map(isfinite,r)) or min(r[3:5]) <= 0 for r in path):
        raise ValueError("制御値は有限で、半幅・半厚は正の値であること")
    if profile is None:
        profile = [(cos(tau*j/24),sin(tau*j/24)) for j in range(24)]
    profile = list(profile)
    if any(len(pair)!=2 for pair in profile) or type(steps)!=int or steps < 1:
        raise ValueError("断面点は2次元、各セグメントのサンプル数は正の整数であること")
    if len(axis)!=3 or not all(map(isfinite,axis)) or Vector(axis).length < 1e-8:
        raise ValueError("有効な初期幅方向を指定すること")
    data = bpy.data.curves.new(name+".Path","CURVE")
    data.dimensions = "3D"
    data.resolution_u = steps
    guide = bpy.data.objects.new(name+".Path",data)
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(path)-1)
    for p,r in zip(spline.bezier_points,path):
        p.co = r[:3]
        p.radius = r[3]
        p.tilt = radians(r[5]) if len(r)==6 else 0.
    for p in spline.bezier_points:
        p.handle_left_type = p.handle_right_type = "AUTO"
    guide["half_depth"] = [float(r[4]) for r in path]
    guide["lock_axis"] = list(map(float,axis))
    guide["lock_steps"] = steps
    guide["lock_section"] = [float(c) for pair in profile for c in pair]
    guide.hide_render = True
    (collection if collection is not None else bpy.context.collection).objects.link(guide)
    bpy.context.view_layer.update()
    rows = _bezier_rows(guide)
    body = rings(name,rows,material,collection=collection)
    body.parent = guide
    body["lock_grid"] = [len(rows),len(rows[0])]
    return guide,body


def sync_bezier_lock(body):
    """Resample after editing the guide in Object Mode. Preserve topology and attributes."""
    guide = body.parent
    if body.type != "MESH" or guide is None or "lock_grid" not in body:
        raise ValueError("bezier_lock で作成されガイドラインと親子関係にある髪束のみ対応")
    if body.mode != "OBJECT" or guide.mode != "OBJECT" or body.data.shape_keys or body.data.users != 1:
        raise ValueError("編集モードを終了し、非共有かつシェイプキーなしの生成メッシュのみ更新すること")
    bpy.context.view_layer.update()
    rows = _bezier_rows(guide)
    n,m = len(rows),len(rows[0])
    data = body.data
    if (list(body["lock_grid"]) != [n,m] or len(data.vertices)!=n*m or
            len(data.polygons)!=(n-1)*m+2):
        raise ValueError("サンプル行列数またはトポロジが変化しているためインプレース更新できない")
    for i in range((n-1)*m):
        j = i+1 if (i+1)%m else i+1-m
        if tuple(data.polygons[i].vertices) != (i,j,j+m,i+m):
            raise ValueError("髪束の面接続または頂点順が変化しているためインプレース更新できない")
    data.vertices.foreach_set("co",[c for row in rows for p in row for c in p])
    data.update()
    return body


def surface_point(target, origin, direction, offset=0.):
    """Project a world-space guide onto the final evaluated mesh, preserving a normal gap."""
    graph = bpy.context.evaluated_depsgraph_get()
    obj = target.evaluated_get(graph)
    world = obj.matrix_world
    inv = world.inverted()
    local = inv.to_3x3() @ Vector(direction)
    if not local.length:
        raise ValueError("投影方向はゼロベクトル不可")
    ok, point, normal, face = obj.ray_cast(inv @ Vector(origin), local.normalized())
    if not ok:
        raise ValueError(f"{target.name} への投影レイが命中しなかった（起点 {tuple(origin)}）")
    n = (inv.to_3x3().transposed() @ normal).normalized()
    return world @ point + offset*n, n, face
