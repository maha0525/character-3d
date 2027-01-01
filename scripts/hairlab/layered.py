"""Head-relative guides for a parted short cut. No imported curves or mesh indices."""
from math import cos, sin, pi, radians
import numpy as np
from .geometry import arc, ease, resample, unit, basis
from .recipes import finite, keys, vector

PARAMS = dict(cross_mm=17., opening_mm=26., sweep_mm=3., cheek_tiers=3,
              cheek_reach_mm=55., cheek_step_mm=17., cheek_turn_deg=104.,
              root_lift_mm=10., crown_divide_mm=3., temple_depth_mm=4.,
              undercut_mm=32., tail_splay_mm=18., back_sweep_mm=30.,
              loop_reach_mm=37., loop_turn_deg=150., tuft_span_mm=78.,
              tuft_height_mm=65., tuft_direction=1, tuft_width_mm=20.,
              tendrils=2, wisps_width_mm=5., fringe_depth_mm=12.,
              cut_variation_mm=8., bow_mm=8., back_cross_mm=44., back_pairs=3,
              lining_mm=19., tier_sweep_mm=30., tip_thin=.25,
              nape_fill=.83, curl_sweep_mm=30., veil_taper=.39,
              profile_clearance_mm=20., nape_raise_mm=12., tip_fan_mm=9.,
              jaw_depth_mm=12., center_raise_mm=8., curl_drop_mm=8.,
              loop_lift_mm=22., cheek_fork_mm=6., part_arc_mm=4.)
FINISH = dict(tip=[.045,.079,.34], fringe=[.113,.06,.10], portrait=False,
              tip_start=.02, tip_end=-.72, glint_height=.62, glint_width=.079,
              glint_arc=.21, glint_breakup=.063, gloss=.12, grain=.32,
              highlight_gain=.9, background=[.95,.96,1.], silk=.28,
              sun=0., rim=0., translucence=0.)


def parameters(data):
    keys(data,PARAMS,"layered")
    out={**PARAMS,**data}
    for field,v in out.items():
        if field in ("cheek_tiers","tendrils","back_pairs"):
            finite(v,field,0,7,True)
        elif field in ("tuft_span_mm","tuft_width_mm","tuft_height_mm","cheek_turn_deg"):
            finite(v,field,1,180)
        elif field in ("tip_thin","nape_fill","veil_taper"):
            finite(v,field,0,1)
        elif field=="tuft_direction":
            if v not in (-1,1):
                raise ValueError("tuft_direction は 1 または -1 にすること")
        elif field.endswith("_deg"):
            finite(v,field,0,220)
        elif field in ("sweep_mm","temple_depth_mm","back_sweep_mm","bow_mm","fringe_depth_mm"):
            finite(v,field,-90,90)
        else:
            finite(v,field,0,180)
    return out


def finish_parameters(data):
    keys(data,FINISH,"finish")
    out={**FINISH,**data}
    for field,v in out.items():
        if field=="portrait":
            if type(v)!=bool:
                raise ValueError("portrait には真偽値が必要")
        elif isinstance(FINISH[field],list):
            rgb=vector(v,field)
            if min(rgb)<0 or max(rgb)>1:
                raise ValueError(f"{field} には 0..1 のリニア RGB が必要")
        else:
            finite(v,field,-2 if field in ("glint_height","tip_start","tip_end","glint_arc") else 0,
                   3 if field in ("highlight_gain","glint_height") else 1)
    if out["tip_end"]>=out["tip_start"] or out["glint_width"]<=0:
        raise ValueError("グラデーション染色の開始位置は終端より高くし、ハイライト帯の幅は正の値にすること")
    return out


def spline(nodes, count=181):
    """C1 arc-weighted cardinal interpolant, preserving curved hooks at extrema."""
    x=np.asarray(nodes,float)
    h=arc(x)
    if np.diff(h).min()<1e-8:
        raise ValueError("スタイリングの隣接キーポイントが重複している")
    slopes=np.diff(x,axis=0)/np.diff(h)[:,None]
    center=.5*(slopes[:-1]+slopes[1:])
    slope=np.vstack([slopes[0],center,slopes[-1]])
    t=np.linspace(0,1,count)
    i=np.clip(np.searchsorted(h,t,side="right")-1,0,len(h)-2)
    width=(h[i+1]-h[i])[:,None]
    a=(t-h[i])[:,None]/width
    y=x[i]+ease(a)*(x[i+1]-x[i])+width*a*(1-a)*((1-a)*slope[i]-a*slope[i+1])
    return resample(y,count)


