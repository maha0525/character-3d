"""Lift selected line-art runs onto a common head surface."""
import numpy as np

from .geometry import arc, ease, interp, resample, unit, basis
from .dressing import fair
from .layered import spline, loop
from .bundles import back_frame, frame
from .recipes import keys, finite


def arch_spine(arch):
    """One open C, in units of the cut height, shared by the left/right pair."""
    keys(arch, {"root","span","turn","end","inset","pitch","sweep"}, "arch")
    a=finite(arch["root"],"root",0.,.35)
    b=finite(arch["turn"],"turn",a+.1,.74)
    c=finite(arch["end"],"end",b+.1,1.20)
    span=finite(arch["span"],"span",.025,.57)
    inset=finite(arch["inset"],"inset",0.,span-.01)
    pitch=finite(arch.get("pitch",.15),"pitch",-.35,.85)
    sweep=finite(arch.get("sweep",.18),"sweep",-.08,.56)
    t=np.linspace(0,1,55)[:,None]
    def cubic(p,q,r,s):
        return (1-t)**3*p+3*t*(1-t)**2*q+3*t*t*(1-t)*r+t**3*s
    # The two halves share a vertical tangent at the widest section.
    out=cubic([.006,a],[.59*span,a+pitch*(b-a)],[span,a+.43*(b-a)],[span,b])
    inside=cubic([span,b],[span,b+.53*(c-b)],[inset+.41*(span-inset),c-sweep*(c-b)],[inset,c])
    return np.vstack((out[:-1],inside))


def compile_atlas(data, mapping):
    """Compile correspondences once, keeping the resulting blend independent of the images."""
    try:
        keys(mapping, {"frames","routes","measures","crossings","matches"}, "atlas")
        return _compile(data,mapping)
    except (IndexError, KeyError, TypeError) as exc:
        raise ValueError(f"線画・エリア・対応関係を確認すること。不足または無効なフィールド: {exc}") from exc


