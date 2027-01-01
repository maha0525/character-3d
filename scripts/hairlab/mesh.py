"""Output adapters for both Blender background jobs and interactive rebuilding."""
import bpy
import numpy as np
from .geometry import arc, ease
from .binding import put, units


def surface_data(lock, sides, card=False):
    """Only one vertex at a pointed end. Flow UV includes seam and cap islands."""
    rings = lock.strip(np.linspace(-1,1,5)) if card else lock.rings(sides)
    count, width, _ = rings.shape
    pointed = bool(np.max(lock.profile[-1,:3])<1.e-8)
    n = count-int(pointed)
    verts = rings[:n].reshape(-1,3)
    if pointed:
        verts = np.vstack([verts, rings[-1,0]])
    faces, tex = [], []
    v = arc(lock.points)*.91+.01
    cols = width-1 if card else width
    for i in range(count-1):
        for j in range(cols):
            a, b = i*width+j, i*width+(j+1)%width
            u, w = j/cols, (j+1)/cols
            if pointed and i==count-2:
                face = (a,b,len(verts)-1)
                uv = [(u,v[i]),(w,v[i]),((u+w)*.5,v[i+1])]
            else:
                face = (a,b,b+width,a+width)
                uv = [(u,v[i]),(w,v[i]),(w,v[i+1]),(u,v[i+1])]
            faces.append(face[::-1] if card else face)
            tex.extend(uv[::-1] if card else uv)
    if not card:
        for i in ([0] if pointed else [0,n-1]):
            ids = list(range(width))
            if i==0:
                ids.reverse()
            faces.append(tuple(i*width+j for j in ids))
            tex.extend([(.25+.5*bool(i)+.027*np.cos(2*np.pi*j/width),
                         .96+.027*np.sin(2*np.pi*j/width)) for j in ids])
    return verts,faces,tex


def finish(obj, key, part, collection, mat=None):
    collection.objects.link(obj)
    obj["hair_id"] = key
    obj["hair_part"] = part
    if mat:
        obj.data.materials.append(mat)
    return obj


def surface(lock, sides, card, collection, mat):
    verts,faces,uv = surface_data(lock,sides,card)
    name = ("Card " if card else "Lock ")+lock.key
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((verts/units()).tolist(),[],faces)
    mesh.update()
    if mesh.validate(verbose=False):
        raise ValueError(f"{name} のメッシュが無効")
    mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),bool))
    if not card:
        mesh.polygons[-1].use_smooth = False
        if lock.profile[-1,0]>0:
            mesh.polygons[-2].use_smooth = False
        if lock.normals is not None:
            normals = np.zeros_like(verts)
            normals[:len(lock.normals)] = lock.normals
            mesh.normals_split_custom_set_from_vertices(normals.tolist())
    layer = mesh.uv_layers.new(name="Flow")
    put(layer.data,"uv",uv)
    obj = bpy.data.objects.new(name,mesh)
    return finish(obj,lock.key,"card" if card else "solid",collection,mat)


def fibers(lock, count, collection, mat, detail=False):
    if lock.fibers is not None:
        paths = lock.fibers
        count = len(paths)
        width = .095
    else:
        rng = np.random.default_rng([ord(c) for c in lock.key])
        u = np.linspace(-.80,.80,count)+rng.uniform(-.18,.18,count)/max(1,count)
        if detail:
            if count==1:
                u[:] = .16
            w,n = lock.frames()
            paths = lock.strip(u)+(n[:,None]*.11)
            paths = paths.transpose(1,0,2)
            width = .102
        else:
            w,n = lock.frames()
            a = np.arange(count)*2.399963
            rho = np.sqrt((np.arange(count)+.5)/count)
            u,v = rho*np.cos(a),rho*np.sin(a)
            center,dims = lock.sections(w,n)
            x = np.where(u[:,None]<0,dims[:,0],dims[:,1])*u[:,None]
            paths = (center+w*x[:,:,None]+n*(.5*dims[:,2]*v[:,None])[:,:,None])
            width = np.clip(np.max(dims[:,0])*.95/count,.075,.48)
    name = ("Thread " if detail else "Fiber ")+lock.key
    data = bpy.data.hair_curves.new(name)
    data.add_curves([paths.shape[1]]*count)
    put(data.position_data,"vector",paths/units())
    radii = data.attributes.get("radius") or data.attributes.new("radius","FLOAT","POINT")
    t = np.linspace(0,1,paths.shape[1])
    factor = np.clip((1-t)*6,.014,1)*np.clip(t*15,.04,1)
    put(radii.data,"value",np.tile(width*factor/units(),count))
    data.update_tag()
    obj = bpy.data.objects.new(name,data)
    return finish(obj,lock.key,"strokes" if detail else "fibers",collection,mat)


