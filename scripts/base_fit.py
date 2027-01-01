"""Non-destructive Blender fitting operations run inside character_versions.revision."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from base_assets import blocks, mesh, coords, transform, world, topology
from base_deform import fields, number, set_keys


def edit_vertices(ob, warp):
    if ob.data.users != 1:
        raise ValueError(f"{ob.name} はメッシュデータを共有しているため、先に対象をシングルユーザーにすること")
    inv = ob.matrix_world.inverted()
    keys = blocks(ob)
    for data in [k.data for k in keys] if keys else [ob.data.vertices]:
        out = transform(warp(world(ob, data)), inv)
        if not np.isfinite(out).all():
            raise ValueError("形状調整で無効な座標が発生した")
        arr = np.ascontiguousarray(out, dtype=np.float32).ravel()
        data.foreach_set("co", arr)
    if keys:
        ob.data.vertices.foreach_set("co", coords(keys[0].data).astype(np.float32).ravel())
    ob.data.update()
    ob.update_tag()


def edit_rig(rig, warp, predicate):
    if not rig:
        return 0
    if rig.data.users != 1:
        raise ValueError("共有アーマチュアのレスト位置は直接変更できない")
    bpy.context.view_layer.objects.active = rig
    hidden = rig.hide_get()
    rig.hide_set(False)
    rig.select_set(True)
    inv = rig.matrix_world.inverted()
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bones = [b for b in rig.data.edit_bones if predicate(b)]
        points = np.array([list(v) for b in bones for v in (b.head, b.tail)])
        if not len(points):
            return 0
        moved = transform(warp(transform(points, rig.matrix_world)), inv)
        for b, (h, t) in zip(bones, moved.reshape(-1, 2, 3)):
            b.head, b.tail = Vector(h), Vector(t)
        return len(bones)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        rig.hide_set(hidden)


def fit_body(p):
    fields(
        p,
        [
            "body",
            "head",
            "keys",
            "height",
            "leg_scale",
            "shoulder_scale",
            "hip_scale",
            "exclude",
            "follow_keys",
        ],
    )
    body = mesh(p["body"])
    rig = body.find_armature()
    changed = []
    values = p.get("keys", {})
    synced = {}
    if values:
        set_keys(body, values)
        for name in p.get("follow_keys", []):
            ob = mesh(name)
            if not rig or ob.find_armature() != rig or ob == body:
                raise ValueError(f"{name} は同一アーマチュアの衣装ではない")
            matched = {k: v for k, v in values.items() if k in blocks(ob)}
            if not matched:
                raise ValueError(f"{name} に指定の同名シェイプキーがないため、サーフェスフィットを使用すること")
            set_keys(ob, matched)
            synced[name] = matched
    if not any(k in p for k in ("height", "leg_scale", "shoulder_scale", "hip_scale")):
        if not values:
            raise ValueError("体型シェイプキーまたは比率を指定すること")
        return dict(keys=values, followed=synced)
    if not rig or "Hips" not in rig.data.bones:
        raise ValueError("比率フィットには Hips を持つレスト状態のアーマチュアが必要")
    if "Neck" not in rig.data.bones:
        raise ValueError("比率フィットには Neck ボーンが必要")
    if any(
        b.constraints or not np.allclose(np.asarray(b.matrix_basis), np.eye(4), atol=1e-5)
        for b in rig.pose.bones
    ):
        raise ValueError("コンストレイントまたは非レスト姿勢があるため、レスト版で比率フィットを行うこと")

    def z(name):
        return (rig.matrix_world @ rig.data.bones[name].head_local).z

    hip, shoulder = z("Hips"), z("Neck")
    points = world(body)
    floor = points[:, 2].min()
    head = mesh(p["head"]) if p.get("head") else None
    if head and head.find_armature() != rig:
        raise ValueError("頭部と身体のアーマチュアが一致しない")
    top = max(points[:, 2].max(), world(head)[:, 2].max() if head else floor)
    if not floor < hip < shoulder < top:
        raise ValueError("Z 上向き、足 < 骨盤(Hips) < 首(Neck) の配置が必要")
    leg = number(p.get("leg_scale", 1), 0.75, 1.3, "leg_scale")
    shoulders = number(p.get("shoulder_scale", 1), 0.75, 1.3, "shoulder_scale")
    hips = number(p.get("hip_scale", 1), 0.75, 1.3, "hip_scale")
    adjusted = top - floor + (leg - 1) * (hip - floor)
    scale = number(p.get("height", float(adjusted)), 0.01, 1000, "height") / adjusted

    def warp(xyz):
        q = xyz.copy()
        x, y, h = xyz.T
        hip_w = np.exp(-(((h - hip) / ((shoulder - hip) * 0.43)) ** 2))
        arm_w = np.exp(-(((h - shoulder) / ((shoulder - hip) * 0.36)) ** 2))
        arm_w *= np.clip(abs(x) / ((shoulder - hip) * 0.34), 0, 1)
        q[:, 0] *= (1 + (hips - 1) * hip_w + (shoulders - 1) * arm_w) * scale
        q[:, 1] *= scale
        q[:, 2] = floor + (h - floor + (leg - 1) * np.minimum(h - floor, hip - floor)) * scale
        return q

    excluded = {mesh(n) for n in p.get("exclude", [])}
    if body in excluded or head in excluded:
        raise ValueError("指定した頭部または身体は除外できない")
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH" and ob not in excluded and ob.find_armature() == rig:
            edit_vertices(ob, warp)
            changed.append(ob.name)
    count = edit_rig(rig, warp, lambda b: True)
    return dict(
        meshes=changed,
        rest_bones=count,
        keys=values,
        followed=synced,
        scale=float(scale),
        initial_span=float(top - floor),
        target_span=float(adjusted * scale),
    )


def fit_face(p):
    controls = [
        "face_width",
        "jaw_width",
        "chin_length",
        "eye_distance",
        "eye_width",
        "eye_height",
        "eye_level",
        "mouth_width",
        "mouth_level",
        "nose_depth",
        "eye_tilt",
    ]
    fields(p, ["face", "also", "landmarks", "keys", *controls])
    ob = mesh(p.get("face", "Face"))
    if p.get("keys"):
        set_keys(ob, p["keys"])
    if not set(controls).intersection(p):
        if not p.get("keys"):
            raise ValueError("顔パラメータが不足している")
        return dict(keys=p["keys"])
    anchors = p.get("landmarks", {})
    fields(anchors, ["eye", "mouth", "nose"])
    if any(len(anchors.get(n, [])) != 3 for n in ("eye", "mouth", "nose")):
        raise ValueError("ワールド座標で eye（+X 側）、mouth、nose の3中心を指定すること")
    eye, mouth, nose = [np.array(anchors[n], dtype=float) for n in ("eye", "mouth", "nose")]
    a = world(ob)
    lo, hi = a.min(0), a.max(0)
    cx = (lo[0] + hi[0]) * 0.5
    h = hi[2] - lo[2]
    if not (h > 0 and cx < eye[0] < hi[0] and lo[2] < mouth[2] < eye[2] < hi[2]):
        raise ValueError("目・口の位置が顔の範囲外。Z 上向き・-Y 正面を前提とする")

    def factor(k):
        if k in ("eye_tilt", "eye_level", "mouth_level", "nose_depth"):
            return number(
                p.get(k, 0), -0.25 if k == "eye_tilt" else -0.08, 0.25 if k == "eye_tilt" else 0.08, k
            )
        return number(p.get(k, 1), 0.7, 1.3, k) - 1

    c = {k: factor(k) for k in controls}

    def warp(xyz):
        q = xyz.copy()
        x, y, z = xyz.T
        side = np.tanh((x - cx) / (0.032 * h))
        dx = abs(x - cx) - (eye[0] - cx)

        def falloff(center, rx, ry, rz, dist):
            return np.exp(
                -(
                    (dist / (rx * h)) ** 4
                    + ((y - center[1]) / (ry * h)) ** 4
                    + ((z - center[2]) / (rz * h)) ** 4
                )
            )

        ew = falloff(eye, 0.205, 0.27, 0.15, dx)
        mw = falloff(mouth, 0.147, 0.23, 0.08, x - mouth[0])
        nw = falloff(nose, 0.077, 0.12, 0.078, x - nose[0])
        lower = np.clip((eye[2] - z) / (0.25 * h), 0, 1)
        front = np.clip((eye[1] - y + 0.32 * h) / (0.25 * h), 0, 1)
        q[:, 0] += (x - cx) * (c["face_width"] + c["jaw_width"] * lower * front)
        q[:, 0] += ew * side * (dx * c["eye_width"] + (eye[0] - cx) * c["eye_distance"])
        q[:, 0] += mw * (x - mouth[0]) * c["mouth_width"]
        q[:, 1] -= nw * h * c["nose_depth"]
        q[:, 2] += ew * ((z - eye[2]) * c["eye_height"] + h * c["eye_level"] + dx * c["eye_tilt"])
        q[:, 2] += (
            mw * h * c["mouth_level"] - lower * front * np.maximum(mouth[2] - z, 0) * c["chin_length"]
        )
        return q

    objs = [ob] + [mesh(n) for n in p.get("also", [])]
    if len(set(objs)) != len(objs):
        raise ValueError("顔連動オブジェクトが重複している")
    for item in objs:
        edit_vertices(item, warp)
    count = edit_rig(ob.find_armature(), warp, lambda b: "eye" in b.name.lower())
    return dict(
        meshes=[o.name for o in objs],
        rest_bones=count,
        shapes=sum(max(len(blocks(o)) - 1, 0) for o in objs),
        parameters=p,
    )


def external(path, name):
    with bpy.data.libraries.load(path, link=False) as (source, out):
        if name not in source.objects:
            raise ValueError(f"参照ファイルに {name} が見つからない")
        out.objects = [name]
    ob = out.objects[0]
    if not ob or ob.type != "MESH":
        raise ValueError("参照オブジェクトはメッシュであること")
    # Evaluate object/parent transforms before accessing world coordinates.
    chain = ob
    while chain:
        if chain.name not in bpy.context.scene.objects:
            bpy.context.scene.collection.objects.link(chain)
        chain = chain.parent
    bpy.context.view_layer.update()
    return ob


def release(ob):
    while ob:
        parent = ob.parent
        bpy.data.objects.remove(ob, do_unlink=True)
        ob = parent


def require_match(src, dst):
    if topology(src.data) != topology(dst.data):
        raise ValueError("頂点数・面順序・頂点インデックスが一致しないため、インデックス順の転送を拒否")


def transfer(cfg):
    dst = mesh(cfg["object"])
    src = external(cfg["donor"], cfg["donor_object"] or dst.name)
    require_match(src, dst)
    if dst.data.users != 1:
        raise ValueError("対象メッシュデータが共有されている")
    if (
        not src.data.shape_keys
        or not src.data.shape_keys.use_relative
        or (dst.data.shape_keys and not dst.data.shape_keys.use_relative)
    ):
        raise ValueError("相対シェイプキーが必要")
    keys = blocks(src)
    if not blocks(dst):
        dst.shape_key_add(name="Basis", from_mix=False)
    targets = blocks(dst)
    for name in cfg["keys"]:
        if name not in keys or keys[name] == keys[0] or name == targets[0].name:
            raise ValueError(f"使用可能なソースシェイプキーがない: {name}")
        if name in targets and not cfg["replace"]:
            raise FileExistsError(f"同名のシェイプキーがすでに存在する: {name}")
        donor = keys[name]
        if donor.vertex_group and donor.vertex_group not in dst.vertex_groups:
            raise ValueError(f"対象にシェイプキー用マスク頂点グループがない: {donor.vertex_group}")
        delta = world(src, donor.data) - world(src, donor.relative_key.data)
        if not np.isfinite(delta).all():
            raise ValueError("無効なシェイプ差分")
        key = targets.get(name) or dst.shape_key_add(name=name, from_mix=False)
        key.relative_key = targets[0]
        key.vertex_group = donor.vertex_group
        key.slider_min, key.slider_max = donor.slider_min, donor.slider_max
        out = transform(world(dst, targets[0].data) + delta, dst.matrix_world.inverted())
        key.data.foreach_set("co", out.astype(np.float32).ravel())
    release(src)
    dst.data.update()
    return dict(object=dst.name, keys=cfg["keys"], topology=topology(dst.data))


def garment(cfg):
    body, cloth = mesh(cfg["body"]), mesh(cfg["garment"])
    if cloth == body:
        raise ValueError("衣装と身体は別のオブジェクトであること")
    gap = number(cfg["max_gap"], 1e-7, 1000, "max_gap")
    src = external(cfg["reference"], body.name)
    require_match(src, body)

    def basis(ob):
        # Resolve body shape keys only. No pose, subdivision or topology-changing modifier.
        state = [(m, m.show_viewport) for m in ob.modifiers]
        try:
            for m, _ in state:
                m.show_viewport = False
            bpy.context.view_layer.update()
            view = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
            require_match(view, ob)
            return world(view)
        finally:
            for m, enabled in state:
                m.show_viewport = enabled
            bpy.context.view_layer.update()

    a, b = basis(src), basis(body)
    tri = np.array([list(t.vertices) for t in src.data.loop_triangles], dtype=int)
    tree = BVHTree.FromPolygons(a.tolist(), tri.tolist(), all_triangles=True)
    pts = world(cloth)
    hits = [tree.find_nearest(Vector(x)) for x in pts]
    if any(i is None or dist > gap for _, _, i, dist in hits):
        raise ValueError("一部の衣装頂点が初期許容距離を超えているため、レストポーズと max-gap を確認すること")
    ids = tri[[i for _, _, i, _ in hits]]
    near = np.array([list(v) for v, _, _, _ in hits])
    mats = np.concatenate([a[ids].transpose(0, 2, 1), np.ones((len(ids), 1, 3))], axis=1)
    weights = np.einsum("nij,nj->ni", np.linalg.pinv(mats), np.column_stack([near, np.ones(len(near))]))
    weights = weights.clip(0, 1)
    weights /= weights.sum(axis=1, keepdims=True)
    shift = np.einsum("ni,nij->nj", weights, (b - a)[ids])
    if not np.isfinite(shift).all():
        raise ValueError("無効な衣装変位")
    edit_vertices(cloth, lambda x: x + shift)
    if cfg["weights"]:
        rig = body.find_armature()
        if not rig or cloth.find_armature() not in (None, rig):
            raise ValueError("対象アーマチュアがないか、衣装が別のアーマチュアにバインドされている")
        names = {
            g.index: g.name
            for g in body.vertex_groups
            if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
        }
        groups = {
            i: cloth.vertex_groups.get(n) or cloth.vertex_groups.new(name=n) for i, n in names.items()
        }
        for g in cloth.vertex_groups:
            if g.name in rig.data.bones and rig.data.bones[g.name].use_deform:
                g.remove(list(range(len(pts))))
        for j, (face, w) in enumerate(zip(ids, weights)):
            v = {}
            for n, s in zip(face, w):
                for g in body.data.vertices[int(n)].groups:
                    if g.group in names:
                        v[g.group] = v.get(g.group, 0) + s * g.weight
            total = sum(v.values())
            if total <= 1e-7:
                raise ValueError(f"衣装頂点 {j} に転送可能なウェイトがない")
            for i, value in v.items():
                if value:
                    groups[i].add([j], float(value / total), "REPLACE")
        if not any(m.type == "ARMATURE" and m.object == rig for m in cloth.modifiers):
            cloth.modifiers.new("Body binding", "ARMATURE").object = rig
    release(src)
    return dict(
        object=cloth.name,
        vertices=len(pts),
        max_gap=max(h[-1] for h in hits),
        max_displacement=float(np.linalg.norm(shift, axis=1).max()),
        weights=cfg["weights"],
    )


def apply(cfg):
    op = cfg["command"]
    if op == "base-fit":
        return fit_body(cfg["params"])
    if op == "face-fit":
        return fit_face(cfg["params"])
    if op == "shape-transfer":
        return transfer(cfg)
    if op == "garment-fit":
        return garment(cfg)
    raise ValueError(op)
