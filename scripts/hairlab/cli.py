"""Versioned hair documents. Reference tracing additionally uses Pillow and SciPy."""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import subprocess
from project_paths import WORK, ROOT, leaf

ACTIONS = ("schema","analyze-head","trace-reference","atlas","create","bind","inspect","sheet","probe","edit","solve","fit-head","check",
           "apply","history","restore","build","preview","audit")
VIEWS = ("front","three","side","back","rear-three","left","top","three-left","rear-three-left")
MODES = ("solid","cards","fibers","hybrid")


def arguments(s):
    s.add_argument("action",choices=ACTIONS)
    s.add_argument("--design",default="main",type=leaf,help="ヘアデザインドキュメント名")
    s.add_argument("--recipe",help="レシピまたは完全なヘアデザイン JSON ファイル")
    s.add_argument("--change",help="JSON Merge Patch ファイルまたはインライン JSON")
    s.add_argument("--revision",type=int,help="読み取り対象のバージョン。書き込み時は古い版の上書き防止に使用")
    s.add_argument("--to",type=int,help="新版として復元する履歴バージョン")
    s.add_argument("--plan",type=leaf,help="名前付き提案の作成または読み込み")
    s.add_argument("--lock",help="髪束 ID")
    s.add_argument("--blend",help="頭部モデルまたは既存髪束の .blend パス。edit 時はパネル編集済みの HairLab ドキュメントを読み込む")
    s.add_argument("--head",help="独立した頭部メッシュ名")
    s.add_argument("--eye",action="append",default=[],help="目オブジェクト（複数指定可）")
    s.add_argument("--context",action="append",help="新ヘアデザインへリンクする頭部・アクセサリコレクション（複数指定可）")
    s.add_argument("--object",help="バインド対象の CURVES・CURVE・MESH オブジェクト名")
    s.add_argument("--guide",help="メッシュバインド用ガイドラインオブジェクト、または原画解析の JSON パラメータ")
    s.add_argument("--image",help="ヘア参考画像または atlas 線画ディレクトリ")
    s.add_argument("--flow",help="trace-reference または atlas が出力した流れドキュメント。atlas 使用時は --change で対応関係を指定")
    s.add_argument("--flank",help="--flow と併用して斜め後ろ側のサイド流れドキュメントを読み込む")
    s.add_argument("--group",help="メッシュバインドのウェイト頂点グループ")
    s.add_argument("--radius",type=float,help="メッシュバインドの空間影響半径（mm）")
    s.add_argument("--npz",help="髪束名をキー、mm 座標を値とする npz をインポート")
    s.add_argument("--rows",help="ストランド行を選択（0 始まり半開区間、例: 206:265,414:456）")
    s.add_argument("--knots",type=int,nargs=2,help="先頭・末尾のサンプル点番号（両端含む）")
    s.add_argument("--range",type=float,nargs=2,help="区間の開始・終了弧長比")
    s.add_argument("--preserve",choices=("front","side","top"),help="平行投影を固定")
    s.add_argument("--limit-mm",type=float,help="1回のソルブあたりの最大移動量")
    s.add_argument("--allow-shorten",action="store_true",help="区間の平均長制約を解除")
    s.add_argument("--strength",type=float)
    s.add_argument("--max-peak-deg",type=float,help="3D 最大局所折れ角のハード上限")
    s.add_argument("--out",type=leaf,help="新規出力ファイル名")
    s.add_argument("--mode",choices=MODES,help="ソリッド・髪板・ストランド・ハイブリッド")
    s.add_argument("--stage",choices=("cut","straight","styled","primary"),help="ストレート裁断・頭部沿い垂下・仕上げ造形・メイン束確認")
    s.add_argument("--views",nargs="+",choices=VIEWS)
    s.add_argument("--turntable",type=int,help="均等周回の静止フレーム数")
    s.add_argument("--size",type=int)
    s.add_argument("--pixel",type=int,nargs=2,help="プレビューのピクセル座標（左上原点）")
    s.add_argument("--at",type=float,help="根元から毛先までの弧長比（--lock と併用して投影位置を取得）")
    s.add_argument("--samples",type=int)
    s.add_argument("--only",nargs="+",help="選択した髪束のみ出力")
    s.add_argument("--full",action="store_true",help="inspect はドキュメント返却、check は束ごとの計測を返却")


def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"))


def read(path):
    return Path(path).read_bytes().decode("utf-8-sig")


def payload(src):
    obj = json.loads(src if src.lstrip().startswith("{") else read(src))
    if not isinstance(obj,dict):
        raise ValueError("JSON オブジェクトが必要")
    return obj


