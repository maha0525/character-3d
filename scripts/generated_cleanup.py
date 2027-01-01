"""Local, reversible repairs for imported meshes in a Blender patch(project)."""
from collections import defaultdict
from operator import index

import numpy as np
from mathutils.bvhtree import BVHTree

from character_audit import array
from character_materials import coordinate, incoming, sample


def _mesh(ob, name):
    if ob.type != "MESH" or ob.mode != "OBJECT" or ob.data.users != 1:
        raise ValueError("オブジェクトモードでシングルユーザーのメッシュを選択すること")
    if not name.strip() or len(name.encode("utf-8")) > 50:
        raise ValueError("今回の修正に簡潔な名称を付けること")
    return ob.data


def _indices(values, size):
    ids = [index(i) for i in values]
    if not ids or min(ids) < 0 or max(ids) >= size or len(ids) != len(set(ids)):
        raise ValueError("選択が空、インデックス重複、または現在メッシュの範囲外")
    return ids


def _check_faces(mesh, points, ids, moved):
    """Check the base cage locally, including nearby disconnected surfaces."""
    mesh.calc_loop_triangles()
    tri = array(mesh.loop_triangles, "vertices", 3, np.int32)
    affected = np.isin(tri, ids).any(axis=1)
    if not affected.any():
        raise ValueError("輪郭修正対象点に関連する面がない")
    local = tri[affected]
    original = points[local]
    candidate = points.copy()
    candidate[ids] = moved
    edited = candidate[local]

    def normals(x):
        return np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0])

    if np.any((normals(original) * normals(edited)).sum(axis=1) <= 0):
        raise ValueError("輪郭修正により縮退面または反転面が発生するため、範囲を狭めるか変位を小さくすること")
    low = np.minimum(original.min((0, 1)), edited.min((0, 1)))
    high = np.maximum(original.max((0, 1)), edited.max((0, 1)))
    near = ~affected
    for axis in range(3):
        x = points[:, axis][tri]
        near &= (x.min(1) <= high[axis]) & (x.max(1) >= low[axis])
    neighborhood = np.concatenate((local, tri[near]))
    vertices, inverse = np.unique(neighborhood.ravel(), return_inverse=True)
    faces = inverse.reshape(-1, 3).tolist()

    def contacts(co):
        v = co[vertices].tolist()
        part = BVHTree.FromPolygons(v, faces[:len(local)], all_triangles=True)
        whole = BVHTree.FromPolygons(v, faces, all_triangles=True)
        return {(i, j) for i, j in part.overlap(whole) if set(faces[i]).isdisjoint(faces[j])}

    if contacts(candidate) - contacts(points):
        raise ValueError("輪郭修正で非隣接面との新たな交差が発生するため、接触部を保持するか別の弧区間を選ぶこと")


