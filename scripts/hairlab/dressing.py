"""Cut a strip, comb it over the head, then bend and layer it.

All three states share ordered material stations. Routing guides are patterns,
not mesh vertices. Distances and thicknesses use head-local millimetres.
"""
from dataclasses import replace
import numpy as np
from .geometry import Lock, arc, ease, interp, length, unit, clearance, surface_fit
from .recipes import finite, keys

DEFAULTS = dict(crossings=[], guide_smooth_mm=9., tier_spacing_mm=18.,
                tip_spread_mm=9., fork_lift_mm=4., turn_start=.58,
                overlap=1.34, rear_turn_deg=38., side_flow_mm=36.,
                face_width=.91, taper=.21, root_depth_mm=6., cuts_mm={},
                curl_fork_scale=1., curl_fork_spacing_mm=0., temple_turn_mm=0., flow={})


def settings(data):
    keys(data, DEFAULTS, "dress")
    v = {**DEFAULTS, **data}
    for key, value in v.items():
        if key=="flow":
            if value:
                from .bundles import settings as check_flow
                check_flow(value)
        elif key == "crossings":
            if type(value) is not list:
                raise ValueError("crossings には交差リストが必要")
            for rule in value:
                keys(rule, {"over","under","under_group","view","start","gap_mm","limit_mm"}, "crossings")
                if ("under" in rule)==("under_group" in rule):
                    raise ValueError("交差ルールでは under と under_group のどちらか一方を指定すること")
                target="under" if "under" in rule else "under_group"
                if (rule.get("view") not in ("front", "back") or
                        not all(isinstance(rule.get(k),str) and rule[k] for k in ("over",target)) or
                        rule["over"] == rule.get("under")):
                    raise ValueError("交差ルールには異なる髪束と front / back ビューが必要")
                finite(rule.get("start",.60),"start",.18,.98)
                finite(rule.get("gap_mm",.65),"gap_mm",0,25)
                finite(rule.get("limit_mm",25.),"limit_mm",0,100)
        elif key=="cuts_mm":
            if not isinstance(value,dict):
                raise ValueError("cuts_mm は髪束 ID をキーとする辞書にすること")
            for name,mm in value.items():
                finite(mm,name+" ストレート長",.5,5000)
        elif key in ("turn_start", "taper"):
            finite(value,key,.03,.9)
        elif key in ("overlap","face_width","curl_fork_scale"):
            finite(value,key,.2,3)
        else:
            finite(value,key,0,120)
    return v


def fair(p, sigma_mm):
    """Smooth curvature on an arc-length domain, preserving both endpoints."""
    if sigma_mm<=0:
        return p
    sigma=sigma_mm*(len(p)-1)/length(np.diff(p,axis=0)).sum()
    n=min(len(p)-1,int(np.ceil(3*sigma)))
    t=np.arange(-n,n+1)
    weights=np.exp(-.5*(t/max(.01,sigma))**2)
    q=np.pad(p,((n,n),(0,0)),mode="reflect",reflect_type="odd")
    return np.column_stack([np.convolve(a,weights/weights.sum(),"valid") for a in q.T])


def _bounds(lock,sign,sides):
    # Bracket the complete projected quads, not just centreline intersections.
    samples=lock.rings(sides)*[1,sign,1]
    lo=samples.min(axis=1)
    hi=samples.max(axis=1)
    return np.minimum(lo[1:],lo[:-1]),np.maximum(hi[1:],hi[:-1])


def supports(rule,items):
    if "under" in rule:
        return [rule["under"]] if rule["under"] in items else []
    return [k for k,v in items.items() if v.get("group","custom")==rule["under_group"]]


def support_bounds(rule,locks,sides,cache):
    """A stroke may have to stay above an entire layer, including its splits."""
    sign=-1 if rule["view"]=="front" else 1
    rows=[]
    for k in rule["_supports"]:
        if (k,sign) not in cache:
            cache[k,sign]=_bounds(locks[k],sign,sides)
        rows.append(cache[k,sign])
    return tuple(np.concatenate(pair) for pair in zip(*rows))


