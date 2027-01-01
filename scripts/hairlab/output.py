"""Blender scene creation, linked context, geometry audit and reproducible views."""
import json
import math
import os
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np
from .engine import Design, merge
from .geometry import length, arc
from .binding import units, target, bind_output, head_geometry, world, get
from .mesh import generate, surface_data


def context_objects(ctx,scene,mounts):
    if not ctx:
        return
    src = str(Path(ctx["source"]).resolve(strict=True))
    name = ctx.get("collection")
    with bpy.data.libraries.load(src,link=True) as (catalog,data):
        if name:
            # Blender replaces entries in this list with live Collection IDs
            # on exit. Keep the JSON document a list of names.
            names=list(name) if isinstance(name,list) else [name]
            if not set(names)<=set(catalog.collections):
                raise ValueError(f"参照コレクションが不足している: {set(names)-set(catalog.collections)}")
            data.collections=names
        else:
            names=[ctx["object"],*ctx.get("eyes",[])]
            if not set(names)<=set(catalog.objects):
                raise ValueError(f"参照オブジェクトが不足している: {names}")
            data.objects=names
    if name:
        for col in data.collections:
            if col.name not in mounts:
                scene.collection.children.link(col)
                continue
            if ctx["object"] in col.all_objects:
                raise ValueError("アクセサリは独立したコレクションにすること。頭部モデルは移動できない")
            pin=bpy.data.objects.new("Hair · "+col.name,None)
            pin.instance_type="COLLECTION"
            pin.instance_collection=col
            pin["HairLab.mount"]=col.name
            scene.collection.objects.link(pin)
    else:
        for o in data.objects:
            scene.collection.objects.link(o)
    bpy.context.view_layer.update()


def fit_mounts(scene,model):
    """Move each linked accessory as a unit. Cast through its projected footprint."""
    report={}
    for pin in scene.objects:
        key=pin.get("HairLab.mount")
        if not key or key not in model.cfg["mounts"]:
            continue
        opt=model.cfg["mounts"][key]
        col=pin.instance_collection
        samples=[world(obj,get(obj.data.vertices,"co")) for obj in col.all_objects
                 if obj.type=="MESH" and not obj.hide_render and len(obj.data.vertices)]
        if not samples:
            raise ValueError(f"アクセサリ {key} に可視メッシュがない")
        from mathutils import Matrix
        center=Vector(np.concatenate(samples).mean(0)/units())
        transform=(Matrix.Translation(center) @ Matrix.Rotation(math.radians(opt.get("tilt_deg",0)),4,"X")
                   @ Matrix.Translation(-center))
        transform.translation+=Vector((opt.get("x_mm",0),0,opt.get("z_mm",0)))/units()
        p=np.concatenate(samples)@np.array(transform)[:3,:3].T+np.array(transform.translation)*units()
        low,high=p.min(0),p.max(0)
        vertices,faces=[],[]
        for lock in model.locks.values():
            rings=lock.rings(model.cfg["sides"])
            if any(rings[:,:,i].max()<low[i] or rings[:,:,i].min()>high[i] for i in (0,2)):
                continue
            v,f,_=surface_data(lock,model.cfg["sides"])
            base=len(vertices)
            faces.extend(tuple(base+i for i in row) for row in f)
            vertices.extend(v.tolist())
        if not vertices:
            raise ValueError(f"{key} が髪型を覆っていない")
        tree=BVHTree.FromPolygons(vertices,faces)
        start=min(q[1] for q in vertices)-1.
        depths=[]
        hits=0
        for part in np.split(p,np.cumsum([len(q) for q in samples[:-1]])):
            shifts=[]
            for x,y,z in part:
                hit=tree.ray_cast((x,start,z),(0,1,0))[0]
                if hit is not None:
                    shifts.append(hit.y-y)
            if shifts:
                hits+=len(shifts)
                depths.append(float(np.quantile(shifts,.04)))
        if not depths:
            raise ValueError(f"{key} の正面投影が髪束にヒットしない")
        # Account for small pendants even when the main clip is much denser.
        shift=min(depths)-opt.get("gap_mm",.4)
        transform.translation.y+=shift/units()
        pin.matrix_world=transform @ Matrix.Translation(col.instance_offset)
        report[key]=dict(depth_shift_mm=round(shift,3),hits=hits)
    return report