def loop(points, radius, angle, toward, samples=45):
    """Circular continuation in the plane of the last tangent and requested swing."""
    if abs(angle)<.1 or radius<.01:
        return points
    t=unit(points[-1]-points[-2])
    side=unit(toward-t*np.dot(t,toward))
    a=np.linspace(0,radians(abs(angle)),samples+1)[1:,None]
    q=points[-1]+radius*(np.sin(a)*t+np.sign(angle)*(1-np.cos(a))*side)
    return resample(np.vstack((points,q)),len(points))


# Each envelope describes width along the *whole* strand. A separate depth profile
# avoids the knife-thin silhouette of a bent ribbon when seen from the side.
ENVELOPES = {
    "fringe":[(0,.14),(.22,.82),(.48,1.),(.68,.91),(.82,.57),(.93,.24),(.983,.055),(1,0)],
    "temple":[(0,.125),(.23,.96),(.49,1.),(.73,.76),(.86,.49),(.94,.21),(.983,.045),(1,0)],
    "cheek":[(0,.12),(.29,.96),(.53,1.),(.71,.81),(.82,.55),(.92,.24),(.975,.062),(1,0)],
    "veil":[(0,.15),(.19,.93),(.43,1.),(.63,.97),(.77,.73),(.91,.31),(.976,.063),(1,0)],
    "under":[(0,.19),(.22,.82),(.53,1.),(.70,.98),(.81,.87),(.90,.58),(.95,.27),(.987,.066),(1,0)],
    "nape":[(0,.25),(.21,.91),(.49,1.),(.76,.88),(.89,.66),(.97,.27),(1,0)],
    "lace":[(0,.15),(.21,.60),(.43,.94),(.56,1.),(.77,.63),(.89,.36),(.96,.11),(1,0)],
    "lining":[(0,.19),(.22,.87),(.47,1.),(.70,.88),(.90,.5),(1,0)],
    "loop":[(0,.12),(.17,.64),(.43,1.),(.73,.71),(.89,.36),(.972,.098),(1,0)],
    "tuft":[(0,.08),(.15,.31),(.37,1.),(.54,.71),(.77,.29),(.91,.12),(1,0)],
    "thread":[(0,.035),(.26,.72),(.52,1.),(.78,.63),(.91,.25),(1,0)]
}


def envelope(p,axis,kind,width,thickness,turn,aim=None):
    table=np.asarray(ENVELOPES[kind])
    u=table[:,0]
    # Align the broad face of the lock with the outside of its local curtain.
    target_angle=0.
    if aim is not None:
        i=int((len(p)-1)*.58)
        w,n=basis(p,axis,np.zeros(len(p)))
        target_angle=np.degrees(np.arctan2(n[i]@aim,w[i]@aim))
        target_angle=(target_angle+90)%180-90
    roll=target_angle*ease(u/.52)+turn*ease((u-.45)/.55)
    return [[float(t),.5*width*v*(1.+.09*sin(t*pi*2)),.5*width*v*(1.-.09*sin(t*pi*2)),
             thickness*(v**.86),float(r)] for (t,v),r in zip(table,roll)]


