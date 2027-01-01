"""Rest-space reprojection and constrained weight fitting. Use from build/patch."""
from itertools import combinations
from math import isfinite

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def fit_weights(predicted, observed, limit=4):
    """predicted[pose, bone, xyz], observed[pose, xyz] in one space. Small local palette."""
    x,y = np.asarray(predicted,float), np.asarray(observed,float)
    if x.ndim!=3 or y.shape!=(len(x),3) or x.shape[2]!=3 or not 1<=x.shape[1]<=12 or not len(y):
        raise ValueError("各サンプルポーズの目標点と 1〜12 本の候補ボーン予測点が必要")
    if not 1<=limit<=4 or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("無効な影響ボーン数または座標")
    n = x.shape[1]
    mat = x.transpose(0,2,1).reshape(-1,n)
    best = None
    for count in range(1,min(n,limit)+1):
        for subset in combinations(range(n),count):
            # Eliminate the last coefficient to enforce sum(w) == 1.
            a = mat[:,subset]
            solved = np.linalg.lstsq(a[:,:-1]-a[:,[-1]], y.ravel()-a[:,-1],rcond=None)[0]
            w = np.r_[solved,1-solved.sum()]
            if w.min() < -1e-8:
                continue
            w = w.clip(0,1)
            w /= w.sum()
            error = np.linalg.norm(a@w-y.ravel())/np.sqrt(len(y))
            if best is None or error<best[0]-1e-10:
                out = np.zeros(n)
                out[list(subset)] = w
                best = float(error),out.tolist()
    return dict(rms=best[0],weights=best[1])


def layer_weights(ob, pairs):
    """Copy deform weights by construction correspondences (outer, lining). Preserve masks and UVs."""
    rig = ob.find_armature()
    if not rig or ob.mode != "OBJECT" or ob.data.users != 1:
        raise ValueError("オブジェクトモードで独立してリギングされた衣装パーツを選択すること")
    groups = {g.index:g for g in ob.vertex_groups if g.name in rig.data.bones and rig.data.bones[g.name].use_deform}
    points = ob.data.vertices
    edits = {}
    for source, target in pairs:
        if (not 0 <= source < len(points) or not 0 <= target < len(points)
                or target in edits or source == target):
            raise ValueError("表地と裏地の対応インデックスを確認すること")
        weights = {g.group:g.weight for g in points[source].groups if g.group in groups and g.weight>0}
        if not weights:
            raise ValueError(f"表地頂点 {source} に変形ウェイトがない")
        current = {g.group:g.weight for g in points[target].groups if g.group in groups}
        changes = {i:weights.get(i,0.) for i in weights.keys() | current.keys()
                   if abs(weights.get(i,0.)-current.get(i,0.))>1e-7}
        if any(groups[i].lock_weight for i in changes):
            raise ValueError("対応箇所にロック済みの変形ウェイトが含まれている")
        edits[target] = changes
    if not edits:
        raise ValueError("対応点が指定されていない")
    for target, changes in edits.items():
        for i, weight in changes.items():
            if weight>0:
                groups[i].add([target],weight,"REPLACE")
            else:
                groups[i].remove([target])
    return sum(bool(changes) for changes in edits.values())


def limit_weights(ob, limit=4, indices=None):
    """Normalize only deform groups, reserving space and weight for locked entries."""
    rig = ob.find_armature()
    if not rig or limit<1:
        raise ValueError("アーマチュアと正の影響ボーン数が必要")
    groups = {g.index:g for g in ob.vertex_groups if g.name in rig.data.bones and rig.data.bones[g.name].use_deform}
    updates = []
    for i in range(len(ob.data.vertices)) if indices is None else indices:
        pairs = [(g.weight,groups[g.group]) for g in ob.data.vertices[i].groups if g.group in groups and g.weight>0]
        locked = [w for w,g in pairs if g.lock_weight]
        free = sorted([(w,g) for w,g in pairs if not g.lock_weight], key=lambda t:-t[0])
        mass = 1-sum(locked)
        keep = free[:limit-len(locked)]
        if mass < -1e-6 or len(locked)>limit or (mass>1e-6 and not keep):
            raise ValueError(f"頂点 {i} に配分可能なウェイトがないか、ロック項目が上限を超過")
        total = sum(w for w,g in keep)
        for j,(w,g) in enumerate(free):
            updates.append((i,g,w*max(0,mass)/total if j<len(keep) else 0))
    for i,g,w in updates:
        if w:
            g.add([i],w,"REPLACE")
        else:
            g.remove([i])