def store(path, value):
    # Publish complete immutable records; never replace a previous revision.
    from uuid import uuid4
    data = encode(value).encode("utf-8")
    path.parent.mkdir(parents=True,exist_ok=True)
    if os.name == "nt":
        if path.exists():
            raise FileExistsError(path)
        pending = path.with_suffix(f".{uuid4().hex}.pending")
        with pending.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        pending.rename(path)  # Windows MoveFile, fails atomically if destination exists
    else:
        with path.open("xb") as f:
            f.write(data)


def bridge(runner, folder, job, source=None):
    cfg = runner.settings()
    runner.need(cfg,"blender")
    tmp = WORK/".temp"
    tmp.mkdir(exist_ok=True,parents=True)
    cmd = [cfg["blender"],"-b","--factory-startup","--disable-autoexec","--python-exit-code","1"]
    if source:
        path = Path(source).resolve(strict=True)
        if path.suffix.lower()!=".blend":
            raise ValueError("Blender ファイルが必要")
        cmd.append(str(path))
    cmd += ["--python",str(ROOT/"scripts"/"hairlab"/"bridge.py")]
    env = dict(os.environ,TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp),
               PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1")
    proc = subprocess.run(cmd,input=encode(job).encode(),stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,cwd=folder if folder.is_dir() else ROOT,env=env)
    output = proc.stdout.decode("utf-8",errors="replace")
    rows = [x[9:] for x in output.splitlines() if x.startswith("HAIRLAB: ")]
    if proc.returncode or len(rows)!=1:
        raise RuntimeError(output[-1800:])
    result = json.loads(rows[0])
    if "failure" in result:
        code = result["failure"]
        raise {"ValueError":ValueError,"FileExistsError":FileExistsError,
               "FileNotFoundError":FileNotFoundError}.get(code,RuntimeError)(result["message"])
    return result


def selected(rows,n):
    if not rows:
        return list(range(n))
    out = []
    for token in rows.split(","):
        a,b = map(int,token.split(":"))
        if not 0<=a<b<=n:
            raise ValueError(f"選択行が範囲外: {a}:{b}（全 {n} 本）")
        out.extend(range(a,b))
    if len(set(out))!=len(out):
        raise ValueError("ストランド選択範囲が重複している")
    return out


def options(a):
    # Reject accidental no-ops on the shared parser.
    valid = set("command project action design".split())
    valid.update({
        "schema":"","analyze-head":"blend head eye context",
        "trace-reference":"image guide out",
        "atlas":"image guide out",
        "create":"recipe blend head eye context",
        "bind":"lock npz blend object rows guide group radius head eye",
        "inspect":"revision plan lock full stage","sheet":"revision plan lock out",
        "edit":"revision change plan blend flow flank","solve":"revision plan lock knots range preserve limit_mm allow_shorten strength max_peak_deg",
        "fit-head":"revision plan mode limit_mm",
        "check":"revision plan full lock","apply":"plan revision","history":"",
        "probe":"revision plan only mode views size pixel lock at",
        "restore":"revision to","audit":"revision plan only mode",
        "preview":"revision plan out mode views turntable size samples only stage",
        "build":"revision plan out mode only"
    }[a.action].split())
    unused = [k for k,v in vars(a).items() if k not in valid and v is not None and v is not False and v!=[]]
    if unused:
        raise ValueError(f"{a.action} ではパラメータ {unused} を指定できない")


