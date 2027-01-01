"""Constrained edits on a common guide. No SciPy dependency, including in Blender."""
import numpy as np
from .geometry import angle_peaks, length, arc, clearance, ease
from .recipes import finite, keys, vector

AXIS = {"front":1, "side":0, "top":2}


def bounded_quadratic(H, g, cap, equality=None):
    """Active-set box QP with an optional single linear equality."""
    n = len(g)
    eye = np.eye(n)
    if equality is None:
        q, rhs = [], []
    else:
        c, value = equality
        if np.linalg.norm(c) < 1e-12:
            raise ValueError("長さ制約に調整可能な方向がない")
        q, rhs = [c], [value]
    active = {}
    for _ in range(5*n+10):
        rows = q+[eye[k]*sign for k,sign in active.items()]
        try:
            if rows:
                Q = np.stack(rows)
                kkt = np.block([[H,Q.T],[Q,np.zeros((len(Q),len(Q)))]])
                v = np.linalg.solve(kkt,np.r_[-g,rhs,np.full(len(active),cap)])
            else:
                v = np.linalg.solve(H,-g)
        except np.linalg.LinAlgError as exc:
            raise ValueError("局所制約が競合しているかランク不足。可動区間を広げること") from exc
        x = v[:n]
        if abs(x).max() > cap+1e-8:
            i = np.argmax(abs(x))
            if i in active:
                break
            active[i] = np.sign(x[i])
            continue
        lam = v[n+len(q):]
        if len(lam) and lam.min() < -1e-9:
            del active[list(active)[np.argmin(lam)]]
            continue
        return x
    raise ValueError("指定された移動範囲内で収束しなかった。制約を調整すること")


def smooth(lock, op):
    keys(op, {"lock","range","knots","preserve","limit_mm","length","strength","max_peak_deg"}, "solve")
    view = op.get("preserve","front")
    if view not in AXIS:
        raise ValueError("preserve は front, side, top から選択すること")
    axis = AXIS[view]
    hold = op.get("length",True)
    if type(hold)!=bool:
        raise ValueError("length は true / false にすること")
    cap = finite(op.get("limit_mm",1.),"limit_mm",.00001,500)
    strength = finite(op.get("strength",1.),"strength",0,1)
    P = lock.paths()
    if "knots" in op:
        if "range" in op:
            raise ValueError("range と knots は同時指定できない")
        lo,hi = op["knots"]
        for x in (lo, hi):
            finite(x,"knots",0,P.shape[1]-1,True)
    else:
        a,b = vector(op.get("range",[0,1]),"range",2)
        if not 0<=a<b<=1:
            raise ValueError("range は 0〜1 の昇順区間にすること")
        s = arc(lock.points)
        lo,hi = [int(abs(s-x).argmin()) for x in (a,b)]
    if hi-lo < 5:
        raise ValueError("サンプル点は6点以上必要（両端2点ずつ固定）")
    before = P.copy()
    old = before[:,lo:hi+1,:]
    mean = old.mean(0)
    ds = length(np.diff(mean,axis=0))
    if np.min(ds) < 1e-6:
        raise ValueError("重複したガイド点ではソルブできない")
    # Integrated squared second derivative on the ORIGINAL mean arc grid.
    I = np.eye(len(mean))
    D = np.diff(np.diff(I,axis=0)/ds[:,None],axis=0)/np.sqrt(.5*(ds[:-1]+ds[1:]))[:,None]
    R = I[:,2:-2]
    K = D@R
    H = K.T@K
    g = K.T@D@mean[:,axis]
    H += (1-strength)*np.diag(np.diag(H))
    g *= strength
    diff = np.diff(old,axis=1)
    Y = diff[:,:,axis]
    other = np.delete(diff,axis,axis=2)
    cross = (other**2).sum(2)
    J = np.diff(R,axis=0)
    def lengths(x):
        return np.sqrt(cross+(Y+(J@x)[None,:])**2)
    x = np.zeros(len(g))
    L = lengths(x).sum(1)
    for iteration in range(80):
        eq = None
        if hold:
            dl = lengths(x)
            c = np.mean((Y+(J@x)[None,:])/np.maximum(dl,1e-12),axis=0)@J
            res = np.mean(dl.sum(1)-L)
            if np.linalg.norm(c)<1e-10 and abs(res)<1e-9:
                break
            eq = c,c@x-res
        w = bounded_quadratic(H,g,cap,eq)
        if not hold or length(x-w)<1e-7:
            x = w
            break
        x = w
    else:
        raise ValueError(f"{lock.key} は長さおよび移動上限内で収束しなかった")
    delta = np.zeros_like(lock.points)
    delta[lo:hi+1,axis] = R@x
    dl = lengths(x).sum(1)
    if abs(x).max()>cap+1e-7 or (hold and abs(np.mean(dl-L))>1e-5):
        raise ValueError(f"{lock.key} の局所制約を満たせなかった")
    lock.shift(delta)
    after = lock.paths()
    report = dict(lock=lock.key, knots=[lo,hi], variables=len(x), preserved=view,
                  iterations=iteration+1, max_move_mm=float(abs(x).max()),
                  projected_drift_mm=float(abs(np.delete(after-before,axis,axis=2)).max()),
                  mean_length_mm=[float(L.mean()),float(dl.mean())],
                  max_length_change_mm=float(abs(dl-L).max()),
                  before=angle_peaks(before,lo,hi), after=angle_peaks(after,lo,hi))
    return report