def repair_outline(ob, name, *, chain, damaged, view, max_move, protected=()):
    """Fit one visible arc through two intact samples on each side of a defect.

    World-space view and displacement limit. Only move marked vertices in the
    image plane of an orthographic view. Reject ambiguous or unsafe changes.
    """
    mesh = _mesh(ob, name)
    chain = _indices(chain, len(mesh.vertices))
    ids = _indices(damaged, len(mesh.vertices))
    marked = set(ids)
    if not marked <= set(chain) or marked.intersection(protected):
        raise ValueError("欠陥頂点は輪郭内にあり、かつ保護対象点を含まないこと")
    offsets = [i for i, v in enumerate(chain) if v in marked]
    start, end = offsets[0], offsets[-1]
    if start < 2 or end + 2 >= len(chain) or end - start + 1 != len(ids):
        raise ValueError("1回につき連続する1区間の欠陥を処理し、前後に各2点の正常頂点を残すこと")
    segment = chain[start-2:end+3]
    ids = segment[2:-2]
    required = {tuple(sorted(edge)) for edge in zip(segment, segment[1:])}
    edges = array(mesh.edges, "vertices", 2, np.int32)
    for edge in edges[np.isin(edges[:, 0], segment)]:
        required.discard(tuple(sorted(edge)))
    if required:
        raise ValueError("隣接するサンプル頂点は実際のメッシュエッジで接続されていること")
    keys = mesh.shape_keys
    if keys:
        if not keys.use_relative or name in keys.key_blocks:
            raise ValueError("輪郭修正には相対シェイプキーと未使用の名称が必要")
        for key in keys.key_blocks:
            if key != keys.reference_key and key.value and not key.mute:
                if any(key.data[i].co != key.relative_key.data[i].co for i in segment):
                    raise ValueError("この区間にはすでに有効な形状修正があるため、実際の形状上で改めて線を取ること")
    direction = np.asarray(view, dtype=float)
    if (direction.shape != (3,) or not np.isfinite(direction).all() or
            not np.linalg.norm(direction) or not np.isfinite(max_move) or max_move <= 0):
        raise ValueError("平行投影の視線方向と正のワールド座標変位上限を指定すること")
    direction = direction / np.linalg.norm(direction)
    basis = keys.reference_key.data if keys else mesh.vertices
    points = array(basis, "co", 3)
    matrix = np.asarray(ob.matrix_world.to_3x3(), dtype=float)
    p = (points[segment].astype(float) - points[segment[1]]) @ matrix.T
    chord = p[-2] - (p[-2] @ direction) * direction
    span = np.linalg.norm(chord)
    if not np.isfinite(span) or not span:
        raise ValueError("この角度では輪郭が重なっている")
    t = (p @ chord) / span**2
    if not np.all(np.diff(t) > 0):
        raise ValueError("輪郭に折り返しまたは遮蔽があるため、屈曲箇所で分割すること")
    normal = np.cross(direction, chord / span)
    height = p @ normal
    # Endpoints have height zero. Fit the remaining cubic coefficients from
    # the two outer anchors. Keep the original depth and along-edge position.
    ends = t[[0, -1]]
    a, b = np.linalg.solve(np.column_stack((np.ones(2), ends)),
                           height[[0, -1]] / (ends * (1 - ends)))
    u = t[2:-2]
    shift = u * (1 - u) * (a + b * u) - height[2:-2]
    peak = float(np.max(np.abs(shift)))
    if not np.isfinite(peak) or peak > max_move:
        raise ValueError(f"フィットに必要な変位 {peak:.6g} が指定上限を超えているため、カーブとスケールを再確認すること")
    moved = (points[ids] + shift[:, None] * np.linalg.solve(matrix, normal)).astype('f')
    if not np.isfinite(moved).all() or np.array_equal(points[ids], moved):
        raise ValueError("書き込み可能な有効な修正がない")
    peak = float(np.max(np.linalg.norm((moved - points[ids]) @ matrix.T, axis=1)))
    if peak > max_move:
        raise ValueError("書き込み精度での実変位が指定上限を超えている")
    _check_faces(mesh, points, ids, moved)
    if not keys:
        ob.shape_key_add(name="Basis", from_mix=False)
    key = ob.shape_key_add(name=name, from_mix=False)
    for i, co in zip(ids, moved):
        key.data[i].co = co
    key.value = 1.
    return dict(shape_key=key.name, vertices=len(ids), max_move=peak)


def _patch_colors(mesh, slot, faces, stains, image_node, uv):
    """Interpolate only inside the chosen, seam-free surface patch."""
    neighbors = defaultdict(set)
    corners = defaultdict(list)
    coords = {}
    edge_count = defaultdict(int)
    donors = set()
    fans = defaultdict(list)
    for face in faces:
        poly = mesh.polygons[face]
        if poly.material_index != slot:
            raise ValueError("マテリアルごとに分けて面を選択すること")
        if not stains.isdisjoint(poly.vertices):
            donors.update(poly.vertices)
        for j in poly.loop_indices:
            loop = mesh.loops[j]
            v = loop.vertex_index
            xy = tuple(uv.data[j].uv)
            if coords.setdefault(v, xy) != xy:
                raise ValueError("選択範囲が UV シームを跨いでいるため、両側で別々にサンプリングすること")
            corners[v].append(j)
            if v in stains:
                prev = j - 1 if j > poly.loop_start else j + poly.loop_total - 1
                fans[v].append({mesh.loops[prev].edge_index, loop.edge_index})
            e = mesh.edges[loop.edge_index]
            edge_count[e.index] += 1
            if edge_count[e.index] > 2 or (edge_count[e.index] > 1 and (e.use_seam or e.use_edge_sharp)):
                raise ValueError("シームまたはシャープエッジに沿って選択範囲を分割すること")
            x, y = e.vertices
            neighbors[x].add(y)
            neighbors[y].add(x)
    if not stains <= coords.keys():
        raise ValueError("すべての汚れ頂点は選択面内に含まれていること")
    for fan in fans.values():
        # Faces that only touch at a vertex may belong to different layers.
        linked = fan.pop()
        while fan:
            adjacent = next((e for e in fan if e & linked), None)
            if adjacent is None:
                raise ValueError("汚れが頂点のみを共有する2つの面領域を跨いでいるため、分けて面を選択すること")
            linked.update(adjacent)
            fan.remove(adjacent)
    colors = {}
    for i in donors - stains:
        c = sample(image_node, coords[i])
        if c is None or len(c) < 3 or (len(c) == 4 and c[3] < .999):
            raise ValueError("隣接するベースカラーが取得不能または透過切り抜きを含むため、サンプリング範囲を調整すること")
        colors[i] = np.array(c[:3], dtype=float)
    # Expand in rings, always reading the previous ring before writing a new one.
    todo = stains.copy()
    while todo:
        layer = {}
        for i in todo:
            known = neighbors[i] & colors.keys()
            if known:
                weights = [1 / max((mesh.vertices[j].co - mesh.vertices[i].co).length, 1e-12)
                           for j in known]
                layer[i] = np.average([colors[j] for j in known], axis=0, weights=weights)
        if not layer:
            raise ValueError("汚れのある表面に隣接するクリーンなサンプルがない")
        colors.update(layer)
        todo.difference_update(layer)
    # Extend the color across all corners of affected polygons. A zero RGB
    # value under the zero-alpha border would cause a dark interpolation halo.
    return {j: (*colors[i], float(i in stains)) for i in donors for j in corners[i]}