def _compile(data, mapping):
    views = {v['id']: v for v in data['views']}
    source = {k: (v['id'], lock) for v in data['views'] for k,lock in v['locks'].items()}
    def chart(view, points):
        cx,top,bottom = mapping['frames'][view]
        if bottom <= top:
            raise ValueError("線画には頭頂から毛先までの垂直範囲が必要")
        return (np.asarray(points)-[cx,top])/(bottom-top)
    def samples(keys):
        out = []
        for part in keys:
            key, low, high = (part,None,None) if isinstance(part,str) else part
            v,lock = source[key]
            xy = np.vstack(lock['visible'])
            if low is not None:
                xy = xy[xy[:,1]>=low]
            if high is not None:
                xy = xy[xy[:,1]<=high]
            out.extend(chart(v,xy))
        a=np.array(out)
        if len(a)<3 or np.ptp(a[:,1])<.075:
            raise ValueError(f"線画の有効な流れが短すぎる: {keys}")
        return a
    bands={}
    for band in mapping['routes']:
        name=band['id']
        kind=band.get('zone','back')
        if kind=='pair':
            partner=band['opposite']
            if name==partner or any(k in bands or k not in source for k in (name,partner)):
                raise ValueError(f"ペア髪束には独立した2つの線画 ID が必要: {name} {partner}")
            p=arch_spine(band['arch'])
            for key,opposite,sign in ((name,partner,1),(partner,name,-1)):
                bands[key]=dict(band,id=key,opposite=opposite,sign=sign,yaw=0,
                    spine=(p*[-sign,1]).round(6).tolist(),width=band['width_mm']/300,
                    members=1,level=0)
            continue
        p=samples(band.get('runs',[name]))
        if kind=='wing':
            # Align front and rear by material distance. In profile use the
            # depth trend only: the profile may depict a different lock.
            p[:,0]*=-1
            rear=samples(band['reverse'])
            p=.52*resample(p,36)+.48*resample(rear,36)
            side=resample(samples(band['profile']),36)[:,0]
            depth=(side-side[0])/max(.06,np.ptp(side))
            band=dict(band,depth=depth.round(6).tolist())
        if name in bands or kind not in ('wing','back','flank') or (band.get('mirror') and kind!='flank'):
            raise ValueError(f"髪束グループを確認すること: {name}")
        band=dict(band,zone=kind,spine=p.round(6).tolist(),width=band['width_mm']/300,
                  yaw=band.get('yaw',42 if kind=='flank' else 0), members=1, level=0)
        bands[name]=band
        if band.get('mirror'):
            bands['M.'+name]=dict(band,yaw=-band['yaw'])
    order=[]
    # A stroke in the oblique view may already have its own full route in
    # the rear view. Test the same solid at the oblique angle, not a copy.
    matches=mapping.get("matches",{})
    for alias,real in matches.items():
        if alias.removeprefix("M.") not in source or real not in bands or alias in bands:
            raise ValueError(f"同一髪束の視点 ID を確認すること: {alias} と {real}")
    for a,b in mapping['crossings']:
        v=source[a][0]
        hit=next((c for c in views[v]['contacts'] if c['over']==a and c['under']==b),None)
        if not hit:
            raise ValueError(f"線画に {a} が {b} の上である指定がない")
        mirrored=bands[matches.get(a,a)].get("mirror") or "M."+a in matches
        for prefix in (['','M.'] if mirrored else ['']):
            over,under=[matches.get(prefix+k,prefix+k) for k in (a,b)]
            row=dict(over=over,under=under,uv=chart(v,hit['at']).round(6).tolist())
            if prefix+a in matches or prefix+b in matches:
                anchor=next((bands[prefix+k] for k in (a,b) if prefix+k in bands),None)
                if anchor is None:
                    raise ValueError(f"{a} と {b} の交差には既知視点のパスを1本残す必要がある")
                row['yaw']=anchor['yaw']
            order.append(row)
    # Proportions, not duplicate geometry, from the front and three-quarter drawings.
    face={}
    for name,ids in mapping['measures'].items():
        face[name]=[samples([k])[-1].round(6).tolist() for k in ids]
    for k,n in [('fringe',2),('cheek',2),('crest',3)]:
        if len(face[k])<n:
            raise ValueError(f"atlas.measures.{k} には少なくとも {n} 個の毛先が必要")
    return dict(atlas=face,bands=bands,order=order,pitch_mm=8.,fan_mm=3.,
                width_scale=1.,liner_inset_mm=13.,side_release_mm=0.,
                curl_relief_mm=11.,nape_tuck_mm=19.)


def pair_checks(design):
    """Compare the fitted 3D centerlines about the part, after all edits."""
    _,_,part=frame(design.head,design.cfg)
    center=design.head["center"][0]+part
    rows=[]
    for name,b in design.cfg["dress"]["flow"]["bands"].items():
        if b.get("zone")!="pair" or b["sign"]!=1:
            continue
        ids=["G."+name,"G."+b["opposite"]]
        row=dict(locks=ids,measured=all(k in design.locks for k in ids))
        rows.append(row)
        if not row["measured"]:
            continue
        a,c=[resample(design.locks[k].points,101) for k in ids]
        c[:,0]=2*center-c[:,0]
        x=np.stack((a[:,0],c[:,0]))-center
        row.update(mirror_error_mm=round(float(np.linalg.norm(a-c,axis=1).max()),4),
                   crossed_center=bool(x.min()<-.01),
                   spread_at_quarter_mm=round(float((x[:,25]-x[:,0]).min()),2),
                   return_mm=round(float((x.max(axis=1)-x[:,-1]).min()),2))
    return rows


