"""Head-local design geometry. All coordinates in world mm, Z up, front = -Y."""
from dataclasses import dataclass
import numpy as np


def length(x):
    return np.linalg.norm(x, axis=-1)


def unit(x):
    return x / np.maximum(length(x)[..., None], 1e-12)


def arc(x):
    d = np.r_[0., np.cumsum(length(np.diff(x, axis=0)))]
    if d[-1] < 1e-6:
        raise ValueError("髪束パスの長さが 0")
    return d / d[-1]


def ease(x):
    t = np.clip(x, 0, 1)
    return t*t*(3-2*t)


def interp(t, table, smooth=True):
    """Shape preserving cubic Hermite with explicit knot positions."""
    a = np.asarray(table, float)
    if a.ndim != 2 or len(a) < 2 or not np.isfinite(a).all():
        raise ValueError("有限の制御点が2点以上必要")
    u, p = a[:, 0], a[:, 1:]
    h = np.diff(u)
    if (h <= 0).any():
        raise ValueError("制御点パラメータは厳密に単調増加にする必要がある")
    i = np.clip(np.searchsorted(u, t, side="right")-1, 0, len(h)-1)
    v = np.clip((t-u[i])/h[i], 0, 1)[..., None]
    if not smooth:
        return p[i]+v*(p[i+1]-p[i])
    d = np.diff(p, axis=0)/h[:, None]
    m = np.zeros_like(p)
    m[0], m[-1] = d[0], d[-1]
    np.divide(2*d[:-1]*d[1:], d[:-1]+d[1:], out=m[1:-1], where=d[:-1]*d[1:] > 0)
    return (p[i]+ease(v)*(p[i+1]-p[i])
            +h[i, None]*v*(1-v)*((1-v)*m[i]-v*m[i+1]))


def resample(x, n):
    a = arc(x)
    if (np.diff(a) < 1e-10).any():
        raise ValueError("隣接するガイド点が重複している")
    return interp(np.linspace(0, 1, n), np.column_stack((a, x)), False)


def basis(path, axis, angle):
    """Parallel-transport the width axis, then apply absolute roll."""
    tangents = unit(np.gradient(path, axis=0))
    if (length(tangents) < .99).any():
        raise ValueError("ガイドラインが逆方向に折り返している")
    a = tangents[0]
    u = np.asarray(axis, float) - a*np.dot(a, axis)
    if length(u) < 1e-6:
        u = np.cross(a, np.eye(3)[np.argmin(abs(a))])
    w = np.empty_like(tangents)
    w[0] = unit(u)
    # The minimal rotation maps T_i to T_i+1 without an arbitrary spin.
    prev, post = tangents[:-1], tangents[1:]
    denom = 1+(prev*post).sum(1)
    if (denom < 1e-7).any():
        raise ValueError("ガイドラインに 180 度の折り返しがある")
    halves = (prev+post)/denom[:, None]
    for i, b in enumerate(post):
        w[i+1] = w[i]-halves[i]*np.dot(w[i], b)
    n = np.cross(tangents, w)
    c, s = np.cos(angle[:, None]), np.sin(angle[:, None])
    return w*c+n*s, n*c-w*s


def head_scale(head, dirs):
    """Bilinear radial atlas on a scaled sphere. Azimuth starts at -Y."""
    if "surface" not in head:
        return np.ones(dirs.shape[:-1])
    grid = np.asarray(head["surface"])
    h, w = grid.shape
    a = np.arctan2(dirs[..., 0], -dirs[..., 1])*(w/(2*np.pi)) % w
    b = np.arccos(np.clip(dirs[..., 2], -1, 1))*((h-1)/np.pi)
    j = np.minimum(b.astype(int), h-2)
    k = a.astype(int) % w
    f = a-np.floor(a)
    def line(row):
        return grid[row, k]*(1-f)+grid[row, (k+1) % w]*f
    return line(j)*(1-(b-j))+line(j+1)*(b-j)


def scalp(head, az, polar, lift=0):
    a, b = np.broadcast_arrays(np.radians(az), np.radians(polar))
    d = np.stack([np.sin(a)*np.sin(b), -np.cos(a)*np.sin(b), np.cos(b)], -1)
    r = np.asarray(head["radii"])
    return (head["center"]+d*r*head_scale(head, d)[..., None]
            +np.asarray(lift)[..., None]*unit(d/r))


def clearance(head, p):
    delta = p-np.array(head["center"])
    r = np.asarray(head["radii"])
    d = unit(delta/r)
    return ((length(delta/r)-head_scale(head, d))*length(d*r),
            unit(d*r))


def surface_fit(head, p, gap, iterations=3, *, keep_front=False):
    """Clear the sampled scalp with a smooth, upper-bounding correction."""
    q = p.copy()
    for _ in range(max(8,iterations) if keep_front else iterations):
        dist, direction = clearance(head, q)
        penalty = np.maximum(gap-dist, 0)
        if penalty.max() < 1e-5:
            break
        if keep_front:
            # Preserve both the crossing and the height authored on the
            # front plane. Only depth is available for clearing the forehead.
            penalty/=np.maximum(.35,-direction[:,1])
            direction=np.array([0.,-1.,0.])
        # Smooth over a physical neighbourhood rather than a number of vertices.
        d = np.r_[0., np.cumsum(length(np.diff(q, axis=0)))]
        sigma = min(15., .08*d[-1])
        influence = np.exp(-.5*((d[:, None]-d)/max(.01, sigma))**2)
        q += np.max(influence*penalty, axis=1)[:, None]*direction
    return q