def margin(over,support,rule,sides):
    """Conservative gap along the viewing direction for overlapping XZ boxes."""
    sign=-1 if rule["view"]=="front" else 1
    alo,ahi=_bounds(over,sign,sides)
    blo,bhi=support
    valid=(arc(over.points)[1:]>=rule.get("start",.6))[:,None]
    # Discard non-overlapping parts of the support layer before the pair test.
    lo,hi=alo[valid[:,0]].min(0),ahi[valid[:,0]].max(0)
    mask=(bhi[:,0]>=lo[0])&(blo[:,0]<=hi[0])&(bhi[:,2]>=lo[2])&(blo[:,2]<=hi[2])
    if not mask.any():
        return np.full(len(alo),np.inf)
    blo,bhi=blo[mask],bhi[mask]
    cover=(alo[:,None,0]<=bhi[None,:,0]) & (blo[None,:,0]<=ahi[:,None,0])
    cover&=(alo[:,None,2]<=bhi[None,:,2]) & (blo[None,:,2]<=ahi[:,None,2]) & valid
    delta=alo[:,None,1]-bhi[None,:,1]
    return np.where(cover,delta,np.inf).min(axis=1)


def weave(strip,lock, rules, locks, sides):
    """One smooth depth displacement per pass. Never pull a single vertex."""
    if not rules:
        return
    start=lock.points.copy()
    cache={}
    obstacles=[(r,support_bounds(r,locks,sides,cache)) for r in rules]
    for _ in range(15):
        moved=False
        for rule,support in obstacles:
            gap=margin(lock,support,rule,sides)
            target=rule.get("gap_mm",.65)
            need=np.maximum(0,target-gap)
            if need.max()<.002:
                continue
            s=arc(lock.points)
            # Broad smooth support around the actual crossing. Zero position
            # and zero derivative at the root. Recheck after length projection.
            t=(s[1:]+s[:-1])*.5
            weights=np.exp(-.5*((s[:,None]-t)/.165)**2)
            lift=(weights*need).max(axis=1)*ease(s/.33)
            lift=fair(np.column_stack((s*300,lift)),10.)[:,1]
            limit=rule.get("limit_mm",25.)
            y=lock.points[:,1]+(-1 if rule["view"]=="front" else 1)*lift*1.1
            y=np.clip(y,start[:,1]-limit,start[:,1]+limit)
            proposal=lock.points.copy()
            proposal[:,1]=y
            new=route(strip,lock,proposal)
            if np.abs(new.points-start).max()<=limit+1e-7:
                moved |= bool(np.max(np.abs(new.points-lock.points))>1e-6)
                lock.points=new.points
        if not moved:
            break


def verify(locks, rules, sides):
    results=[]
    cache={}
    for rule in rules:
        support=support_bounds(rule,locks,sides,cache)
        gaps=margin(locks[rule["over"]],support,rule,sides)
        value=float(gaps.min())
        target=rule.get("gap_mm",.65)
        ok=np.isfinite(value) and value>=target-.005
        public={k:v for k,v in rule.items() if k!="_supports"}
        results.append(dict(**public,measured_mm=round(value,4) if np.isfinite(value) else None,
                            satisfied=bool(ok)))
    return results


def _bend(strip, origin, directions, axis, roll):
    """Apply rotations to segments of an actual straight, untwisted blank."""
    ds=-np.diff(strip.points[:,2])
    d=unit(directions)
    if (length(d)<.99).any():
        raise ValueError(f"{strip.key} の曲げ方向が退化している")
    p=origin+np.vstack((np.zeros(3),np.cumsum(d*ds[:,None],axis=0)))
    profile=strip.profile.copy()
    profile[:,3]=roll
    return replace(strip,points=p,profile=profile,axis=axis)


def cut(key,group,parent,profile,guide,settings):
    """Make the flat pattern before head fitting, collisions or crossing rules."""
    mm=np.r_[0.,np.cumsum(length(np.diff(guide,axis=0)))]
    if key in settings["cuts_mm"]:
        mm*=settings["cuts_mm"][key]/mm[-1]
    profile=profile.copy()
    profile[:,3]=0.
    return Lock(key,group,np.column_stack((mm*0,mm*0,-mm)),profile,
                np.array([1.,0.,0.]),parent=parent)


def route(strip,guide,p):
    s=arc(strip.points)
    target=interp(s,np.column_stack((arc(p),p)),False)
    out=_bend(strip,p[0],np.diff(target,axis=0),guide.axis,guide.profile[:,3])
    out.anchors=guide.anchors
    return out


