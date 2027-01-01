"""Turn measured back-view contours into broad, layered groups of locks."""
import numpy as np
from .geometry import arc, basis, ease, interp, length, resample, unit
from .recipes import array, keys, finite


def compile_view(data,view):
    if data.get("view")!=view or data.get("format")!=1 or not data.get("bundles"):
        raise ValueError(f"スタイリングには {view} の認識データと有効なメイン輪郭線が必要")
    x0=data.get("center_x",data["part_px"][0])
    y0=data["crown_y"]
    height=data["hem_y"]-y0
    if height<=0:
        raise ValueError("頭頂は毛先より高い位置にある必要がある")
    bands={}
    for name,style in data["bundles"].items():
        keys(style,{"kind","level","width","members"},"bundle")
        if name not in data["tracks"]:
            raise ValueError(f"輪郭線が不足している: {name}")
        rec=data["tracks"][name]
        p=array(rec["points"],2,name)
        if np.count_nonzero(rec["visible"])<5:
            raise ValueError(f"{name} の可視区間が短すぎる")
        # Preserve the measured sweeps in a head-relative, unmirrored chart.
        uv=(p-[x0,y0])/height
        if np.ptp(uv[:,1])<.16:
            raise ValueError(f"{name} の可視弧長がメイン束を支えるのに不足している")
        edge=interp(np.linspace(0,1,24),np.column_stack((arc(uv),uv)),False)
        bands[name]=dict(spine=edge.round(6).tolist(),**style)
        bands[name].setdefault("level",0. if style.get("kind")=="under" else 1.)
        if "ribbon" in rec:
            region=rec["ribbon"]
            sides=np.asarray(region["sides"],float)
            if sides.shape!=(len(p),2,2):
                raise ValueError(f"{name} の両側輪郭線と中心線のサンプル点数が一致しない")
            # Keep transverse widths only where both edges remain visible.
            # Bridge the gaps along the same curve instead of measuring
            # against the occluding stroke at a crossing.
            ok=np.asarray(region["edge_visible"],bool).all(axis=1)
            if np.count_nonzero(ok)<4:
                raise ValueError(f"{name} の有効な両側線画が不足している")
            sizes=length(sides[:,1]-sides[:,0])/height
            widths=np.interp(np.linspace(0,1,len(edge)),arc(uv)[ok],sizes[ok])
            widths=np.convolve(np.pad(widths,2,mode="edge"),[1,2,3,2,1],"valid")/9
            bands[name]["widths"]=widths.round(6).tolist()
            bands[name]["members"]=1
            if region.get("parent"):
                if view!="back":
                    raise ValueError("側縁の分岐には背面座標が必要")
                bands[name]["parent"]=region["parent"]
    # Estimate local scale from separation between adjacent edges at midrun.
    for name,band in bands.items():
        if "widths" in band:
            band["width"]=float(np.clip(max(band["widths"]),.02,.45))
            continue
        p=np.asarray(band["spine"])
        y=np.clip(.43,p[:,1].min()+.035,p[:,1].max()-.035)
        positions={}
        for k,other in bands.items():
            xy=np.asarray(other["spine"])
            if not other.get("parent") and xy[0,1]<=y<=xy[-1,1] and other.get("kind","veil")==band.get("kind","veil"):
                positions[k]=float(np.interp(y,xy[:,1],xy[:,0]))
        if name not in positions:
            raise ValueError(f"{name} の幅を決定できない")
        distances=[x-positions[name] for x in positions.values()]
        gaps=[min((sign*v for v in distances if sign*v>.012),default=.104) for sign in [-1,1]]
        band.setdefault("width",round(float(np.clip(sum(gaps)*.87,.106,.195)),5))
        if data.get("selection") is not None:
            # A short return or narrow gap already accounts for one edge.
            # Giving every such edge two satellites triples the apparent tips.
            main=(data["tracks"][name]["selection"]=="sweep" and band["width"]>=.12)
            band.setdefault("members",3 if main and view=="back" else 1)
    crosses=[]
    for hit in data["crossings"]:
        if hit["over"] in bands and hit["under"] in bands:
            loc=((np.array(hit["xy"])-[x0,y0])/height).round(6).tolist()
            crosses.append(dict(over=hit["over"],under=hit["under"],uv=loc))
    return bands,crosses