def setup(model,scene,only=None,stage="styled"):
    h = model.head
    items = [o for k,o in model.locks.items() if not only or k in only]
    points = np.concatenate([obj.points for obj in items])
    a,b = points.min(0),points.max(0)
    if stage!="cut" and not only and (model.spec.get("context") or not model.spec.get("binding")):
        a = np.minimum(a,np.array(h["center"])-h["radii"])
        b = np.maximum(b,np.array(h["center"])+h["radii"])
    center = (a+b)*.5
    span = 1.19*max(b-a)+max(max(obj.profile[:,0]) for obj in items)*1.8
    if stage!="cut" and not only and model.cfg["style"]=="layered_bob":
        center[0]=h["center"][0]
        if stage=="straight":
            # The ears still extend above the roots after the tuft is combed down.
            b[2]=max(b[2],h["center"][2]+h["radii"][2]*1.65)
            center[2]=(a[2]+b[2])*.5
        span=max(1.12*max(b[0]-a[0],b[2]-a[2]),4.20*h["radii"][0])
    scene["HairLab.center"] = center.tolist()
    scene["HairLab.span"] = float(span)
    scene.world = bpy.data.worlds.new("Hair · pearl")
    w = scene.world
    w.use_nodes = True
    nodes = w.node_tree.nodes
    bg = next(n for n in nodes if n.type=="BACKGROUND")
    bg.inputs[0].default_value = (.73,.77,.94,1)
    bg.inputs[1].default_value = .46
    camera_bg = nodes.new("ShaderNodeBackground")
    camera_bg.inputs[0].default_value = (.86,.835,.925,1)
    portrait=model.cfg["finish"].get("portrait",False)
    if model.cfg["finish"]:
        camera_bg.inputs[0].default_value = (*model.cfg["finish"]["background"],1)
        camera_bg.inputs[1].default_value=1.0 if portrait else 5.0
    if portrait:
        bg.inputs[0].default_value=(1.,1.,1.,1.)
        bg.inputs[1].default_value=.59
    ray = nodes.new("ShaderNodeLightPath")
    mix = nodes.new("ShaderNodeMixShader")
    links = w.node_tree.links
    links.new(ray.outputs["Is Camera Ray"],mix.inputs[0])
    links.new(bg.outputs[0],mix.inputs[1])
    links.new(camera_bg.outputs[0],mix.inputs[2])
    links.new(mix.outputs[0],next(n for n in nodes if n.type=="OUTPUT_WORLD").inputs[0])
    lights=[
        ("Key",(-.85,-1.05,1.4),9.5,(1,.90,.86)),
        ("Pearl",(.78,-.8,.56),4.6,(.71,.76,1.)),
        ("Edge",(.65,.88,1.),14.,(1,.87,.96))]
    if portrait:
        # Match the neutral three-sun lighting of the Nyxie portrait scene.
        lights=[("Key",(-.4,-.6,.7),1.62,(1,1,1)),("Pearl",(.8,-.6,.36),.45,(1,1,1)),
                ("Edge",(.3,.8,.6),1.30,(1,1,1))]
        sun=model.cfg["finish"]["sun"]
        if sun:
            lights=[("Key",(-.52,-.62,.81),1.62+.33*sun,(1.,1-.086*sun,1-.16*sun)),
                    ("Pearl",(.8,-.65,.36),.45+.29*sun,(1-.32*sun,1-.20*sun,1.)),
                    ("Edge",(-.69,.36,.38),1.30+1.35*sun,(1.,1-.16*sun,1-.24*sun)),
                    ("Sky",(.54,.86,.18),.85*sun,(.60,.69,1.))]
    for name,offset,power,color in lights:
        lamp=bpy.data.lights.new("Hair · "+name,"SUN" if portrait else "AREA")
        if portrait:
            lamp.angle=math.radians({"Key":22,"Pearl":25,"Edge":20,"Sky":34}[name])
            lamp.energy=power
        else:
            lamp.shape="DISK"
            lamp.size=span*.96/units()
            lamp.energy=power*(span/units()/.4)**2
        lamp.color=color
        ob=bpy.data.objects.new(lamp.name,lamp)
        scene.collection.objects.link(ob)
        ob.location=(center+np.array(offset)*span)/units()
        ob.rotation_euler=(-Vector(offset)).to_track_quat("-Z","Y").to_euler()
    cam = bpy.data.cameras.new("Hair · Orthographic")
    cam.type="ORTHO"
    cam.ortho_scale=span/units()
    cam.clip_start=.001
    cam.clip_end=max(100,span/units()*8)
    scene.camera=bpy.data.objects.new(cam.name,cam)
    scene.collection.objects.link(scene.camera)
    aim(scene,"front")
    scene.render.engine="CYCLES"
    scene.render.resolution_x=scene.render.resolution_y=960
    scene.render.resolution_percentage=100
    scene.cycles.samples=24
    scene.cycles.use_denoising=True
    scene.cycles.max_bounces=4
    scene.view_settings.view_transform="Standard" if portrait else "AgX"
    scene.view_settings.look="None" if portrait else "AgX - Medium High Contrast"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                space=area.spaces.active
                space.overlay.show_overlays=False
                space.shading.color_type="MATERIAL"
                space.region_3d.view_distance=cam.ortho_scale*1.25
                space.region_3d.view_location=center/units()
                space.region_3d.view_perspective="CAMERA"