def arch_route(head,cfg,b):
    """Follow the dome in depth while retaining the complete rear projection."""
    top,height,part=frame(head,cfg)
    rx,ry,_=head['radii']
    opt=cfg['dress']['flow']
    path=arch_spine(b['arch'])
    x=path[:,0]*height
    z=top-path[:,1]*height
    t=arc(path)
    side=rx+cfg['side_volume_mm']+13.
    r2=(x/side)**2+(np.maximum(z-6,0.)/(top-4))**2
    # Round the tangency near the ears.
    dome=np.sqrt(.052+.025*np.logaddexp(0,(.948-r2)/.025))
    y=ry*1.26*dome+interp(t,b['relief'])[:,0]
    y-=opt['nape_tuck_mm']*ease((7-z)/119.)
    # A fan parts along the sagittal line. More lateral sections start
    # further toward the forehead and lift smoothly over the crown.
    fan=np.clip((b['arch']['span']-.042)/.355,0.,1.)
    shoulder=np.clip(t/.335,0.,1.)
    y-=(y[0]-ry*(.665-.595*fan))*(1-ease(shoulder))
    z+=13.*fan*np.sin(np.pi*shoulder)**2
    z+=(top-26.+8.*fan-z[0])*(1-ease(shoulder))
    z-=3.*(1.-ease(t/.122))
    p=np.column_stack((part+b['sign']*x,y,z))
    # Stagger each hidden start along the part. Keep it narrow in front
    # projection, but overlap the neighbouring starts in plan view.
    u=np.linspace(1,0,10,endpoint=False)
    lead=p[0]-np.column_stack((b["sign"]*x[0]*u,16*u,4*u**2))
    return resample(fair(np.vstack((lead,p)),b.get('smooth_mm',9.)),211)


def surface_route(head,cfg,b):
    if b['zone']=='pair':
        return arch_route(head,cfg,b)
    top,ht,part=frame(head,cfg)
    rx,ry,rz=head['radii']
    side=rx+cfg['side_volume_mm']
    opt=cfg['dress']['flow']
    wing=b['zone']=='wing'
    flank=b['zone']=='flank'
    pts=np.array(b['spine'])
    if wing:
        # The cheek-facing and back-facing drawings share a silhouette.
        # The curl bends in depth by a capped fraction of its profile sweep.
        x=-pts[:,0]*ht
        x*=b.get('reach',1.)
        z=top-pts[:,1]*ht
        t=arc(pts)
        y=b['offset_mm']+b['sweep_mm']*np.array(b['depth'])
        # Return around the shoulder of the cut instead of ending in space.
        x-=np.sign(x)*b.get('return_mm',0.)*ease((t-.70)/.30)
        x+=np.sign(x)*b.get('arch_mm',0.)*(1-ease(t/.63))
        z+=b.get('drop_mm',0.)*ease(t/.63)
        radius=np.hypot(x,y)
        cap=side+b.get('release_mm',48.)
        shrink=1-4*np.logaddexp(0,(radius-cap)/4)/np.maximum(radius,1)
        x*=shrink
        y*=shrink
        route=np.column_stack((x,y,z))
    else:
        # Extend hidden roots in polar space instead of connecting a short
        # visible contour to a far-away crown point by a chord.
        pts=pts[pts[:,1]>=.154]
        if len(pts)<2:
            raise ValueError(f"{b['id']} に頭頂より下の可視パスが不足している")
        x=-pts[:,0]*ht*b.get('reach',1.)
        z=top-pts[:,1]*ht
        radius=side+6.
        dome=np.sqrt(np.maximum(.02,1-(np.maximum(0,z-8)/(top-8))**2))
        # Smoothly round the silhouette. Taking arcsin of independent
        # pixels near a tangent can turn a 2 mm kink into a 30 mm spike.
        q=np.abs(x)/(dome*radius)
        phi=np.sign(x)*np.arcsin(np.minimum(q,.8)+.18*np.tanh(np.maximum(q-.8,0)/.18))
        x=radius*dome*np.sin(phi)
        y=(ry*1.265 if not flank else side+3.)*dome*np.cos(phi)
        lay=interp(arc(pts),b['relief'])[:,0]
        y+=lay*ease(pts[:,1]/.39)
        y-=opt['nape_tuck_mm']*ease((16-z)/110.)
        route=np.column_stack((x,y,z))
    if 'tail_mm' in b:
        # Continue the existing tangent around the cap by material length.
        # Never extrapolate a thin tip in the camera's depth direction.
        v=unit((route[-1]-route[-3])[[0,2]])
        end=route[-1].copy()
        end[[0,2]]+=v*b['tail_mm']
        end[1]+=(route[-1,0]**2-end[0]**2)/(2*side)
        route=np.vstack((route,end))
    # A fall belongs to a crown sector. Its lead follows that sector over
    # the skull even when the first readable mark is down at ear height.
    sx,sy,sz=route[0]
    v=np.arccos(np.clip((sz-8)/(top-8),.01,.995))
    a=np.linspace(0.,v,11)[:-1]
    u=a/v
    factor=np.sin(a)/np.sin(v)
    spread=b.get('spread',1.)
    rail=np.column_stack((sx*factor*(spread+(1-spread)*u),
                          sy*factor+(.08*ry if not wing else -ry*.24)*(1-u)**2,
                          8+(top-8)*np.cos(a)))
    # Match the crown tangent to the first leg of the visible sweep.
    if sz<8:
        rail[:,2]+=(sz-8)*u**3
    rail[:,2]+=b.get('crest_mm',0.)*np.sin(np.pi*u)
    rail[:,2]-=20*(1-ease(u/.44))
    rail[:,1]+=(ry*.15 if not wing else 0.)*np.sin(np.pi*u)*(1-u)
    if wing:
        # Keep releases under their common side cap until above the ear.
        rail[:,0]*=.86+.14*ease(u)
    guide=np.vstack((rail,route))
    if flank:
        guide=guide@back_frame(b['yaw']).T
    # A single cap bounds all extrapolated shoulders, including the ones
    # approached from the opposite ear. Tuck the lower roots into the crown.
    cap=top-(11 if b.get('kind') in ('loop','under','lace') else 3)
    r=np.hypot(guide[:,0]/side,guide[:,1]/(ry*1.28))
    high=6+(cap-6)*np.sqrt(np.maximum(.10,1-r*r))
    guide[:,2]-=3*np.logaddexp(0,(guide[:,2]-high)/3)*ease((guide[:,2]-62)/44)
    guide[:,0]+=part
    path=spline(guide,231)
    if b.get("hook"):
        radius,turn=b["hook"]
        path=loop(path,radius,turn,np.array([0.,-.35,1.]))
    p=resample(fair(path,b.get('smooth_mm',12.)),211)
    return p


