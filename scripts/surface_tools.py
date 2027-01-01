"""Opt-in sculpt, projection, baking and cloth helpers for Blender build/patch scripts."""
from contextlib import contextmanager
import bpy
import numpy as np

from character_audit import evaluated_mesh


@contextmanager
def active(ob, others=()):
    view = bpy.context.view_layer
    previous,selection = view.objects.active,list(bpy.context.selected_objects)
    if bpy.context.mode!="OBJECT":
        raise ValueError("オブジェクトモードが必要")
    def select(target, objects):
        for o in list(bpy.context.selected_objects):
            o.select_set(False)
        for o in objects:
            o.select_set(True)
        view.objects.active = target
    select(ob,[ob,*others])
    try:
        yield
    finally:
        if bpy.context.mode!="OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        select(previous,selection)


def sculpt_copy(source, mode="MULTIRES", *, levels=2, voxel=None):
    """Branch the evaluated surface. Destructive sculpt edits stay on the branch."""
    graph = bpy.context.evaluated_depsgraph_get()
    data = bpy.data.meshes.new_from_object(source.evaluated_get(graph),depsgraph=graph)
    ob = bpy.data.objects.new(source.name+" Sculpt",data)
    bpy.context.collection.objects.link(ob)
    ob.matrix_world = source.matrix_world
    with active(ob):
        if mode=="MULTIRES" and levels>=1:
            m = ob.modifiers.new("Sculpt levels","MULTIRES")
            for _ in range(levels):
                bpy.ops.object.multires_subdivide(modifier=m.name,mode="CATMULL_CLARK")
            m.sculpt_levels = m.render_levels = m.total_levels
            m.levels = min(1,m.total_levels)
        elif mode=="VOXEL" and voxel and voxel>0:
            data.remesh_voxel_size = voxel
            if "FINISHED" not in bpy.ops.object.voxel_remesh():
                raise RuntimeError("ボクセルリメッシュに失敗")
        elif mode=="DYNTOPO":
            bpy.ops.object.mode_set(mode="SCULPT")
            if not ob.use_dynamic_topology_sculpting:
                bpy.ops.sculpt.dynamic_topology_toggle()
        else:
            raise ValueError("MULTIRES、DYNTOPO、または正の voxel を指定した VOXEL を選択すること")
    return ob


def conform(low, high, *, offset=0, group=""):
    if low==high or (group and group not in low.vertex_groups):
        raise ValueError("投影ターゲットとマスクを確認すること")
    m = low.modifiers.new("Retopo fit","SHRINKWRAP")
    m.target,m.vertex_group,m.offset = high,group,offset
    m.wrap_method,m.wrap_mode = "NEAREST_SURFACEPOINT","ABOVE_SURFACE"
    return m


def _image(name, size, rgba):
    image = bpy.data.images.new(name,width=size[0],height=size[1],alpha=True)
    image.use_fake_user = True
    image.colorspace_settings.name = "Non-Color"
    if rgba is not None:
        image.pixels.foreach_set(np.ascontiguousarray(rgba,dtype=np.float32).reshape(-1))
        image.update()
        image.pack()
    return image


def pack_channels(name, red, green, blue, alpha=1.):
    """Inputs are (image, channel index) or linear constants, e.g. AO/Roughness/Metallic."""
    channels = (red,green,blue,alpha)
    sizes = {tuple(c[0].size) for c in channels if isinstance(c,tuple)}
    if len(sizes)!=1 or 0 in next(iter(sizes)):
        raise ValueError("最低1枚の画像が必要で、全チャンネルのサイズが一致すること")
    size = sizes.pop()
    pixels = np.empty((size[0]*size[1],4),np.float32)
    for i,c in enumerate(channels):
        if isinstance(c,tuple):
            image,k = c
            buf = np.empty(len(image.pixels),np.float32)
            image.pixels.foreach_get(buf)
            pixels[:,i] = buf.reshape(-1,4)[:,k]
        else:
            pixels[:,i] = c
    if not np.isfinite(pixels).all() or pixels.min()<0 or pixels.max()>1:
        raise ValueError("パック対象チャンネルは 0〜1 の範囲であること")
    return _image(name,size,pixels)