def guide(lock,collection):
    data = bpy.data.curves.new("Guide "+lock.key,"CURVE")
    data.dimensions = "3D"
    sp = data.splines.new("POLY")
    sp.points.add(len(lock.points)-1)
    put(sp.points,"co",np.column_stack((lock.points/units(),np.ones(len(lock.points)))))
    obj = bpy.data.objects.new(data.name,data)
    obj.show_in_front = True
    obj.hide_render = True
    obj.hide_viewport = True
    return finish(obj,lock.key,"guide",collection)


def material(cfg, head, thread=False):
    color, light = np.array(cfg["color"]),np.array(cfg["highlight"])
    mat = bpy.data.materials.new("Hair · silk" if not thread else "Hair · fine lines")
    mat.use_nodes = True
    mat.diffuse_color = (*color,1.)
    tree = mat.node_tree
    bs = next(n for n in tree.nodes if n.type=="BSDF_PRINCIPLED")
    bs.location = (720,0)
    next(n for n in tree.nodes if n.type=="OUTPUT_MATERIAL").location=(1080,0)
    bs.inputs["Roughness"].default_value=.52 if not thread else .43
    bs.inputs["Specular IOR Level"].default_value=.18
    def node(kind,x,y):
        obj = tree.nodes.new("ShaderNode"+kind)
        obj.location = (x,y)
        return obj
    link = tree.links.new
    geo = node("NewGeometry",-1250,220)
    sep = node("SeparateXYZ",-1050,220)
    link(geo.outputs["Position"],sep.inputs[0])
    height = node("MapRange",-830,200)
    link(sep.outputs["Z"],height.inputs[0])
    z,r = head["center"][2], head["radii"][2]
    height.inputs[1].default_value = (z-1.28*r)/units()
    height.inputs[2].default_value = (z+1.28*r)/units()
    ramp = node("ValToRGB",-350,240)
    def gradient(values):
        cr = ramp.color_ramp
        cr.interpolation="EASE"
        for i,(pos,c) in enumerate(values):
            stop = cr.elements[0] if i==0 else cr.elements[-1] if i==len(values)-1 else cr.elements.new(pos)
            stop.position = pos
            stop.color = (*np.clip(c,0,1),1)
    gradient([(0,color*.42),(.22,color*.62),(.48,color*.90),(.684,color*.91),
              (.734,color*.49+light*.66),(.771,color*.98),(.94,color+.11*light),(1,color*.61)])
    link(height.outputs[0],ramp.inputs[0])
    if thread:
        mix = node("MixRGB",180,120)
        mix.blend_type="MULTIPLY"
        mix.inputs[0].default_value=.40
        mix.inputs[2].default_value=(.24,.19,.37,1)
        link(ramp.outputs[0],mix.inputs[1])
    else:
        uv = node("UVMap",-1240,-160)
        uv.uv_map="Flow"
        stretch = node("VectorMath",-990,-160)
        stretch.operation="MULTIPLY"
        stretch.inputs[1].default_value=(48,1.2,1)
        link(uv.outputs[0],stretch.inputs[0])
        grain = node("TexNoise",-740,-180)
        grain.inputs["Scale"].default_value=1.95
        grain.inputs["Detail"].default_value=2
        link(stretch.outputs[0],grain.inputs[0])
        tint = node("ValToRGB",-430,-130)
        tint.color_ramp.elements[0].position=.26
        tint.color_ramp.elements[0].color=(.37,.30,.45,1)
        tint.color_ramp.elements[1].position=.65
        link(grain.outputs[0],tint.inputs[0])
        mix = node("MixRGB",15,120)
        mix.blend_type="MULTIPLY"
        mix.inputs[0].default_value=.51
        link(ramp.outputs[0],mix.inputs[1])
        link(tint.outputs[0],mix.inputs[2])
        bump = node("Bump",300,-220)
        bump.inputs["Strength"].default_value=.085
        bump.inputs["Distance"].default_value=.17/units()
        link(grain.outputs[0],bump.inputs["Height"])
        link(bump.outputs[0],bs.inputs["Normal"])
    link(mix.outputs[0],bs.inputs["Base Color"])
    link(mix.outputs[0],bs.inputs["Emission Color"])
    bs.inputs["Emission Strength"].default_value=.18
    if cfg.get("finish"):
        styled_material(cfg,thread,bs,node,link,ramp,mix)
    return mat