def dispatch(folder,a,runner):
    options(a)
    try:
        import numpy as np
        from .engine import Design, document, merge
        from .recipes import DEFAULTS, STYLES, BANGS, OPTIONS
    except ModuleNotFoundError as exc:
        from commands import DependencyError
        raise DependencyError(f"ヘアツールには NumPy がインストールされた Python が必要。{exc}") from exc
    action = a.action
    home = folder/"hair"/a.design
    def reply(r,result):
        return dict(action=action,revision=r,design=a.design,result=result)
    def revision(i):
        return home/f"r{i:06d}.json"
    def load(i):
        if type(i)!=int or i<1 or i>999999:
            raise ValueError("有効なリビジョン番号を指定すること")
        return json.loads(read(revision(i)))
    def save(i,spec,method,**extra):
        path = revision(i)
        store(path,dict(revision=i,method=method,spec=spec,**extra))
        return str(path)
    plan = home/"plans"/(a.plan+".json") if a.plan else None
    revisions = sorted(home.glob("r[0-9][0-9][0-9][0-9][0-9][0-9].json"))
    latest = int(revisions[-1].stem[1:]) if revisions else 0
    path_data = home/"source.npz"
    if action=="atlas":
        if not a.image or not a.guide or not a.out or not a.out.endswith(".json"):
            raise ValueError("--image（線画ディレクトリ）、--guide（アノテーションファイル）、--out（新規.json）が必要")
        from .atlas import compile_atlas, render
        dst=home/a.out
        page=dst.with_suffix(".html")
        if page.exists():
            raise FileExistsError(page)
        data=compile_atlas(Path(a.image).resolve(),payload(a.guide),page.parent)
        html=render(data)
        store(dst,data)
        with page.open("x",encoding="utf8") as f:
            f.write(html)
        return reply(0,dict(file=str(dst),page=str(page),views=[
            dict(view=v["name"],paths=len(v["locks"]),contacts=len(v["contacts"]),
                 unresolved=sum(c["over"] is None for c in v["contacts"])) for v in data["views"]]))
    if action=="trace-reference":
        if not a.image or not a.guide or not a.out or not a.out.endswith(".json"):
            raise ValueError("--image（参考画像）、--guide（解析パラメータ）、--out（新規.json）が必要")
        try:
            from .tracing import analyze
        except ModuleNotFoundError as exc:
            from commands import DependencyError
            raise DependencyError(f"原画の読み取りには Pillow と SciPy が必要。{exc}") from exc
        from .trace_view import render as trace_view
        dst=home/a.out
        page=dst.with_suffix(".html")
        if page.exists():
            raise FileExistsError(page)
        if "part_px" not in (guide:=payload(a.guide)):
            raise ValueError("--guide に分け目座標 part_px を指定すること")
        source=Path(a.image).resolve()
        data=analyze(source,guide)
        html=trace_view(source,page,data)
        data.pop("_outline",None)
        store(dst,data)
        with page.open("x",encoding="utf8") as f:
            f.write(html)
        return reply(0,dict(file=str(dst),page=str(page),tracks=list(data["tracks"]),
                            crossings=data["crossings"],bundles=list(data["bundles"])))
    if action=="schema":
        from .layered import PARAMS, FINISH
        from .dressing import DEFAULTS as DRESS
        return reply(0,dict(format=1,actions=ACTIONS,modes=MODES,views=VIEWS,recipe=DEFAULTS,
                            styles=STYLES,bangs=BANGS,lock_fields=sorted(OPTIONS),
                            layered=PARAMS,finish=FINISH,dress=DRESS,stages=["cut","straight","styled","primary"],
                            mount_fields=["x_mm","z_mm","gap_mm","tilt_deg"],
                            rules=["eye","gap","cover","clearance"],units="mm",axis="Z up, -Y front",
                            guide=str(ROOT/"references"/"hairlab.md")))
    if action in ("analyze-head","create","bind"):
        if action!="analyze-head" and latest:
            raise FileExistsError(f"{a.design} には既にリビジョン {latest} が存在する")
        if (a.head or a.eye or a.context or action=="analyze-head") and not (a.blend and a.head):
            raise ValueError("計測には --blend と --head が必要")
        if a.blend and action=="create" and not a.head:
            raise ValueError("--head で頭部メッシュを指定すること")
        source = str(Path(a.blend).resolve(strict=True)) if a.blend else None
        if action=="bind":
            if not a.lock or bool(source)==bool(a.npz):
                raise ValueError("bind には --lock と、--blend または --npz のどちらか一方が必要")
            if source and not a.object:
                raise ValueError("--blend バインドには --object が必要")
            if a.npz and any([a.object,a.guide,a.group,a.radius]):
                raise ValueError("npz では --rows によるストランド選択のみ対応")
        info = {}
        if source:
            info = bridge(runner,folder,dict(action=action,head=a.head,eyes=a.eye,
                          collection=a.context,object=a.object,guide=a.guide,group=a.group,
                          radius=a.radius,rows=a.rows),source)
            if action=="analyze-head":
                return reply(0,info)
        raw = payload(a.recipe) if a.recipe else {}
        if raw and set(raw)<=set(DEFAULTS):
            raw = {"recipe":raw}
        if "context" in raw or "binding" in raw:
            raise ValueError("データソースは --blend または bind で設定すること")
        spec = document(raw)
        if "head" in info:
            spec["head"] = merge(info["head"],raw.get("head",{}))
            spec["context"] = dict(source=source,object=a.head,collection=a.context,eyes=a.eye)
        data = None
        if action=="bind":
            spec["recipe"] = {"style":"custom"}
            if source:
                data = np.load(io.BytesIO(base64.b64decode(info["paths"])),allow_pickle=False)
                binding = dict(info["binding"],source=source)
            else:
                with np.load(a.npz,allow_pickle=False) as file:
                    paths = file[a.lock]
                    ids = selected(a.rows,len(paths))
                    data = paths[ids].astype(float)
                binding = dict(kind="NPZ",source=str(Path(a.npz).resolve()),indices=ids)
            spec["binding"] = dict(binding,id=a.lock,has_head=bool(a.head))
        design = Design(spec,data)
        design.require_valid()
        home.mkdir(exist_ok=True,parents=True)
        if data is not None:
            with path_data.open("xb") as fp:
                np.savez_compressed(fp,paths=data)
        path = save(1,spec,action)
        return reply(1,dict(file=path,**design.summary()))
    if not latest:
        raise FileNotFoundError(f"ヘアデザインが存在しない: {home}")
    if action=="history":
        def entry(f):
            item = json.loads(read(f))
            item.pop("spec")
            return item
        return reply(latest,dict(versions=[entry(f) for f in revisions]))
    writing = action in ("apply","restore","solve","edit","fit-head")
    if writing and a.revision!=latest:
        raise FileExistsError(f"現在のリビジョンは {latest}。--revision を確認すること")
    rev = a.revision if a.revision is not None else latest
    original = load(rev)["spec"]
    spec = original
    if action=="restore":
        spec = load(a.to)["spec"]
    elif action=="fit-head":
        if (not original.get("context") or original.get("binding") or a.mode=="fibers"):
            raise ValueError("fit-head には頭部モデルと紐付いたソリッドまたは髪板デザインが必要")
        from .recipes import finite
        limit = finite(12. if a.limit_mm is None else a.limit_mm,"limit_mm",.01,100)
        fit = bridge(runner,folder,dict(action=action,spec=original,limit=limit,
                                       cache=None,mode=a.mode or "hybrid"))
        if not fit["ok"]:
            return reply(rev,dict(passed=False,fit=fit,issues=fit["remaining"]))
        spec=merge(original,{"locks":fit["updates"]})
    elif action=="edit":
        if a.flank and not a.flow:
            raise ValueError("--flank には --flow の同時指定が必要")
        if bool(a.change or a.flow)==bool(a.blend):
            raise ValueError("edit には --change・--flow または --blend が必要（.blend と前二者は混用不可）")
        if a.blend:
            data = bridge(runner,folder,dict(action="read-document"),a.blend)
            if data["revision"]!=rev or (data.get("design") and data["design"]!=a.design):
                raise FileExistsError("プロジェクトが現在のヘアデザインまたはリビジョンと一致しない")
            spec = data["spec"]
            if any(spec.get(k)!=original.get(k) for k in ("format","context","binding")):
                raise ValueError("ファイルのバインド情報がヘアデザインのソースと一致しない")
        else:
            change = payload(a.change) if a.change else {}
            base=original
            if a.flow:
                from .bundles import compile_flow
                source=payload(a.flow)
                base=merge(original,{"recipe":{"dress":{"flow":None}}})
                if source.get("format")=="hairlab.atlas.1":
                    from .atlas_flow import compile_atlas
                    if a.flank or "atlas" not in change:
                        raise ValueError("5面図には --change 内の atlas 対応関係が必要（--flank は不要）")
                    base["recipe"]["dress"]["flow"]=compile_atlas(source,change.pop("atlas"))
                else:
                    base["recipe"]["dress"]["flow"]=compile_flow(source,payload(a.flank) if a.flank else None)
            if {"format","binding","context"} & set(change):
                raise ValueError("フォーマット・元のバインド情報・ソースは変更不可")
            spec = merge(base,change)
    elif action=="solve":
        if not a.lock:
            raise ValueError("solve には --lock が必要")
        op = {k:v for k,v in vars(a).items() if k in
              ("lock","knots","range","preserve","strength","limit_mm","max_peak_deg") and v is not None}
        op["length"] = not a.allow_shorten
        spec = dict(original,solves=original["solves"]+[op])
    elif plan:
        candidate = json.loads(read(plan))
        if candidate["base"]!=rev or candidate.get("design")!=a.design:
            raise FileExistsError("提案とリビジョンが一致しない")
        spec = candidate["spec"]
        if any(original.get(k)!=spec.get(k) for k in ("binding","context")):
            raise ValueError("提案のデータソースが一致しない")
    elif action=="apply":
        raise ValueError("apply には --plan が必要")
    raw_paths = None
    if spec.get("binding"):
        with np.load(path_data,allow_pickle=False) as data:
            raw_paths = data["paths"]
    try:
        model = Design(spec,raw_paths)
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError(f"ヘアデザインのフィールド・寸法・関連 ID を確認すること: {exc}") from exc
    if a.stage in ("cut","straight") and not model.cuts:
        raise ValueError("ストレート段階には recipe.dress が必要")
    if a.only and any(k not in model.locks for k in a.only):
        raise ValueError("--only に存在しない髪束が含まれている")
    if a.stage=="primary":
        if action!="preview" or a.only or not model.cfg["dress"].get("flow"):
            raise ValueError("primary には流れ読み込み済みの完全なヘアデザインが必要（preview 専用）")
        result=dict(layer_checks=model.layer_checks)
    else:
        result = model.stage_summary(a.stage or "styled",a.only)
    if action in ("edit","solve","fit-head"):
        if action=="fit-head":
            result["fit"]=fit
        old = Design(original,raw_paths)
        result["changed"] = model.changes_from(old)
        result["recipe_changed"] = sorted(k for k in model.cfg if model.cfg[k]!=old.cfg[k])
        if plan:
            store(plan,dict(base=rev,design=a.design,action=action,spec=spec))
            result["plan"] = str(plan)
    elif action in ("apply","restore"):
        model.require_valid()
        result["file"] = save(rev+1,spec,action,**({"plan":a.plan} if plan else {"restored":a.to}))
        rev += 1
    elif action=="inspect":
        result["locks"] = list(model.locks)
        result["recipe"] = model.cfg
        result["file"] = str(plan or revision(rev))
        if a.full:
            result["spec"] = spec
        if a.lock:
            result["lock"] = model.unpack(a.lock,a.stage or "styled")
            if a.stage not in ("cut","straight"):
                result["metrics"] = model.metrics[a.lock]
            result["controls"] = {k:v.tolist() if isinstance(v,np.ndarray) else v
                                  for k,v in model.definitions[a.lock].items() if k!="points"}
    elif action=="check":
        if a.full or a.lock:
            result = model.check(a.lock)
    elif action=="sheet":
        if not a.lock:
            raise ValueError("sheet には --lock が必要")
        result = model.unpack(a.lock)
        if a.out:
            from .sheet import write
            result = write(home/a.out,model,a.lock)
    else:
        mode = a.mode or "hybrid"
        binding = spec.get("binding",{})
        src = binding.get("source") if binding.get("kind") in ("MESH","CURVE","CURVES") else None
        if src and (a.mode or a.only):
            raise ValueError("バインド時は元モデルとマテリアルを保持するため、出力モードや部分出力は指定不可")
        if action=="probe":
            if binding or mode=="fibers":
                raise ValueError("probe はレシピ生成のソリッド・ハイブリッド・髪板に対応")
            if not 64<=(a.size if a.size is not None else 700)<=4096:
                raise ValueError("size は 64〜4096 の範囲で指定すること")
            if a.pixel:
                if a.lock or a.at is not None or not all(0<=x<(a.size or 700) for x in a.pixel):
                    raise ValueError("有効な --pixel 座標を指定すること（--lock・--at と混用不可）")
            else:
                if a.lock not in (a.only or model.locks) or a.at is None or not 0<=a.at<=1:
                    raise ValueError("--pixel X Y、または --lock ID --at 0.8 を指定すること")
        if action=="build":
            model.require_valid()
            if not a.out or Path(a.out).suffix.lower()!=".blend":
                raise ValueError("build には --out 新規ファイル名.blend が必要")
        if action=="preview":
            if not a.out or Path(a.out).suffix.lower()!=".png":
                raise ValueError("preview には --out 新規ファイル名.png が必要")
            if a.turntable is not None and (a.views or not 2<=a.turntable<=72):
                raise ValueError("2〜72 の周回アングル数、または --views を指定すること")
            if not 64<=(a.size if a.size is not None else 700)<=4096 or not 1<=(a.samples if a.samples is not None else 8)<=1024:
                raise ValueError("size は 64〜4096、samples は 1〜1024 の範囲で指定すること")
        out = home/a.out if a.out else None
        if out and out.exists():
            raise FileExistsError(out)
        views = [i*360/a.turntable for i in range(a.turntable)] if a.turntable else (a.views or ["front","three","side","back"])
        if a.stage=="cut" and not a.views and not a.turntable:
            views=["front"]
        output = bridge(runner,folder,dict(action=action,spec=spec,revision=rev,design=a.design,mode=mode,
                        stage=a.stage or "styled",
                        cache=str(path_data) if binding else None,only=a.only,views=views,
                        pixel=a.pixel,lock=a.lock,at=a.at,
                        out=str(out) if out else None,size=a.size or 700,samples=a.samples or 8),src)
        result.update(output)
    return reply(rev,result)
