"""Read evaluated heads and deform bound Blender data without changing topology."""
from pathlib import Path
import io
import base64
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from .geometry import arc, length, unit, ease
from .cli import selected


def target(name, kinds):
    obj = bpy.data.objects.get(name)
    if not obj or obj.type not in kinds:
        raise ValueError(f"{kinds} オブジェクトが見つからない: {name}")
    return obj


def units():
    return 1000.*bpy.context.scene.unit_settings.scale_length


def world(obj, xyz):
    mat = np.array(obj.matrix_world)
    return (xyz@mat[:3,:3].T+mat[:3,3])*units()


def local_delta(obj, xyz):
    return (xyz/units())@np.array(obj.matrix_world.inverted())[:3,:3].T


def get(data, prop, width=3):
    x = np.empty(len(data)*width,np.float32)
    data.foreach_get(prop,x)
    return x.reshape(-1,width).astype(float)


def put(data, prop, x):
    data.foreach_set(prop,np.ascontiguousarray(x,dtype=np.float32).ravel())


def head_geometry(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        p = world(evaluated,get(mesh.vertices,"co"))
        tree = BVHTree.FromPolygons(p.tolist(),[list(f.vertices) for f in mesh.polygons])
    finally:
        evaluated.to_mesh_clear()
    return p, tree


def analyze(job):
    obj = target(job["head"],("MESH",))
    if job.get("collection"):
        names=job["collection"]
        cols=[bpy.data.collections.get(k) for k in (names if isinstance(names,list) else [names])]
        if not all(cols) or len(set(cols))!=len(cols) or not any(obj.name in c.all_objects for c in cols):
            raise ValueError("表示用コレクションが不足・重複しているか、対象ヘッドメッシュを含んでいない")
    p,tree = head_geometry(obj)
    low,high = p.min(0),p.max(0)
    c,r = (low+high)*.5,(high-low)*.5
    if min(r)<=0 or max(r)/min(r)>3.5:
        raise ValueError("独立した厚みのある頭部メッシュを指定すること")
    theta,phi = np.meshgrid(np.arange(96)*np.pi/48,np.arange(49)*np.pi/48)
    dirs = np.stack([np.sin(theta)*np.sin(phi),-np.cos(theta)*np.sin(phi),np.cos(phi)],-1)*r
    grid = np.ones(theta.shape)
    misses = 0
    for idx in np.ndindex(theta.shape):
        d = dirs[idx]
        # Cast from outside to take the outer skin when the head includes a mouth cavity.
        hit = tree.ray_cast(c+2.5*d,-d,2.38*float(length(d)))[0]
        if hit is None:
            misses += 1
        else:
            grid[idx] = length((np.array(hit)-c)/r)
    eyes = {}
    for name in job.get("eyes",[]):
        eye = target(name,("MESH",))
        ev = eye.evaluated_get(bpy.context.evaluated_depsgraph_get())
        pts = world(ev,get(ev.data.vertices,"co"))
        a,b = pts.min(0),pts.max(0)
        eyes[name] = dict(center=((a+b)/2).tolist(),radii=((b-a)[[0,2]]*.5).tolist())
    h = dict(center=c.tolist(),radii=r.tolist(),eyes=eyes,
             landmarks={"chin":p[np.argmin(p[:,2])].tolist(),"crown":p[np.argmax(p[:,2])].tolist()},
             coverage=round(1-misses/grid.size,5),surface=grid.round(6).tolist())
    return dict(head=h,vertices=len(p),missing_rays=misses,scale_mm=units())


def paths(obj):
    if obj.type=="CURVES":
        data = obj.data
        counts = [c.points_length for c in data.curves]
        if len(set(counts))!=1:
            raise ValueError("各ストランドのサンプル数が一致する CURVES を選択すること")
        return world(obj,get(data.position_data,"vector").reshape(len(counts),-1,3))
    rows = []
    for sp in obj.data.splines:
        if sp.use_cyclic_u:
            raise ValueError("ガイドラインは非閉曲線にすること")
        points = sp.bezier_points if sp.type=="BEZIER" else sp.points
        rows.append(np.array([v.co[:3] for v in points]))
    if len(set(map(len,rows)))!=1:
        raise ValueError("ガイドラインのサンプル数が一致しない")
    return world(obj,np.array(rows))


def capture(job):
    obj = target(job["object"],("CURVES","CURVE","MESH"))
    if obj.type=="MESH":
        if not job.get("guide") or not (job.get("group") or job.get("radius")):
            raise ValueError("メッシュバインドには --guide および --group または --radius が必要")
        if job.get("group") and job["group"] not in obj.vertex_groups:
            raise ValueError("頂点グループが存在しない")
        if job.get("radius") is not None and job["radius"]<=0:
            raise ValueError("バインド半径は正の値にすること")
        if job.get("rows"):
            raise ValueError("メッシュバインドでは --rows を指定できない")
        guide = target(job["guide"],("CURVE","CURVES"))
        data = paths(guide)
        if len(data)!=1:
            raise ValueError("メッシュバインドにはガイドライン1本が必要")
    else:
        if any(job.get(k)!=None for k in ("guide","group","radius")):
            raise ValueError("guide・group・radius はメッシュ専用")
        data = paths(obj)
    ids = selected(job["rows"],len(data))
    buf = io.BytesIO()
    np.save(buf,data[ids],allow_pickle=False)
    return dict(paths=base64.b64encode(buf.getvalue()).decode("ascii"),
                binding=dict(kind=obj.type,object=obj.name,indices=ids,rows=len(data),
                             guide=job.get("guide"),group=job.get("group"),radius=job.get("radius"),
                             vertex_count=len(obj.data.vertices) if obj.type=="MESH" else None))


def nearest(p, guide, delta):
    """Project onto line segments in blocks. Interpolate guide displacement in rest space."""
    ab = np.diff(guide,axis=0)
    denom = np.maximum((ab*ab).sum(1),1.e-12)
    out = np.zeros_like(p)
    dist = np.empty(len(p))
    for i in range(0,len(p),512):
        block = p[i:i+512]
        rel = block[:,None]-guide[None,:-1]
        t = np.clip((rel*ab).sum(-1)/denom,0,1)
        d = length(rel-t[:,:,None]*ab)
        k = d.argmin(1)
        idx = np.arange(len(k))
        dist[i:i+len(k)] = d[idx,k]
        out[i:i+len(k)] = delta[k]+t[idx,k,None]*(delta[k+1]-delta[k])
    return out,dist


def make_local(obj):
    if obj.library:
        raise ValueError(f"{obj.name} は外部リンクオブジェクト。ローカル編集可能なオブジェクトを使用すること")
    if obj.data.users>1 or obj.data.library:
        obj.data = obj.data.copy()


def modify_curve(obj, before, after):
    make_local(obj)
    delta = local_delta(obj,after-before)
    if obj.type=="CURVES":
        data = obj.data
        coords = get(data.position_data,"vector").reshape(delta.shape)
        coords += delta
        put(data.position_data,"vector",coords)
        direction = data.attributes.get("129 · Direction")
        if direction:
            put(direction.data,"vector",unit(np.gradient(coords,axis=1)))
    else:
        for sp,disp in zip(obj.data.splines,delta):
            if sp.type=="BEZIER":
                for v,d in zip(sp.bezier_points,disp):
                    handles = np.array([v.co[:],v.handle_left[:],v.handle_right[:]])+d
                    v.co,v.handle_left,v.handle_right = handles
            else:
                for v,d in zip(sp.points,disp):
                    v.co = (*(np.array(v.co[:3])+d),v.co[3])
    obj.data.update_tag()


def partners(obj, p, q):
    """Nyxie: sampled copy, paired rest/edit controls and guide arclength attribute."""
    tag = obj.get("编号")
    if not tag or obj.name!="纯发丝 · "+tag:
        return []
    trace = target("走向 · "+tag,("CURVES",))
    baseline = paths(trace)
    # Each sampled curve must have an unambiguous source by geometric match.
    ids = []
    for line in baseline:
        j = int(np.argmin(((p-line)**2).sum(axis=(1,2))))
        if np.max(abs(p[j]-line))>.005:
            raise ValueError("サンプリング軌跡とヘアストランドが一致しないため未書き込み")
        ids.append(j)
    modify_curve(trace,baseline,baseline+(q-p)[ids])
    mid = int(ids[-1]+1)//2
    sl = slice(max(mid-2,0),mid+3)
    a = p[sl].mean(0)
    b = q[sl].mean(0)
    if abs(a-b).max()>1e-8:
        for stem in ("引导 · ","初始 · "):
            ctrl = target(stem+tag,("CURVE",))
            make_local(ctrl)
            pts = ctrl.data.splines[0].bezier_points
            handles = np.array([[v.co[:],v.handle_left[:],v.handle_right[:]] for v in pts])
            off,_ = nearest(world(ctrl,handles).reshape(-1,3),a,b-a)
            for v,row in zip(pts,handles+local_delta(ctrl,off.reshape(handles.shape))):
                v.co,v.handle_left,v.handle_right = row
            ctrl.data.update_tag()
        for o in (trace,obj):
            attr = o.data.attributes.get("lock_s")
            if attr:
                put(attr.data,"value",np.interp(get(attr.data,"value",1).ravel(),arc(a),arc(b)))
                o.data.update_tag()
    return [trace.name,"引导 · "+tag,"初始 · "+tag]


def bind_output(model, raw):
    info = model.spec["binding"]
    obj = target(info["object"],(info["kind"],))
    ids = info["indices"]
    guide = obj if obj.type!="MESH" else target(info["guide"],("CURVE","CURVES"))
    src = paths(guide)
    if (len(src)!=info["rows"] or src[ids].shape!=raw.shape or
            np.max(np.abs(src[ids]-raw))>.0002):
        raise ValueError("バインド元の座標が変更されているため再バインドが必要")
    q = src.copy()
    q[ids] = model.locks[info["id"]].paths()
    touched = [obj.name]
    changed = 0
    if obj.type=="MESH":
        if len(obj.data.vertices)!=info["vertex_count"]:
            raise ValueError("バインド元のメッシュトポロジが変更されている")
        make_local(obj)
        mesh = obj.data
        base = get(mesh.vertices,"co")
        offset, dist = nearest(world(obj,base),raw[0],q[0]-raw[0])
        if info.get("group"):
            group = obj.vertex_groups[info["group"]].index
            weights = [next((g.weight for g in v.groups if g.group==group),0.) for v in mesh.vertices]
            offset *= np.array(weights)[:,None]
        if info.get("radius"):
            offset *= ease(1-dist/info["radius"])[:,None]
        offset = local_delta(obj,offset)
        changed = int(np.count_nonzero(length(offset)>1.e-10))
        if not changed and abs(q-src).max()>1.e-7:
            raise ValueError("選択した頂点グループまたは半径内に移動する頂点がない")
        if mesh.shape_keys:
            for block in mesh.shape_keys.key_blocks:
                put(block.data,"co",get(block.data,"co")+offset)
        put(mesh.vertices,"co",base+offset)
        mesh.update()
        touched.append(guide.name)
    elif obj.type=="CURVES":
        touched.extend(partners(obj,src,q))
    modify_curve(guide,src,q)
    bpy.context.view_layer.update()
    error = float(abs(paths(guide)-q).max())
    checked = False
    if guide.type=="CURVES" and guide.name in bpy.context.view_layer.objects:
        ev = guide.evaluated_get(bpy.context.evaluated_depsgraph_get())
        out = paths(ev)
        if out.shape!=q.shape:
            raise ValueError("モディファイアによりサンプリングトポロジが変化したためバインド出力を検証できない")
        error = max(error,float(abs(out-q).max()))
        checked = True
    if error>.05:
        raise ValueError(f"バインド結果が目標から {error:.4f} mm ずれている。モディファイアを確認すること")
    return dict(touched=touched,vertices_moved=changed,guide_error_mm=error,evaluated=checked)