def _contact(lock, other, rule):
    """Conservative signed gap of sampled cross-sections; full shape checked separately."""
    a, b = lock.samples(), other.samples()
    kind = rule["kind"]
    if kind=="cover":
        axis = AXIS[rule.get("view","front")]
        dims = [i for i in range(3) if i!=axis]
        lo = a[:,:,dims].min(1)[:,None]-b[:,:,dims].max(1)[None]
        hi = b[:,:,dims].min(1)[None]-a[:,:,dims].max(1)[:,None]
        overlap = (np.maximum(lo,hi)<=0).all(axis=-1)
        sign = -1 if axis==1 else 1
        depth = (sign*a[:,:,axis]).min(1)[:,None]-(sign*b[:,:,axis]).max(1)[None]
        gap = np.min(np.where(overlap,depth,np.inf),axis=1)
        direction = np.broadcast_to(sign*np.eye(3)[axis],lock.points.shape)
    else:
        delta = lock.points[:,None]-other.points[None]
        dist = length(delta)
        ra = length(a-lock.points[:,None]).max(1)
        rb = length(b-other.points[:,None]).max(1)
        gaps = dist-ra[:,None]-rb[None]
        j = gaps.argmin(1)
        i = np.arange(len(j))
        gap = gaps[i,j]
        direction = delta[i,j]/np.maximum(dist[i,j,None],1e-10)
    return gap,direction


def evaluate_rule(rule, locks, head):
    k, kind = rule["lock"],rule["kind"]
    lock = locks[k]
    p = lock.points
    s = arc(p)
    low,high = vector(rule.get("range",[0,1]),"range",2)
    if not 0<=low<high<=1:
        raise ValueError(f"{k} の range が 0..1 の範囲外")
    zone = (s>=low-1e-10)&(s<=high+1e-10)
    if not zone.any():
        raise ValueError(f"{k} の range 内にサンプル点がない")
    mm = finite(rule.get("mm",0),"mm",0,500)
    if kind in ("cover","gap"):
        gap, direction = _contact(lock,locks[rule["other"]],rule)
    elif kind == "clearance":
        gap = clearance(head, lock.samples())[0].min(1)
        direction = clearance(head,p)[1]
    elif kind == "eye":
        eye = head["eyes"][rule["eye"]]
        d = lock.samples()-np.array(eye["center"])
        rx,rz = np.array(eye["radii"])+mm
        # Raise the lower boundary above the visible eye ellipse at that x.
        active = (abs(d[:,:,0])<=rx)&(d[:,:,1]<0)
        limit = rz*np.sqrt(np.clip(1-(d[:,:,0]/rx)**2,0.,1.))
        gap = np.min(np.where(active,d[:,:,2]-limit+mm,np.inf),1)
        direction = np.broadcast_to([0.,0.,1.],p.shape)
    else:
        raise ValueError(f"未知の制約: {kind}")
    gap = np.where(zone,gap,np.inf)
    i = int(np.argmin(gap))
    overlap = bool(np.isfinite(gap[i]))
    valid = bool(gap[i] >= mm-.01) and (kind!="cover" or overlap)
    missing = np.maximum(mm-gap,0.)
    result = dict(**rule, target_mm=mm, measured_mm=round(float(gap[i]),5) if overlap else None,
                  at=float(s[i]) if overlap else None, satisfied=valid)
    if not overlap and kind=="cover":
        result["reason"] = "投影に重なり領域がない"
    return result,direction,missing,zone


def enforce(lock, rules, locks, head):
    start = lock.points.copy()
    moving = [r for r in rules if r.get("adjust",False)]
    if not moving:
        return
    views = {r["preserve"] for r in moving if "preserve" in r}
    allowed = np.ones(3)
    if lock.anchors:
        allowed[list(lock.anchors)] = 0
    for v in views:
        allowed *= np.eye(3)[AXIS[v]]
    cap = min(finite(r.get("limit_mm",10),"limit_mm",0,500) for r in moving)
    s = arc(start)
    kernel = np.exp(-.5*((s[:,None]-s)/.055)**2)
    for _ in range(16):
        changed = False
        for r in moving:
            row,v,need,zone = evaluate_rule(r,locks,head)
            if row["satisfied"] or need.max()<1e-8:
                continue
            amount = np.max(kernel*need,1)
            shift = (amount*zone*ease(s/.08))[:,None]*v*allowed
            d = lock.points+shift-start
            d *= np.minimum(1.,cap/np.maximum(length(d),1e-10))[:,None]
            delta = start+d-lock.points
            if length(delta).max() > .0001:
                changed = True
                lock.shift(delta)
        if not changed:
            break
