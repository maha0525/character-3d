"""Read visible hair flow and interruptions from a drawing, in image pixels.

The filter gives an unoriented line. The crown marker and a transverse
section supply root direction and extent, never the shape of a curl.
"""
import math
import numpy as np
from scipy.ndimage import gaussian_filter as blur, gaussian_filter1d
from scipy.signal import find_peaks
from PIL import Image
from .geometry import length, unit, arc, interp
from .recipes import keys,finite


def sample(a,xy):
    x,y=xy[...,0],xy[...,1]
    h,w=a.shape
    i,j=np.clip(x.astype(int),0,w-2),np.clip(y.astype(int),0,h-2)
    x,y=np.clip(x-i,0,1),np.clip(y-j,0,1)
    return (1-y)*((1-x)*a[j,i]+x*a[j,i+1])+y*((1-x)*a[j+1,i]+x*a[j+1,i+1])


def point(p,size):
    p=np.asarray(p,float)
    if p.shape!=(2,) or not ((p>=0)&(p<np.asarray(size))).all():
        raise ValueError("座標は参考画像の範囲内にする必要がある")
    return p


def vector(theta):
    return np.stack((np.cos(theta),np.sin(theta)),axis=-1)


class Drawing:
    def __init__(self,path,guide):
        with Image.open(path) as im:
            self.size=im.size
            rgba=np.asarray(im.convert("RGBA"),np.float32)
            a=rgba[:,:,3]/255
            light=(rgba[:,:,0]*.26+rgba[:,:,1]*.61+rgba[:,:,2]*.13)*a+255*(1-a)
        keys(guide,{"part_px","bounds_px","section","extra_sections","seeds","max_gap_px","spacing_px",
                    "view","center_x","crown_y","hem_y","bundles","selection","ribbons","lineart"},"flow")
        self.view=guide.get("view","back")
        if self.view not in ("front","back","side","three","left","rear-three"):
            raise ValueError("未対応の視点")
        self.part=point(guide["part_px"],self.size)
        box=guide.get("bounds_px",[0,0,*self.size])
        if len(box)!=4:
            raise ValueError("bounds_px には左・上・右・下の4値が必要")
        self.lo,self.hi=np.array(box[:2],float),np.array(box[2:],float)
        if (self.lo<0).any() or (self.hi>self.size).any() or min(self.hi-self.lo)<30:
            raise ValueError("参考画像の範囲を確認すること")
        self.scale=float(max(.45,(self.hi[1]-self.lo[1])/790))
        self.gap=finite(guide.get("max_gap_px",min(120,21*self.scale)),"max_gap_px",0,120)
        self.step=3.5*self.scale
        # Dark curvilinear seams survive on both violet highlights and indigo ends.
        s=self.scale
        self.light=blur(light,max(.54,.78*s))
        mid=blur(light,3*s)
        broad=blur(light,7*s)
        self.ink=np.clip((.65*mid+.35*broad-self.light)/(4.2+.108*broad),0,1.65)
        # Signed double-angle structure tensor. Limit the influence of bright
        # silhouette gradients and avoid smearing across high-curvature turns.
        y,x=np.gradient(self.light)
        g=(x+1j*y)/np.power(1+(x*x+y*y)/55,.36)
        self.tensors=[]
        for window in (4.5,12.):
            self.tensors.append(-blur(g*g,window*s)/(blur(np.abs(g)**2,window*s)+.28))

    def field(self,p):
        fine,coarse=(sample(x,p) for x in self.tensors)
        return .68*fine+.32*coarse

    def starts(self,guide):
        seeds=self.section(guide)
        for j,sec in enumerate(guide.get("extra_sections",[])):
            batch=self.section(dict(guide,**sec))
            seeds.extend((f"B{j+1}.{k}",p) for k,p in batch)
        return seeds

    def section(self,guide):
        if "seeds" in guide:
            return [(k,point(v,self.size)) for k,v in guide["seeds"].items()]
        x0,y,x1=guide.get("section",[self.lo[0],self.lo[1]+.36*(self.hi[1]-self.lo[1]),self.hi[0]-1])
        x0,y=point([x0,y],self.size).astype(int)
        x1=int(point([x1,y],self.size)[0])
        band=int(max(2,4*self.scale))
        row=self.ink[max(0,y-band):y+band+1,x0:x1+1].mean(0)
        space=finite(guide.get("spacing_px",30*self.scale),"spacing_px",1,self.size[0])
        ix,_=find_peaks(row,distance=space,height=.24,prominence=.18)
        if len(ix)>80:
            raise ValueError("断面サンプルが密すぎる。spacing_px を大きくすること")
        return [(f"S{i+1:02}",np.array([x0+k,y],float)) for i,k in enumerate(ix)]

    def follow(self,p,theta,sense):
        # Follow short arcs with curvature memory. Look ahead across a brief
        # loss of ink rather than jumping onto the first line at a crossing.
        step=self.step
        dist=np.array([.85,1.5,2.3,3.35,4.5])*step
        offsets=np.linspace(-.42,.42,19)
        path=[]
        weak=0
        bend=0.
        turn=0.
        low=high=theta
        for _ in range(360):
            angles=theta+offsets
            q=p+dist[:,None,None]*vector(angles[None,:]+.5*bend*(dist[:,None]/step-1))
            data=sample(self.ink,q)
            scores=(data*np.array([.8,1.,1.,.75,.45])[:,None]).mean(0)
            scores-=2.9*(offsets-bend)**2+.19*offsets**2
            best=np.argmax(scores)
            delta=offsets[best]
            bend=np.clip(.66*bend+.34*delta,-.105,.105)
            theta+=delta
            # A taper can touch a different lock. End this *visible* edge
            # at a return, or when a near-horizontal run starts a new arc.
            low,high=min(low,theta),max(high,theta)
            if sense*np.sin(theta)<-.035:
                break
            turn=max(turn,abs(np.cos(theta)))
            if turn>.74 and (turn-abs(np.cos(theta)))>.155:
                break
            if high-low>2.21:
                break
            p=p+step*vector(theta)
            if (p<self.lo).any() or (p>=self.hi).any():
                break
            strength=float(data[0,best])
            weak=weak+1 if strength<.16 else 0
            if weak*step>self.gap:
                break
            if len(path)>15 and np.min(length(np.array(path[:-12])-p))<step*2.:
                break
            path.append(p)
        return path[:len(path)-weak] if weak else path

    def trace(self,start):
        t=.5*np.angle(self.field(start))
        sense=1 if start[1]>=self.part[1] else -1
        if np.sin(t)*sense<0:
            t+=np.pi
        a,b=self.follow(start,t+np.pi,-sense),self.follow(start,t,sense)
        raw=np.array([*a[::-1],start,*b])
        if len(raw)<10:
            return None
        return gaussian_filter1d(raw,1.2,axis=0,mode="nearest")

    def paths(self,guide):
        paths={}
        for k,p in self.starts(guide):
            line=self.trace(p)
            if line is not None:
                if k.startswith("B") and any(overlap(v,line,self.scale)>.61 for v in paths.values()):
                    continue
                paths[k]=line
        if not paths:
            raise ValueError("連続した髪束エッジが見つからない。断面位置を調整すること")
        return paths