def clean_pigment(ob, name, *, slot, faces, stains, targets, strength=1., detail=0., tolerance=.1):
    """Blend a local color correction into specified direct base-texture inputs.

    Targets are (node name, input name) pairs. Source images, UVs and normals
    are untouched. Controls and the face-corner mask remain editable.
    """
    mesh = _mesh(ob, name)
    faces = _indices(faces, len(mesh.polygons))
    stains = set(_indices(stains, len(mesh.vertices)))
    slot = _indices([slot], len(ob.material_slots))[0]
    mat = ob.material_slots[slot].material
    targets = list(targets)
    if not mat or not mat.node_tree or not targets or name in mesh.attributes:
        raise ValueError("有効なマテリアル入力と未使用のカラー属性名を指定すること")
    if not (0 <= strength <= 1 and 0 <= detail <= 1 and 0 < tolerance < float('inf')):
        raise ValueError("強度と細部保持量は 0〜1 の範囲、許容差は正の数であること")
    sockets = [mat.node_tree.nodes[node].inputs[socket] for node, socket in targets]
    src = incoming(sockets[0])
    if (src is None or src.node.type != "TEX_IMAGE" or src.name != "Color" or
            any(s.type != "RGBA" or incoming(s) != src for s in sockets)):
        raise ValueError("同一のベースカラー画像から直接駆動されるカラー入力のみ対応")
    uv_name, mode = coordinate(src.node, mesh)
    if not uv_name or uv_name not in mesh.uv_layers or src.node.mute:
        raise ValueError(f"実際のサンプリング用 UV と画像ノードを先に確認すること（現在のマッピング: {mode}）")
    patch = _patch_colors(mesh, slot, faces, stains, src.node, mesh.uv_layers[uv_name])
    attr = mesh.color_attributes.new(name=name, type='FLOAT_COLOR', domain='CORNER')
    rgba = np.zeros((len(mesh.loops), 4), 'f')
    for j, color in patch.items():
        rgba[j] = color
    attr.data.foreach_set("color", rgba.ravel())
    if mat.users > 1:
        mat = mat.copy()
        ob.material_slots[slot].material = mat
    tree = mat.node_tree
    link = tree.links.new
    sockets = [tree.nodes[node].inputs[socket] for node, socket in targets]
    src = incoming(sockets[0])

    def add(kind, label, x, y):
        node = tree.nodes.new('ShaderNode' + kind)
        node.label = f"{name} · {label}"
        node.location = (sockets[0].node.location.x + x, src.node.location.y + y)
        return node

    paint = add('VertexColor', '局所ベースカラー', -1100, -400)
    paint.layer_name = attr.name
    distance = add('VectorMath', '色ズレ量', -895, -400)
    distance.operation = 'DISTANCE'
    link(src, distance.inputs[0])
    link(paint.outputs['Color'], distance.inputs[1])
    fade = add('MapRange', '細部保持範囲', -690, -400)
    fade.clamp = True
    fade.inputs['From Max'].default_value = tolerance
    fade.inputs['To Min'].default_value = 1. - detail
    link(distance.outputs['Value'], fade.inputs['Value'])
    mask = add('Math', '汚れ除去強度', -690, -750)
    mask.operation = 'MULTIPLY'
    link(paint.outputs['Alpha'], mask.inputs[0])
    mask.inputs[1].default_value = strength
    amount = add('Math', '適用範囲制限', -465, -400)
    amount.operation = 'MULTIPLY'
    link(mask.outputs[0], amount.inputs[0])
    link(fade.outputs[0], amount.inputs[1])
    mix = add('MixRGB', 'ベースカラー汚れ除去', -245, -400)
    link(amount.outputs[0], mix.inputs[0])
    link(src, mix.inputs[1])
    link(paint.outputs['Color'], mix.inputs[2])
    for sock in sockets:
        link(mix.outputs[0], sock)
    return dict(attribute=attr.name, corners=int(rgba[:, 3].sum()), material=mat.name, control=mask.name)