def shade_samples(obj,lock,model):
    """Vertex fields in rest space so dye boundaries follow the authored shape."""
    h=model.head
    cfg=model.cfg
    finish=cfg["finish"]
    mesh=obj.data
    p=np.empty(len(mesh.vertices)*3,np.float32)
    mesh.vertices.foreach_get("co",p)
    q=(p.reshape(-1,3)*units()-h["center"])/h["radii"]
    dye=q
    if model.cuts:
        # Editable shape data in object space, with exactly the same topology.
        # Vertex attributes keep these coordinates out of the render hierarchy.
        card=obj["hair_part"]=="card"
        for key,part in (("HairCut",model.cuts[lock.key]),("HairStraight",model.straight[lock.key])):
            ring=part.strip(np.linspace(-1,1,5)) if card else part.rings(cfg["sides"])
            data=ring.reshape(-1,3)[:len(p)//3]
            put(mesh.attributes.new(key,"FLOAT_VECTOR","POINT").data,"vector",data/units())
        if not finish:
            return
        if hasattr(model,"styled"):
            # Transfer the authored dye to the same vertices on the combed
            # or flat strip. Highlights still follow the preview geometry.
            base=model.styled[lock.key]
            ring=base.strip(np.linspace(-1,1,5)) if card else base.rings(cfg["sides"])
            dye=(ring.reshape(-1,3)[:len(q)]-h["center"])/h["radii"]
        if getattr(model,"stage","styled")=="cut":
            along=-model.cuts[lock.key].points[:,2]
            t=np.repeat(along/along[-1],5 if card else cfg["sides"])[:len(q)]
            q=np.column_stack([t*0,-np.ones(len(t)),1.35-2.45*t])
    x,y,z=q.T
    dx,dy,dz=dye.T
    # Dye the underside separately from the taper on face-framing locks.
    tone=np.array(cfg["color"],float)
    blue=np.array(finish["tip"])
    v=lock.group
    if v in ("under","loop","veil","nape","lace"):
        rate={"under":1.,"loop":.94,"veil":.18,"nape":.92,"lace":.13}[v]
        amount=ease((finish["tip_start"]-dz+.048*np.sin(dx*5+dy))/(finish["tip_start"]-finish["tip_end"]))
        tint=tone+amount[:,None]*(rate*blue-tone)*(.94 if v not in ("veil","lace") else .58)
    elif v in ("fringe","temple","cheek"):
        amount=ease((.13-dz)*1.88)
        tint=tone+(np.array(finish["fringe"])-tone)*amount[:,None]*(.99 if v=="fringe" else .39)
    else:
        tint=np.broadcast_to(tone,q.shape).copy()
    if v=="thread":
        tint*=1.55
    if v=="lace":
        tint*=1.14
    if v=="tuft":
        distance=z-(1+(cfg["crown_volume_mm"]+.67*cfg["layered"].get("tuft_height_mm",65))/h["radii"][2])
    else:
        distance=z-finish["glint_height"]-finish["glint_arc"]*(np.sqrt(x*x+.04)-.2)
        distance-=.035*np.sin(10*x+3*y)
    rng=np.random.default_rng([ord(k) for k in lock.key])
    distance+=rng.uniform(-.041,.041)
    tint*=rng.uniform(.80,1.14)
    if v in ("veil","cheek","temple","tuft"):
        # A weaker broken reflection curves out from the part at the roots.
        span=np.sqrt(x*x+y*y)
        crest=z-1.23+.29*span+.042*np.sin(x*9+3*y)
        tint+=np.array(cfg["highlight"])*(.27*finish["highlight_gain"]*
              ease(1.-np.abs(crest)/.075))[:,None]
    if finish["sun"]:
        # The section coordinate is tied to the cut. Sun and sky directions
        # are evaluated in the shader, so the rim follows the actual normals.
        cols=5 if obj["hair_part"]=="card" else cfg["sides"]
        along=np.repeat(arc(lock.points),cols)[:len(q)]
        edge=ease((along-.67)/.32)
        if v in ("fringe","temple","cheek"):
            tint+=edge[:,None]*finish["translucence"]*np.array([.075,.040,.033])
        if v in ("veil","under","loop","nape"):
            tint+=edge[:,None]*finish["translucence"]*np.array([.024,.038,.133])
        if v=="tuft":
            distance=z-1.80+.18*x
            tint+=np.array(cfg["highlight"])*(.4*finish["sun"]*ease((z-1.59)/.29))[:,None]
        else:
            # The sheen steepens on the curved temples and softens across
            # the bangs. Vary it on each lock without painting the whole cap.
            distance-=.018*np.cos(11*x)+.010*np.cos(16*x+5*y)
            distance+=.021*np.sin(10*x+3*y)
            crest=z-1.32+.39*abs(x)+.095*abs(y)
            tint+=np.array(cfg["highlight"])*(.52*finish["sun"]*
                     ease(1-np.abs(crest+.022*np.sin(22*x))/.074))[:,None]
        # The left-facing planes collect a broader reflection from the sky.
        # Keep this low frequency so the moving highlights can remain narrow.
        sunward=ease((.54-x)/1.54)*ease((z+.6)/1.45)
        tint+=np.array([.053,.039,.069])*finish["sun"]*sunward[:,None]
        if v in ("loop","under","nape"):
            tint+=np.array([.020,.041,.155])*finish["sun"]*ease((-dz-.43)/.58)[:,None]
        if v in ("thread","lace"):
            tint*=1+(.83 if v=="thread" else .43)*finish["sun"]
        if v=="loop":
            tint+=np.array(cfg["highlight"])*(.25*finish["sun"]*
                     ease((.78-z)/.52)*ease((z+.76)/.62))[:,None]
        if v in ("temple","cheek","veil","loop"):
            glimmer=ease(1-np.abs(abs(x)-1.12+.38*z)/.058)*ease((.96-z)/.35)
            tint+=np.array(cfg["highlight"])*(.28*finish["sun"]*glimmer)[:,None]
    put(mesh.attributes.new("HairTint","FLOAT_COLOR","POINT").data,"color",
        np.column_stack([tint,np.ones(len(tint))]))
    put(mesh.attributes.new("HairBand","FLOAT","POINT").data,"value",distance)


def styled_material(cfg,thread,bs,node,link,ramp,mix):
    f=cfg["finish"]
    bs.inputs["Specular IOR Level"].default_value=f["gloss"]
    bs.inputs["Roughness"].default_value=.48-.085*f["sun"]
    bs.inputs["Emission Strength"].default_value=f["silk"]
    if thread:
        for s in ramp.color_ramp.elements:
            s.color=(*((np.array(f["tip"])*.26 if s.position<.2 else np.array(cfg["color"])*.72)),1.)
        return
    # Use an anisotropic noise field across the flow UV to break the glint
    # into small serrations. This leaves geometry and silhouette untouched.
    attr=node("Attribute",-1450,630)
    attr.attribute_name="HairBand"
    albedo=node("Attribute",-490,730)
    albedo.attribute_name="HairTint"
    def op(operation,x,y,a,b=None):
        n=node("Math",x,y)
        n.operation=operation
        for i,val in enumerate((a,b)):
            if val is None:
                continue
            if isinstance(val,(int,float)):
                n.inputs[i].default_value=val
            else:
                link(val,n.inputs[i])
        return n.outputs[0]
    uv=node("UVMap",-2070,1050)
    uv.uv_map="Flow"
    stretch=node("VectorMath",-1880,1050)
    stretch.operation="MULTIPLY"
    stretch.inputs[1].default_value=(26.,.8,1.)
    link(uv.outputs[0],stretch.inputs[0])
    notch=node("TexNoise",-1660,1050)
    notch.inputs["Scale"].default_value=1.08
    notch.inputs["Detail"].default_value=1.35
    link(stretch.outputs[0],notch.inputs[0])
    offset=op("SUBTRACT",-1420,1120,notch.outputs[0],.5)
    scaled=op("MULTIPLY",-1230,1120,offset,f["glint_breakup"]*2.6)
    d=op("ADD",-1040,1090,scaled,attr.outputs["Fac"])
    d=op("ABSOLUTE",-860,1080,d)
    strength=node("MapRange",-670,1100)
    strength.interpolation_type="SMOOTHSTEP"
    link(d,strength.inputs[0])
    strength.inputs[1].default_value=f["glint_width"]*.35
    strength.inputs[2].default_value=f["glint_width"]*1.43
    strength.inputs[3].default_value=f["highlight_gain"]
    strength.inputs[4].default_value=0.
    glitter=node("MixRGB",-220,790)
    glitter.blend_type="ADD"
    link(albedo.outputs["Color"],glitter.inputs[1])
    link(strength.outputs[0],glitter.inputs[0])
    glitter.inputs[2].default_value=(*cfg["highlight"],1.)
    link(glitter.outputs[0],mix.inputs[1])
    mix.inputs[0].default_value=f["grain"]
    facing=node("LayerWeight",10,800)
    shadow=op("MULTIPLY",180,800,facing.outputs["Facing"],.68)
    border=node("MixRGB",395,620)
    link(shadow,border.inputs[0])
    link(mix.outputs[0],border.inputs[1])
    border.inputs[2].default_value=(.003,.001,.009,1.)
    color=border.outputs[0]
    if f["rim"]>0:
        normal=node("NewGeometry",-550,-690)
        dot=node("VectorMath",-340,-690)
        dot.operation="DOT_PRODUCT"
        link(normal.outputs["Normal"],dot.inputs[0])
        dot.inputs[1].default_value=(-.77,.10,.63)
        lit=op("MAXIMUM",-124,-600,dot.outputs["Value"],0.)
        graze=op("POWER",60,-570,facing.outputs["Facing"],1.45)
        coat=op("MULTIPLY",235,-605,graze,lit)
        edge=node("MixRGB",518,210)
        edge.blend_type="ADD"
        link(coat,edge.inputs[0])
        link(color,edge.inputs[1])
        edge.inputs[2].default_value=(*(.43*f["rim"]*np.array([1.,.73,.66])),1.)
        color=edge.outputs[0]
        bs.location=(850,0)
    link(color,bs.inputs["Base Color"])
    link(color,bs.inputs["Emission Color"])


def generate(model, mode, only, scene, reuse=None):
    root = bpy.data.collections.new("Hair · "+model.cfg["style"])
    scene.collection.children.link(root)
    groups = {}
    cfg = model.cfg
    silk = material(cfg,model.head,thread=mode=="fibers" and bool(cfg.get("finish")))
    ink = material(cfg,model.head,True) if mode=="hybrid" else None
    items = []
    for k,lock in model.locks.items():
        if only and k not in only:
            continue
        group = lock.group
        if group not in groups:
            groups[group] = bpy.data.collections.new("Hair · "+group)
            root.children.link(groups[group])
        col = groups[group]
        if reuse and k in reuse:
            for obj in reuse[k]:
                col.objects.link(obj)
                if obj.get("hair_part")!="guide":
                    items.append(obj)
            continue
        if lock.fibers is not None or mode=="fibers":
            items.append(fibers(lock,cfg["strands"],col,silk))
        else:
            items.append(surface(lock,cfg["sides"],mode=="cards",col,silk))
            entry=model.definitions.get(k,{})
            if "bundle" in entry:
                items[-1]["hair_bundle"]=entry["bundle"]
                items[-1]["hair_primary"]=entry["primary"]
            if cfg.get("finish") or model.cuts:
                shade_samples(items[-1],lock,model)
            if mode=="hybrid" and cfg["strokes"] and group!="wisp":
                items.append(fibers(lock,cfg["strokes"],col,ink,True))
        guide(lock,col)
    return root,items
