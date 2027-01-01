"""Editable procedural styles. Degrees around Z are measured from the front."""
from math import sin, cos, radians, pi
import numpy as np
from .geometry import (Lock, arc, basis, clearance, ease, interp, length, resample,
                       scalp, surface_fit, unit)

STYLES = ("bob", "layered_bob", "long", "wave", "ponytail", "twins", "braid", "bun", "custom")
BANGS = ("sweep", "parted", "straight", "airy", "none")
DEFAULT_HEAD = {"center": [0., 0., 0.], "radii": [95., 104., 115.]}
DEFAULTS = dict(style="bob", bangs="sweep", layers=2, count=20, fringe_count=10,
                stations=64, crown_volume_mm=17., side_volume_mm=18.,
                length_offset_mm=-12., curl_radius_mm=23., curl_angle_deg=58.,
                bang_offset_mm=2., part=-.10, symmetry=.72, wave_mm=13.,
                wave_period_mm=140., wisps=8, ahoge=True, clearance_mm=1.5, accents=1,
                seed=7, color=[.14, .085, .24], highlight=[.62, .48, .88],
                strands=32, strokes=3, sides=12, nape=0, layered={}, finish={}, mounts={}, dress={})
OPTIONS = {"points", "front", "depth", "surface", "axis", "profile", "parent", "sampled",
           "mirror", "at", "group", "offset", "enabled", "width_scale", "thickness_scale",
           "roll_deg", "tip_offset_mm", "curl_angle_deg", "curl_radius_mm", "length_offset_mm",
           "clearance_mm", "fit", "keep_front", "stations", "tip", "bend", "root_across", "root_inset", "project"}
STANDARD = [[0, 1.8, 1.8, 1.1, 0], [.22, 9., 11., 5., 2], [.63, 13., 14., 6., 4],
            [.90, 6., 8., 3., 14], [1, 0., 0., 0., 21]]


def finite(x, tag, low=-100000, high=100000, integer=False):
    if (type(x) not in ((int,) if integer else (int, float))
            or not np.isfinite(x) or not low <= x <= high):
        raise ValueError(f"{tag} は {low}〜{high} の範囲にすること")
    return x


def array(value, cols, tag, *, knots=False):
    x = np.asarray(value, float)
    if x.ndim != 2 or x.shape[1] != cols or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError(f"{tag} には {cols} 列×2行以上の数値が必要")
    if knots and (x[0, 0] != 0 or x[-1, 0] != 1 or np.any(np.diff(x[:, 0]) <= 0)):
        raise ValueError(f"{tag} の1列目は 0 から 1 へ厳密に単調増加にする必要がある")
    return x


def vector(x, tag, size=3):
    a = np.asarray(x, float)
    if a.shape != (size,) or not np.isfinite(a).all():
        raise ValueError(f"{tag} には {size} 個の有限値が必要")
    return a


def keys(obj, allowed, tag):
    if not isinstance(obj, dict):
        raise ValueError(f"{tag} には JSON オブジェクトが必要")
    extra = set(obj)-set(allowed)
    if extra:
        raise ValueError(f"{tag} に未知のパラメータがある: {sorted(extra)}")


def validate_head(h):
    keys(h, {"center", "radii", "surface", "eyes", "landmarks", "coverage"}, "head")
    vector(h.get("center"), "center")
    if min(vector(h.get("radii"), "radii")) <= 0:
        raise ValueError("頭部モデルの3半径は正の値にすること")
    if "surface" in h:
        a = np.asarray(h["surface"], float)
        if a.ndim != 2 or min(a.shape)<3 or not np.isfinite(a).all() or a.min() <= 0:
            raise ValueError("頭皮半径のサンプリングが無効")
    for name, eye in h.get("eyes", {}).items():
        vector(eye["center"], name)
        if min(vector(eye["radii"], name, 2)) <= 0:
            raise ValueError(f"{name} の目の半径は正の値にすること")
    for name, pt in h.get("landmarks", {}).items():
        vector(pt, name)