def compile_flow(data,flank=None):
    """Keep only selected observations and local overlap evidence in the recipe."""
    bands,crosses=compile_view(data,"back")
    if flank:
        # The oblique drawing covers one ear. Preserve provenance, including
        # which half was reflected, without stretching a back trace to the ear.
        side,order=compile_view(flank,"rear-three")
        for prefix,yaw in (("F.",42.),("M.",-42.)):
            for k,b in side.items():
                if prefix+k in bands:
                    raise ValueError(f"髪束グループが重複している: {prefix+k}")
                bands[prefix+k]=dict(b,yaw=yaw)
            crosses.extend(dict(over=prefix+r["over"],under=prefix+r["under"],uv=r["uv"]) for r in order)
    return dict(bands=bands,order=crosses,pitch_mm=8.,fan_mm=6.,width_scale=1.,
                liner_inset_mm=18.,side_release_mm=31.,curl_relief_mm=12.,nape_tuck_mm=26.)


def settings(flow):
    keys(flow,{"bands","order","pitch_mm","fan_mm","width_scale","atlas",
               "liner_inset_mm","side_release_mm","curl_relief_mm","nape_tuck_mm"},"flow")
    if not isinstance(flow.get("bands"),dict) or not flow["bands"]:
        raise ValueError("flow には髪束グループが必要")
    for name,b in flow["bands"].items():
        if not name or len(name.encode())>30 or not name.replace(".","").isalnum():
            raise ValueError("髪束グループ名を確認すること")
        extra=set()
        if "atlas" in flow:
            extra={"id","width_mm","thick_mm","taper","zone","offset_mm","sweep_mm","release_mm",
                   "relief","reach","spread","crest_mm","smooth_mm","depth","roll","mirror","runs","reverse","profile",
                   "tail_mm","return_mm","arch_mm","drop_mm","hook"}
            finite(b["width_mm"],"width_mm",1.,115.)
            finite(b["thick_mm"],"thick_mm",.5,35.)
            finite(b.get("taper",.68),"taper",.48,.86)
            if b.get("zone")=="pair":
                extra.update({"opposite","arch","sign"})
                other=flow["bands"].get(b["opposite"],{})
                if b["sign"] not in (-1,1) or other.get("opposite")!=name or other.get("sign")!=-b["sign"]:
                    raise ValueError(f"{name} に対応する反対側の髪束がない")
            if "hook" in b:
                radius,turn=b["hook"]
                finite(radius,"hook radius",4.,100.)
                finite(turn,"hook turn",5.,170.)
            if b["zone"]!="wing":
                array(b["relief"],2,"relief",knots=True)
            elif len(b["depth"])!=len(b["spine"]):
                raise ValueError(f"{name} に側面の奥行きが不足している")
        keys(b,{"spine","kind","members","width","level","yaw","widths","parent"}|extra,"flow.bands")
        finite(b.get("yaw",0.),"yaw",-90.,90.)
        array(b["spine"],2,name)
        if "widths" in b:
            arr=np.asarray(b["widths"],float)
            if arr.shape!=(len(b["spine"]),) or not ((arr>0)&(arr<.6)).all() or b.get("members")!=1:
                raise ValueError(f"{name} の区間幅と単束設定を確認すること")
        if "parent" in b:
            parent=flow["bands"].get(b["parent"])
            if not parent or b["parent"]==name or parent.get("parent") or "widths" not in b or b.get("yaw"):
                raise ValueError(f"{name} に有効な背面メイン束がない")
        if b.get("kind","veil") not in (("veil","under","lace","loop") if "atlas" in flow else ("veil","under")):
            raise ValueError(f"未知の髪レイヤー: {name}")
        if b.get("members",3) not in (1,3,5):
            raise ValueError("各グループは 1・3・5 束のいずれかにすること")
        finite(b["width"],"width",.02,.45)
        finite(b.get("level",0.),"level",0.,9.)
    for row in flow["order"]:
        keys(row,{"over","under","uv","yaw"},"flow.order")
        if any(row[k] not in flow["bands"] for k in ("over","under")) or row["over"]==row["under"]:
            raise ValueError(f"レイヤー順が未知または同一の髪束グループを参照している: {row}")
        if "yaw" in row and "atlas" in flow:
            finite(row["yaw"],"yaw",-90.,90.)
        elif flow["bands"][row["over"]].get("yaw",0)!=flow["bands"][row["under"]].get("yaw",0):
            raise ValueError("交点上の2本の輪郭線は同一視点由来である必要がある")
        if np.asarray(row["uv"]).shape!=(2,) or not np.isfinite(row["uv"]).all():
            raise ValueError("交点には2つの座標が必要")
    finite(flow["pitch_mm"],"pitch_mm",1.,20.)
    finite(flow["fan_mm"],"fan_mm",0.,35.)
    finite(flow["width_scale"],"width_scale",.35,2.)
    for name in ("liner_inset_mm","side_release_mm","curl_relief_mm","nape_tuck_mm"):
        finite(flow[name],name,0.,65.)