def generate(head,cfg,overrides):
    c=np.array(head["center"])
    rx,ry,rz=np.array(head["radii"])
    bottom=head.get("landmarks",{}).get("chin",c-[0,0,rz])[2]-c[2]
    eye_points=[np.array(e["center"])-c for e in head.get("eyes",{}).values()]
    eyes=np.mean(eye_points,0) if eye_points else np.array([0.,-ry*.7,-rz*.27])
    spacing=np.mean([abs(p[0]) for p in eye_points]) if eye_points else rx*.46
    eye=eyes[2]+cfg["bang_offset_mm"]
    top=rz+cfg["crown_volume_mm"]
    side=rx+cfg["side_volume_mm"]
    fore=ry+cfg["layered"]["fringe_depth_mm"]
    part=cfg["part"]*rx
    v=cfg["layered"]
    dress=cfg.get("dress")
    if dress:
        from .flow import finish_path,curtain,rear_lock,side_arc
    atlas=dress and dress["flow"].get("atlas")
    root_z=top-.31*rz
    root_y=-ry*.54
    result={}
    eye_front=eyes[1]
    temple_plane=eye_front+v["profile_clearance_mm"]

    def clear_profile(p,width):
        # Front view fixes x and z. Push only in depth, with a smooth upper
        # envelope instead of individually clamping points at the eye boundary.
        if not v["profile_clearance_mm"]:
            return p
        z=p[:,2]-eyes[2]
        local=np.abs(z)<rz*.19
        if not local.any():
            return p
        y=temple_plane+min(width*.28,12)-p[:,1]-.018*z*z
        anchor=int(np.argmax(np.where(local,y,-np.inf)))
        if y[anchor]<=0:
            return p
        out=p.copy()
        distance=(arc(p)-arc(p)[anchor])*np.linalg.norm(np.diff(p,axis=0),axis=1).sum()
        out[:,1]+=y[anchor]*np.exp(-.5*(distance/(.33*rz))**2)
        return out

    def jitter(family,idx,sign=1):
        def draw(k):
            return np.random.default_rng([cfg["seed"],family,idx,k]).uniform(-1,1,6)
        mix=cfg["symmetry"]
        return (mix*draw(0)+(1-mix)*draw(1 if sign==1 else 2)).tolist()

    def add(k,kind,path,axis,width,height,roll=0.,aim=None,fit=True):
        if min(width,height)<=0:
            return
        if dress:
            path=finish_path(cfg,kind,path)
            if kind in ("fringe","cheek","temple"):
                width*=dress["face_width"]
            if kind=="lace":
                width*=.44
                height*=.83
            if kind=="nape":
                height*=.72
            if kind=="cheek":
                width*=.96
            height*=.72 if kind in ("veil","under","lace","nape") else .93
        axis=np.asarray(axis,float)
        profile=envelope(path,axis,kind,width,height,roll,aim)
        if kind in ("under","veil"):
            for row in profile:
                gain=1-v["tip_thin" if kind=="under" else "veil_taper"]*ease((row[0]-.67)/.31)
                if dress:
                    gain*=1-dress["taper"]*ease((row[0]-.51)/.43)
                row[1:4]=[p*float(gain) for p in row[1:4]]
        result[k]=dict(group=kind,points=c+path,axis=axis,fit=fit,profile=profile,
                       keep_front=kind=="fringe")
    def attach(k,parent,t,across,offset,width=.45,depth=.42,roll=0.,kind="thread"):
        if parent in result:
            result[k]=dict(group=kind,parent=parent,at=t,root_across=across,root_inset=.26,
                           width_scale=width,thickness_scale=depth,roll_deg=roll,
                           tip_offset_mm=np.asarray(offset))

    # The eye window and crossing are two independent design quantities. The
    # fringe fans from a low shared part and then sweeps back towards the nose.
    if cfg["bangs"]!="none":
        if atlas:
            # A short inner lock spans the part between the two crown fans.
            # Keep it below the peaks so the part remains readable from above.
            bridge=spline([[part,ry*.22,top-36],[part,ry*.10,top-32],
                           [part,-ry*.24,top-32],[part,-ry*.55,root_z-12],
                           [part,-ry*.77,root_z-32]])
            if any(b.get("zone")=="pair" for b in dress["flow"]["bands"].values()):
                bridge=spline([[part,ry*.72,top-54],[part,ry*.54,top-43],
                               [part,ry*.31,top-34],[part,ry*.07,top-29],
                               [part,-ry*.15,top-31],[part,-ry*.49,root_z-11],
                               [part,-ry*.77,root_z-32]])
                add("P.crown","lining",bridge,[1,0,0],.20*rx,8.)
            else:
                add("P.crown","lining",bridge,[1,0,0],.23*rx,7.)
        for sign,half in [(-1,"L"),(1,"R")]:
            front = sign==1
            sweep=v["sweep_mm"]
            depth=fore+(4. if front else -3.5)
            width=spacing*.84
            cross=v["cross_mm"] if cfg["bangs"]=="sweep" else -spacing*.27
            if atlas and cfg["bangs"]=="sweep":
                target=abs(atlas["fringe"][int(front)][0])*(top-bottom)
                cross=.45*cross+.55*np.clip(target,.22*spacing,.50*spacing)
            peak=spacing*.35
            zs=eye+(1 if front else 4)
            if dress:
                zs+=2.4 if front else 1.8
            k="A."+half
            path=spline([[part,root_y,root_z],
                         [part+sign*.32*peak,-fore*.77,root_z-10],
                         [sign*.73*peak,-depth*.95,rz*.65],
                         [sign*peak,-depth,rz*.26],
                         [sign*.63*peak+sweep,-depth+1,eye+36],
                         [sweep-sign*cross*(.24 if dress else .34),-depth+5,eye+(8.3 if dress else 12)],
                         [sweep-sign*cross,-depth+13,zs]])
            add(k,"fringe",path,[1.,0.,0.],width,8.,-sign*5)
            for m in range(cfg["accents"]):
                delta=[sign*(7+6*m),-4-m,-4+6*m]
                if dress:
                    delta=[sign*(7+6*m),(-5 if front else 1)-m,(-4.8 if front else -.5)+4*m]
                attach(f"{k}.{m+1}",k,.26+.11*m,sign*(.67-.34*m),delta,.45,.55,sign*6,"fringe")
            # Narrow strands at the edges split from the main fan, revealing the brow.
            gap=v["opening_mm"]
            flank=spacing-gap*.63
            edges=(cfg["fringe_count"]+int(front))//2-1
            for j in range(edges):
                a,b,e,g,_,_=jitter(1,j,sign)
                f=(j+.5)/edges
                x=flank+(19 if dress else 14)*(f-.5)+2*a
                y=fore-4+3*g-(12*f if dress else 0)
                tip=sign*(x-13+8*f)+sweep*.5
                tip_z=eye+2+13*f+3*e
                for iris in head.get("eyes",{}).values():
                    dx=(tip-iris["center"][0]+c[0])/(iris["radii"][0]+3)
                    if abs(dx)<1:
                        tip_z=max(tip_z,iris["center"][2]-c[2]+(iris["radii"][1]+2)*np.sqrt(1-dx*dx))
                path=spline([[part,root_y+6,root_z+1],
                             [part+sign*x*.42,-fore*.77,root_z-6],
                             [sign*x*.9,-y*.96,rz*.66],
                             [sign*x,-y,rz*.21],
                             [sign*x,-y+4,eye+27],
                             [tip,-y+10,tip_z]])
                add(f"A.{half}.edge{j+1}","fringe",path,[1.,0.,0.],(18+2*b)*min(1.,2.3/edges),6.,-sign*10)
            width=rx*.49
            x=spacing+gap*.63
            path=spline([[part,root_y,root_z+4],
                         [part+sign*.33*x,-fore*.69,root_z+1],
                         [sign*.72*x,-fore*.86,rz*.83],
                         [sign*x,-fore*.91,rz*.39],
                         [sign*(x+6),-fore*.85,eye+42],
                         [sign*(spacing+31),-fore*.65,eye+18]])
            k="T."+half
            add(k,"temple",clear_profile(path,width),[1.,sign*.7,0.],width,10.,-sign*7,[1.,sign*.46,0.])
            attach(k+".split",k,.19,-sign*.77,[-sign*12,-23,3],.53,.67,sign*8,"temple")
            result[k+".split"].update(fit=True,clearance_mm=cfg["clearance_mm"]*.6)
            attach(k+".edge",k,.27,sign*.66,[sign*7,0,-15],.52,.68,-sign*10,"temple")
            if atlas:
                # Only height is invariant under the yaw of a three-quarter
                # portrait. Keep the eye clearance and depth of the temple.
                z_tip=top-atlas["crest"][0][1]*(top-bottom)
                rise=np.clip(z_tip-path[-1,2],-8,11)
                result[k]["offset"]=[[0,0,0,0],[.55,0,0,0],[1,-sign*3,-1,.55*rise]]
                result[k+".edge"]["tip_offset_mm"]=[sign*8,2,
                    np.clip(top-atlas["crest"][1][1]*(top-bottom)-path[-1,2]-.55*rise,-18,-8)]
                if sign<0:
                    # The fine return crosses the near temple, not the eye.
                    attach(k+".arc",k,.18,.29,[18,-10,13],.35,.39,8,"thread")
                    result[k+".arc"].update(fit=True,keep_front=True)
                    result[k+".arc"]["offset"]=[[0,0,0,0],[.18,.4,-3,0],
                        [.51,-5,-7,2],[.78,-3,-12,3],[1,1,-21,-4]]
            # A shorter foundation following the upper hairline covers the gaps
            # between the crown, temple and fringe without closing the brow.
            if v["lining_mm"]:
                p=spline([[part,root_y+5,root_z-1],
                          [sign*.39*rx,-fore*.60,root_z-4],
                          [sign*.62*rx,-fore*.76,rz*.72],
                          [sign*.75*rx,-fore*.78,rz*.39],
                          [sign*.82*rx,-fore*.69,eye+6]])
                add("B."+half,"lining",clear_profile(p,width),[1,sign*.9,0],width+v["lining_mm"],13.,0,[1,sign*.56,0])
        # Fine surface strands have independent depth and an eye-relative end.
        for m in range(v["tendrils"]):
            side_sign=(-1)**m
            scale=1-.06*m
            drift=side_sign*spacing*scale
            y=fore+11+1.1*m
            p=spline([[part,root_y-3,root_z],[part+.24*drift,-fore*.94,rz*.88],
                      [part+.38*drift,-y,rz*.48],
                      [part+.21*drift,-y-2,eye+65+4*m],
                      [part-.16*drift,-y,eye+45+4*m],
                      [part-.60*drift,-y+4,eye+39+4*m]])
            add("A.arc" if not m else f"A.arc{m+1}","thread",p,[1,0,0],
                v["part_arc_mm"]/(1+1.6*m),2.2)
    # The framing tiers are tangent-continuous arcs. Each tier inherits its
    # eye and cheek reference heights from the selected head.
    for sign,half in [(-1,"L"),(1,"R")]:
        for j in range(v["cheek_tiers"]):
            a,b,d,g,_,_=jitter(2,j,sign)
            f=j/max(1,v["cheek_tiers"]-1)
            x=rx*(.87+.21*f)+3*b
            target=eye-31-v["cheek_step_mm"]*j+4*a+sign*1.4
            tip=v["cheek_reach_mm"]+6*f+2*g
            if atlas:
                marks=atlas["cheek"]
                u,vv=marks[min(2*j+int(sign==1),len(marks)-1)]
                target=.55*target+.45*np.clip(top-vv*(top-bottom),bottom+8,eye-21)
                if j==0:
                    target=.60*target+.40*np.clip(top-atlas["crest"][2][1]*(top-bottom),eye-44,eye-22)
                tip=.61*tip+.39*np.clip(abs(u)*(top-bottom),.38*rx,.65*rx)
            swing=radians(v["cheek_turn_deg"]+5*d)
            rad=max(3.,(x-tip)/(1-cos(swing)+.05))
            rad=min(rad,.46*rz)
            depth=ry*(.70-.29*f)+v["temple_depth_mm"]
            z0=target+rad*sin(swing)
            p=spline([[part,root_y+16*j,root_z+5+6*j],
                      [part+sign*rx*.31,root_y-16+13*j,root_z+14+5*j],
                      [sign*rx*.69,-depth*.78-25,rz*.90+4*j],
                      [sign*x*.94,-depth-4,rz*.42],
                      [sign*x,-depth,z0+11],
                      [sign*x,-depth,z0]])
            # The inner edge of the lock sits nearer the face than the upper edge.
            p=loop(p,rad,np.degrees(swing),np.array([-sign,-.20-.41*f,0.]))
            if atlas:
                # Settle each tier under its neighbour at the part. A lifted
                # cheek root otherwise stands clear of the crown in profile.
                p[:,2]-=(4+5*f)*np.exp(-.5*((arc(p)-.106)/.078)**2)
            p=clear_profile(p,.42*rx)
            if dress:
                p[:,1]+=ease((arc(p)-.31)/.36)*j*dress["tier_spacing_mm"]*.61
            # The bottom hook must not project beyond the nose in profile.
            # Keep the cheek endpoint close to the face even if a tier is taller.
            y_goal=eye_front-v["jaw_depth_mm"]+f*rx*.19
            p[:,1]+=ease((arc(p)-.67)/.33)*(y_goal-p[-1,1])
            if dress:
                p[:,0]-=sign*ease((arc(p)-.66)/.34)*(2+4*f)
            width=(.34+.06*f)*rx
            k=f"C.{half}{j+1}"
            add(k,"cheek",p,[1,sign*.72,-.2],width,10.-2*f,-sign*(2+f*6),[1,sign*.57,0])
            if cfg["accents"]:
                q=v["cheek_fork_mm"]
                attach(k+".fine",k,.39,sign*.73,[sign*(6+3*a),-4,-q+g*5],.61,.8,sign*9,"cheek")
    # Layered half-capes. Root placement follows a sagittal part line, the
    # broad side follows the skull, the last arc is free to curl in any plane.
    groups=dress and dress["flow"]
    if groups:
        from .bundles import build
        result.update(build(head,cfg))
        has_flank=any(b.get("yaw") for b in groups["bands"].values())
        guided_sides={1 if b["spine"][0][0]<0 else -1 for b in groups["bands"].values() if b.get("parent")}
    for layer in range(cfg["layers"]):
        amount=cfg["count"]
        tier=layer/max(1,cfg["layers"]-1)
        outer=layer==cfg["layers"]-1 and cfg["layers"]>1
        start=63+1*tier
        step=(360-2*start)/amount
        for j in range(amount):
            k=f"{'V' if outer else 'U'}{layer+1}.{j+1:02}"
            opt=overrides.get(k,{})
            sign=1 if j<amount/2 else -1
            a,b,d,g,l,e=jitter(10+layer,min(j,amount-1-j),sign)
            az=start+(j+.5+.32*(layer%2-.5)+.18*a)*step
            ang=radians(az)
            az_abs=min(az,360-az)
            if groups and outer and az_abs>111:
                continue
            radial=np.array([sin(ang),-cos(ang),0.])
            axis=np.array([cos(ang),sin(ang),0.])
            f=(az_abs-start)/(180-start)
            back=ease((az_abs-114)/58)
            ry2=ry*(1.23+.10*tier)
            rx2=side-13*(1-tier)+5*d
            fall=np.array([rx2*radial[0],ry2*radial[1],0.])
            crown_y=root_y+(ry*.94)*f
            lift=top-9*(1-tier)+2*a
            # Separate the upper veil from the dyed underlayer.
            base=bottom-cfg["length_offset_mm"]+4+v["cut_variation_mm"]*g
            at_ear=1-ease((az_abs-65)/32)
            tip_height=base+(v["undercut_mm"]+(13 if dress else 22)*b if outer else tier*6)+11*(1-back)-5*back
            if not outer:
                tip_height+=v["center_raise_mm"]*ease((az_abs-146)/30)
            radius=finite(opt.get("curl_radius_mm",cfg["curl_radius_mm"]*(.91+.23*l)),k+".radius",1,200)
            turn=finite(opt.get("curl_angle_deg",float(cfg["curl_angle_deg"]*(.88+.18*b)
                                                        *(1-(.43 if outer else .21)*at_ear))),k+".angle",-210,210)
            off=finite(opt.get("length_offset_mm",cfg["length_offset_mm"]),k+".length",-150,800)
            tip_height+=cfg["length_offset_mm"]-off
            root=np.array([part+sign*v["crown_divide_mm"]*.2,crown_y,
                           lift-v["root_lift_mm"]-.33*rz*(1-f)**3-.13*rz*f**4])
            summit=np.array([.20*fall[0]+sign*7+part,crown_y*.77+fall[1]*.17,
                             lift-3-.19*rz*(1-f)**3-.13*rz*f**4])
            kind="veil" if outer else "under"
            if dress:
                p,axis,width=curtain(cfg,tier,outer,top,side,(rx,ry,rz),root,summit,
                                     az,start,step,sign,tip_height,radius,turn,(a,b,d,g,l,e))
            else:
                z=tip_height+radius*sin(radians(min(abs(turn),90)))
                splay=v["tail_splay_mm"]*(.8+.22*a)+(1-tier)*v["tip_fan_mm"]*e
                # Sweep the profile toward the part at the back. Locks near the
                # ear instead turn toward the cheek. Their lower third is never
                # connected by a horizontal shelf.
                toward_back=ease((az_abs-65)/63)
                shift=sign*(v["back_sweep_mm"]*(.23+.65*tier)*back-
                            v["tier_sweep_mm"]*(1-toward_back)*(.46+.56*tier)*(1-.66*at_ear))
                upper=np.array([fall[0]*.61+part*.5,crown_y*.31+fall[1]*.63,
                                lift*(.75+.015*f)-rz*.11*(1-f)**3])
                shoulder=fall*.89+[0,0,lift*.425]
                bow=v["bow_mm"]*(.4+.55*d)
                roll_back=sign*(1-back)*v["curl_sweep_mm"]*(1+.29*e)*(1-.6*at_ear)
                lip=fall+radial*splay+axis*(shift+9*d+sign*at_ear*10)+[0,0,z]
                sweep=fall+radial*(.53*splay+bow)+axis*(roll_back*.85+.12*shift+5*d)
                sweep[2]=.31*z+.27*lift*.425
                shoulder+=axis*(.38*roll_back)
                lead=lip+axis*(roll_back*.4-.32*shift)
                lead[2]=.70*z+.30*sweep[2]
                lead+=radial*(.21*splay+.48*bow)
                nodes=[root,summit,upper,shoulder,sweep,lead,lip]
                p=spline(nodes)
                inward=-radial*.81+axis*sign*((2*toward_back-1)*.66+.53*b+at_ear*.37)
                p=loop(p,radius,turn,inward)
                width=(rx2+ry2)*.5*radians(step)*((1.73 if outer else 1.98)+.29*a)
            add(k,kind,clear_profile(p,width) if at_ear>.3 else p,axis,width,
                10+2.4*d,-sign*((19+7*e) if dress else (14+17*e)),axis)
            result[k].update(curl_radius_mm=radius,curl_angle_deg=turn,length_offset_mm=off)
            if groups:
                rank=min(j,amount-1-j)
                release=groups["side_release_mm"]
                if release and sign not in guided_sides and ((outer and (rank==1 or rank==4 and not has_flank)) or (not outer and rank==3)):
                    # This is a local split of a wide side lock. It follows
                    # its parent back into the bob instead of crossing the skull.
                    q=release*(.59 if rank==1 else .82 if outer else 1.04)
                    delta=9. if rank==1 else -7.
                    child=k+".split"
                    attach(child,k,.39,.18*sign,[0,0,0],1.44,1.67,sign*(49 if outer else 37),kind)
                    drop=3 if rank==1 else -6 if outer else -4
                    result[child]["offset"]=[[0,0,0,0],[.2,sign*q*.045,0,0],
                        [.46,sign*q*.48,delta,6],[.69,sign*q,1.1*delta,drop],
                        [.84,sign*q*.79,delta,drop-3],[1,sign*2,0,8]]
                if not outer and (rank%3!=1 or back>.8):
                    continue
            for m in range(cfg["accents"]):
                if dress:
                    # Always leave the branch on the air side of the layer.
                    # With a downward tangent cross(tangent,width) points out.
                    lift=dress["fork_lift_mm"]
                    branch=f"{k}.d{m+1}"
                    offset=axis*sign*(6+5*a)*(-1)**m+radial*(lift+3*b)+[0,0,-v["curl_drop_mm"]+4*e]
                    attach(branch,k,.30+.11*m+.04*d,sign*(.54+.12*b),offset,
                           .39+.17*abs(a),.55,-sign*5,kind)
                    if not outer:
                        # Separate the rolled edges vertically. Alternate a soft
                        # outer curl with a shorter split tucked into the lining.
                        rank=min(j,amount-1-j)
                        pitch=dress["curl_fork_spacing_mm"]
                        exposed=(rank+m)%3==1
                        reveal=.35 if exposed else -(.68+.09*a)
                        result[branch]["tip_offset_mm"][2]-=pitch*reveal
                        gain=dress["curl_fork_scale"] if exposed else 1.
                        result[branch]["width_scale"]*=gain
                        result[branch]["thickness_scale"]*=gain
                        split=.64-.49*back
                        outward=radial*(9+4*a)*split
                        result[branch]["offset"]=[[0,0,0,0],[.27,0,0,0],
                             [.68,*outward[:2],-3*split],[.86,*(outward*.6)[:2],-7*split],[1,0,0,4*split]]
                    continue
                offset=axis*sign*(15+8*a)*(1 if m%2==0 else -1)+radial*(13+7*b)+[0,0,-v["curl_drop_mm"]+6*e]
                attach(f"{k}.d{m+1}",k,.29+.11*m+.06*d,sign*(.48+.19*b),offset,
                       .59+.18*abs(a),.85,-sign*12,kind)
    # Shorter concave inner shell. The nape follows the neck below the jaw.
    # Its own width and cut line are independent of the exposed curled ends.
    for j in range(cfg["nape"]):
        n=cfg["nape"]
        sign=1 if j<n/2 else -1
        a,b,d,g,e,_=jitter(3,min(j,n-1-j),sign)
        yaw=radians((78+204*(j+.5+.11*d)/n) if dress else (69+222*(j+.5+.11*d)/n))
        radial=np.array([sin(yaw),-cos(yaw),0])
        axis=np.array([cos(yaw),sin(yaw),0])
        radius=rx+(side-rx)*.43
        r=radial*np.array([radius,radius*1.10,0])
        bottom_z=bottom-cfg["length_offset_mm"]+v["nape_raise_mm"]+v["cut_variation_mm"]*.55*g
        bottom_z+=v["center_raise_mm"]*ease(1-abs(yaw-pi)/.55)
        tuck=sign*(19+9*b)
        arc_dir=axis*(-tuck if abs(yaw-pi)>1 else .4*tuck)
        path=spline([r*.69+[0,0,rz*.96],r+[0,0,rz*.42],
                     r*1.04+[0,0,eye-14],r*.98+arc_dir*.32+[0,0,bottom_z+30],
                     r*.80+arc_dir+[0,0,bottom_z+6],r*.65+1.55*arc_dir+[0,0,bottom_z]])
        if dress:
            path-=radial*(dress["tier_spacing_mm"]*.61*ease((arc(path)-.25)/.40))[:,None]
            if groups:
                # The short nape support must turn in with the coloured
                # lining. Otherwise it peeks out through the ends of the bob.
                rear=ease((.96-abs(yaw-pi))/.69)
                recess=groups["liner_inset_mm"]+.54*groups["nape_tuck_mm"]
                path-=radial*(recess*rear*ease((36-path[:,2])/117))[:,None]
        add(f"N{j+1:02}","nape",clear_profile(path,44),axis,radius*radians(222/n)*2.2*v["nape_fill"],
            13+2*d,sign*(21 if dress else 8),axis)
    # Rear veil: a family of drawn arcs on an elliptic section. The tip crosses
    # the center plane, but its depth still tracks the curved back of the head.
    for sign,half in [(-1,"L"),(1,"R")]:
        for j in range(v["back_pairs"]):
            f=j/max(1,v["back_pairs"]-1)
            a,b,e,g,_,_=jitter(7,j,sign)
            k=f"D.{half}{j+1}"
            if dress:
                p=rear_lock(cfg,sign,j,eye,part,side,ry,rz,top,(a,b,e,g,0.,0.))
            else:
                x=(.34+.50*f)*side
                reach=v["back_cross_mm"]*(1-f)-.17*rx*f+8*e
                z=eye-9-f*45+9*a+8*sign
                depth=ry*1.33+3+.5*v["tail_splay_mm"]+1*sign+3*g
                def point(fraction,height,scale):
                    xx=fraction*x
                    return [sign*xx,scale*depth*np.sqrt(max(.08,1-(xx/(side*1.07))**2)),height]
                p=spline([[part,ry*.28,top-24],point(.34,top-33,.48),
                          point(.76,top*(.56-.13*f),.77),point(1.,rz*.34,.975),
                          point(.77,.50*z+rz*.16,1.025),point(.37,.90*z,1.075),
                          point(-reach/x,z+(f-.6)*14,1.015)])
            add(k,"lace",p,[1,0,0],12+10*f+3*b,4+1.2*f,-sign*11,[1,-sign*.36,0])
            if cfg["accents"]:
                attach(k+".edge",k,.31,sign*.72,[-sign*9,(-2 if dress else 4),-7],.41,.65,sign*10,"lace")
    # Separate outer loops with an open space between each loop and the silhouette.
    for j in range(cfg["wisps"]):
        sign=(-1)**j
        idx=j//2
        a,b,d,g,e,f=jitter(4,idx,sign)
        pos=idx/max(1,(cfg["wisps"]-1)//2)
        az=radians(sign*(68+88*pos+3*a))
        radial=np.array([sin(az),-cos(az),0.])
        axis=np.array([cos(az),sin(az),0.])
        root=np.array([sign*rx*.52,-ry*.38,top*.74])
        if dress and idx in (1,2):
            q=side_arc(cfg,root,sign,side,ry,rz,eye,idx,(a,b,d,g,e,f))
        else:
            reach=side+v["loop_reach_mm"]*(1.10-.37*pos+.29*b)
            h=eye-4-pos*34+15*d+v["loop_lift_mm"]*(1-pos)
            if idx%2:
                h-=20
            zmid=h+42+10*e
            outside=np.array([sign*reach,ry*radial[1],h])
            sweep=np.array([sign*(reach-26-8*g),.94*ry*radial[1],zmid])
            shoulder=side-5+9*b-16*pos
            guide=spline([root,[sign*rx*.94,-ry*.53+79*pos,rz*.91],
                         [sign*shoulder,ry*radial[1]*.59-18*(1-pos),max(rz*.47,zmid+28)],sweep,
                         outside+[sign*(-8+2*g),-6*a,21],outside])
            rad=26+5*b
            q=loop(guide,rad,(.89+.12*d)*v["loop_turn_deg"],np.array([-sign,.55*a,0.]))
        name=f"W{j+1:02}"
        aim=[1,sign*.85,0] if dress and idx in (1,2) else [1,0,0]
        add(name,"loop",clear_profile(q,6),[sign,0,0],v["wisps_width_mm"]*(1+.6*g),2.5,12*f,aim)
        if cfg["accents"] and idx%2==0:
            attach(name+".line",name,.18,sign*.85,[sign*5,-2,-8],.28,.40,0,"loop")
            if name+".line" in result:
                result[name+".line"]["offset"]=[[0,0,0,0],[.10,0,0,0],[.42,sign*12,-5,10],
                                               [.75,sign*4,-2,2],[1,0,0,0]]
    # A single large forelock. The size and direction are independent of the cap.
    if cfg["ahoge"]:
        # Begin inside the parted crown, at the same height as the lowest root
        # at this longitude. The full ellipse preserves a downward-facing tip.
        embed=v["root_lift_mm"]+rz*.07
        origin=np.array([part,-ry*.14,top-embed])
        d=v["tuft_direction"]
        s=v["tuft_span_mm"]*.5
        h=v["tuft_height_mm"]
        angles=np.linspace(-1.84,-6.66 if dress else -6.405,181)
        t=(1+np.sin(angles))*.5
        x=s*(np.cos(angles)-.07+.88*(1-t)**3)
        if dress:
            x-=s*.88*(1-t)**3*ease((-angles-3.30)/1.7)
        depth=x*.86
        if atlas:
            depth=x*.44+(h*.24)*t-.19*ry*ease((-angles-5.18)/1.44)
        p=np.stack((d*x,depth,(h+embed)*t),1)
        if atlas:
            # Start inside the parting, then join the rising tangent of
            # the arc. The curl may otherwise hover just clear of the cap.
            a=ease(arc(p)/.215)
            p[:,0]*=.12+.88*a
            p[:,1]*=.32+.68*a
            p[:,2]-=(1-a)*(33-embed)
        add("F01","tuft",p+origin,[0,0,1],v["tuft_width_mm"],11.,-6.,[1.,.23,1.])
        if cfg["accents"]:
            attach("F01.rim","F01",.12,-.86,[.9,-1.,0.],.15,.19,kind="thread")
            if "F01.rim" in result:
                result["F01.rim"]["bend"]=[[0,0,0],[.34,-4.,0],[.68,-1.6,0],[1,0,0]]
    return result