def aim(scene,view):
    angle=math.radians({"front":0,"three":42,"side":90,"left":-90,"top":0,"back":180,
                        "rear-three":138,"three-left":-42,"rear-three-left":-138}.get(view,view))
    offset=Vector((0,0,1)) if view=="top" else Vector((math.sin(angle),-math.cos(angle),0.))
    cam=scene.camera
    cam.location=Vector(scene["HairLab.center"])/units()+offset*scene["HairLab.span"]*2.8/units()
    cam.rotation_euler=(0.,0.,0.) if view=="top" else (-offset).to_track_quat("-Z","Y").to_euler()


def render(scene,job):
    out = Path(job["out"])
    views = job["views"]
    files = [out if len(views)==1 else out.with_name(f"{out.stem}-{i+1:02}-{v if isinstance(v,str) else round(v,2)}.png")
             for i,v in enumerate(views)]
    for f in files:
        if f.exists():
            raise FileExistsError(f)
    scene.render.engine="CYCLES"
    scene.cycles.samples=job["samples"]
    scene.cycles.use_denoising=True
    scene.render.resolution_x=scene.render.resolution_y=job["size"]
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    scene.render.use_border=False
    scene.render.use_overwrite=False
    scene.render.use_persistent_data=True
    if os.getenv("HAIRLAB_DEVICE","").upper()=="CPU":
        scene.cycles.device="CPU"
        scene.render.threads_mode="FIXED"
        scene.render.threads=min(8,os.cpu_count() or 1)
    elif "cycles" in bpy.context.preferences.addons:
        prefs=bpy.context.preferences.addons["cycles"].preferences
        for api in ("OPTIX","CUDA"):
            try:
                devices=prefs.get_devices_for_type(api)
                if any(d.type==api for d in devices):
                    prefs.compute_device_type=api
                    for d in devices:
                        d.use=d.type==api
                    scene.cycles.device="GPU"
                    break
            except (TypeError,RuntimeError):
                continue
    for v,f in zip(views,files):
        aim(scene,v)
        scene.render.filepath=str(f)
        bpy.ops.render.render(scene=scene.name,write_still=True)
        if not f.is_file():
            raise RuntimeError(f"出力ファイルが生成されなかった: {f}")
    return dict(previews=list(map(str,files)),views=views)


