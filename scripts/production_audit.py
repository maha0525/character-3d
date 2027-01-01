"""Observe editable topology and evaluated cost separately. No scene writes."""
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from math import isfinite
from time import perf_counter

import bpy
import bmesh
import numpy as np
from mathutils.bvhtree import BVHTree

from character_audit import evaluated_mesh, textures


def issues(ids):
    return {"count":len(ids), "examples":ids[:12]}


def face_islands(bm, selected):
    """Count shared-edge components. Contact, coincident points and loose edges do not join faces."""
    pending = {f for f in bm.faces if all(v.index in selected for v in f.verts)}
    if not pending:
        raise ValueError("--connected の選択範囲に完全な面がない。頂点グループの範囲を確認すること")
    starts = []
    for face in bm.faces:
        if face not in pending:
            continue
        starts.append(face.index)
        pending.remove(face)
        stack = [face]
        while stack:
            for edge in stack.pop().edges:
                for other in edge.link_faces:
                    if other in pending:
                        pending.remove(other)
                        stack.append(other)
    return starts


def topology(ob, cfg):
    region = ob.vertex_groups.get(cfg["region"]) if cfg["region"] else None
    if cfg["region"] and not region:
        raise ValueError(f"{ob.name} に頂点グループ {cfg['region']} がない")
    mesh = ob.data
    rig = ob.find_armature()
    deform = {g.index for g in ob.vertex_groups if rig and g.name in rig.data.bones
              and rig.data.bones[g.name].use_deform}
    selected = set()
    problems = defaultdict(list)
    counts = Counter()
    for v in mesh.vertices:
        if region and not any(g.group==region.index and g.weight>0 for g in v.groups):
            continue
        selected.add(v.index)
        if not all(map(isfinite,v.co)):
            problems["nonfinite"].append(v.index)
        if rig:
            w = [g.weight for g in v.groups if g.group in deform and g.weight>0]
            counts[len(w)] += 1
            if not w:
                problems["unweighted"].append(v.index)
            elif abs(sum(w)-1)>.001:
                problems["unnormalized"].append(v.index)
            if len(w)>cfg["influences"]:
                problems["over_limit"].append(v.index)
    if not selected:
        raise ValueError(ob.name+" に選択頂点がない")
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        poles, border = [], []
        for v in bm.verts:
            if v.index in selected:
                if not v.link_faces:
                    problems["loose"].append(v.index)
                elif not v.is_manifold:
                    problems["nonmanifold_vertex"].append(v.index)
                elif not v.is_boundary and len(v.link_edges)!=4:
                    poles.append(v.index)
        for e in bm.edges:
            if not any(v.index in selected for v in e.verts):
                continue
            if e.is_boundary:
                border.append(e.index)
            elif not e.is_manifold:
                problems["nonmanifold_edge"].append(e.index)
            elif not e.is_contiguous:
                problems["winding"].append(e.index)
        sizes = Counter()
        for f in bm.faces:
            if any(v.index in selected for v in f.verts):
                sizes[len(f.verts)] += 1
                if f.calc_area() <= 1e-14:
                    problems["zero_area"].append(f.index)
        if border and cfg["closed"]:
            problems["open_edge"] = border
        extra = {}
        if cfg.get("connected"):
            islands = face_islands(bm, selected)
            extra["face_islands"] = issues(islands)
            if len(islands) > 1:
                problems["disconnected"] = islands
        return dict(name=ob.name, region=cfg["region"], vertices=len(selected), face_sizes=dict(sizes),
                    boundary_edges=issues(border), interior_poles=issues(poles), influences=dict(counts),
                    armature=rig.name if rig else None, issues={k:issues(v) for k,v in problems.items()}, **extra)
    finally:
        bm.free()


def mesh_report(scene, cfg):
    if cfg["frame"] is not None:
        scene.frame_set(cfg["frame"])
    graph = bpy.context.evaluated_depsgraph_get()
    rows, materials, images, rigs, selected = [], set(), set(), set(), []
    for pat in cfg["only"]:
        if not any(o.type=="MESH" and fnmatchcase(o.name,pat) for o in scene.objects):
            raise ValueError("一致するメッシュがない: "+pat)
    for ob in scene.objects:
        if ob.type!="MESH" or (cfg["only"] and not any(fnmatchcase(ob.name,p) for p in cfg["only"])):
            continue
        row = topology(ob, cfg)
        rig = ob.find_armature()
        if rig:
            rigs.add(rig.data)
        obj = ob.evaluated_get(graph)
        with evaluated_mesh(obj, graph) as mesh:
            row["evaluated_vertices"] = len(mesh.vertices)
            row["triangles"] = len(mesh.loop_triangles)
            row["slots_used"] = len({p.material_index for p in mesh.polygons})
            for m in obj.material_slots:
                if m.material:
                    materials.add(m.material)
                    images.update(n.image for n,_ in textures(m.material, mesh) if n.image)
        rows.append(row)
        selected.append(ob)
    if not rows:
        raise ValueError("Mesh が選択されていない")
    totals = dict(triangles=sum(r["triangles"] for r in rows), materials=len(materials),
                  vertices=sum(r["evaluated_vertices"] for r in rows),
                  bones=sum(len(r.bones) for r in rigs), slots=sum(r["slots_used"] for r in rows),
                  texture_mib=sum(im.size[0]*im.size[1]*4 for im in images)/1048576)
    exceeded = {k:cfg["max_"+k] for k,v in totals.items()
                if cfg.get("max_"+k) is not None and v>cfg["max_"+k]}
    result = dict(objects=rows, frame=scene.frame_current, totals=totals, exceeded=exceeded,
                  passed=not exceeded and not any(r["issues"] for r in rows))
    if cfg.get("profile"):
        first,last = cfg["profile"]
        samples = []
        for f in range(first,last+1):
            begin = perf_counter()
            scene.frame_set(f)
            graph = bpy.context.evaluated_depsgraph_get()
            evaluated = perf_counter()
            for ob in selected:
                with evaluated_mesh(ob.evaluated_get(graph),graph):
                    pass
            samples.append([(evaluated-begin)*1000,(perf_counter()-evaluated)*1000])
        result["profile"] = dict(frames=len(samples), units="ms", columns=["scene","mesh"],
                                 median=np.median(samples,axis=0).tolist(),
                                 p95=np.percentile(samples,95,axis=0).tolist())
    return result


