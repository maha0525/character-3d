"""Blender-independent engine shared by the CLI and the optional Blender panel."""
from collections import Counter
from copy import deepcopy
import numpy as np
from .geometry import Lock, angle_peaks, arc, ease, interp, length, measure
from .recipes import (DEFAULT_HEAD, definitions, recipe, construct, keys, finite, vector,
                      validate_head, array)
from .solver import AXIS, smooth, enforce, evaluate_rule


def merge(doc, patch):
    """JSON Merge Patch. An array, including the rule list, is replaced as a unit."""
    if not isinstance(patch,dict):
        return deepcopy(patch)
    new = deepcopy(doc) if isinstance(doc,dict) else {}
    for k,v in patch.items():
        if v is None:
            new.pop(k,None)
        else:
            new[k] = merge(new.get(k),v)
    return new


def document(source=None):
    data = dict(format=1, head=deepcopy(DEFAULT_HEAD), recipe={}, locks={}, rules=[], solves=[])
    if source is not None:
        if not isinstance(source,dict):
            raise ValueError("ヘアデザインドキュメントは JSON オブジェクトにすること")
        data.update(deepcopy(source))
    return data


def imported(binding, paths, patch):
    key = binding["id"]
    keys(patch,{"offset","tip_offset_mm","taper_at","taper_ratio","width_scale"},"binding edit")
    fibers = np.array(paths,float,copy=True)
    if (fibers.ndim!=3 or fibers.shape[2]!=3 or fibers.shape[1]<6 or not len(fibers)
            or not np.isfinite(fibers).all()):
        raise ValueError("インポートパスには [本数, サンプル点数>=6, 3] の有限座標が必要")
    p = fibers.mean(0)
    t = arc(p)
    delta = np.zeros_like(p)
    if "offset" in patch:
        delta += interp(t,array(patch["offset"],4,"offset",knots=True))
    if "tip_offset_mm" in patch:
        delta += ease((t-.2)/.8)[:,None]*vector(patch["tip_offset_mm"],"tip_offset_mm")
    if "taper_ratio" in patch and "taper_at" not in patch:
        raise ValueError("taper_ratio には taper_at の指定が必要")
    spread = fibers-p
    if "taper_at" in patch:
        start = finite(patch["taper_at"],"taper_at",0,.9999)
        factor = finite(patch.get("taper_ratio",0),"taper_ratio",0,1)
        spread *= (1-(1-factor)*ease((t-start)/(1-start)))[:,None]
    if "width_scale" in patch:
        gain = finite(patch["width_scale"],"width_scale",.001,50)
        spread *= (1+(gain-1)*ease(t/.15))[:,None]
    size = np.maximum(.01,length(spread).max(0))
    profile = np.stack([size,size,size,np.zeros_like(size)],1)
    return Lock(key,"import",p+delta,profile,np.array([1.,0.,0.]),p+delta+spread)


def order_items(items, rules):
    deps = {}
    for k, item in items.items():
        dep = [item[name] for name in ("parent","mirror") if name in item]
        dep += [r["other"] for r in rules[k] if r.get("adjust") and "other" in r]
        deps[k] = set(dep)
    while deps:
        ready = [k for k,v in deps.items() if not v]
        if not ready:
            raise ValueError(f"依存関係が循環しているか親束が不足している: {sorted(deps)}")
        for k in ready:
            del deps[k]
        for v in deps.values():
            v.difference_update(ready)
        yield from ready