def levels(flow):
    # Do not propagate a guessed global front/back order from unrelated lines.
    # A directed relation only adjusts the material near its measured crossing.
    bands=flow["bands"]
    lifts={name:[] for name in bands}
    for r in flow["order"]:
        a,b=r["over"],r["under"]
        lower=bands[b].get("level",0.)
        need=max(0.,lower+1.25-bands[a].get("level",0.))
        lifts[a].append((np.asarray(r["uv"]),need))
    return lifts


def frame(head,cfg):
    c=np.asarray(head["center"])
    rx,ry,rz=head["radii"]
    top=rz+cfg["crown_volume_mm"]
    chin=head.get("landmarks",{}).get("chin",c-[0,0,rz])[2]-c[2]
    return top,top-chin+cfg["length_offset_mm"],rx*cfg["part"]


def back_frame(yaw):
    """Columns are projected left, toward camera and up (mirrored if yaw < 0)."""
    theta=np.deg2rad(abs(yaw))
    s,c=np.sin(theta),np.cos(theta)
    sign=-1 if yaw<0 else 1
    return np.array([[sign*c,sign*s,0],[-s,c,0],[0,0,1.]])


def side_branch(head,cfg,b,owner):
    """Use the measured X,Z exit while staying alongside the parent in depth."""
    from .dressing import fair
    top,height,part=frame(head,cfg)
    p=np.asarray(b["spine"])
    spine=np.asarray(owner["points"])-head["center"]
    z=top-p[:,1]*height
    x=part-p[:,0]*height
    # Attach a little above the first visible stroke. The new strip follows
    # the parent's actual Y, including its tuck towards the cheek.
    arrival=np.argmin(abs(spine[:,2]-z[0]))
    at=float(np.clip(arc(spine)[arrival]-.105,.16,.82))
    tail=np.column_stack((x,z))
    stations=np.linspace(0,1,71)
    base=interp(at+(1-at)*stations,np.column_stack((arc(spine),spine)),False)
    prefix=base[:9][:,[0,2]]
    guide=np.vstack((prefix,tail))
    coord=arc(guide)
    target=interp(stations,np.column_stack((coord,guide)),False)
    delta=fair(target,9.)-base[:,[0,2]]
    delta*=ease(stations/.18)[:,None]
    widths=np.interp(stations,coord[len(prefix):],b["widths"])*height
    # A crossing can look like a short width spike. Preserve the smooth
    # width trend while retaining the original section data for inspection.
    widths=fair(np.column_stack((stations*160,widths)),12.)[:,1]
    widths=np.clip(widths,.013*height,.035*height)
    size=widths*(.07+.93*ease(stations/.29))*(1-ease((stations-.84)/.16))
    profile=np.column_stack((stations,size*.5,size*.5,size*.54,stations*0))
    return dict(parent="G."+b["parent"],at=at,group=b.get("kind","under"),
                offset=np.column_stack((stations,delta[:,0],stations*0,delta[:,1])),
                profile=profile,fit=True,primary=False,view_facing=True)