def recipe(spec):
    raw = spec.get("recipe", {})
    keys(raw, DEFAULTS, "recipe")
    cfg = {**DEFAULTS, **raw}
    if cfg["style"] not in STYLES or cfg["bangs"] not in BANGS:
        raise ValueError(f"style は {STYLES}、bangs は {BANGS} から選択すること")
    if cfg["style"]=="layered_bob":
        from .layered import parameters
        cfg["layered"]=parameters(cfg["layered"])
    elif cfg["layered"]:
        raise ValueError("layered パラメータには layered_bob が必要")
    if cfg["finish"]:
        from .layered import finish_parameters
        cfg["finish"]=finish_parameters(cfg["finish"])
    if cfg["dress"]:
        from .dressing import settings
        if "binding" in spec:
            raise ValueError("段階スタイリングには裁断可能な髪束レシピが必要")
        cfg["dress"]=settings(cfg["dress"])
        if cfg["dress"]["flow"] and cfg["style"]!="layered_bob":
            raise ValueError("参考画像の髪束グループには layered_bob が必要")
    if not isinstance(cfg["mounts"],dict):
        raise ValueError("mounts はアクセサリコレクション名ごとに設定すること")
    cols=spec.get("context",{}).get("collection") or []
    for name,opt in cfg["mounts"].items():
        if "context" in spec and name not in ([cols] if isinstance(cols,str) else cols):
            raise ValueError(f"--context で髪飾りコレクション {name} を指定すること")
        keys(opt,{"gap_mm","x_mm","z_mm","tilt_deg"},name)
        for key,val in opt.items():
            finite(val,key,-90,90)
    if cfg["style"] in ("long", "wave") and "length_offset_mm" not in raw:
        cfg["length_offset_mm"] = 180.
    ranges = dict(layers=(1,5), count=(6,64), fringe_count=(3,32), stations=(12,256), nape=(0,36),
                  seed=(0,999999), wisps=(0,64), accents=(0,3), strokes=(0,15), strands=(1,1024), sides=(6,48))
    for name, (a, b) in ranges.items():
        finite(cfg[name], name, a, b, True)
    for name in ("crown_volume_mm","side_volume_mm","wave_mm","clearance_mm"):
        finite(cfg[name], name, 0, 300)
    for name in ("length_offset_mm","bang_offset_mm"):
        finite(cfg[name], name, -150, 1800)
    finite(cfg["curl_radius_mm"], "curl_radius_mm", 1, 200)
    finite(cfg["curl_angle_deg"], "curl_angle_deg", -160, 160)
    finite(cfg["wave_period_mm"], "wave_period_mm", 10, 1000)
    finite(cfg["symmetry"], "symmetry", 0, 1)
    finite(cfg["part"], "part", -.8, .8)
    if type(cfg["ahoge"]) != bool:
        raise ValueError("ahoge には true/false が必要")
    for tag in ("color", "highlight"):
        cols = vector(cfg[tag], tag)
        if (cols < 0).any() or (cols > 1).any():
            raise ValueError(f"{tag} には 0〜1 のリニア RGB が必要")
    return cfg