def overlap(p,q,s):
    # Ignore near-duplicates from a second section of the same seam.
    d=length(p[::3,None,:]-q[None,::3,:])
    return max((d.min(0)<8*s).mean(),(d.min(1)<8*s).mean())


def cross(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def meetings(a,b):
    x,y=a[:-1,None],b[None,:-1]
    u,v=np.diff(a,axis=0)[:,None],np.diff(b,axis=0)[None,:]
    det=cross(u,v)
    denom=np.where(abs(det)>.0001,det,np.nan)
    s,t=cross(y-x,v)/denom,cross(y-x,u)/denom
    for i,j in zip(*np.nonzero((s>=0)&(s<1)&(t>=0)&(t<1))):
        pos=x[i,0]+s[i,j]*u[i,0]
        yield pos,i+s[i,j],j+t[i,j]


def continuity(d,p,i):
    # Follow the local seam through an intersection. Compare its centre and
    # both shoulders with ink measured on the same curve before and after.
    step=d.step
    t=np.arange(-19,20,1.0)*d.scale/step+i
    q=interp(t,np.column_stack((np.arange(len(p)),p)),False)
    tangent=unit(q[23]-q[15])
    normal=np.array([-tangent[1],tangent[0]])
    offsets=np.array([-1.,0.,1.])*d.scale
    ink=sample(d.ink,q[:,None]+normal*offsets[:,None]).max(1)
    base=min(ink[:9].mean(),ink[-9:].mean())
    inside=np.min(np.convolve(ink[10:29],np.ones(4)*.25,mode="valid"))
    orientation=d.field(q[16:23]).mean()
    dot=(orientation*complex(*tangent).conjugate()**2).real
    return tangent,base,np.clip(inside/max(.1,base),0,1),dot


def border_votes(d,candidates,xy):
    # Test actual border contacts, not the usually blank interior of a lock.
    observations=[]
    for p in candidates[0]:
        for q in candidates[1]:
            near=min(meetings(p,q),key=lambda hit:length(hit[0]-xy),default=None)
            if near is None:
                continue
            loc,i,j=near
            if length(loc-xy)>96*d.scale or min(i,j,len(p)-1-i,len(q)-1-j)*d.step<20*d.scale:
                continue
            u,a,v1,h1=continuity(d,p,i)
            v,b,v2,h2=continuity(d,q,j)
            diff,align=v1-v2,h1-h2
            good=(abs(u@v)<.92 and min(a,b)>.25 and abs(diff)>.23 and abs(align)>.16
                  and diff*align>0 and max(v1,v2)>.56)
            observations.append(dict(xy=loc.round(1).tolist(),continuity=np.round([v1,v2],3).tolist(),
                                     vote=int(np.sign(diff)) if good else 0))
    if sum(bool(o["vote"]) for o in observations)>=2:
        return observations
    # A broad foreground ribbon can cover the whole local baseline on
    # one side of each contact. Look for continuation *beyond* both edges.
    def far_support(curve,opposite):
        at=[u for other in opposite for pt,u,_ in meetings(curve,other)
            if length(pt-xy)<96*d.scale]
        if len(at)!=2:
            return False
        lo,hi=sorted(at)
        span=np.arange(10.,19.)*d.scale/d.step
        if lo<span[-1] or hi+span[-1]>=len(curve):
            return False
        q=interp(np.r_[lo-span,hi+span],np.column_stack((np.arange(len(curve)),curve)),False)
        return sample(d.ink,q).reshape(2,-1).mean(axis=1).min()>.35
    if len(observations)==4 and all(far_support(curve,candidates[1-i])
                                    for i,side in enumerate(candidates) for curve in side):
        differences=[o["continuity"][0]-o["continuity"][1] for o in observations]
        if min(differences)>.48 or max(differences)<-.48:
            for o in observations:
                o["vote"]=int(np.sign(differences[0]))
    return observations


def ordering(d,paths,ribbons=None):
    ribbons=ribbons or {}
    hits=[]
    for a,p in paths.items():
        for b,q in paths.items():
            if b<=a:
                continue
            for pos,i,j in meetings(p,q):
                if min(i,j,len(p)-1-i,len(q)-1-j)*d.step<20*d.scale:
                    continue
                u,base1,visible1,align1=continuity(d,p,i)
                v,base2,visible2,align2=continuity(d,q,j)
                angle=math.degrees(math.acos(np.clip(abs(u@v),0,1)))
                if angle<23:
                    continue
                # Require *both* loss of continuity and local directional
                # agreement. A geometric X alone says nothing about depth.
                dc,da=visible1-visible2,align1-align2
                certain=(min(base1,base2)>.25 and abs(dc)>.23 and abs(da)>.16
                         and dc*da>0 and max(visible1,visible2)>.56)
                first,second=(a,b) if dc>0 else (b,a)
                extra={}
                if a in ribbons or b in ribbons:
                    candidates=[list(ribbons[k][0].transpose(1,0,2)) if k in ribbons else [paths[k]]
                                for k in (a,b)]
                    obs=border_votes(d,candidates,pos)
                    values=[z["vote"] for z in obs if z["vote"]]
                    certain=len(values)>=2 and len(set(values))==1
                    if certain:
                        first,second=(a,b) if values[0]>0 else (b,a)
                    extra["contacts"]=obs
                    if obs:
                        visible1,visible2=np.median([z["continuity"] for z in obs],axis=0)
                hits.append(dict(pair=[a,b],xy=pos.round(1).tolist(),angle_deg=round(angle,1),
                        continuity=np.round([visible1,visible2],3).tolist(),
                        orientation=np.round([align1,align2],3).tolist(),
                        over=first if certain else None,under=second if certain else None,
                        source="image" if certain else "unresolved",**extra))
    return hits


def select_bands(paths,tracks,hits,guide,top,height,scale):
    """Distinguish a broad sweep from a short detail in a two-tier bob.

    An extent below liner_start is a *cut* prior. Local over/under relations
    are independent of that prior and must be supported by the drawing.
    """
    cfg=guide["selection"]
    keys(cfg,{"min_span","min_extent","min_coverage","liner_start"},"selection")
    span=finite(cfg.get("min_span",.32),"min_span",.16,1.)
    extent=finite(cfg.get("min_extent",.6),"min_extent",0.,1.)
    coverage=finite(cfg.get("min_coverage",.6),"min_coverage",0.,1.)
    liner=finite(cfg["liner_start"],"liner_start",0.,1.2)
    support={k:set() for k in paths}
    for row in hits:
        if row["over"]:
            a,b=row["pair"]
            support[a].add(b)
            support[b].add(a)
    selected={}
    # Keep the longer run if two paths share most of the same boundary
    # and only split close to the tip.
    for k,p in sorted(paths.items(),key=lambda kv:-len(kv[1])):
        end=(p[-1,1]-top)/height
        vertical=(p[-1,1]-p[0,1])/height
        good=tracks[k]["coverage"]>=coverage
        reason="sweep"
        if end<extent or vertical<.16:
            reason="short"
        elif not good and len(support[k])<2:
            reason="weak"
        elif vertical<span or not good:
            reason="crossing" if support[k] else "detail"
        if reason in ("sweep","crossing"):
            if any(overlap(p,paths[other],scale)>.45 for other in selected):
                reason="duplicate"
            else:
                selected[k]=dict(kind="under" if end>=liner else "veil")
        tracks[k].update(selection=reason,span=round(float(vertical),3),
                         extent=round(float(end),3),supported_by=sorted(support[k]))
    return {k:selected[k] for k in paths if k in selected}


def sweep(p,height):
    """Summarise horizontal travel without counting small tracking wiggles."""
    margin=.028*height
    turns=[0]
    direction=0
    best=0
    for i,x in enumerate(p[:,0]):
        if not direction:
            if abs(x-p[0,0])<margin:
                continue
            direction=1 if x>p[0,0] else -1
        delta=direction*(x-p[best,0])
        if delta>0:
            best=i
        elif delta < -margin:
            turns.append(best)
            best=i
            direction=-direction
    turns.append(len(p)-1)
    return p[turns].round(1).tolist()


def analyze(path,guide):
    d=Drawing(path,guide)
    paths=d.paths(guide)
    corrections=guide.get("ribbons",{})
    if not isinstance(corrections,dict) or not corrections.keys()<=paths.keys():
        raise ValueError("ribbons には元の候補線の ID を指定すること")
    ribbons={}
    if corrections:
        from .lineart import ridge_map,solve_pair,pair_record
        ridges=ridge_map(d)
        for name,guide_row in corrections.items():
            mid,sides,seen=solve_pair(d,ridges,guide_row)
            ribbons[name]=(sides,seen,paths[name])
            paths[name]=mid
    crosses=ordering(d,paths,ribbons)
    records={}
    for k,p in paths.items():
        ink=sample(d.ink,p)
        t=unit(np.gradient(p,axis=0))
        field=d.field(p)
        agree=np.real(field*(t[:,0]-1j*t[:,1])**2)
        evidence=(ink>.18)&(agree>.02)
        if k in ribbons:
            evidence=ribbons[k][1].all(axis=1)
        indices=np.unique(np.r_[np.arange(0,len(p),3),len(p)-1])
        records[k]=dict(points=p[indices].round(2).tolist(),
                        visible=evidence[indices].astype(int).tolist(),
                        coverage=round(float(evidence.mean()),3))
        if k in ribbons:
            records[k]["ribbon"]=pair_record(corrections[k],*ribbons[k],indices)
    origin=finite(guide.get("crown_y",float(d.part[1])),"crown_y",0,d.size[1])
    end=finite(guide.get("hem_y",float(d.hi[1])),"hem_y",origin+10,d.size[1])
    for k,p in paths.items():
        records[k]["sweep_px"]=sweep(p,end-origin)
    # Keep visible evidence distinct from the editable assignment of seams to
    # broad locks. The latter carries no hand-drawn path coordinates.
    if "selection" in guide and "bundles" in guide:
        raise ValueError("selection（自動選別）と bundles（手動選択）はどちらか一方のみ指定すること")
    bundles=(select_bands(paths,records,crosses,guide,origin,end-origin,d.scale)
             if "selection" in guide else guide.get("bundles",{}))
    if not isinstance(bundles,dict) or not bundles.keys()<=paths.keys():
        raise ValueError("選択した髪束グループの輪郭線が認識できなかった。tracks を確認すること")
    bundles=dict(bundles)
    for k,hint in corrections.items():
        if "kind" in hint:
            bundles[k]=dict(kind=hint["kind"],members=1)
            records[k]["selection"]="guided"
        owner=hint.get("parent")
        if owner and (k not in bundles or owner not in bundles or owner==k or owner in corrections):
            raise ValueError(f"{k} には選択済みの独立メイン束が必要")
    center=finite(guide.get("center_x",float(d.part[0])),"center_x",0,d.size[0])
    output=dict(format=1,view=d.view,size=d.size,part_px=d.part.tolist(),center_x=center,crown_y=origin,
                hem_y=end,tracks=records,crossings=crosses,bundles=bundles,
                selection=guide.get("selection"))
    if guide.get("lineart",False):
        from .lineart import ridge_map,spans
        output["_outline"]=spans(ridges if corrections else ridge_map(d))
    return output
