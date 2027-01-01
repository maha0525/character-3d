"""Evaluate short pose probes against actual evaluated geometry. No saved keyframes."""

import math
import bpy
import numpy as np
from mathutils import Matrix
from base_assets import blocks, mesh, world, topology


def number(value, lo, hi, label):
    if type(value) not in (float, int) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{label} は {lo} から {hi} の範囲内であること")
    return value


def fields(data, allowed):
    if not isinstance(data, dict) or set(data) - set(allowed):
        raise ValueError(f"パラメータはオブジェクトであること。許可フィールド: {allowed}")


def set_keys(ob, values):
    if not isinstance(values, dict):
        raise ValueError("シェイプキーパラメータは名称から数値へのマッピングであること")
    keys = blocks(ob)
    for name, value in values.items():
        if name not in keys or keys[name] == keys[0]:
            raise ValueError(f"{ob.name} のシェイプキーが存在しないか基準キーである: {name}")
        key = keys[name]
        key.value = number(value, key.slider_min, key.slider_max, name)


def sample(ob):
    evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = evaluated.data
    p = world(evaluated)
    if not np.isfinite(p).all():
        raise ValueError(f"{ob.name} の変形座標に異常がある")
    edges = np.empty((len(m.edges), 2), np.int32)
    m.edges.foreach_get("vertices", edges.ravel())
    size = np.linalg.norm(p[edges[:, 0]] - p[edges[:, 1]], axis=1)
    return p, edges, size


def evaluate(recipe, draw=None, reference=None, capture=None):
    fields(recipe, ["tests", "max_p99", "min_move"])
    limit = number(recipe.get("max_p99", 3), 1, 10000, "max_p99")
    minimum = number(recipe.get("min_move", 1e-6), 0, 100, "min_move")
    if not recipe.get("tests") or not isinstance(recipe["tests"], list):
        raise ValueError("少なくとも1つの変形テストを指定すること")
    result = []
    for idx, case in enumerate(recipe["tests"]):
        fields(case, ["object", "name", "keys", "bones", "companions"])
        ob = mesh(case["object"])
        before, edges, size = sample(ob)
        siblings = [mesh(x) for x in case.get("companions", [])]
        backup = [(k, k.value) for item in [ob, *siblings] for k in blocks(item)]
        matrices = []
        try:
            for subject in [ob, *siblings]:
                set_keys(subject, case.get("keys", {}))
            for name, angles in case.get("bones", {}).items():
                arm = ob.find_armature()
                if not arm or name not in arm.pose.bones or len(angles) != 3:
                    raise ValueError(f"{ob.name} にボーンが見つからないか回転パラメータが不正: {name}")
                b = arm.pose.bones[name]
                matrices.append((b, b.matrix_basis.copy()))
                rot = Matrix.Identity(4)
                for value, axis in zip(angles, "XYZ"):
                    rot = rot @ Matrix.Rotation(math.radians(number(value, -180, 180, axis)), 4, axis)
                b.matrix_basis = b.matrix_basis @ rot
            bpy.context.view_layer.update()
            after, e2, new = sample(ob)
            if before.shape != after.shape or not np.array_equal(edges, e2):
                raise ValueError("評価中に頂点またはトポロジ接続が変化した")
            delta = np.linalg.norm(after - before, axis=1)
            moved = delta > minimum
            active = (size > 1e-7) & moved[edges].any(axis=1)
            ratio = new[active] / size[active]
            p99 = float(np.percentile(ratio, 99)) if ratio.size else None
            row = dict(
                name=case.get("name", str(idx)),
                object=ob.name,
                moved=int(moved.sum()),
                max_displacement=float(delta.max()),
                p99_edge_ratio=p99,
                collapsed=int((ratio < 0.01).sum()),
                over_limit=int((ratio > limit).sum()),
                passed=bool(moved.any() and p99 is not None and p99 <= limit),
            )
            if capture is not None or reference is not None:
                all_ratios = np.divide(new, size, out=np.ones_like(size), where=size > 1e-7)
                if capture is not None:
                    capture.append((topology(ob.data), edges, all_ratios, float(delta.max())))
                else:
                    key, ref_edges, ref_ratio, ref_move = reference[idx]
                    if key != topology(ob.data) or not np.array_equal(edges, ref_edges):
                        raise ValueError("基準と候補版のメッシュ接続関係が異なる")
                    worse = (all_ratios > limit) & (all_ratios > ref_ratio * 1.1)
                    collapsed = (all_ratios < 0.01) & (ref_ratio >= 0.01)
                    row.update(
                        worse_over_limit=int(worse.sum()),
                        new_collapsed=int(collapsed.sum()),
                        baseline_max_move=ref_move,
                        regression_free=bool(
                            not worse.any()
                            and not collapsed.any()
                            and delta.max() > minimum
                            and delta.max() >= 0.5 * ref_move
                        ),
                    )
            result.append(row)
            if draw:
                draw(idx, ob, siblings)
        finally:
            for k, v in backup:
                k.value = v
            for b, m in matrices:
                b.matrix_basis = m
            bpy.context.view_layer.update()
    return dict(
        tests=result,
        passed=all(t["passed"] for t in result),
        regression_free=all(t["regression_free"] for t in result) if reference is not None else None,
        scope="実変位と影響を受けたエッジ長倍率を計測する。表情の見栄え、めり込み、ウェイトの美しさは判定しない",
    )