def generated(head, cfg, overrides):
    """Generate source definitions, with stable slots per group and layer."""
    result = {}
    style = cfg["style"]
    if style == "custom":
        return result
    if style == "layered_bob":
        from .layered import generate
        return generate(head,cfg,overrides)
    c, r = np.array(head["center"]), np.array(head["radii"])
    chin = head.get("landmarks", {}).get("chin", c-r)[2]
    eyes = [v["center"][2] for v in head.get("eyes", {}).values()]
    eye = np.mean(eyes) if eyes else c[2]-.25*r[2]
    top = cfg["crown_volume_mm"]
    side = cfg["side_volume_mm"]
    seed = cfg["seed"]
    split = cfg["part"]*r[0]
    t = np.linspace(0, 1, 109)
    def put(k, group, p, axis, width, depth, roll, *, fringe=False):
        if fringe:
            row = [(0,.07,.06,.26),(.24,.71,.68,.75),(.62,1.,1.,1.),
                   (.80,.86,.94,.76),(.92,.48,.62,.46),(.98,.106,.22,.14),(1,0,0,0)]
        else:
            row = [(0,.075,.07,.16),(.18,.65,.68,.68),(.47,1.,1.,1.),
                   (.72,.98,.96,.9),(.86,.68,.56,.61),(.94,.24,.34,.28),(.98,.055,.098,.087),(1,0,0,0)]
        profile = [[a,l*width*.5,b*width*.5,h*depth,roll*ease(a)] for a,l,b,h in row]
        result[k] = dict(group=group, points=p, axis=axis, profile=profile, fit=True)

    def noise(i, group, parity):
        # Mirror the random variations in paired slots only; inserting unrelated
        # wisps or changing output density cannot change any existing guide.
        def rand(k):
            return np.random.default_rng([seed, group, i, k]).uniform(-1,1,6)
        a = cfg["symmetry"]
        return (a*rand(0)+(1-a)*rand(1+parity)).tolist()

    tied = style in ("ponytail","twins","bun","braid")
    if cfg["bangs"] != "none":
        count = cfg["fringe_count"]
        for j in range(count):
            k = f"A{j+1:02}"
            f = (2*j+1)/count-1
            sign = -1 if f < 0 else 1
            a,b,d,g,e,_ = noise(min(j,count-j-1), 1, int(f>=0))
            fan = 56*f+1.7*b
            fall = cfg["bangs"]
            sweep = dict(sweep=10., parted=sign*10., straight=0., airy=6.)[fall]
            theta = np.radians(fan+(sweep*(1-t)**2-4*g*np.sin(pi*t)))
            off = (9 if fall=="straight" else 7+6*d+7*abs(f))
            if fall == "parted":
                off += 22*(1-abs(f))
                theta += sign*.09*t
            if fall == "sweep":
                off += 9*np.sin(f*4+.35)
            z = eye+off+cfg["bang_offset_mm"]+12*np.exp(-((abs(f)-.45)/.21)**2)
            alpha = np.arccos(np.clip((z-c[2])/r[2],-.8,.75))*t
            lift = top+4+3*e+(side*.78-top+1)*ease(t)-15*ease((t-.64)/.36)
            x = (r[0]+lift)*np.sin(alpha)*np.sin(theta)+split*(1-t)**2
            x += (6*b+sign*6+sweep*.68)*ease((t-.72)/.28)
            y = c[1]-(r[1]+lift)*np.sin(alpha)*np.cos(theta)-5*np.sin(pi*t)
            p = np.stack([c[0]+x,y,c[2]+(r[2]+lift*(1-t))*np.cos(alpha)],1)
            width = (2.12*(r[0]+side)/count)*(1.10 if fall=="airy" else 1.57)*(1+.19*a)
            put(k,"fringe",p,[cos(theta[0]),sin(theta[0]),0],width,6+g,sign*9+g*17,fringe=True)
    count = cfg["count"]
    start = 0 if cfg["bangs"]=="none" else 48.
    step = (360-2*start)/count
    for layer in range(cfg["layers"]):
        for j in range(count):
            k = f"B{layer+1}.{j+1:02}"
            local = overrides.get(k, {})
            a,b,d,g,e,f = noise(min(j,count-1-j),layer+10,int(j>=count/2))
            deg = start+step*(j+.5+.43*(layer%2)+.11*b)
            sign = 1 if deg < 180 else -1
            near = np.clip((88-min(deg,360-deg))/39,0,1)
            ang = radians(deg)
            axis = [cos(ang), sin(ang), 0]
            rad = finite(local.get("curl_radius_mm",cfg["curl_radius_mm"]),k+".radius",1,300)
            turn = finite(local.get("curl_angle_deg",cfg["curl_angle_deg"]*(.86+.14*a)),k+".turn",-165,165)
            offset = finite(local.get("length_offset_mm",cfg["length_offset_mm"]),k+".length",-180,2500)
            # Separate the meridian, free drop and circular turn. Tangents at
            # the joins are downwards. Arc length of the turned span is R*angle.
            inner = side+layer*8+3*d
            az = ang+sign*.14*(1-t)**2+(.09*a+.05)*np.sin(pi*t)
            h = top+layer*6+2*g
            alpha = t*(pi/2)
            puff = (h+(inner-h)*ease(t))
            crown = c+np.stack([(r[0]+puff)*np.sin(alpha)*np.sin(az)+split*(1-t)**2,
                                -(r[1]+puff)*np.sin(alpha)*np.cos(az),
                                (r[2]+h)*np.cos(alpha)],1)
            w = (r[0]+side)*radians(step)*(1.66+.16*a)
            if tied and near < .62:
                base = c+np.array([sign*r[0]*.97 if style=="twins" else 0.,r[1]*1.08,r[2]*.48])
                mid = crown[63]+np.array([sign*15,20,0])
                q = t[:,None]
                p = ((1-q)**3*crown[0]+3*(1-q)**2*q*crown[41]+3*(1-q)*q*q*mid+
                     q**3*(base+np.array([6*sin(ang),3*d,6*cos(ang)])))
                put(k,"gather",p,axis,w*1.32,11,12*b)
                continue
            ztip = chin-offset+layer*14+13*e+near*(32+14*a)-17*ease((min(deg,360-deg)-82)/45)
            theta = abs(radians(turn))
            drop = c[2]-ztip-rad*sin(theta)
            if drop < 1:
                raise ValueError(f"{k} の有効垂下長が不足している。毛先を下げるかカール半径を調整すること")
            fall = np.linspace(0, drop, max(4,int(drop/2)+2))
            phi = theta*np.linspace(.001,1,36) if theta>.0001 else np.empty(0)
            travel = np.r_[fall, drop+rad*phi]
            z = np.r_[fall,drop+rad*np.sin(phi)]
            fdrop = travel/travel[-1]
            bend = np.r_[np.zeros_like(fall),np.sign(turn)*rad*(1-np.cos(phi))]
            out = 6*np.sin(pi*fdrop)+4*fdrop-bend-8*ease(fdrop)*(1-near)
            cross = ((b*18-6+6*layer)*ease(fdrop)+sign*near*(-42*ease(fdrop))
                     -sign*(8+7*g)*ease((fdrop-.65)/.35))
            if style == "wave":
                out += cfg["wave_mm"]*np.sin(travel*2*pi/cfg["wave_period_mm"]+a)*ease(travel/44)
            p = crown[-1]+out[:,None]*[sin(ang),-cos(ang),0]+cross[:,None]*axis
            p[:,2] -= z
            # Follow the cheek in depth as the tip curls laterally.
            p[:,1] += (27+12*layer)*near**1.45*ease(fdrop)
            p[:,0] -= sign*(5+7*layer)*near*ease(fdrop)
            p[:,0] -= sign*21*ease((min(deg,360-deg)-147)/27)*ease(fdrop)
            path = np.vstack([crown[:-1],p])
            path = resample(path,180)
            for _ in range(7):
                path[1:-1] = .25*(path[:-2]+2*path[1:-1]+path[2:])
            put(k,"temple" if near>.25 else "back",path,axis,w,10+3*d,15*f+sign*near*13)
            result[k]["curl_angle_deg"] = turn
            result[k]["curl_radius_mm"] = rad
            result[k]["length_offset_mm"] = offset

    if cfg["nape"] and not tied:
        # Short, broad underlayer behind the ear. Roots sit inside the back volume.
        for j in range(cfg["nape"]):
            a,b,d,g,e,_ = noise(min(j,cfg["nape"]-1-j),78,int(j*2>=cfg["nape"]))
            angle=radians(101+158*(j+.5)/cfg["nape"])
            nape_z=chin-cfg["length_offset_mm"]-28+10*b+23*abs(sin(angle))**3
            u=t[:,None]
            base=scalp(head,np.degrees(angle),67,4)
            outside=np.array([sin(angle),-cos(angle),0])
            axis=np.array([cos(angle),sin(angle),0])
            span=base[2]-nape_z
            mid=base+outside*14-[0,0,.45*span]
            end=c+np.array([.84*r[0]*sin(angle),-.9*r[1]*cos(angle),nape_z-c[2]])
            p=(1-u)**3*base+3*(1-u)**2*u*mid+3*(1-u)*u**2*(end+outside*26+[0,0,.15*span])+u**3*(end+axis*(12*a))
            key=f"N{j+1:02}"
            put(key,"nape",p,axis,5.3*r[0]/cfg["nape"],10.,12*g)
            result[key]["profile"]=[[0,2,2,1,0],[.32,22,21,7,0],[.80,20,21,8,4*d],
                [.93,13,12,4,9*d],[1,0,0,0,15*d]]
            for row in result[key]["profile"]:
                row[1]*=.12*r[0]/cfg["nape"]
                row[2]*=.12*r[0]/cfg["nape"]
    if tied:
        for sign in ([1,-1] if style=="twins" else [0]):
            base = c+np.array([sign*r[0]*.97,r[1]*1.08,r[2]*.48])
            chunks = 3 if style=="braid" else 7
            for j in range(chunks):
                angle = 2*pi*j/chunks
                a = angle+2*pi*t
                if style=="bun":
                    radius=34+7*np.cos(2*pi*t+angle)
                    p = base+np.stack([radius*np.sin(a),23+14*np.sin(2*pi*t-angle),radius*np.cos(a)],1)
                elif style=="braid":
                    p = base+np.stack([16*np.sin(4*pi*t+angle),22*ease(t*4)+8*np.cos(8*pi*t+2*angle),
                                       -(r[2]*2.1+cfg["length_offset_mm"])*t],1)
                else:
                    spread = .2+np.sin(pi*t)
                    p = base+np.stack([17*np.cos(angle)*spread+sign*t*56, 55*(1-np.exp(-5*t))+18*np.sin(angle)*spread,
                                       20*np.sin(2*pi*t)-(2*r[2]+cfg["length_offset_mm"])*t],1)
                put(f"T{sign+1}.{j+1}","tail",p,[0,1,0] if style=="bun" else [1,0,0],29,16,18*sin(angle))
    for j in range(cfg["wisps"]):
        sign = (-1)**j
        a,b,d,g,e,f = noise(j//2, 33, j%2)
        ang = radians(sign*(54+(j//2%5)*9+6*a))
        polar = 23+(69+12*d+7*(j//2%4))*t
        p = scalp({"center":c,"radii":r},np.degrees(ang)+sign*5*np.sin(pi*t),
                  polar,top+6+9*np.sin(pi*t)+4*e)
        u = np.clip((t-.6)/.4,0,1)
        p[:,0] += sign*(39+14*b)*u**2
        p[:,1] -= (14+7*g)*u**2
        p[:,2] += d*22*t+(16+13*a)*u**3
        put(f"W{j+1:02}","wisp",p,[cos(ang),sin(ang),0],3.4+1.4*f,1.7,20*e)
    if cfg["ahoge"]:
        u=t[:,None]
        points = (c+[split,0,r[2]+top-3]+3*(1-u)**2*u*[41,-1,35]+
                  3*(1-u)*u**2*[-4,-15,68]+u**3*[-25,-26,35])
        put("F01","ahoge",points,[1,0,0],8.,4.8,27)
    for k,source in list(result.items()):
        if source["group"] not in ("back","temple","fringe"):
            continue
        fringe = source["group"]=="fringe"
        for layer in range(cfg["accents"]):
            rng=np.random.default_rng([seed,92,layer]+list(k.encode()))
            x,y,z = rng.uniform(-1,1,3).tolist()
            angle = np.arctan2(source["axis"][1],source["axis"][0])
            lateral = np.array([cos(angle),sin(angle),0])
            radial = np.array([sin(angle),-cos(angle),0])
            shift = lateral*(7+5*y)*(1 if x>0 else -1)+radial*(6+6*x)+[0,0,6*z-3]
            if not fringe:
                shift += radial*(3+9*y)+lateral*(12*z)+[0,0,-5+8*x]
            result[f"{k}.d{layer+1}"] = dict(group="accent",parent=k,at=.37+.19*y,
                root_across=.63*x,tip_offset_mm=shift,width_scale=.28+.22*abs(y),
                thickness_scale=.48,roll_deg=16*z)
    return result


def construct(k, item, locks, head, cfg, cuts=None):
    source_n = len(locks[item["mirror"]].points) if "mirror" in item else cfg["stations"]
    n = finite(item.get("stations",source_n),k+".stations",8,512,True)
    t = np.linspace(0,1,n)
    axis = vector(item.get("axis",[1,0,0]),k+".axis")
    if length(axis) < 1e-6:
        raise ValueError(f"{k} の幅軸は 0 ベクトルにできない")
    parent = item.get("parent",item.get("mirror",""))
    origin = locks.get(parent)
    profile = item.get("profile",STANDARD)
    default_tip = "point"
    if any(type(item.get(k2,False))!=bool for k2 in ("fit","keep_front")):
        raise ValueError(f"{k} の fit と keep_front は true / false にすること")
    if not isinstance(item.get("group","custom"),str):
        raise ValueError(f"{k} の group は文字列にすること")
    if "sampled" in item:
        # A finished section and its centre must stay on the same station. A
        # parent here describes the junction, not another path to resample.
        keys(item, {"sampled","axis","group","parent","at","enabled"}, k)
        if cfg["style"] != "custom" or cfg.get("dress"):
            raise ValueError(f"{k} の sampled には再造形しない custom レシピが必要")
        rows = array(item["sampled"],7,k+".sampled")
        if not 8 <= len(rows) <= 512 or (length(np.diff(rows[:,:3],axis=0)) < 1.e-7).any():
            raise ValueError(f"{k} には重複しない隣接断面が 8〜512 個必要")
        tip = rows[-1,3:6]
        if (rows[:-1,3:6] <= 0).any() or not ((tip == 0).all() or (tip > 0).all()):
            raise ValueError(f"{k} の断面幅・厚みは正の値にすること（先端のみ全て 0 可）")
        if parent:
            finite(item.get("at",.72),k+".at",0,1)
        return Lock(k,item.get("group","custom"),rows[:,:3].copy(),rows[:,3:].copy(),
                    axis,parent=parent)
    if "mirror" in item:
        p = origin.points.copy()
        p[:,0] = 2*head["center"][0]-p[:,0]
        if n!=len(p):
            p = resample(p,n)
        axis = origin.axis*[1,-1,-1]
        if "profile" not in item:
            prof = origin.profile[:,[1,0,2,3]].copy()
            prof[:,3] *= -1
            profile = np.column_stack((arc(origin.points),prof))
            if prof[-1,0]>0:
                default_tip = "flat"
    elif "parent" in item:
        at = finite(item.get("at",.72),k+".at",0,.98)
        across = finite(item.get("root_across",0),k+".across",-1,1)
        q = origin.strip([across])[:,0] if across else origin.points
        u = arc(origin.points)
        s = at+(1-at)*t
        p = interp(s,np.column_stack((u,q)),False)
        # The mathematical ellipse is outside the inscribed polygon between
        # vertices. Embed the first few stations before the branch emerges.
        inset=finite(item.get("root_inset",0),k+".root_inset",0,1)
        if inset:
            centerline=interp(s,np.column_stack((u,origin.points)),False)
            p+=(centerline-p)*(inset*(1-ease(t/.21)))[:,None]
        w,b = origin.frames()
        axis = interp(s[:1],np.column_stack((u,w)),False)[0]
        if "profile" not in item:
            section = interp(s,np.column_stack((u,origin.profile)),False)
            section[:, :3] *= .48
            section[:, :3] *= (.04+.96*ease(t/.36))[:,None]
            section[:,3] -= section[0,3]
            profile = np.column_stack((t,section))
    elif "front" in item:
        front = interp(t, array(item["front"],3,k+".front",knots=True))
        depth = interp(t, array(item.get("depth"),2,k+".depth",knots=True))
        p = np.column_stack((front[:,0],depth[:,0],front[:,1]))
    elif "surface" in item:
        a,b,h = interp(t, array(item["surface"],4,k+".surface",knots=True)).T
        p = scalp(head,a,b,h)
        if "axis" not in item:
            axis = np.array([cos(radians(a[0])),sin(radians(a[0])),0])
    elif "points" in item:
        q = array(item["points"],3,k+".points")
        p = interp(t,np.column_stack((arc(q),q)),len(q)<n)
    else:
        raise ValueError(f"{k} に points / surface / front+depth / parent / mirror が不足している")
    root = p[0].copy()
    if "offset" in item:
        v = interp(t,array(item["offset"],4,k+".offset",knots=True))
        if "parent" in item and (length(v[0])>1e-8 or length(v[1])>.5):
            raise ValueError(f"{k} の分岐始点は親束に接続させること。オフセットは 0 から滑らかに広げること")
        p += v
    if "tip_offset_mm" in item:
        p += ease((t-.12)/.88)[:,None]*vector(item["tip_offset_mm"],k+".tip")
    if "bend" in item:
        w,b = basis(p,axis,np.zeros(n))
        x,y = interp(t,array(item["bend"],3,k+".bend",knots=True)).T
        p += x[:,None]*w+y[:,None]*b
    table = array(profile,5,k+".profile",knots=True)
    if np.any(table[:-1,1:4]<=0) or np.any(table[-1,1:4]<0):
        raise ValueError(f"{k} の断面幅・厚みは正の値にすること（先端のみ 0 可）")
    t = arc(p)
    prof = interp(t,table)
    if item.get("view_facing"):
        # A split near the silhouette can inherit a nearly edge-on width
        # axis. Use the transverse projection of its own observed ribbon.
        direction=unit(np.gradient(p,axis=0))
        target=unit(np.cross([0.,1.,0.],direction))
        along,cross=basis(p,axis,np.zeros(n))
        angle=np.unwrap(np.arctan2((target*cross).sum(1),(target*along).sum(1)))
        angle-=np.round(angle[0]/np.pi)*np.pi
        prof[:,3]+=np.degrees(angle)*ease(t/.27)
    prof[:, :2] *= finite(item.get("width_scale",1), k+".width_scale",.01,100)
    prof[:, 2] *= finite(item.get("thickness_scale",1), k+".thickness_scale",.01,100)
    prof[:, 3] += finite(item.get("roll_deg",0), k+".roll_deg",-360,360)*t
    if item.get("tip",default_tip) == "point":
        prof[-1,:3] = 0
    elif item.get("tip",default_tip)!="flat" or min(prof[-1,:3])<=0:
        raise ValueError(f"{k} のフラット先端には非ゼロの終端断面が必要。tip は point / flat から選択")
    if cuts is not None and cfg.get("dress"):
        from .dressing import cut
        cuts[k]=cut(k,item.get("group","custom"),parent,prof,p,cfg["dress"])
    lock = Lock(k,item.get("group","custom"),p,prof,axis,parent=parent)
    if item.get("fit",False):
        gap = finite(item.get("clearance_mm",cfg["clearance_mm"]), k+".clearance",0,300)
        keep=item.get("keep_front",False)
        lock.points = surface_fit(head,p,gap+prof[:,2]*.5,keep_front=keep)
        for _ in range(4):
            gap_ring = clearance(head,lock.rings())[0].min(axis=1)
            if gap_ring.min()>=gap-.005:
                break
            current = clearance(head,lock.points)[0]
            lock.points = surface_fit(head,lock.points,current+np.maximum(gap-gap_ring,0),keep_front=keep)
    if "project" in item:
        # A target is given in orthographic mm, not in an unspecified pixel space.
        anchors = {}
        for view, data in item["project"].items():
            dims = {"front":[0,2],"side":[1,2],"top":[0,1]}.get(view)
            if dims is None:
                raise ValueError(f"{k} の未知の視点: {view}")
            targets = interp(t,array(data,3,k+".project",knots=True))
            for dim,col in zip(dims,targets.T):
                if dim in anchors and abs(anchors[dim]-col).max()>.001:
                    raise ValueError(f"{k} のマルチビューが {'XYZ'[dim]} 軸で矛盾している（偏差 {abs(anchors[dim]-col).max():.3f} mm）")
                anchors[dim] = col
                lock.points[:,dim] = col
        lock.anchors = anchors
    if "parent" in item and length(lock.points[0]-root)>.001:
        raise ValueError(f"{k} の頭皮クリアランスまたは投影制約により分岐が離脱してしまう")
    return lock


def definitions(spec, cfg):
    overrides = spec.get("locks",{})
    if not isinstance(overrides,dict):
        raise ValueError("locks は髪束 ID をキーとするオブジェクトにすること")
    for k,item in overrides.items():
        if not isinstance(k,str) or not k or len(k.encode())>40:
            raise ValueError("髪束 ID の長さは 1〜40 バイトにすること")
        keys(item,OPTIONS,k)
    auto = generated(spec["head"],cfg,overrides)
    result = {}
    for k in dict.fromkeys((*auto,*overrides)):
        patch = overrides.get(k,{})
        if type(patch.get("enabled",True))!=bool:
            raise ValueError(f"{k} の enabled は true / false にすること")
        owner = auto.get(k,{}).get("parent")
        if not patch.get("enabled",True) or (owner and not overrides.get(owner,{}).get("enabled",True)):
            continue
        sources = set(patch) & {"points","front","surface","parent","mirror","sampled"}
        if "sampled" in sources:
            sources.discard("parent")
        if len(sources)>1 or ("depth" in patch and "front" not in patch):
            raise ValueError(f"{k} には一意の位置ソースが必要（front と depth は同時指定）")
        for name in ("curl_angle_deg","curl_radius_mm","length_offset_mm"):
            if name in patch and (sources or name not in auto.get(k,{})):
                raise ValueError(f"{k} のカスタムパスでは {name} を使用できない。bend または offset を編集すること")
        if "parent" not in patch and {"at","root_across","root_inset"} & set(patch) and (sources or not owner):
            raise ValueError(f"{k} の at・root_across・root_inset には parent が必要")
        result[k] = {**({} if sources else auto.get(k,{})),**patch}
    return result
