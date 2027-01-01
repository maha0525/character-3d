"""Accessories, procedural trim and versioned local collection reuse."""
from pathlib import Path
from math import radians

import bpy
from mathutils import Vector


def hardware(ob, *, cutters=(), bevel=.001, segments=3, hinge=None, limits=(-90,90), axis="X"):
    if bevel<=0 or segments<1 or ob in cutters or axis not in ("X","Y","Z") or limits[0]>limits[1]:
        raise ValueError("ベベル、カッター、ヒンジ回転範囲を確認すること")
    for cutter in cutters:
        m = ob.modifiers.new("Recess","BOOLEAN")
        m.operation,m.solver,m.object = "DIFFERENCE","EXACT",cutter
        cutter.display_type,cutter.hide_render = "WIRE",True
    bevel_mod = ob.modifiers.new("Edge highlights","BEVEL")
    bevel_mod.limit_method = "ANGLE"
    bevel_mod.width,bevel_mod.segments,bevel_mod.harden_normals = bevel,segments,True
    ob.modifiers.new("Panel normals","WEIGHTED_NORMAL").keep_sharp = True
    if hinge is None:
        return ob
    if ob.parent or ob.animation_data:
        raise ValueError("未バインドかつ未アニメーションの独立パーツにヒンジを取り付けること")
    control = bpy.data.objects.new(ob.name+" Hinge",None)
    bpy.context.collection.objects.link(control)
    control.location = Vector(hinge)
    bpy.context.view_layer.update()
    for part in (ob,*cutters):
        if part.parent:
            raise ValueError("ヒンジパーツにすでに親オブジェクトが存在する")
        part.parent = control
        part.matrix_parent_inverse = control.matrix_world.inverted()
    constraint = control.constraints.new("LIMIT_ROTATION")
    constraint.owner_space = "LOCAL"
    for a in "xyz":
        setattr(constraint,"use_limit_"+a,True)
        for key,value in zip(("min_","max_"),limits):
            setattr(constraint,key+a,radians(value) if axis.lower()==a else 0.)
    return control


def trim(curve, part, *, count, seed, minimum=.96, maximum=1.04, realize=False):
    """Editable count/seed and scale interval per spline, with deliberate realization."""
    if curve.type!="CURVE" or curve==part or not 1<=count<=10000 or not 0<minimum<=maximum:
        raise ValueError("独立したパス、有効範囲内の個数、正のスケールが必要")
    group = bpy.data.node_groups.new(curve.name+" Trim","GeometryNodeTree")
    interface = group.interface
    interface.new_socket(name="Geometry",in_out="INPUT",socket_type="NodeSocketGeometry")
    interface.new_socket(name="Geometry",in_out="OUTPUT",socket_type="NodeSocketGeometry")
    for key,value,low,high,kind in (("Count",count,1,10000,"Int"),("Seed",seed,0,2147483647,"Int"),
                                    ("Min",minimum,.001,100.,"Float"),("Max",maximum,.001,100.,"Float")):
        if not low<=value<=high:
            raise ValueError(key)
        s = interface.new_socket(name=key,in_out="INPUT",socket_type="NodeSocket"+kind)
        s.min_value,s.max_value,s.default_value = low,high,value
    def node(kind,x,y):
        n = group.nodes.new(kind)
        n.location = (x,y)
        return n
    link = group.links.new
    inp = node("NodeGroupInput",-600,0)
    points = node("GeometryNodeCurveToPoints",-330,220)
    points.mode = "COUNT"
    link(inp.outputs["Geometry"],points.inputs["Curve"])
    link(inp.outputs["Count"],points.inputs["Count"])
    obj = node("GeometryNodeObjectInfo",-320,-50)
    obj.inputs["Object"].default_value = part
    obj.inputs["As Instance"].default_value = True
    rand = node("FunctionNodeRandomValue",-300,-330)
    rand.data_type = "FLOAT"
    for key in ("Seed","Min","Max"):
        link(inp.outputs[key],next(i for i in rand.inputs if i.enabled and i.name==key))
    inst = node("GeometryNodeInstanceOnPoints",0,150)
    link(obj.outputs["Geometry"],inst.inputs["Instance"])
    for key in ("Points","Rotation"):
        link(points.outputs[key],inst.inputs[key])
    link(next(o for o in rand.outputs if o.enabled),inst.inputs["Scale"])
    geo = inst.outputs["Instances"]
    if realize:
        mesh = node("GeometryNodeRealizeInstances",220,150)
        link(geo,mesh.inputs[0])
        geo = mesh.outputs[0]
    link(geo,node("NodeGroupOutput",450,150).inputs[0])
    mod = curve.modifiers.new("Repeat along path","NODES")
    mod.node_group = group
    return mod


def collection(path, name, *, version, mode="LINK"):
    """Pin the named library file. LINK returns an instance, other modes return a collection."""
    path = Path(path).resolve(strict=True)
    if not version or path.suffix.lower()!=".blend" or mode not in ("LINK","OVERRIDE","APPEND"):
        raise ValueError("明確なライブラリバージョン、.blend パス、再利用モードが必要")
    if bpy.data.filepath and Path(bpy.data.filepath).resolve()==path:
        raise ValueError("現在のプロジェクト自身は参照できない")
    with bpy.data.libraries.load(str(path),link=mode!="APPEND",relative=False) as (src,dst):
        if name not in src.collections:
            raise ValueError("ライブラリにコレクションが存在しない: "+name)
        dst.collections = [name]
    result = dst.collections[0]
    members = set(result.all_objects)
    keys = {o.data.shape_keys for o in members if getattr(o.data,"shape_keys",None)}
    for ob in members:
        arm = ob.find_armature() if ob.type=="MESH" else None
        if arm and arm not in members:
            raise ValueError(f"コレクションに {ob.name} が参照するアーマチュア {arm.name} が含まれていないため、ライブラリに同梱すること")
    for key in keys:
        if not key.animation_data:
            continue
        for curve in key.animation_data.drivers:
            for var in curve.driver.variables:
                for t in var.targets:
                    if (isinstance(t.id,bpy.types.Key) and t.id not in keys or
                            isinstance(t.id,bpy.types.Object) and t.id not in members):
                        raise ValueError(f"コレクションにシェイプドライバの依存先 {t.id.name} が含まれていない")
    if mode=="LINK":
        ob = bpy.data.objects.new(name+" "+version,None)
        ob.instance_type,ob.instance_collection = "COLLECTION",result
        bpy.context.collection.objects.link(ob)
        result = ob
    else:
        root = bpy.context.collection
        root.children.link(result)
        if mode=="OVERRIDE":
            linked = result
            result = linked.override_hierarchy_create(bpy.context.scene,bpy.context.view_layer,
                                                       do_fully_editable=True)
            if not result:
                raise RuntimeError("編集可能なライブラリオーバーライドを作成できない")
            if linked in list(root.children):
                root.children.unlink(linked)
            if result not in list(root.children):
                root.children.link(result)
    result["source_library"],result["source_version"],result["source_mode"] = str(path),str(version),mode
    return result
