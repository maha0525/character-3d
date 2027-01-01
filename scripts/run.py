"""Run with system Python. Blender tasks are executed by the embedded interpreter."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import base_cli
import production_cli

from project_paths import LIBRARY, ROOT, WORK, leaf, project_dir


def absolute(src):
    path = Path(src).expanduser()
    if not path.is_absolute():
        raise ValueError(f"絶対パスを指定すること：{src}")
    return path.resolve()


def settings():
    path = ROOT / "local.json"
    cfg = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    for name in ("blender", "ffmpeg", "ffprobe", "node"):
        if not cfg.get(name):
            cfg[name] = shutil.which(name)
    return cfg


def need(cfg, *names):
    from commands import DependencyError
    for name in names:
        if not cfg.get(name) or not absolute(cfg[name]).is_file():
            raise DependencyError(f"{name} が見つからない。local.json または PATH を確認し、references/tools.md を参照すること")


def budget():
    counts = {}
    excluded = {LIBRARY, WORK}
    # Honor literal root paths kept local when running from a checkout.
    ignore = ROOT / ".gitignore"
    if ignore.is_file():
        for rule in ignore.read_text(encoding="utf-8").splitlines():
            if rule.startswith("/") and not any(c in rule for c in "*?["):
                excluded.add(ROOT / rule.strip("/"))
    for base, folders, files in os.walk(ROOT):
        folders[:] = [d for d in folders if d not in {".git", "__pycache__"}
                      and Path(base, d) not in excluded]
        for f in files:
            if f.lower().endswith(".md"):
                path = Path(base, f)
                if path not in excluded:
                    counts[str(path.relative_to(ROOT))] = (path.stat().st_size + 3) // 4
    if any(v > 9000 for v in counts.values()):
        raise ValueError(f"単一 Markdown が 9000 tokens を超過：{counts}")
    return counts


def execute(cmd, folder):
    tmp = WORK / ".temp"
    if not tmp.is_dir():
        tmp = folder
    env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
               PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    proc = subprocess.run(cmd, cwd=folder, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise RuntimeError(f"{Path(cmd[0]).name} ({proc.returncode})\n{proc.stdout[-3200:]}")
    return proc.stdout


def ffmpeg(cfg, folder, args):
    execute([absolute(cfg["ffmpeg"]), "-nostdin", "-v", "error", "-n", *args], folder)


def preview_baseline(args):
    """Reuse a chosen preview, never the most recent files in the project."""
    path = absolute(args.baseline)
    record = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(record, dict) or not isinstance(record.get("blend"), str):
        raise ValueError("--baseline には preview の出力 JSON 全体が必要")
    if any(s.split(":")[0] == "scene" or ":" not in s for s in args.shots):
        raise ValueError("--baseline では平行投影カメラとフレーム番号を個別に指定すること（例: front:1 back:1）")
    for key in ("shots", "style", "size", "only", "hide"):
        if record.get(key) != getattr(args, key):
            raise ValueError(f"基準プレビューの {key} が欠落または不一致。画角および表示・非表示パラメータを確認すること")
    if args.style == "topology":
        diag = record.get("diagnostic") or {}
        if diag.get("mesh_slot") != args.mesh_slot or diag.get("deformed") != args.deformed:
            raise ValueError("トポロジ比較では同一のマテリアルスロット範囲と変形設定を使用すること")
    box = record.get("box")
    if (not isinstance(box, list) or len(box) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in box) or box[3] <= 0):
        raise ValueError("基準プレビューに有効な平行投影画角がない")
    if args.box and args.box != box:
        raise ValueError("--box が基準画角と異なる（--box 省略で基準を流用可能）")
    files = record.get("previews")
    if (not isinstance(files, list) or len(files) != len(args.shots)
            or not all(isinstance(f, str) for f in files)):
        raise ValueError("基準プレビューの個別画像とカメラアングルが一致しない")
    images = [absolute(f).resolve(strict=True) for f in files]
    if len(set(images)) != len(images) or not all(p.is_file() and p.suffix.lower() == ".png" for p in images):
        raise ValueError("各基準カメラアングルに独立した PNG 画像が必要")
    args.box = box
    return {"record": str(path), "blend": record["blend"], "previews": list(map(str, images))}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def blender(cfg, folder, options):
    if options["command"] in {"build", "preview", "patch", "animate", *base_cli.OPS}:
        (WORK / ".temp").mkdir(parents=True, exist_ok=True)
    cmd = [absolute(cfg["blender"]), "-b", "--factory-startup", "--disable-autoexec",
           "--python-exit-code", "1"]
    source = options.get("blend")
    if options["command"] != "build" and not (options["command"] in ("base-import","base-inspect") and not source):
        source = Path(source or folder / (options["version"] + ".blend"))
        if not source.is_file():
            raise FileNotFoundError(source)
        options["source_hash"] = digest(source)
        if options.get("expect") and options["expect"].lower() != options["source_hash"]:
            raise FileExistsError("元プロジェクトが変更されている。再確認すること")
        cmd.append(source)
    cmd += ["--python", ROOT / "scripts" / "studio.py", "--", json.dumps(options)]
    output = execute(cmd, folder)
    records = [line[15:] for line in output.splitlines() if line.startswith("CHARACTER_JSON ")]
    if len(records) == 1:
        result = json.loads(records[0])
        if "failure" in result:
            from commands import DependencyError
            failure = result["failure"]
            kind = {"ValueError": ValueError, "FileNotFoundError": FileNotFoundError,
                    "DependencyError": DependencyError,
                    "FileExistsError": FileExistsError}.get(failure["type"], RuntimeError)
            raise kind(failure["message"])
        return result
    raise RuntimeError("Blender の結果を受信できなかった\n" + output[-2200:])


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise ValueError(message)


def configuration():
    from commands import COMMANDS
    p = Parser(description=__doc__)
    actions = p.add_subparsers(dest="command", required=True)
    for key, (summary, _, _) in COMMANDS.items():
        s = actions.add_parser(key, help=summary, description=summary)
        if key == "guide-index":
            s.add_argument("--source", required=True, help="PDF または book.json の絶対パス")
            s.add_argument("--out", required=True, help="プロジェクト内の *.index.json の絶対パス")
            s.add_argument("--labels", help="確認済みの旧版 PDF 図版位置ラベル JSON の絶対パス")
            s.add_argument("--replace", action="store_true", help="既存索引を更新")
            continue
        if key == "guide-find":
            s.add_argument("--index", required=True, help="*.index.json の絶対パス")
            s.add_argument("words", nargs="*", help="複数キーワードの AND 検索")
            s.add_argument("--id", help="完全なページ ID または図番号")
            s.add_argument("--page", type=int, help="表紙から数えた物理ページ番号")
            s.add_argument("--limit", type=int, default=6, help="最大返却ページ数")
            continue
        if key not in ("tools", "budget", "capabilities"):
            s.add_argument("project", type=leaf, help="プロジェクト名（bases はローカル素体ライブラリ assets/bases を指す）")
        if key == "presenter":
            from presenter import arguments
            arguments(s)
            continue
        if key == "hair":
            from hairlab.cli import arguments
            arguments(s)
            continue
        if key in base_cli.OPS:
            base_cli.arguments(key, s, leaf)
            continue
        if key in ("build", "animate"):
            s.add_argument("--version", type=leaf, default="model")
        if key in ("build", "patch"):
            s.add_argument("--hairmesh", action="store_true",
                           help="今回のプロジェクトスクリプトのみインストール済み HairMesh 髪束モデリングプラグインを有効化")
        if key == "build":
            s.add_argument("--ref", action="append", default=[])
            s.add_argument("--script", type=leaf, default="model.py", help="プロジェクトディレクトリ内のビルドスクリプト")
            s.add_argument("--rigify", action="store_true", help="プロジェクトで Rigify が必要な場合に有効化")
        if key in {"preview", "probe", "inspect", "check-uv", "compare", "patch",
                   "check-mesh", "check-motion", "export", "render-passes"}:
            source = s.add_mutually_exclusive_group()
            if key == "patch":
                source.required = True
                source.add_argument("--from-version", type=leaf)
                s.add_argument("--version", type=leaf, required=True, help="新バージョン名")
                s.add_argument("--script", type=leaf, required=True, help="プロジェクト内で patch(project) を定義する Python ファイル")
                s.add_argument("--expect", help="想定する元プロジェクトの SHA-256")
            else:
                source.add_argument("--version", type=leaf, default="model")
            source.add_argument("--blend", help="既存 .blend の絶対パス")
        production_cli.arguments(key, s)
        if key in {"patch", "compare"}:
            s.add_argument("--protect", nargs="+", default=[], help="変更せず保持するオブジェクト名またはワイルドカード")
        if key == "compare":
            s.add_argument("--against", required=True, help="候補バージョン名または .blend の絶対パス")
        if key in {"inspect", "check-uv"}:
            s.add_argument("--frame", type=int)
            s.add_argument("--only", nargs="+", default=[])
        if key == "inspect":
            s.add_argument("--clearance-to", metavar="MESH", help="指定サーフェスに対する毛束半径または表面頂点距離を計測")
        if key == "check-uv":
            s.add_argument("--tiles", type=int, nargs="+", default=[1001], help="許可する UDIM 番号")
            s.add_argument("--stretch", type=float, default=4., help="局所の最大・最小伸縮比")
        if key in {"preview", "probe"}:
            if key == "probe":
                s.add_argument("--shot", required=True, help="プレビュー内のカメラアングルとフレーム")
                s.add_argument("--pixel", type=int, nargs=2, required=True, metavar=("X", "Y"))
            else:
                s.add_argument("--style", choices=("render", "clay", "line", "projection", "topology",
                                                   "alpha", "checker", "layers"), default="render")
                s.add_argument("--mesh-slot", type=int, action="append", default=[],
                               help="topology で指定マテリアルスロットの面のみ描画（0 始まり・複数指定可）")
                s.add_argument("--loop-edge", type=int, nargs=2, action="append", default=[], metavar=("A","B"),
                               help="topology で隣接する2つの編集頂点から閉じたエッジループを追跡（複数指定可）")
                s.add_argument("--deformed", action="store_true",
                               help="topology で現在フレームの変形後位置を使用（面・頂点順序の不変が前提）")
            s.add_argument("--size", type=int, default=640)
            s.add_argument("--only", nargs="+", default=[], help="一致するオブジェクトのみ表示（* ワイルドカード対応）")
            s.add_argument("--hide", nargs="+", default=[], help="一致するオブジェクトを非表示（* ワイルドカード対応）")
            s.add_argument("--box", type=float, nargs=4, metavar=("X", "Y", "Z", "SPAN"),
                           help="プレビューが返した平行投影中心と画幅を再利用")
        if key == "preview":
            s.add_argument("--shots", nargs="+", default=["front:1", "quarter:1", "side:1"],
                           help="静止カメラアングルとフレーム番号（例: front:0 top:0 high:0 yaw-65up30:0）")
            s.add_argument("--sheet", type=leaf)
            s.add_argument("--label", type=leaf, help="同一バージョン・同一アングルのプレビューを区別するラベル")
            s.add_argument("--baseline", help="固定比較用 preview 出力 JSON の絶対パス（画角と個別画像を再利用）")
            ref = s.add_mutually_exclusive_group()
            ref.add_argument("--beside", nargs="+", default=[], help="比較シート左側の参考画像・旧版画像の絶対パス")
            ref.add_argument("--above", nargs="+", default=[], help="上段参考画像の絶対パス（平行投影カメラと列ごとに1対1対応）")
        if key == "overlay":
            s.add_argument("--guide", required=True, type=leaf, help="プロジェクト内の原画カーブと固定位置合わせ点 JSON")
            s.add_argument("--image", required=True, help="実モデルの単一アングル PNG 絶対パス")
            s.add_argument("--samples", type=leaf, help="プロジェクト内の現版モデル可視エッジ・基準点ピクセル座標 JSON")
            s.add_argument("--out", required=True, type=leaf, help="プロジェクト内の新規 PNG 名")
        if key == "animate":
            s.add_argument("--start", type=int, required=True)
            s.add_argument("--end", type=int, required=True)
            s.add_argument("--stream", action="store_true", help="FFmpeg へ1フレームずつ送信し、連番 PNG の保存を省略")
        if key == "reference":
            s.add_argument("video")
            where = s.add_mutually_exclusive_group(required=True)
            where.add_argument("--at", type=float, nargs="+")
            where.add_argument("--frames", type=int, nargs="+", help="参考映像のフレーム番号（1 始まり）")
            s.add_argument("--label", type=leaf, default="ref")
        if key == "deliver":
            s.add_argument("file", type=leaf)
            s.add_argument("destination")
    return p, actions


def main():
    p, actions = configuration()
    args = p.parse_args()
    kind = args.command
    if kind == "capabilities":
        from commands import describe
        return describe(actions.choices)
    if kind == "budget":
        return budget()
    if kind in {"guide-index", "guide-find"}:
        sys.path.insert(0, str(ROOT / "assets" / "guide"))
        import guide_index
        if kind == "guide-find":
            return guide_index.find(absolute(args.index), args.words, args.id, args.page, args.limit)
        try:
            return guide_index.write_index(absolute(args.source), absolute(args.out), replace=args.replace,
                                           labels=absolute(args.labels) if args.labels else None)
        except ModuleNotFoundError as exc:
            if exc.name != "pypdf":
                raise
            from commands import DependencyError
            raise DependencyError("旧 PDF の索引作成には pypdf を導入済みの Python が必要。索引検索には不要。") from exc
    if kind == "tools":
        cfg = settings()
        available = {k: bool(v) and Path(v).is_absolute() and
                     (Path(v).is_dir() if k in {"install_root","modules","vrm_addon"} else Path(v).is_file())
                     for k, v in cfg.items()}
        return {"root": str(ROOT), "config": str(ROOT / "local.json"),
                "python": sys.executable, "tools": cfg, "available": available,
                "setup": str(ROOT / "references" / "tools.md")}
    folder = project_dir(args.project)
    if kind == "hair":
        from hairlab.cli import dispatch
        return dispatch(folder, args, sys.modules[__name__])
    if kind == "init":
        folder.mkdir(exist_ok=False, parents=True)
        todo = folder / "TODO.md"
        shutil.copyfile(ROOT / "assets" / "TODO.md", todo)
        return {"project": str(folder), "script": str(folder / "model.py"), "todo": str(todo)}
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    if kind == "presenter":
        from presenter import render
        return render(folder, args, sys.modules[__name__])
    if kind == "base-select":
        return base_cli.select(folder, args, sys.modules[__name__])
    if kind=="base-index":
        need(settings(), "blender")
        return base_cli.index(folder,args,sys.modules[__name__])
    if kind == "deliver":
        src = folder / args.file
        dst = absolute(args.destination) / args.file
        if not src.is_file() or src.resolve().parent != folder:
            raise FileNotFoundError(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as reader, dst.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
        return {"source": str(src), "copy": str(dst)}
    cfg = settings()
    if kind in ("check-runtime", "reduce"):
        need(cfg, "node")
        return production_cli.runtime(args, folder, cfg, execute)
    production_cli.prepare(args, folder, cfg)
    if kind == "overlay":
        from reference_overlay import overlay
        need(cfg, "ffmpeg")
        return overlay(folder, args, absolute(args.image), cfg["ffmpeg"], digest)
    if kind == "reference":
        need(cfg, "ffmpeg")
        video = absolute(args.video).resolve(strict=True)
        refs = folder / "references"
        refs.mkdir(exist_ok=True)
        out = []
        for value in args.frames or args.at:
            if args.frames:
                if value < 1:
                    raise ValueError("参考映像のフレーム番号は 1 から開始")
                dst = refs / f"{args.label}-f{value:06d}.png"
                params = ["-i", video, "-map", "0:v:0", "-vf", f"select=eq(n\\,{value-1})", "-vsync", "0"]
            else:
                if not math.isfinite(value) or value < 0:
                    raise ValueError("0以上の秒数を指定すること")
                dst = refs / f"{args.label}-{value:.3f}.png"
                params = ["-ss", str(value), "-i", video, "-map", "0:v:0"]
            ffmpeg(cfg, folder, [*params, "-frames:v", "1", dst])
            if not dst.is_file():
                raise ValueError(f"動画から指定位置 {value} を取得できなかった")
            out.append(str(dst))
        return {"images": out}
    need(cfg, "blender")
    if kind in base_cli.OPS:
        if kind == "deform-check" and args.sheet:
            need(cfg, "ffmpeg")
        result = blender(cfg, folder, base_cli.prepare(args, folder, absolute, leaf, digest))
        if kind == "deform-check" and args.sheet:
            inputs = result["previews"]
            dst = folder / args.sheet
            params = [arg for f in inputs for arg in ("-i", f)]
            if len(inputs)>1:
                params += ["-filter_complex", f"hstack=inputs={len(inputs)}"]
            ffmpeg(cfg, folder, [*params, "-frames:v","1",dst])
            result["sheet"] = str(dst)
        return result
    if kind in {"build", "patch"}:
        script = folder / args.script
        if script.suffix.lower() != ".py" or not script.is_file():
            raise FileNotFoundError(f"プロジェクト内にビルドスクリプトを用意すること: {script}")
        if kind == "build":
            args.ref = [str(absolute(f).resolve(strict=True)) for f in args.ref]
        elif not args.blend:
            args.blend = str(folder / (args.from_version + ".blend"))
        if (folder / (args.version + ".blend")).exists():
            raise FileExistsError("出力先バージョンは既に存在する。別のバージョン名を指定すること")
    if kind == "animate":
        need(cfg, "ffmpeg")
        if args.start < 0 or args.end < args.start:
            raise ValueError("有効な開始・終了フレームを指定すること")
        dst = folder / (args.version + ".mp4")
        if dst.exists():
            raise FileExistsError(dst)
        if args.stream:
            args.encoder = str(absolute(cfg["ffmpeg"]))
    if getattr(args, "blend", None):
        source = absolute(args.blend).resolve(strict=True)
        if source.suffix.lower() != ".blend" or not source.is_file():
            raise ValueError("既存の .blend ファイルを指定すること")
        args.blend = str(source)
        if kind != "patch":
            args.version = source.stem
    if kind == "compare":
        path = (absolute(args.against) if Path(args.against).is_absolute()
                else folder / (leaf(args.against) + ".blend"))
        if not path.is_file() or path.suffix.lower() != ".blend":
            raise FileNotFoundError(path)
        args.against = str(path.resolve())
    if kind == "check-uv":
        if min(args.tiles) < 1001 or not math.isfinite(args.stretch) or args.stretch < 1:
            raise ValueError("有効な UDIM 番号と 1 以上の有限伸縮比を指定すること")
    if kind == "inspect" and args.clearance_to and not args.only:
        raise ValueError("距離チェックには --only で髪束などの計測対象を指定すること")
    if kind in {"preview", "probe"}:
        if args.box and (not all(map(math.isfinite, args.box)) or args.box[-1] <= 0):
            raise ValueError("--box には有限の中心座標と正の画幅が必要")
        if args.size < 4:
            raise ValueError("解像度が小さすぎる")
    if kind == "probe":
        args.shots, args.style, args.label, args.sheet = [args.shot], "probe", None, None
    if kind == "preview":
        if args.style == "topology":
            if not args.only:
                raise ValueError("topology では --only でメッシュオブジェクトを1つ指定すること")
            if any(i < 0 for i in args.mesh_slot):
                raise ValueError("--mesh-slot は 0 から開始")
            args.mesh_slot = sorted(set(args.mesh_slot))
        elif args.mesh_slot or args.loop_edge or args.deformed:
            raise ValueError("--mesh-slot、--loop-edge、--deformed は --style topology 専用")
        if (args.beside or args.above or args.baseline) and not args.sheet:
            raise ValueError("--beside、--above、--baseline には --sheet 出力ファイル名が必要")
        if args.baseline and args.beside:
            raise ValueError("--baseline は行単位で配置するため、参考画像は --above を使用すること")
        baseline = preview_baseline(args) if args.baseline else None
        if args.above:
            if len(args.above) != len(args.shots) or any(v.split(":")[0]=="scene" for v in args.shots):
                raise ValueError("--above には各平行投影カメラに対応する参考画像が1枚ずつ必要")
            args.above = [str(absolute(f).resolve(strict=True)) for f in args.above]
        args.beside = [str(absolute(f).resolve(strict=True)) for f in args.beside]
        if args.sheet and not args.sheet.lower().endswith(".png"):
            raise ValueError("--sheet には PNG ファイル名を指定すること")
        if args.sheet:
            need(cfg, "ffmpeg")
            if (folder / args.sheet).exists():
                raise FileExistsError(folder / args.sheet)
    result = blender(cfg, folder, vars(args))
    if kind == "preview":
        result.update(only=args.only, hide=args.hide)
    if kind == "preview" and args.sheet:
        groups = {}
        if args.above:
            groups["reference"] = args.above
        if baseline:
            result["baseline"] = baseline
            groups["baseline"] = baseline["previews"]
        groups["current"] = result["previews"]
        inputs = args.beside + [f for row in groups.values() for f in row]
        dst = folder / args.sheet
        params = [arg for f in inputs for arg in ("-i", f)]
        if len(groups) > 1:
            n, h = len(args.shots), args.size
            filters = [f"[{i}:v]scale={h}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
                       f"format=rgb24,pad={h}:{h}:(ow-iw)/2:(oh-ih)/2:color=0xeeeeee,setsar=1[c{i}]"
                       for i in range(len(inputs))]
            rows = ["".join(f"[c{i}]" for i in range(k,k+n)) for k in range(0,len(inputs),n)]
            if n > 1:
                filters.extend(f"{row}hstack=inputs={n}[r{i}]" for i,row in enumerate(rows))
                rows = [f"[r{i}]" for i in range(len(groups))]
            filters.append("".join(rows)+f"vstack=inputs={len(groups)}")
            params += ["-filter_complex", ";".join(filters)]
            result["row_roles"] = list(groups)
            result["rows"] = list(groups.values())
        elif len(inputs) > 1:
            h = result["heights"][0]
            scale = "".join(f"[{i}:v]scale=-1:{h}:flags=lanczos,setsar=1,format=rgb24[c{i}];"
                            for i in range(len(inputs)))
            row = "".join(f"[c{i}]" for i in range(len(inputs)))
            params += ["-filter_complex", scale + row + f"hstack=inputs={len(inputs)}"]
        ffmpeg(cfg, folder, [*params, "-frames:v", "1", dst])
        result["sheet"] = str(dst)
        result["columns"] = [list(col) for col in zip(*result["rows"])] if "rows" in result else inputs
    if kind == "animate" and not args.stream:
        ffmpeg(cfg, folder, ["-framerate", str(result["fps"]), "-start_number", str(args.start),
                              "-i", result["pattern"], "-frames:v", str(args.end - args.start + 1),
                              "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                              "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst])
        result["movie"] = str(dst)
    return result


if __name__ == "__main__":
    try:
        data = main()
        from commands import validate
        validate(sys.argv[1], data)
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    except (Exception, KeyboardInterrupt) as exc:
        from commands import error
        sys.exit(error(exc))