def build(head,cfg):
    from .dressing import fair
    from .layered import spline
    flow=cfg["dress"]["flow"]
    if "atlas" in flow:
        from .atlas_flow import build as build_atlas
        return build_atlas(head,cfg)
    lifts=levels(flow)
    c=np.asarray(head["center"])
    rx,ry,rz=head["radii"]
    side=rx+cfg["side_volume_mm"]
    top,height,part=frame(head,cfg)
    guided_flank=any(g.get("yaw") and "widths" in g for g in flow["bands"].values())
    out={}
    for name,b in sorted(flow["bands"].items(),key=lambda pair:"parent" in pair[1]):
        if b.get("parent"):
            branch=side_branch(head,cfg,b,out["G."+b["parent"]])
            out["G."+name]=dict(branch,bundle=name)
            continue
        group=b.get("kind","veil")
        yaw=b.get("yaw",0.)
        under=group=="under"
        pitch=flow["pitch_mm"]
        pts=np.asarray(b["spine"])
        # The hidden roots meet under the crown. Use visible evidence only
        # below the part, where the image is no longer dominated by the ears.
        pts=pts[pts[:,1]>.175]
        if len(pts)<3:
            raise ValueError(f"髪束グループ {name} に頭頂より下の可視区間が不足している")
        x=part-pts[:,0]*height
        z=top-pts[:,1]*height
        radial=side+(5 if not under else 2)
        dome=np.sqrt(np.maximum(.045,1-(np.maximum(z-7,0)/(top-7))**2))
        r=radial*dome
        depth=ry*(1.225 if not under else 1.145)
        if yaw:
            depth=radial+.015*side
        flank=not yaw and under and np.median(abs(x))>.52*side
        # Map the drawing to an elliptical shell. Preserve the front projection
        # over its visible domain, easing softly around the side silhouette.
        q=x/r
        phi=np.arcsin(np.clip(q,-.98,.98))
        x=r*np.sin(phi)
        y=depth*dome*np.cos(phi)
        if flank:
            # The same horizontal coordinate occurs twice on the ellipse
            # when a tip turns inward. Let it continue towards the cheek.
            release=ease((pts[:,1]-.72)/.27)
            y=y*(1-release)+(.44*ry-29*release)*release
            z+=9*release
        base=b.get("level",0.)
        rise=np.full(len(z),base,float)
        for loc,gain in lifts[name]:
            # Nearby observations on one lock describe the same raised arc.
            # Stacking the displacements would inflate its profile.
            rise=np.maximum(rise,base+gain*np.exp(-.5*(length(pts-loc)/.135)**2))
        y+=(pitch*rise+(4 if not under else 0))*ease(pts[:,1]/.44)
        if yaw:
            # At the ear, let the tip return to the support shell. Keep
            # the measured bend in the source projection unchanged.
            y-=2*ease((arc(pts)-.72)/.28)
            if guided_flank:
                # Seat the shoulder under the ear. Fade out this depth
                # adjustment before the observed overlap.
                y-=.115*side*(1-ease((pts[:,1]-.31)/.20))
        if not flank:
            # A common support turns in towards the neck. Depth is never
            # extended just to make the measured tip longer in projection.
            y-=flow["nape_tuck_mm"]*ease((20-z)/104.)*(.67 if under else 1.)
        root=np.array([part,ry*.05,top-25])
        route=np.column_stack((x,y,z))
        if pts[0,1]>.32:
            # A lower layer can be occluded almost all the way to its tip.
            # Run the concealed section inside the visible shell.
            lead=np.linspace(.19,pts[0,1],6)[:-1]
            zh=top-lead*height
            xh=x[0]*ease(lead/max(.33,pts[0,1]))
            yh=ry*1.15*np.sqrt(np.maximum(.03,1-(xh/side)**2-(np.maximum(0,zh)/top)**2))
            yh-=flow["nape_tuck_mm"]*.64*ease((20-zh)/104.)
            if yaw:
                # On an oblique flank the same latitude can be nearly
                # tangent to the camera. Approach it at a stable azimuth.
                ratio=np.sqrt(np.maximum(.045,1-(np.maximum(zh-7,0)/(top-7))**2))/dome[0]
                ratio*=.89+.11*ease(lead/pts[0,1])
                xh=part+(x[0]-part)*ratio
                yh=y[0]*ratio
                if guided_flank:
                    yh-=9*(1-ease((lead-.18)/.20))
            route=np.vstack((np.column_stack((xh,yh,zh)),route))
        if yaw:
            route[:,0]-=part
            route=route@back_frame(yaw).T
            route[:,0]+=part
        landmarks=route[-len(pts):]
        crown=np.array([part+route[0,0]*.18,ry*.28,top-9.-5*under])
        p=spline(np.vstack((root,crown,route)),215)
        p=resample(fair(p,9.),len(p))
        t=arc(p)
        tangent=unit(np.gradient(p,axis=0))
        normal=unit(np.column_stack((p[:,0]/side**2,p[:,1]/depth**2,np.maximum(p[:,2],0)/top**2)))
        w=unit(np.cross(normal,tangent))
        n=unit(np.cross(tangent,w))
        width=height*b["width"]*flow["width_scale"]*(.68 if under else 1.)
        if yaw:
            width*=.58
        # The parent is a full, rounded lock. Its neighbours share the bend
        # and only peel away where the cross-section starts to narrow.
        envelope=interp(t,np.array([[0,.09],[.19,.61],[.4,.99],[.59,1.],
                        [.73,.92],[.84,.70],[.92,.42],[.97,.18],[1,0]]))[:,0]
        count=b.get("members",3)
        if count==1 and yaw:
            envelope*=1-.35*ease((t-.64)/.33)
        for j in range(-(count//2),count//2+1):
            k="G."+name+("" if not j else (".a" if j<0 else ".b")+str(abs(j)))
            data=cfg["seed"]+sum((i+1)*ord(ch) for i,ch in enumerate(k))
            rng=np.random.default_rng(data)
            phase,tail,lift=rng.uniform(-1,1,3)
            if j:
                ratio=abs(j)/(count//2)
                offset=(.18+.235*ratio)*width*envelope
                spread=ease((t-.54)/.46)
                offset+=spread*(flow["fan_mm"]*(1+.46*phase)+.13*width*ratio)*(.42 if under else .85)
                if yaw:
                    offset*=1-.66*spread
                # Stagger the ends along the group tangent, never pull a thin
                # strand out of the side of the head to suggest a back sweep.
                route=p+np.sign(j)*offset[:,None]*w
                route+=n*((.8+1.3*lift)*envelope)[:,None]
                route+=tangent*(((-14.+10*tail) if yaw else (-5.+8*tail))*spread)[:,None]
                # Offsetting a tight inside arc can otherwise create a cusp.
                # Average the offset over material distance on the parent.
                delta=fair(np.column_stack((t*length(np.diff(p,axis=0)).sum(),route-p)),16.)
                route=resample(fair(p+delta[:,1:],11.),len(t))
            else:
                route=p
            tw=unit(np.gradient(route,axis=0))
            goal=unit(np.cross(n,tw))
            axis=goal[0]
            along,cross=basis(route,axis,np.zeros(len(t)))
            roll=np.degrees(np.unwrap(np.arctan2((goal*cross).sum(1),(goal*along).sum(1))))
            section=width*envelope*(.29 if j else .9 if count==1 else .77)
            thickness=(4.4 if j else 9.5)*envelope**.72
            if yaw:
                thickness*=.83
            if "widths" in b:
                # Map the visible cross-sections to their own material
                # stations. Limit foreshortening compensation near the rim.
                sizes=height*np.asarray(b["widths"])[-len(landmarks):]
                indices=np.maximum.accumulate(length(landmarks[:,None]-p[None]).argmin(1))
                measured=np.interp(t,t[indices],sizes)
                projected=goal@back_frame(yaw)
                measured/=np.clip(length(projected[:,[0,2]]),.78,1.)
                blend=ease((t-t[indices[0]]+.13)/.16)
                section=(section*(1-blend)+measured*blend)*(1-ease((t-.91)/.09))
                thickness=np.minimum(9.,section*.47)
            profile=np.column_stack((t,section*.49,section*.51,thickness,roll))
            out[k]=dict(group=group,points=c+route,axis=axis,profile=profile,fit=True,
                        bundle=name,primary=not j)
    return out


def ray_depth(rings,x,z):
    """Frontmost Y of the closed section walls on an orthographic back ray."""
    lo,hi=rings.min(axis=1),rings.max(axis=1)
    lower=np.minimum(lo[:-1],lo[1:])
    upper=np.maximum(hi[:-1],hi[1:])
    ids=np.flatnonzero((lower[:,0]<=x)&(upper[:,0]>=x)&(lower[:,2]<=z)&(upper[:,2]>=z))
    if not len(ids):
        return None
    a,b=rings[ids],rings[ids+1]
    c,d=np.roll(b,-1,axis=1),np.roll(a,-1,axis=1)
    p=np.vstack((a,a))
    u,v=np.vstack((b,c))-p,np.vstack((c,d))-p
    det=u[:,:,0]*v[:,:,2]-v[:,:,0]*u[:,:,2]
    det=np.where(abs(det)<1e-10,np.nan,det)
    dx,dz=x-p[:,:,0],z-p[:,:,2]
    i=(dx*v[:,:,2]-dz*v[:,:,0])/det
    j=(dz*u[:,:,0]-dx*u[:,:,2])/det
    sel=(i>=-1e-7)&(j>=-1e-7)&(i+j<=1.0000001)
    y=p[:,:,1]+u[:,:,1]*i+v[:,:,1]*j
    return float(y[sel].max()) if sel.any() else None


def is_primary(design,k):
    o=design.locks[k]
    return design.definitions[k].get("primary",not o.parent and o.group not in ("loop","thread","lace","wisp"))


def direction_checks(design):
    """Check transfer from the measured run to the styled parent, without details."""
    top,height,part=frame(design.head,design.cfg)
    origin=np.asarray(design.head["center"])+[part,0,top]
    results={}
    for name,band in design.cfg["dress"]["flow"]["bands"].items():
        target=np.asarray(band["spine"])
        target=target[target[:,1]>.175]
        k="G."+name
        if k not in design.locks or len(target)<4:
            results[name]=dict(measured=False)
            continue
        view=(design.locks[k].points-origin)@back_frame(band.get("yaw",0.))
        curve=-view[:,[0,2]]/height
        # Match the visible stations monotonically along the projected lock.
        near=np.argmin(length(target[:,None]-curve[None]),axis=1)
        actual=curve[np.maximum.accumulate(near)]
        a=target[3:]-target[:-3]
        b=actual[3:]-actual[:-3]
        delta=length(actual-target)
        cosine=(unit(a)*unit(b)).sum(axis=1)
        angle=np.degrees(np.arccos(np.clip(cosine,-1,1)))
        # Flag reversed or absent lateral travel only for sizable sweeps.
        turns=abs(a[:,0])>.028
        wrong=turns&(a[:,0]*b[:,0]<=0)
        results[name]=dict(measured=True,p90_angle_deg=round(float(np.percentile(angle,90)),2),
                           max_offset_mm=round(float(delta.max()*height),2),
                           lateral_samples=int(turns.sum()),reversed_or_flat=int(wrong.sum()))
    return results


def check_order(design):
    top,height,part=frame(design.head,design.cfg)
    cx,cy,cz=design.head["center"]
    flow=design.cfg["dress"]["flow"]
    walls={k:o.rings(design.cfg["sides"]) for k,o in design.locks.items()}
    origin=np.array([cx+part,cy,cz])
    views={0:walls}
    results=[]
    for row in flow["order"]:
        yaw=row.get("yaw",flow["bands"][row["over"]].get("yaw",0.))
        if yaw not in views:
            axes=back_frame(yaw)
            views[yaw]={k:(w-origin)@axes+origin for k,w in walls.items()}
        x,z=np.array([cx+part,cz+top])-height*np.asarray(row["uv"])
        depth,core={},{}
        for k,w in views[yaw].items():
            y=ray_depth(w,x,z)
            if y is not None:
                entry=design.definitions[k]
                g=entry.get("bundle",k)
                depth[g]=max(depth.get(g,-np.inf),y)
                if is_primary(design,k):
                    core[g]=max(core.get(g,-np.inf),y)
        a,b=row["over"],row["under"]
        gap=depth[a]-depth[b] if a in depth and b in depth else None
        first=max(depth,key=depth.get,default=None)
        broad=max(core,key=core.get,default=None)
        results.append(dict(over=a,under=b,nearest=first,primary=broad,uv=row["uv"],
                            separation_mm=None if gap is None else round(gap,3),
                            satisfied=bool(gap is not None and gap>.05 and first==a and broad==a and b in core)))
    return results
