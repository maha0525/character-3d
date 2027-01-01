"""Eevee cel shading and reproducible guide-to-card conversion."""
import bpy
import numpy as np
from mathutils import Vector


def cel(name, colors, *, rim=(.12,.1,.08,1), cutoff=.45, albedo=None):
    """Two-tone, scene-lit Eevee look with optional texture and a grazing highlight."""
    if not 0<cutoff<1 or len(colors)!=2:
        raise ValueError("2段階のリニア RGBA と境界値を指定")
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes,link = mat.node_tree.nodes,mat.node_tree.links.new
    nodes.clear()
    def node(kind,x,y=0):
        n = nodes.new("ShaderNode"+kind)
        n.location = (x,y)
        return n
    diffuse = node("BsdfDiffuse",-850)
    rgb = node("ShaderToRGB",-650)
    ramp = node("ValToRGB",-450)
    ramp.color_ramp.interpolation = "CONSTANT"
    low,high = ramp.color_ramp.elements
    low.color,high.color,high.position = *colors,cutoff
    link(diffuse.outputs[0],rgb.inputs[0])
    link(rgb.outputs[0],ramp.inputs[0])
    color = ramp.outputs[0]
    if albedo:
        tex = node("TexImage",-440,-300)
        tex.image = albedo
        mult = node("MixRGB",-120)
        mult.blend_type = "MULTIPLY"
        mult.inputs[0].default_value = 1
        link(color,mult.inputs[1])
        link(tex.outputs[0],mult.inputs[2])
        color = mult.outputs[0]
    fresnel = node("Fresnel",-80,-300)
    add = node("MixRGB",120)
    add.blend_type = "ADD"
    add.inputs[2].default_value = rim
    link(fresnel.outputs[0],add.inputs[0])
    link(color,add.inputs[1])
    emission = node("Emission",340)
    link(add.outputs[0],emission.inputs[0])
    link(emission.outputs[0],node("OutputMaterial",540).inputs["Surface"])
    return mat


def outline(ob, thickness, color=(.015,.01,.025,1)):
    if thickness<=0 or len(ob.material_slots)!=1 or ob.data.users>1:
        raise ValueError("背面法線反転アウトラインには独立した単一マテリアルメッシュと正の厚みが必要")
    m = bpy.data.materials.new(ob.name+" Ink")
    m.use_nodes,m.use_backface_culling = True,True
    e = m.node_tree.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = color
    m.node_tree.links.new(e.outputs[0],m.node_tree.nodes.get("Material Output").inputs["Surface"])
    ob.data.materials.append(m)
    mod = ob.modifiers.new("Outline","SOLIDIFY")
    mod.thickness,mod.offset,mod.use_flip_normals = thickness,1,True
    mod.use_rim,mod.material_offset = False,1
    return mod


def hair_atlas(name, *, seed, tiles=4, size=(1024,1024), strands=48, color=(.24,.12,.18)):
    """Analytic strand masks. V=0 is the root, the transparent side gutters stay empty."""
    w,h = size
    if tiles<1 or w%tiles or w//tiles<16 or h<16 or strands<1:
        raise ValueError("画像幅は有効な髪束列数で均等に割り切れる必要がある")
    rng = np.random.default_rng(seed)
    tile = w//tiles
    u = (np.arange(tile,dtype=np.float32)[None,:]+.5)/tile
    v = (np.arange(h,dtype=np.float32)[:,None]+.5)/h
    pixels = np.zeros((h,w,4),np.float32)
    for i in range(tiles):
        dst = pixels[:,i*tile:(i+1)*tile]
        for _ in range(strands):
            end = rng.uniform(.72,1.)
            shift = rng.uniform(-.38,.38)
            bend = rng.uniform(-.08,.08)
            x = .5+shift*(1-.9*v**2)+bend*np.sin(v*4)
            width = rng.uniform(.004,.03)*np.clip((end-v)*5,0,1)
            mask = np.clip((width-np.abs(u-x))*tile+.5,0,1)*(v<end)
            mask[:, :2] = mask[:,-2:] = 0
            tint = rng.uniform(.65,1.25)*(1+.65*np.exp(-((v-.36-.16*shift)/.07)**2))
            dst[:,:,:3] += mask[:,:,None]*(tint[:,:,None]*color-dst[:,:,:3])
            dst[:,:,3] += mask*(1-dst[:,:,3])
        dst[:,:,:3] /= np.maximum(dst[:,:,3:],1e-6)
    image = bpy.data.images.new(name,width=w,height=h,alpha=True)
    image.alpha_mode = "STRAIGHT"
    image.pixels.foreach_set(pixels.clip(0,1).reshape(-1))
    image["tiles"] = tiles
    image.update()
    image.pack()
    return image


def guides(ob):
    """Read Hair Curves or poly/Bezier control polygons in world space."""
    if ob.type=="CURVES":
        return [[ob.matrix_world@p.position for p in s.points] for s in ob.data.curves]
    if ob.type=="CURVE":
        return [[ob.matrix_world@p.co.xyz for p in (s.bezier_points if s.type=="BEZIER" else s.points)]
                for s in ob.data.splines]
    raise ValueError("CURVES または CURVE が必要")


def cards(name, paths, atlas, *, width, normal=(0,-1,0), stride=1, segments=None, seed=0):
    """Transport each ribbon frame along its guide. Keep tile assignments stable across LODs."""
    rng = np.random.default_rng(seed)
    verts,faces,uvs = [],[],[]
    tiles = int(atlas["tiles"])
    if width<=0 or stride<1 or (segments is not None and segments<1):
        raise ValueError("無効な髪板パラメータ")
    for n,path in enumerate(paths):
        tile = int(rng.integers(tiles))
        if n%stride:
            continue
        points = np.asarray(path,dtype=float)
        d = np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
        if len(points)<2 or np.any(np.diff(d)<=1e-8):
            raise ValueError(f"髪束 {n} に重複点があるか点数が不足")
        d /= d[-1]
        if segments:
            t = np.linspace(0,1,segments+1)
            points = np.column_stack([np.interp(t,d,col) for col in points.T])
            d = t
        p = list(map(Vector,points))
        for j,point in enumerate(p):
            tangent = (p[min(j+1,len(p)-1)]-p[max(j-1,0)]).normalized()
            side = tangent.cross(Vector(normal)) if not j else side-side.dot(tangent)*tangent
            if side.length<1e-6:
                side = tangent.orthogonal()
            side.normalize()
            size = width*.5*(1-.72*d[j]**3)
            index = len(verts)
            verts.extend([point-side*size,point+side*size])
            uvs.extend([(tile/tiles,d[j]),((tile+1)/tiles,d[j])])
            if j:
                faces.append((index-2,index-1,index+1,index))
    if not faces:
        raise ValueError("髪板が生成されていない")
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    layer = mesh.uv_layers.new()
    for loop in mesh.loops:
        layer.uv[loop.index].vector = uvs[loop.vertex_index]
    ob = bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(ob)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.surface_render_method = "DITHERED"
    nodes = mat.node_tree.nodes
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = atlas
    tex.extension = "EXTEND"
    tex.location = (-500,200)
    bsdf = next(n for n in nodes if n.type=="BSDF_PRINCIPLED")
    for a,b in (("Color","Base Color"),("Alpha","Alpha")):
        mat.node_tree.links.new(tex.outputs[a],bsdf.inputs[b])
    mesh.materials.append(mat)
    return ob