def motion_report(scene, cfg):
    rig = scene.objects.get(cfg["rig"])
    if not rig or rig.type!="ARMATURE":
        raise ValueError("シーン内のアーマチュアを指定すること")
    start,end = cfg["frames"] or [scene.frame_start,scene.frame_end]
    if end<=start or (cfg["loop"] and end-start<2):
        raise ValueError("有効なサンプリング区間が必要（ループは最低3フレーム）")
    if cfg["root"] and cfg["root"] not in rig.pose.bones:
        raise ValueError("ルートボーンが存在しない")
    contacts = []
    for n,a,b in cfg["contact"]:
        if n not in rig.pose.bones or not start<=a<b<=end:
            raise ValueError("接地ボーンまたは区間が無効: "+n)
        contacts.append(dict(bone=n,start=a,end=b,drift=0.,peak=a))
    pairs = []
    for a,b in cfg["pair"]:
        if a==b or any(not scene.objects.get(n) or scene.objects[n].type!="MESH" for n in (a,b)):
            raise ValueError("交差チェックには異なる2つのメッシュが必要")
        pairs.append(dict(objects=[a,b], frames=0, first=None))
    shapes = [o for o in scene.objects if o.type=="MESH" and o.find_armature()==rig and o.data.shape_keys]
    anim = rig.animation_data
    tracks = [dict(name=t.name,mute=t.mute,strips=[(s.name,s.frame_start,s.frame_end) for s in t.strips])
              for t in anim.nla_tracks] if anim else []
    snapshots, pins, path, prev = {}, {}, 0., None
    for frame in range(start,end+1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        obj = rig.evaluated_get(graph)
        world = obj.matrix_world
        bones = obj.pose.bones
        root = world @ bones[cfg["root"]].matrix if cfg["root"] else world
        pos = root.translation.copy()
        if prev is not None:
            path += (prev-pos).length
        prev = pos
        if frame in (start,start+1,end-1,end):
            state = {}
            offset = pos if cfg["loop"]=="travel" else pos*0
            for bone in bones:
                p,q,s = (world @ bone.matrix).decompose()
                state[bone.name] = (p-offset,q,s)
            values = {(o.name,k.name):k.value for o in shapes
                      for k in o.evaluated_get(graph).data.shape_keys.key_blocks}
            snapshots[frame] = pos,state,values
        for i,c in enumerate(contacts):
            if c["start"]<=frame<=c["end"]:
                head = world @ bones[c["bone"]].head
                drift = (head-pins.setdefault(i,head)).length
                if drift>c["drift"]:
                    c.update(drift=drift, peak=frame)
        trees = {}
        for pair in pairs:
            for name in pair["objects"]:
                if name not in trees:
                    other = scene.objects[name].evaluated_get(graph)
                    with evaluated_mesh(other,graph) as mesh:
                        trees[name] = BVHTree.FromPolygons([other.matrix_world@v.co for v in mesh.vertices],
                                                            [p.vertices[:] for p in mesh.polygons])
            a,b = pair["objects"]
            hit = trees[a].overlap(trees[b])
            if hit:
                pair["frames"] += 1
                if not pair["first"]:
                    pair["first"] = dict(frame=frame,faces=hit[:6])
    A,B,C,D = (snapshots[i] for i in (start,start+1,end-1,end))
    delta = D[0]-A[0]
    peaks = {}
    def record(key, name, value):
        if not isfinite(value):
            raise ValueError("モーションに非有限値が含まれている: "+name)
        if key not in peaks or value>peaks[key]["error"]:
            peaks[key] = dict(name=name,error=value)
    def turn(x,y):
        q = x.rotation_difference(y)
        return min(q.angle, abs(6.283185307179586-q.angle))
    for name in A[1]:
        a,b,c,d = [s[1][name] for s in (A,B,C,D)]
        record("position", name, (a[0]-d[0]).length)
        record("velocity", name, (b[0]-a[0]-d[0]+c[0]).length)
        record("scale", name, (a[2]-d[2]).length)
        record("angle", name, turn(a[1],d[1]))
        record("angular_step", name, turn(a[1].rotation_difference(b[1]),c[1].rotation_difference(d[1])))
    for k in A[2]:
        a,b,c,d = [s[2][k] for s in (A,B,C,D)]
        record("shape", "/".join(k),abs(a-d))
        record("shape_step", "/".join(k),abs(b-a-d+c))
    if cfg["loop"]=="travel":
        record("root_step", cfg["root"] or rig.name, (B[0]-A[0]-D[0]+C[0]).length)
    ok = not any(p["frames"] for p in pairs) and all(c["drift"]<=cfg["tolerance"] for c in contacts)
    if cfg["loop"]:
        ok &= all(p["error"]<=cfg["tolerance"] for p in peaks.values())
    return dict(samples=end-start+1, root=dict(delta=list(delta), distance=path),
                loop=dict(mode=cfg["loop"], peaks=peaks), contacts=contacts, intersections=pairs,
                tracks=tracks, active=anim.action.name if anim and anim.action else None, passed=ok)
