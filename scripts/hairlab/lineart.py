"""Trace the two sides of a guided lock in original drawing coordinates."""
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d, label
from .geometry import arc, ease, length, unit
from .recipes import array, finite, keys
from .tracing import sample, point


def ridge_map(d):
    # Thin ink responses across, never along, the local tangent. A gap
    # here remains a gap even if the curve fitter later bridges it.
    tangent=.5*np.angle(d.tensors[0])
    dx,dy=-np.sin(tangent)*d.scale,np.cos(tangent)*d.scale
    y,x=np.indices(d.ink.shape,dtype=np.float32)
    bright=d.ink
    keep=(bright>.33)&(np.abs(d.tensors[0])>.16)
    for sign in (-1,1):
        keep&=bright>=sample(bright,np.stack((x+sign*dx,y+sign*dy),axis=-1))
    groups,n=label(keep,structure=np.ones((3,3)))
    long=np.bincount(groups.ravel(),minlength=n+1)>max(3,4*d.scale)
    return bright*(keep&long[groups])


def spans(ridges):
    """Encode exact horizontal runs for the optional SVG line drawing."""
    mask=ridges>0
    y,x=np.nonzero(np.diff(np.pad(mask,((0,0),(1,1))),axis=1))
    return "".join(f"M{j} {i}h{n-j}" for i,j,n in zip(y[::2],x[::2],x[1::2]))


def paper_clearance(d,center,normal,width):
    """For dark hair on light paper, keep the route inside a coloured lane.

    Find a continuous path on transverse slices before looking for paired
    edges. Two good ink edges can just as easily enclose white background.
    """
    light=d.light
    paper=np.median(np.concatenate([light[0],light[-1],light[:,0],light[:,-1]]))
    at=sample(light,center)
    # A long gap can occupy most of the initial annotation. Use dark
    # support at its ends as evidence even if the median lies on paper.
    if paper<215 or np.percentile(at,20)>paper*.66:
        return center,None
    threshold=paper*.76
    offsets=np.linspace(-width,width,61)
    xy=center[:,None]+normal[:,None]*offsets[:,None]
    inside=sample(light,xy)<threshold
    if inside[:,30].all():
        return center,threshold
    # Prefer the inside of a strip over a line on its very edge. A lock
    # may be very narrow near the tip, so cap the reward for wider areas.
    score=inside*3.0
    for shift in (1,2,3,4):
        score[:,shift:-shift]+=.17*(inside[:,:-2*shift]&inside[:,2*shift:])
    score-=.85*(offsets/width)**2
    penalty=.7*((offsets[:,None]-offsets[None,:])/d.step)**2
    loss=-score[0]
    steps=[]
    for row in score[1:]:
        cost=loss[:,None]+penalty
        idx=cost.argmin(0)
        steps.append(idx)
        loss=cost[idx,np.arange(len(idx))]-row
    selected=[int(loss.argmin())]
    for step in reversed(steps):
        selected.append(step[selected[-1]])
    move=gaussian_filter1d(offsets[selected[::-1]],1.85,mode="nearest")
    return center+move[:,None]*normal,threshold


def solve_pair(d,ridges,guide):
    """Joint shortest path over candidate boundary pairs on normal slices.

    Candidate widths and centre offsets vary together. A low response costs
    less than turning onto an unrelated seam for just one or two slices.
    """
    keys(guide,{"via_px","width_px","parent","kind","taper_start"},"ribbons")
    a=array(guide["via_px"],2,"via_px")
    for p in a:
        point(p,d.size)
    if np.min(length(np.diff(a,axis=0)))<1:
        raise ValueError("参考点が近すぎる")
    width=finite(guide["width_px"],"width_px",3.,min(d.size)/3)
    taper=finite(guide.get("taper_start",.63),"taper_start",0.,.95)
    route=CubicSpline(arc(a),a,bc_type="natural")
    dense=route(np.linspace(0,1,360))
    size=int(np.ceil(length(np.diff(dense,axis=0)).sum()/d.step))+1
    if size<14 or size>1800:
        raise ValueError("線画ガイドの弧長を確認すること")
    u=np.linspace(0,1,size)
    center=np.column_stack([np.interp(u,arc(dense),c) for c in dense.T])
    tang=unit(np.gradient(center,axis=0))
    normal=tang[:,::-1]*[1,-1]
    center,threshold=paper_clearance(d,center,normal,width)
    tang=unit(np.gradient(center,axis=0))
    normal=tang[:,::-1]*[1,-1]
    # Test pairs at many widths, with a small common lateral displacement.
    q=np.linspace(-.36,.36,13)
    factor=np.linspace(.2,1.52,17)
    offset,f=np.meshgrid(q,factor)
    offset,f=offset.ravel(),f.ravel()
    expected=width*(1-.88*ease((u-taper)/(1-taper)))
    centers=offset[None,:]*np.maximum(.46*width,expected[:,None])
    half=np.maximum(1.,expected[:,None]*f/2)
    positions=np.stack((centers-half,centers+half),axis=2)
    xy=center[:,None,None,:]+positions[...,None]*normal[:,None,None,:]
    align=(d.field(xy)*(tang[:,0]-1j*tang[:,1])[:,None,None]**2).real
    ridge=sample(ridges,xy)
    response=(.56*sample(d.ink,xy)+.44*ridge)*np.clip(align+.2,0,1)
    evidence=np.clip(response,0,1.)
    score=.6*evidence.mean(2)+.4*evidence.min(2)
    score-=1.55*offset**2+.32*(f-1)**2
    if threshold:
        # Charged even if the two exterior strokes are very dark.
        for mix in (.12,.31,.5,.69,.88):
            across=xy[:,:,0]*(1-mix)+xy[:,:,1]*mix
            score-=.68*(sample(d.light,across)>threshold)
    # The order of anchors is fixed, but the edges between them are not.
    neighbour=(offset[:,None]-offset[None,:])**2+.25*(f[:,None]-f[None,:])**2
    loss=-score[0]
    links=[]
    for i in range(1,size):
        table=loss[:,None]+neighbour*(.115*(expected[i]/d.step)**2+1.3)
        ids=table.argmin(0)
        links.append(ids)
        loss=table[ids,np.arange(len(ids))]-score[i]
    ids=[int(loss.argmin())]
    for link in reversed(links):
        ids.append(link[ids[-1]])
    pair=positions[np.arange(size),ids[::-1]]
    pair=gaussian_filter1d(pair,1.65,axis=0)
    position=center[:,None,:]+normal[:,None,:]*pair[:,:,None]
    mid=position.mean(1)
    # Lock the annotated entry and exit. Don't straighten an upturned tip.
    mid=center+(mid-center)*(ease(u/.08)*ease((1-u)/.08))[:,None]
    mid=gaussian_filter1d(mid,1.45,axis=0,mode="nearest")
    position+= (mid-position.mean(1))[:,None,:]
    field=d.field(position)
    agreement=(field*(tang[:,0]-1j*tang[:,1])[:,None]**2).real
    ink=np.maximum.reduce([sample(d.ink,position+dx*normal[:,None,:]) for dx in [-1.,0.,1.]])
    visible=(ink>.31)&(agreement>.15)
    if threshold:
        visible[sample(d.light,mid)>threshold]=False
    return mid,position,visible


def pair_record(guide,sides,seen,old,indices):
    return dict(via_px=guide["via_px"],width_px=guide["width_px"],
                sides=sides[indices].round(2).tolist(),edge_visible=seen[indices].astype(int).tolist(),
                previous=old[::2].round(2).tolist(),parent=guide.get("parent"),
                paired_fraction=round(float(seen.all(axis=1).mean()),3))