def styled_guides(locks, edits, sides=None):
    """Apply the final styling layer after procedural dependencies, before validation."""
    if not isinstance(edits, dict) or set(edits)-locks.keys():
        raise ValueError("styled_guides には現行レシピ内の髪束 ID が必要")
    for key, row in edits.items():
        keys(row, {"source", "result", "fit_layer", "rest_section", "normals", "contour"}, "styled_guides")
        lock = locks[key]
        source = np.asarray(row["source"], float)
        target = np.asarray(row["result"], float)
        base = np.column_stack((lock.points, lock.profile[:, 3]))
        if (lock.fibers is not None or source.shape != base.shape or
                not np.allclose(base, source, atol=1e-6, rtol=0)):
            raise ValueError(f"{key} のベースが変更されている。新しいガイドラインから再スタイリングすること")
        if target.shape != base.shape or not np.isfinite(target).all():
            raise ValueError(f"{key} のスタイリングには各ステーションの XYZ と断面ロール角が必要")
        rest = length(np.diff(lock.points,axis=0))
        if np.max(abs(length(np.diff(target[:, :3],axis=0))-rest)) > 1e-5:
            raise ValueError(f"{key} のスタイリングにより元のセグメント長が変化した")
        lock.points = target[:, :3].copy()
        lock.profile = lock.profile.copy()
        lock.profile[:, 3] = target[:, 3]
        if "fit_layer" in row:
            rest = np.asarray(row["rest_section"], float)
            d = np.asarray(row["fit_layer"], float)
            ref = np.vstack((lock.axis, lock.profile[:, :3]))
            if rest.shape != ref.shape or not np.allclose(rest, ref, atol=1e-6, rtol=0):
                raise ValueError(f"{key} の断面が変更されている。髪束を再調整すること")
            if (d.shape != (len(base),5) or not np.isfinite(d).all() or
                    (lock.profile[:, :3]+d[:, 2:] < .01*lock.profile[:, :3]).any() or
                    (lock.profile[-1, :3].max() < 1e-8 and np.any(d[-1,2:]))):
                raise ValueError(f"{key} のフィットレイヤーが無効")
            lock.fit_layer = d
        if "contour" in row:
            item = row["contour"]
            keys(item,{"sides","stations","mm"},"contour")
            ids = np.asarray(item["stations"])
            data = np.asarray(item["mm"],float)
            count = item["sides"]
            if (lock.fit_layer is None or type(count)!=int or count<3 or
                    (sides is not None and count!=sides) or ids.ndim!=1 or
                    ids.dtype.kind not in "iu" or not len(ids) or len(np.unique(ids))!=len(ids) or
                    ids.min()<0 or ids.max()>=len(base) or data.shape!=(len(ids),count) or
                    not np.isfinite(data).all()):
                raise ValueError(f"{key} の断面輪郭がベースと一致しない")
            depth = lock.profile[ids,2]+lock.fit_layer[ids,4]
            j = np.arange(1,(count+1)//2)
            space = depth[:,None]*np.sin(2*np.pi*j/count)+data[:,j]-data[:,-j]
            if np.any(space<=0.) or np.any(data[depth<1.e-8]):
                raise ValueError(f"{key} の断面の上下面が交差しているか先端が開いている")
            lock.contour = np.zeros((len(base),count))
            lock.contour[ids] = data
        if "normals" in row:
            item = row["normals"]
            keys(item,{"sides","vertices","values"},"normals")
            idx = np.asarray(item["vertices"])
            data = np.asarray(item["values"],float)
            count = item["sides"] if sides is None else sides
            if type(count)!=int or count<3 or item["sides"]!=count:
                raise ValueError(f"{key} の断面サンプル数が変更されている。再スムージングすること")
            n = (len(lock.points)-int(lock.profile[-1,:3].max()<1.e-8))*count
            if (idx.ndim!=1 or idx.dtype.kind not in "iu" or
                    not idx.size or idx.min()<0 or idx.max()>=n or len(np.unique(idx))!=len(idx) or
                    data.shape!=(len(idx),3) or not np.allclose(length(data),1.,atol=1.e-5)):
                raise ValueError(f"{key} の頂点法線がソリッドメッシュと一致しない")
            lock.normals = np.zeros((n,3))
            lock.normals[idx] = data


class Design:
    def __init__(self, spec, paths=None):
        keys(spec,{"format","head","recipe","locks","rules","solves","context","binding","limits","styled_guides"},"spec")
        if type(spec.get("format"))!=int or spec.get("format")!=1:
            raise ValueError("ヘアデザインドキュメントは format=1 にすること")
        if not {"head","recipe","locks","rules","solves"}.issubset(spec):
            raise ValueError("必須フィールド head・recipe・locks・rules・solves は削除できない")
        self.spec = spec
        self.cfg = recipe(spec)
        self.head = h = spec["head"]
        validate_head(h)
        binding = spec.get("binding")
        if binding:
            if paths is None or self.cfg["style"]!="custom":
                raise ValueError("既存髪束には元サンプリングと custom モードが必要")
            if set(spec["locks"])-{binding["id"]}:
                raise ValueError("インポートモードではバインド済みの髪束のみ編集可能")
            items = {binding["id"]:spec["locks"].get(binding["id"],{})}
        else:
            items = definitions(spec,self.cfg)
        self.definitions = items
        if not items:
            raise ValueError("ドキュメントに有効化された髪束がない")
        if type(spec["rules"])!=list or type(spec["solves"])!=list:
            raise ValueError("rules と solves は配列にすること")
        grouped = {k:[] for k in items}
        for r in spec["rules"]:
            keys(r,{"kind","lock","other","mm","eye","range","adjust","limit_mm","preserve","view"},"rule")
            k = r["lock"]
            if binding and not binding.get("has_head") and r["kind"] in ("eye","clearance"):
                raise ValueError("頭部モデル未指定のため頭部制約を適用できない")
            if k not in items:
                raise ValueError(f"制約が存在しない髪束を参照している: {k}")
            if r["kind"] in ("gap","cover"):
                if r.get("other") not in items or k==r["other"]:
                    raise ValueError(f"{k} には別の有効な髪束が必要")
            elif "other" in r:
                raise ValueError("other は gap・cover のみ指定可能")
            if r["kind"]=="eye" and r.get("eye") not in h.get("eyes",{}):
                raise ValueError(f"{k} の指定した目が見つからない")
            if r.get("view","front") not in AXIS or r.get("preserve","front") not in AXIS:
                raise ValueError("視点は front / side / top のいずれかにすること")
            if type(r.get("adjust",False))!=bool:
                raise ValueError("adjust は true / false にすること")
            grouped[k].append(r)
        self.cuts,self.straight,self.crossings={},{},[]
        dress=self.cfg.get("dress")
        routing={k:[] for k in items}
        crossing_rules=[]
        if dress:
            from .dressing import weave,pattern,verify,supports
            unknown=set(dress["cuts_mm"])-items.keys()
            if unknown:
                raise ValueError(f"ストレート束の長さが有効化されていない髪束を参照している: {sorted(unknown)}")
            for row in dress["crossings"]:
                over=row["over"]
                targets=supports(row,items)
                if over not in items or not targets or over in targets:
                    raise ValueError(f"交差に必要な髪束が有効化されていないか自身と重複している: {row}")
                resolved=dict(**row,_supports=targets)
                routing[over].append(resolved)
                crossing_rules.append(resolved)
                if grouped[over] or "project" in items[over]:
                    raise ValueError(f"{over} の交差深度が既存制約と競合している")
        for op in spec["solves"]:
            if op["lock"] not in items:
                raise ValueError(f"{op['lock']} は有効化されていない髪束のためソルブできない")
        self.locks, self.solves, self.issues = {}, [], []
        order={k:grouped[k]+[dict(other=target,adjust=True) for r in routing[k]
                             for target in r["_supports"]] for k in items}
        checks = {}
        for k in order_items(items,order):
            obj = (imported(binding,paths,items[k]) if binding else
                   construct(k,items[k],self.locks,h,self.cfg,self.cuts))
            self.locks[k] = obj
            enforce(obj,grouped[k],self.locks,h)
            jobs = [op for op in spec["solves"] if op["lock"]==k]
            reports = [smooth(obj,op) for op in jobs]
            if dress:
                self.straight[k],obj=pattern(self.cuts[k],obj,items[k],self.straight,h,self.cfg)
                weave(self.cuts[k],obj,routing[k],self.locks,self.cfg["sides"])
                self.locks[k]=obj
            self.solves.extend(reports)
            checks[k] = (jobs, reports)
        styled_guides(self.locks, spec.get("styled_guides", {}),self.cfg["sides"])
        for k, obj in self.locks.items():
            jobs, reports = checks[k]
            for op,result in zip(jobs,reports):
                if "max_peak_deg" in op:
                    v = finite(op["max_peak_deg"],"max_peak_deg",0,180)
                    actual = angle_peaks(obj.paths(),*result["knots"])["3d"]["worst"]
                    if actual>v:
                        self.issues.append(dict(lock=k,kind="max_peak_deg",target=v,
                                                actual=actual,knots=result["knots"]))
            for dim,target in (obj.anchors or {}).items():
                drift = float(abs(obj.points[:,dim]-target).max())
                if drift>.001:
                    self.issues.append(dict(lock=k,kind="project",axis="XYZ"[dim],target=0,actual=drift))
        self.rules = [evaluate_rule(r,self.locks,h)[0] for r in spec["rules"]]
        self.layer_checks=[]
        if dress and dress["flow"]:
            from .bundles import check_order
            self.layer_checks=check_order(self)
            self.issues.extend(dict(kind="layer_order",**r) for r in self.layer_checks if not r["satisfied"])
        if dress:
            self.crossings=verify(self.locks,crossing_rules,self.cfg["sides"])
            self.issues.extend(r for r in self.crossings if not r["satisfied"])
        self.issues += [r for r in self.rules if not r["satisfied"]]
        limits = spec.get("limits",{})
        keys(limits,{"max_peak_deg","min_scalp_mm","max_tip_radius_mm","eyes_clear","min_profile_mm"},"limits")
        for field,v in limits.items():
            if field == "eyes_clear":
                if type(v)!=bool or not h.get("eyes"):
                    raise ValueError("eyes_clear には真偽値と目マーカーが必要")
            else:
                finite(v, field)
                if field=="min_profile_mm" and not h.get("eyes"):
                    raise ValueError("min_profile_mm には目マーカーが必要")
        self.metrics = {}
        for k,obj in self.locks.items():
            data = measure(obj,h if not binding or binding.get("has_head") else None)
            self.metrics[k] = data
            for kind,test in limits.items():
                if kind=="min_scalp_mm" and "min_scalp_mm" not in data:
                    raise ValueError("頭皮クリアランス検査には実際の頭部パラメータが必要")
                actual = {"max_peak_deg":data["peak_deg"]["3d"]["worst"],
                          "min_scalp_mm":data.get("min_scalp_mm"),
                          "min_profile_mm":min(data.get("profile_gaps_mm",{}).values(),default=float("inf")),
                          "eyes_clear":not data.get("eye_samples"),
                          "max_tip_radius_mm":data["tip_radius_mm"]}[kind]
                if (actual < test if kind in ("min_scalp_mm","min_profile_mm","eyes_clear") else actual>test):
                    self.issues.append(dict(lock=k,kind=kind,target=test,actual=actual))

    def summary(self):
        vals = self.metrics
        worst = max(vals,key=lambda k:vals[k]["peak_deg"]["3d"]["worst"])
        gaps = [(m["min_scalp_mm"],k) for k,m in vals.items() if "min_scalp_mm" in m]
        profile=[(v,k,eye) for k,m in vals.items() for eye,v in m.get("profile_gaps_mm",{}).items()]
        result=dict(count=len(vals),groups=dict(Counter(o.group for o in self.locks.values())),
                    peak={"lock":worst,**vals[worst]["peak_deg"]["3d"]},
                    min_scalp_mm=min(gaps)[0] if gaps else None,
                    scalp_lock=min(gaps)[1] if gaps else None,
                    eye_hits=[k for k,v in vals.items() if v.get("eye_samples")],
                    min_profile_mm=min(profile)[0] if profile else None,
                    profile_lock=min(profile)[1] if profile else None,
                    passed=not self.issues, issues=self.issues, rules=self.rules, solves=self.solves)
        if self.cuts:
            result["crossings"]=self.crossings
            if self.cfg["dress"]["flow"]:
                result["layer_checks"]=self.layer_checks
                result["bundle_count"]=len(self.cfg["dress"]["flow"]["bands"])
            result["cut_count"]=len(self.cuts)
            result["max_length_error_mm"]=round(float(max(
                abs(length(np.diff(variant[k].points,axis=0)).sum()+o.points[-1,2])
                for variant in (self.straight,self.locks) for k,o in self.cuts.items())),7)
        return result

    def stage_summary(self,stage,only=None):
        """Keep final acceptance checks distinct from the visible intermediate state."""
        if stage=="styled":
            return self.summary()
        parts=self.cuts if stage=="cut" else self.straight
        names=only or list(parts)
        info=dict(stage=stage,count=len(names),cut_count=len(self.cuts),
                  cut_lengths_mm={k:round(float(-self.cuts[k].points[-1,2]),4) for k in names})
        if stage=="straight":
            stats={k:measure(parts[k],self.head) for k in names}
            info["min_scalp_mm"]=min(m["min_scalp_mm"] for m in stats.values())
            info["eye_hits"]=[k for k,m in stats.items() if m.get("eye_samples")]
        return info

    def check(self, key=None):
        if key and key not in self.locks:
            raise ValueError(f"髪束が存在しない: {key}")
        result=self.summary()
        if self.cuts and self.cfg["dress"]["flow"]:
            from .bundles import direction_checks
            result["direction_checks"]=direction_checks(self)
            if "atlas" in self.cfg["dress"]["flow"]:
                from .atlas_flow import pair_checks
                result["pair_checks"]=pair_checks(self)
        return {**result,"metrics":{key:self.metrics[key]} if key else self.metrics}

    def changes_from(self, old):
        return [k for k in dict.fromkeys((*old.locks,*self.locks))
                if k not in old.locks or k not in self.locks or
                self.locks[k].group!=old.locks[k].group or
                not np.array_equal(old.locks[k].paths(),self.locks[k].paths()) or
                not np.array_equal(old.locks[k].profile,self.locks[k].profile) or
                not np.array_equal(old.locks[k].axis,self.locks[k].axis) or
                not np.array_equal(old.locks[k].fit_layer,self.locks[k].fit_layer) or
                not np.array_equal(old.locks[k].contour,self.locks[k].contour) or
                not np.array_equal(old.locks[k].normals,self.locks[k].normals) or
                (k in old.cuts)!=(k in self.cuts) or
                (k in self.cuts and (
                    not np.array_equal(old.cuts[k].points,self.cuts[k].points) or
                    not np.array_equal(old.straight[k].paths(),self.straight[k].paths()) or
                    not np.array_equal(old.straight[k].profile,self.straight[k].profile) or
                    not np.array_equal(old.straight[k].axis,self.straight[k].axis)))]

    def unpack(self, key, stage="styled"):
        if key not in self.locks:
            raise ValueError(f"髪束が存在しない: {key}")
        o = {"cut":self.cuts,"straight":self.straight,"styled":self.locks}[stage][key]
        sections = {}
        if o.fit_layer is not None:
            center, size = o.sections(*o.frames())
            sections["surface"] = dict(columns=["x","y","z","left","right","thickness"],
                                       rows=np.column_stack((center,size)).round(7).tolist())
        if o.contour is not None:
            sections["contour_mm"] = o.contour.round(7).tolist()
        return dict(id=key,group=o.group,axis=o.axis.tolist(),parent=o.parent,**sections,
                    columns=["s","x","z","depth_y","left","right","thickness","roll_deg"],
                    rows=np.column_stack((arc(o.points),o.points[:,[0,2,1]],o.profile)).round(7).tolist())

    def require_valid(self):
        if self.issues:
            raise ValueError(f"必須制約を満たしていないため未適用: {self.issues[:3]}")