def build(head,cfg):
    result={}
    flow=cfg['dress']['flow']
    c=np.asarray(head['center'])
    for name,b in flow['bands'].items():
        p=surface_route(head,cfg,b)
        t=arc(p)
        tangent=unit(np.gradient(p,axis=0))
        paired=b['zone']=='pair'
        x=p[:,0]-cfg['part']*head['radii'][0] if paired else p[:,0]
        n=unit(np.column_stack((x,p[:,1],np.maximum(p[:,2]-6,0)*.87)))
        # A curl near the silhouette needs an oval cross-section, not a
        # camera-facing flat strip. Width is transported along each arc.
        if b['zone']=='wing':
            aim=np.array([np.sign(p[-1,0]),np.sign(b['offset_mm']+.6*b['sweep_mm'])*.72,0.])
            n=unit(n+(ease((t-.38)/.36)[:,None]*aim))
        w=unit(np.cross(n,tangent))
        axis=w[0]
        along,cross=basis(p,axis,np.zeros(len(t)))
        roll=np.degrees(np.unwrap(np.arctan2((w*cross).sum(1),(w*along).sum(1))))
        roll+=b.get('sign',1)*b.get('roll',0)*ease((t-.60)/.40)
        f=b.get('taper',.68)
        opening=[[0,.13],[.12,.57],[.29,.92]] if paired else [[0,.075],[.12,.41],[.29,.86]]
        envelope=interp(t,[*opening,[.46,1.],[f,.90],
                           [f+.43*(1-f),.65],[f+.74*(1-f),.33],[f+.935*(1-f),.073],[1,0]])[:,0]
        width=b['width_mm']*flow['width_scale']*envelope
        # Full crown volume, then a flatter section where sheets overlap.
        thick=b['thick_mm']*envelope**.84*(1-.30*ease((t-.50)/.26))
        split=.5+b.get('sign',1)*.045*np.sin(t*5.1)
        profile=np.column_stack((t,width*split,width*(1-split),thick,roll))
        result['G.'+name]=dict(group=b.get('kind','veil'),points=c+p,axis=axis,
            profile=profile,fit=True,bundle=name,primary=True)
    return result