def bake(low, sources, *, size, kind, margin=8, cage=None, extrusion=0., distance=0., samples=8):
    """Bake to an embedded data image, restoring the original slots, selection and render engine."""
    if not sources or low in sources or kind not in ("NORMAL","AO") or not low.data.uv_layers.active:
        raise ValueError("独立したハイポリ・ローポリ UV・NORMAL または AO が必要")
    if min(size)<=margin*2 or min(margin,extrusion,distance)<0 or samples<1:
        raise ValueError("無効なベイク設定")
    if low.data.users>1:
        raise ValueError("ベイク対象は独立したメッシュであること")
    if cage and (len(cage.data.vertices)!=len(low.data.vertices) or
                 [p.vertices[:] for p in cage.data.polygons]!=[p.vertices[:] for p in low.data.polygons]):
        raise ValueError("投影ケージはローポリと同一トポロジの複製から作成すること")
    sc = bpy.context.scene
    engine,count = sc.render.engine,sc.cycles.samples
    image = _image(low.name+" "+kind,size,None)
    mat = bpy.data.materials.new("Bake target")
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    mat.node_tree.nodes.active = tex
    slots = [(s.link,s.material) for s in low.material_slots]
    try:
        if not slots:
            low.data.materials.append(mat)
        for slot in low.material_slots:
            slot.link,slot.material = "OBJECT",mat
        sc.render.engine,sc.cycles.samples = "CYCLES",samples
        with active(low,sources):
            result = bpy.ops.object.bake(type=kind, use_selected_to_active=True, target="IMAGE_TEXTURES",
                margin=margin, use_clear=True, normal_space="TANGENT", max_ray_distance=distance,
                use_cage=bool(cage or extrusion),cage_object=cage.name if cage else "",cage_extrusion=extrusion,
                uv_layer=low.data.uv_layers.active.name)
        if "FINISHED" not in result:
            raise RuntimeError("ベイクに失敗")
        pixels = np.empty(len(image.pixels),np.float32)
        image.pixels.foreach_get(pixels)
        rgb = pixels.reshape(-1,4)[:,:3]
        if not np.isfinite(rgb).all() or not np.any(rgb):
            raise ValueError("ベイク画像が空または無効。レイ設定と UV を確認すること")
        image.pack()
        image["range"] = [float(rgb.min()),float(rgb.max())]
        return image
    finally:
        sc.render.engine,sc.cycles.samples = engine,count
        if slots:
            for slot,(link,material) in zip(low.material_slots,slots):
                slot.link,slot.material = link,material
        else:
            low.data.materials.clear()


def cloth(proxy, pins, colliders, *, first, last, quality=6, gap=.003, bending=.5,
          tension=15., damping=5., self_collision=False, garment=None):
    """Pins is {vertex:strength}. Simulate the coarse proxy and optionally bind a render mesh."""
    if first>=last or not pins or not 0<gap or proxy in colliders or garment==proxy:
        raise ValueError("無効なクロスパラメータ")
    if any(m.type=="CLOTH" for m in proxy.modifiers):
        raise ValueError("既存のクロスキャッシュがある。新しいプロキシオブジェクトを明示すること")
    group = proxy.vertex_groups.new(name="Cloth pins")
    for i,w in pins.items():
        if not 0<=i<len(proxy.data.vertices) or not 0<=w<=1:
            raise ValueError("固定点またはウェイトが無効")
        group.add([i],w,"REPLACE")
    for ob in colliders:
        if not any(m.type=="COLLISION" for m in ob.modifiers):
            ob.modifiers.new("Cloth collider","COLLISION")
        ob.collision.thickness_outer = gap
    mod = proxy.modifiers.new("Fabric","CLOTH")
    s,c,cache = mod.settings,mod.collision_settings,mod.point_cache
    s.quality,s.vertex_group_mass = quality,group.name
    s.bending_stiffness,s.tension_stiffness,s.tension_damping = bending,tension,damping
    c.use_collision,c.distance_min = True,gap
    c.use_self_collision,c.self_distance_min = self_collision,gap
    cache.frame_start,cache.frame_end = first,last
    bpy.context.scene.frame_set(first)
    if garment:
        m = garment.modifiers.new("Follow cloth","SURFACE_DEFORM")
        m.target = proxy
        with active(garment):
            bpy.ops.object.surfacedeform_bind(modifier=m.name)
        if not m.is_bound:
            raise RuntimeError("プロキシのバインドに失敗")
    return mod


def cache_shapes(ob, first, last, *, warmup=None, step=1):
    """Stream sampled evaluated geometry into a new mesh with no live cloth or double skin."""
    if first>=last or step<1 or (warmup is not None and warmup>first):
        raise ValueError("プリロールとサンプリングフレームを確認すること")
    sc = bpy.context.scene
    old = sc.frame_current
    dst = prev = None
    try:
        for frame in range(first if warmup is None else warmup,last+1):
            sc.frame_set(frame)
            if frame<first or ((frame-first)%step and frame!=last):
                continue
            graph = bpy.context.evaluated_depsgraph_get()
            current = ob.evaluated_get(graph)
            if dst is None:
                data = bpy.data.meshes.new_from_object(current,depsgraph=graph)
                dst = bpy.data.objects.new(ob.name+" Samples",data)
                bpy.context.collection.objects.link(dst)
                dst.matrix_world = current.matrix_world
                dst.shape_key_add(name="Basis")
                topology = [p.vertices[:] for p in data.polygons]
            with evaluated_mesh(current,graph) as mesh:
                if len(data.vertices)!=len(mesh.vertices) or topology!=[p.vertices[:] for p in mesh.polygons]:
                    raise ValueError("キャッシュ中にトポロジが変化した")
                key = dst.shape_key_add(name=f"Sample {frame}",from_mix=False)
                rel = dst.matrix_world.inverted()@current.matrix_world
                for v,out in zip(mesh.vertices,key.data):
                    out.co = rel@v.co
                if prev:
                    key.value = 0
                    key.keyframe_insert("value",frame=previous)
                    prev.value = 0
                    prev.keyframe_insert("value",frame=frame)
                key.value = 1
                key.keyframe_insert("value",frame=frame)
                prev,previous = key,frame
        ad = dst.data.shape_keys.animation_data
        for layer in ad.action.layers:
            for strip in layer.strips:
                for curve in strip.channelbag(ad.action_slot).fcurves:
                    for point in curve.keyframe_points:
                        point.interpolation = "LINEAR"
        return dst
    finally:
        sc.frame_set(old)