def recover(source, target, *, gap, shapes=(), weights=True, source_group=None, limit=4, follow=False):
    """Map relative deltas and skin onto new topology, never replace target positions or UVs."""
    if source==target or target.data.users>1 or gap<=0 or not isfinite(gap):
        raise ValueError("独立した新メッシュと正の距離上限が必要")
    old,new = source.data,target.data
    keys = old.shape_keys
    if shapes and (not keys or not keys.use_relative):
        raise ValueError("相対シェイプキーが必要")
    if new.shape_keys:
        raise ValueError("対象メッシュに既存のシェイプキーがないこと")
    rig = source.find_armature()
    if weights and (not rig or target.find_armature() not in (None,rig)):
        raise ValueError("同一のアーマチュアが不足")
    for name in shapes:
        key = keys.key_blocks.get(name)
        if not key or key==keys.reference_key or key.relative_key!=keys.reference_key or key.vertex_group:
            raise ValueError("マスクなし・Basis 基準の独立表情のみ対応: "+name)
    old.calc_loop_triangles()
    points = [source.matrix_world@v.co for v in (keys.reference_key.data if keys else old.vertices)]
    allowed = None
    if source_group:
        idx = source.vertex_groups[source_group].index
        allowed = {v.index for v in old.vertices if any(g.group==idx and g.weight>0 for g in v.groups)}
    tris = [tuple(t.vertices) for t in old.loop_triangles if t.area>1e-14 and
            (allowed is None or all(i in allowed for i in t.vertices))]
    if not tris:
        raise ValueError("一致領域に利用可能な三角形がない")
    tree = BVHTree.FromPolygons(points,tris,all_triangles=True)
    unit = [Vector(v) for v in np.eye(3)]
    mapping = []
    for v in new.vertices:
        hit,normal,index,dist = tree.find_nearest(target.matrix_world@v.co)
        if index is None or dist>gap:
            raise ValueError(f"頂点 {v.index} が許容距離を超過")
        ids = tris[index]
        bary = barycentric_transform(hit,*(points[i] for i in ids),*unit)
        mapping.append((ids,bary,dist))
    if weights:
        groups = {g.index:g.name for g in source.vertex_groups if g.name in rig.data.bones
                  and rig.data.bones[g.name].use_deform}
        if any(g.name in rig.data.bones and rig.data.bones[g.name].use_deform for g in target.vertex_groups):
            raise ValueError("対象に既存の変形グループがある。未リギングの複製上で復元すること")
        created = {i:target.vertex_groups.new(name=n) for i,n in groups.items()}
        for j,(ids,bary,_) in enumerate(mapping):
            for i,w in zip(ids,bary):
                for g in old.vertices[i].groups:
                    if g.group in groups and w*g.weight>1e-8:
                        created[g.group].add([j],w*g.weight,"ADD")
        if not target.find_armature():
            target.modifiers.new("Restored skin","ARMATURE").object = rig
        limit_weights(target,limit)
    if shapes:
        transform = target.matrix_world.inverted().to_3x3() @ source.matrix_world.to_3x3()
        target.shape_key_add(name="Basis",from_mix=False)
        for name in shapes:
            src = keys.key_blocks[name]
            dst = target.shape_key_add(name=name,from_mix=False)
            dst.slider_min,dst.slider_max = src.slider_min,src.slider_max
            if follow:
                driver = dst.driver_add("value").driver
                driver.type = "AVERAGE"
                var = driver.variables.new()
                var.type = "SINGLE_PROP"
                channel = var.targets[0]
                channel.id_type = "KEY"
                channel.id = keys
                channel.data_path = src.path_from_id("value")
            for j,(ids,bary,_) in enumerate(mapping):
                delta = sum(((src.data[i].co-keys.reference_key.data[i].co)*w for i,w in zip(ids,bary)),Vector())
                dst.data[j].co = new.vertices[j].co + transform@delta
    return dict(vertices=len(mapping),max_gap=max(d for _,_,d in mapping),shapes=list(shapes))