@dataclass
class Lock:
    key: str
    group: str
    points: np.ndarray
    profile: np.ndarray    # [left half-width, right half-width, full depth, roll degrees]
    axis: np.ndarray
    fibers: np.ndarray = None
    parent: str = ""
    anchors: dict = None
    # Surface corrections in the material frame, in mm. The cut and its rod stay editable.
    fit_layer: np.ndarray = None
    normals: np.ndarray = None  # per-ring solid vertex normals, zero for automatic
    contour: np.ndarray = None  # signed height at each perimeter sample, in the moving frame

    def frames(self):
        return basis(self.points, self.axis, np.radians(self.profile[:, 3]))

    def sections(self, w, n):
        if self.fit_layer is None:
            return self.points, self.profile[:, :3]
        d = self.fit_layer
        return self.points+w*d[:, :1]+n*d[:, 1:2], self.profile[:, :3]+d[:, 2:5]

    def strip(self, samples):
        w, n = self.frames()
        u = np.asarray(samples)[None, :]
        center, dims = self.sections(w, n)
        left, right, height = dims.T
        x = np.where(u < 0, left[:, None], right[:, None])*u
        y = .5*height[:, None]*np.sqrt(np.maximum(0, 1-u*u))
        if self.contour is not None:
            y += self.offsets(np.arccos(np.clip(u[0],-1.,1.)))
        return center[:, None]+x[..., None]*w[:, None]+y[..., None]*n[:, None]

    def offsets(self, angles):
        """Periodic interpolation for cards and lower-resolution previews."""
        size = self.contour.shape[1]
        u = angles*(size/(2*np.pi))
        i = np.floor(u).astype(int)
        t = u-i
        return self.contour[:,i%size]*(1.-t)+self.contour[:,(i+1)%size]*t

    def rings(self, sides=12):
        w, n = self.frames()
        a = 2*np.pi*np.arange(sides)/sides
        c, s = np.cos(a), np.sin(a)
        center, dims = self.sections(w, n)
        l, r, h = dims.T
        x = np.where(c < 0, l[:, None], r[:, None])*c
        y = .5*h[:, None]*s
        if self.contour is not None:
            y += self.contour if sides==self.contour.shape[1] else self.offsets(a)
        return center[:, None]+w[:, None]*x[..., None]+n[:, None]*y[..., None]

    def paths(self):
        return self.points[None] if self.fibers is None else self.fibers

    def shift(self, delta):
        self.points += delta
        if self.fibers is not None:
            self.fibers += delta[None]

    def samples(self):
        if self.fibers is not None:
            return self.fibers.transpose(1, 0, 2)
        return self.rings(12 if self.contour is None else self.contour.shape[1])


def angle_peaks(paths, lo=0, hi=None):
    def turns(dims):
        d = np.diff(paths[:, :, dims], axis=1)
        valid = length(d) > 1e-6
        v = unit(d)
        angle = np.degrees(np.arccos(np.clip((v[:, 1:]*v[:, :-1]).sum(-1), -1, 1)))
        angle[~(valid[:, 1:] & valid[:, :-1])] = 0
        offset = max(0, lo-1)
        part = angle[:, offset:hi]
        idx = np.argmax(np.median(part, axis=0))
        return {"median": round(float(np.median(part.max(1))), 4),
                "worst": round(float(part.max()), 4), "knot": int(idx+offset+1)}
    return {name: turns(dims) for name, dims in
            (("3d", [0, 1, 2]), ("front", [0, 2]), ("side", [1, 2]))}


def measure(lock, head=None):
    paths, p = lock.paths(), lock.points
    if not np.isfinite(paths).all() or np.any(length(np.diff(p, axis=0)) < 1e-7):
        raise ValueError(f"{lock.key} のパスが退化しているか非有限値を含む")
    angles = angle_peaks(paths)
    info = dict(group=lock.group, count=len(paths), stations=len(p),
                length_mm=round(float(length(np.diff(paths, axis=1)).sum(1).mean()), 4),
                peak_deg=angles, root_mm=p[0].round(4).tolist(), tip_mm=p[-1].round(4).tolist(),
                tip_radius_mm=round(float(length(paths[:, -1]-p[-1]).max() if lock.fibers is not None
                                          else max(*lock.profile[-1,:2],lock.profile[-1,2]*.5)), 4),
                max_width_mm=round(float(lock.profile[:, :2].sum(1).max()), 4))
    if head:
        samples = lock.samples()
        gap, _ = clearance(head, samples)
        i = np.unravel_index(gap.argmin(), gap.shape)[0]
        info.update(min_scalp_mm=round(float(gap.min()), 4), min_at=round(float(arc(p)[i]), 5))
        hits = {}
        profile = {}
        for key, eye in head.get("eyes", {}).items():
            d = samples-np.asarray(eye["center"])
            inside = (d[..., 0]/eye["radii"][0])**2+(d[..., 2]/eye["radii"][1])**2
            covered = (inside < 1) & (d[..., 1] < 0)
            if covered.any():
                hits[key] = int(covered.sum())
            # In profile the temple is in front of the eye along the X axis.
            # A front ellipse test alone misses those locks. Sample the central
            # half of the iris vertically, ignoring the fringe above the brow.
            sign=np.sign(eye["center"][0]-head["center"][0])
            side=(sign*d[...,0]>=eye["radii"][0]) & (abs(d[...,2])<=eye["radii"][1]*.5)
            if side.any():
                profile[key]=round(float(d[...,1][side].min()),4)
        info["eye_samples"] = hits
        info["profile_gaps_mm"] = profile
    return info