def settle(strip,lock,item,head,cfg):
    """Alternate scalp clearance and segment-length projection on the same cut."""
    gap=item.get("clearance_mm",cfg["clearance_mm"])
    for _ in range(10):
        actual=clearance(head,lock.rings(cfg["sides"]))[0].min(axis=1)
        if actual.min()>=gap-.005:
            break
        current=clearance(head,lock.points)[0]
        target=current+1.18*np.maximum(gap-actual,0)
        planned=surface_fit(head,lock.points,target,keep_front=item.get("keep_front",False))
        if "parent" in item:
            planned=lock.points+(planned-lock.points)*ease(arc(strip.points)/.15)[:,None]
        lock=route(strip,lock,planned)
    return lock


def pattern(strip,guide,item,straight,head,cfg):
    """Comb in head space, then rotate each segment without stretching it."""
    p=guide.points
    s=arc(strip.points)
    origin=p[0].copy()
    direction=unit(np.diff(p,axis=0))
    axis=guide.axis
    roll=guide.profile[:,3]
    if item.get("parent"):
        parent=straight[item["parent"]]
        a=item.get("at",.72)
        across=item.get("root_across",0.)
        container=parent.strip([across])[:,0] if across else parent.points
        container=container+(parent.points-container)*item.get("root_inset",0.)
        on_parent=interp(a+(1-a)*s,np.column_stack((arc(parent.points),container)),False)
        origin=on_parent[0]
        direction=unit(np.diff(on_parent,axis=0))
        axis=interp(np.array([a]),np.column_stack((arc(parent.points),parent.frames()[0])),False)[0]
        roll=roll*.18
    elif guide.group=="tuft":
        # Before the tuft is lifted, comb the top lock back across the crown.
        a=ease(s[:-1]/.86)*1.75-.29
        direction=np.column_stack((0*a,np.cos(a),-np.sin(a)))
        axis=np.array([1.,0.,0.])
        roll=0.
    elif guide.group=="loop":
        # Loose strands are still against the temple at the combing stage.
        side=np.sign(origin[0]-head["center"][0])
        a=ease((s[:-1]-.02)/.47)*.9
        direction=np.column_stack((side*np.sin(.9-a),np.zeros_like(a),-np.cos(.9-a)))
        axis=np.array([0.,1.,0.])
        roll=0.
    else:
        fall= {"fringe":.52,"temple":.78,"cheek":.56,"lace":.49,"lining":.78,
               "thread":.58,"nape":.53}.get(guide.group,cfg["dress"]["turn_start"])
        amount=ease((s[:-1]-fall+.15)/.21)[:,None]
        direction=direction*(1-amount)+[0.,0.,-1.]*amount
        if guide.group in ("temple","lining"):
            direction[:,0]+=np.sign(p[-1,0]-head["center"][0])*.18*ease(s[:-1]/.4)
        roll=np.interp(np.minimum(s,fall),s,roll)
    comb=_bend(strip,origin,direction,axis,roll)
    # Redistribute the tangent field by material distance. Sections keep
    # their widths and dye coordinates as the path bends around neighbours.
    styled=route(strip,guide,p)
    if item.get("fit"):
        comb=settle(strip,comb,item,head,cfg)
        styled=settle(strip,styled,item,head,cfg)
    return comb,styled


def layout(blanks,only=None):
    """Lay the straight solids out for inspection in a separate view."""
    rows=[blanks[k] for k in dict.fromkeys(only or blanks)]
    out={}
    widths=[o.profile[:,:2].sum(1).max()+9 for o in rows]
    # Choose the number of rows first so a nearly full row does not push a
    # single thin lock into an otherwise empty second row.
    lines=max(1,round(np.sqrt(sum(widths)/max(-o.points[-1,2] for o in rows))))
    row_size=(len(rows)+lines-1)//lines
    height=0.
    for i in range(0,len(rows),row_size):
        line=rows[i:i+row_size]
        x=-sum(widths[i:i+row_size])*.5
        for j,o in enumerate(line):
            w=widths[i+j]
            out[o.key]=replace(o,points=o.points+[x+w*.5,0.,-height])
            x+=w
        height+=max(-o.points[-1,2] for o in line)+18
    return out