def fit_head(model,job):
    """Adapt only intersecting independent locks; verify descendants on each pass."""
    ctx = model.spec["context"]
    tree = head_geometry(target(ctx["object"],("MESH",)))[1]
    mode = job["mode"]
    cap = job["limit"]
    def contacts(design):
        hits = []
        for key,obj in design.locks.items():
            p,f,_ = surface_data(obj,design.cfg["sides"],mode=="cards")
            if (p.min(0)>high).any() or (p.max(0)<low).any():
                continue
            candidate = BVHTree.FromPolygons(p.tolist(),f)
            pairs = tree.overlap(candidate)
            if pairs:
                rows = [j for _,i in pairs for j in f[i]]
                width = 5 if mode=="cards" else design.cfg["sides"]
                s = arc(obj.points)
                hits.append(dict(lock=key,contacts=len(pairs),
                                 interval=[float(s[min(rows)//width]),float(s[max(rows)//width])]))
        return hits
    h=model.head
    high=np.array(h["center"])+h["radii"]
    low=np.array(h["center"])-h["radii"]
    change = {}
    initial = hits = contacts(model)
    trial = model
    distance = 0.
    for step in range(10):
        if not hits:
            break
        moved = set()
        for contact in hits:
            key = contact["lock"]
            # A branch inherits the root placement from its independent parent.
            while model.locks[key].parent:
                key=model.locks[key].parent
            if key in moved:
                continue
            moved.add(key)
            old = trial.spec["locks"].get(key,{})
            gap = old.get("clearance_mm",model.cfg["clearance_mm"])
            change[key] = dict(fit=True,clearance_mm=gap+min(1.5,cap/5))
        trial = Design(merge(model.spec,{"locks":change}))
        distance = max(float(length(obj.points-model.locks[k].points).max()) for k,obj in trial.locks.items())
        if distance>cap+1e-6:
            return dict(ok=False,reason="調整が指定最大移動量を超える",before=initial,remaining=hits,required_mm=distance)
        hits = contacts(trial)
    return dict(ok=not hits,before=initial,remaining=hits,max_move_mm=distance,updates=change)


def audit(scene,model,items):
    """Triangle overlap tests on solid/card surfaces, not broad-phase boxes."""
    ctx = model.spec.get("context")
    head = head_geometry(target(ctx["object"],("MESH",)))[1] if ctx else None
    trees,contacts,intersections,bad = [],[],[],[]
    tails,late={},[]
    for ob in items:
        if ob.type!="MESH" or not ob.get("hair_id"):
            continue
        p,tree=head_geometry(ob)
        k=ob["hair_id"]
        ob.data.calc_loop_triangles()
        tri=np.array([t.vertices[:] for t in ob.data.loop_triangles])
        a,b,c = p[tri].transpose(1,0,2)
        degenerate=int((np.linalg.norm(np.cross(b-a,c-a),axis=-1)<1.e-9).sum())
        if degenerate:
            bad.append([k,degenerate])
        if head:
            pairs = head.overlap(tree)
            if pairs:
                contacts.append([k,len(pairs)])
        low,high=p.min(0),p.max(0)
        # Compare only the free ends of both locks. Shared roots and the
        # embedded sections of branches intentionally touch their neighbours.
        if k in model.locks and ob.get("hair_part") in ("solid","card"):
            t=arc(model.locks[k].points)
            cols=4 if ob["hair_part"]=="card" else model.cfg["sides"]
            tails[k]=(int(np.searchsorted(t,.70))*cols,(len(t)-1)*cols)
        for other,lo,hi,prior in trees:
            if (lo>high).any() or (low>hi).any():
                continue
            hits = prior.overlap(tree)
            if hits:
                intersections.append([other,k,len(hits)])
                if k in tails and other in tails:
                    a0,a1=tails[other]
                    b0,b1=tails[k]
                    if any(a0<=i<a1 and b0<=j<b1 for i,j in hits):
                        late.append([other,k])
        trees.append((k,low,high,tree))
    # A forelock can have a good silhouette yet float above the scalp. Report
    # components separately because a fully nested lock has no triangle crossing.
    neighbors={k:set() for k,*_ in trees}
    for first,second,_ in intersections:
        neighbors[first].add(second)
        neighbors[second].add(first)
    components=[]
    while neighbors:
        pending=[next(iter(neighbors))]
        group=set()
        while pending:
            key=pending.pop()
            if key not in group:
                group.add(key)
                pending.extend(neighbors.pop(key))
        components.append(sorted(group))
    components.sort(key=len,reverse=True)
    return dict(surfaces=len(trees),head_tested=bool(head and trees),head_contacts=contacts,
                tail_pair_count=len(late),tail_pairs=late,tail_start=.70,
                component_count=len(components),outside_main=components[1:],
                coincident_or_crossing=intersections,degenerate_triangles=bad,
                scope="生成されたソリッドまたは髪板の三角面。重なりには意図的な交差を含み、細毛・完全包含・アニメーションは検査対象外。")


def deliver(job):
    spec=job["spec"]
    raw=None
    if job["cache"]:
        with np.load(job["cache"],allow_pickle=False) as data:
            raw=data["paths"]
    model=Design(spec,raw)
    binding=spec.get("binding",{})
    bound=binding.get("kind") in ("CURVES","CURVE","MESH")
    mode=job["mode"]
    action=job["action"]
    if action=="build":
        model.require_valid()
    info={}
    if bound:
        obj=target(binding["object"],(binding["kind"],))
        scenes = [s for s in bpy.data.scenes if obj.name in s.objects]
        if not scenes:
            raise ValueError("バインド対象オブジェクトがどのシーンにも存在しない")
        head = spec.get("context",{}).get("object")
        scene=next((s for s in scenes if head and head in s.objects),scenes[0])
        bpy.context.window.scene=scene
        bpy.context.view_layer.update()
        info["binding"]=bind_output(model,raw)
        items=[obj]
        if action=="preview":
            setup(model,scene)
    else:
        scene=bpy.data.scenes.new("HairLab")
        bpy.context.window.scene=scene
        stage=job.get("stage","styled")
        if stage in ("cut","straight"):
            model.styled=model.locks
        if stage=="primary":
            from .bundles import is_primary
            model.locks={k:o for k,o in model.locks.items() if is_primary(model,k)}
            mode="solid"
        if stage=="cut":
            from .dressing import layout
            model.locks=layout(model.cuts,job["only"])
        else:
            context_objects(spec.get("context"),scene,model.cfg["mounts"])
        if stage=="straight":
            model.locks=model.straight
        model.stage=stage
        info["stage"]=stage
        if action=="fit-head":
            return fit_head(model,job)
        root,items=generate(model,mode,job["only"],scene)
        if stage!="cut" and model.cfg["mounts"]:
            info["mounts"]=fit_mounts(scene,model)
        scene["HairLab.collection"]=root.name
        setup(model,scene,job["only"],stage)
        bpy.context.view_layer.update()
    info.update(meshes=sum(o.type=="MESH" for o in items),
                fiber_objects=sum(o.type=="CURVES" for o in items),
                vertices=sum(len(o.data.vertices) for o in items if o.type=="MESH"),
                mode="bound" if bound else "fibers" if binding else mode)
    if action=="probe":
        from .picking import probe
        info["probe"]=probe(scene,model,items,job,aim)
    elif action=="preview":
        info.update(render(scene,job))
    elif action=="audit":
        info["audit"]=audit(scene,model,items)
        if info["audit"]["head_contacts"] or info["audit"]["degenerate_triangles"]:
            info["passed"]=False
    elif action=="build":
        dst=Path(job["out"])
        if dst.exists():
            raise FileExistsError(dst)
        doc=bpy.data.texts.new("HairLab.json")
        doc.use_fake_user=True
        doc.write(json.dumps(spec,ensure_ascii=False,indent=2))
        scene["HairLab.document"]=doc.name
        scene["HairLab.revision"]=job["revision"]
        scene["HairLab.design"]=job["design"]
        scene["HairLab.mode"]=info["mode"]
        scene["HairLab.bound"]=bool(binding)
        scene["HairLab.only"]=json.dumps(job["only"])
        bpy.context.preferences.filepaths.save_version=0
        status=bpy.ops.wm.save_as_mainfile(filepath=str(dst),compress=True,relative_remap=True,copy=True)
        if "FINISHED" not in status or not dst.is_file():
            raise RuntimeError("Blender の別名保存に失敗した")
        info.update(blend=str(dst),bytes=dst.stat().st_size)
    return info
