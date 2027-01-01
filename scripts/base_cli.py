"""Argument and file contracts for the reusable asset tools (system Python)."""

import json
import math
from pathlib import Path

WRITES = ("base-import", "base-fit", "face-fit", "shape-transfer", "garment-fit")
OPS = WRITES + ("base-inspect", "base-index", "base-select", "deform-check")


def arguments(key, p, leaf):
    if key == "base-index":
        p.add_argument("--prepare-from", help="ローカルのソース素材ディレクトリからカタログに従い不足しているマスター版を作成")
        p.add_argument("--catalog", required=True, help="バージョン・キャラクター部位・メッシュ別に索引を作る JSON の絶対パス")
        p.add_argument("--index", type=leaf, default="library.json")
        return
    if key == "base-select":
        p.add_argument("--target", required=True, help="目標比率と必要機能の仕様 JSON")
        p.add_argument("--index", type=leaf, default="library.json")
        return
    if key in ("base-inspect", "base-import"):
        p.add_argument("--source", required=True, help=".blend/.fbx/.glb/.gltf/.vrm の絶対パス")
        p.add_argument("--only", nargs="+", default=[], help="指定メッシュのみ保持（アーマチュアと親オブジェクトは保持）")
        p.add_argument("--profile", help="出典・ライセンス・オブジェクト・テクスチャを含む素材マッピング JSON")
        p.add_argument("--yaw", type=float, help="ワールド Z 軸周りの回転角度（VRM 0 のデフォルトは 180）")
    else:
        sel = p.add_mutually_exclusive_group(required=True)
        sel.add_argument("--from-version", type=leaf)
        sel.add_argument("--blend", help="基準 .blend の絶対パス")
        if key in WRITES:
            p.add_argument("--protect", nargs="+", default=[])
        if key in ("face-fit", "base-fit", "deform-check"):
            p.add_argument("--recipe", required=True, help="パラメータ JSON の絶対パス")
        if key == "shape-transfer":
            p.add_argument("--donor", required=True, help="シェイプキーを含む .blend パスまたはプロジェクトバージョン")
            p.add_argument("--object", required=True)
            p.add_argument("--donor-object")
            p.add_argument("--keys", nargs="+", required=True)
            p.add_argument("--replace", action="store_true")
        if key == "garment-fit":
            p.add_argument("--reference", required=True, help="変形前の身体バージョンまたは .blend パス")
            p.add_argument("--body", required=True, help="フィット基準となる身体メッシュ（自動的に保護対象へ追加）")
            p.add_argument("--garment", required=True, help="現在のプロジェクト内の未フィット衣装オブジェクト")
            p.add_argument("--max-gap", required=True, type=float, help="許容される最大初期距離（ワールド単位）")
            p.add_argument("--weights", action="store_true", help="身体から同名ボーンのウェイトを再構築してバインド")
    if key in WRITES:
        p.add_argument("--version", required=True, type=leaf)
    if key == "deform-check":
        p.add_argument("--baseline", help="同トポロジの基準 .blend パスまたはプロジェクトバージョン（エッジごとに新規伸縮を比較）")
        p.add_argument("--sheet", type=leaf, help="同一オブジェクトの各テスト正面図 .png")
        p.add_argument("--size", type=int, default=320)
    p.add_argument("--expect", help="期待される入力の SHA-256")


def json_object(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} は JSON オブジェクトである必要がある")
    return data


def index(folder, args, runner):
    config = runner.absolute(args.catalog)
    dst = folder / args.index
    if dst.exists():
        raise FileExistsError(dst)
    if dst.suffix.lower() != ".json":
        raise ValueError("索引ファイルには .json を使用すること")
    items = json_object(config).get("models")
    if not items or not isinstance(items, list):
        raise ValueError("models 配列が必要")
    rows = []
    cache = {}
    for item in items:
        version = runner.leaf(item["version"])
        path = folder / (version + ".blend")
        if not path.is_file() and args.prepare_from:
            root = runner.absolute(args.prepare_from)
            source = (root / item["source"]).resolve(strict=True)
            mapping = item["profile"]
            if not source.is_relative_to(root) or source.suffix.lower() not in (
                ".fbx",
                ".blend",
                ".glb",
                ".gltf",
                ".vrm",
            ):
                raise ValueError("カタログ内のソースモデルパスが無効")
            checksum = runner.digest(source)
            if checksum != mapping["sha256"]:
                raise FileExistsError(f"{version} がカタログ記載のソースファイルと異なる")
            opts = dict(
                command="base-import",
                project=args.project,
                version=version,
                source=str(source),
                blend=str(source) if source.suffix.lower() == ".blend" else None,
                only=[],
                mapping=mapping,
                source_hash=checksum,
                ref=[str(source), str(config)],
            )
            cache[version] = runner.blender(runner.settings(), folder, opts)
        if not path.is_file():
            raise FileNotFoundError(path)
        if version not in cache:
            opts = dict(
                command="base-inspect",
                project=args.project,
                version=version,
                source=str(path),
                blend=str(path),
                only=[],
                source_hash=runner.digest(path),
            )
            cache[version] = runner.blender(runner.settings(), folder, opts)
        record = cache[version]
        inv = record["inventory"]
        if (
            args.prepare_from
            and "profile" in item
            and not any(c.get("sha256") == item["profile"]["sha256"] for c in inv["credits"])
        ):
            raise FileExistsError(f"{version} は別ソース由来のプロジェクトのため、別ディレクトリを指定すること")
        obj = next((m for m in inv["objects"] if m["name"] == item["object"]), None)
        if not obj:
            raise ValueError(f"{version} に {item['object']} が存在しない")
        keys = set(obj["keys"]) - set(obj["empty_keys"])
        features = []
        if obj["armature"]:
            features.append("rig")
        if obj["uv"]:
            features.append("uv")
        for flag, names in item.get("bindings", {}).items():
            if not names or not isinstance(names, list) or not set(names) <= keys:
                raise ValueError(f"{version} の {flag} マッピングが欠損または変位ゼロのシェイプキーを参照している")
            features.append(flag)
        rows.append(
            dict(
                {k: v for k, v in item.items() if k != "profile"},
                sha256=record["sha256"],
                features=features,
                ratios=obj["ratios"],
                keys=len(keys),
                vertices=obj["vertices"],
                topology=obj["topology"],
                unweighted=obj["unweighted"],
                weight_sum_outliers=obj["weight_sum_outliers"],
                missing_textures=inv["missing_textures"],
                credits=inv["credits"],
            )
        )
    with dst.open("x", encoding="utf-8") as f:
        json.dump({"models": rows}, f, ensure_ascii=False, indent=2, allow_nan=False)
    return dict(index=str(dst), models=rows)


def select(folder, args, run):
    spec = json_object(run.absolute(args.target))
    if set(spec) - {"role", "ratios", "requires", "pixels"}:
        raise ValueError("role、ratios、requires、pixels のみサポート")
    ratios = spec.get("ratios", {})
    if "pixels" in spec:
        px = spec["pixels"]
        if (
            ratios
            or not isinstance(px, dict)
            or not {"width", "height"} <= px.keys()
            or set(px) - {"width", "height", "eyes", "depth"}
        ):
            raise ValueError("pixels には width、height および任意の eyes、depth のみ指定すること")
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in px.values()):
            raise ValueError("ピクセル寸法は正の数であること")
        ratios = {"width_height": px["width"] / px["height"]}
        if "eyes" in px:
            ratios["eye_separation"] = px["eyes"] / px["width"]
        if "depth" in px:
            ratios["depth_height"] = px["depth"] / px["height"]
    if not isinstance(ratios, dict) or any(
        type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in ratios.values()
    ):
        raise ValueError("ratios は正の数であること")
    required = spec.get("requires", [])
    if not isinstance(required, list) or not all(isinstance(x, str) for x in required):
        raise ValueError("requires は文字列配列であること")
    rows, skipped = [], []
    for entry in json_object(folder / args.index)["models"]:
        if entry["role"] != spec.get("role", "head"):
            continue
        path = folder / run.leaf(entry["version"] + ".blend")
        missing = sorted(set(required) - set(entry["features"]))
        unknown = sorted(set(ratios) - set(entry["ratios"]))
        if missing or unknown or not path.is_file() or run.digest(path) != entry["sha256"]:
            skipped.append(
                dict(
                    version=entry["version"],
                    missing=missing,
                    unknown=unknown,
                    reason="requirements" if missing or unknown else "missing_or_changed",
                )
            )
            continue
        errors = {k: abs(entry["ratios"][k] / v - 1) for k, v in ratios.items()}
        rows.append(
            dict(entry, blend=str(path), errors=errors, score=sum(errors.values()) / max(len(errors), 1))
        )
    return {
        "matches": sorted(rows, key=lambda x: x["score"]),
        "excluded": skipped,
        "metric": "指定比率の平均相対誤差順に並べ替え、同点時はライブラリ順を保持。候補選定の参考用。",
    }


def prepare(args, folder, absolute, leaf, digest):
    opt = vars(args).copy()
    kind = args.command
    refs = []
    if kind in WRITES and (folder / (args.version + ".blend")).exists():
        raise FileExistsError("対象バージョンはすでに存在するため、別のバージョン名を指定すること")
    if kind in ("base-import", "base-inspect"):
        source = absolute(args.source)
        if source.suffix.lower() not in {".blend", ".fbx", ".vrm", ".glb", ".gltf"}:
            raise ValueError("未対応のベースモデル形式")
        if args.yaw is not None and not math.isfinite(args.yaw):
            raise ValueError("無効な回転角度")
        opt["source"] = str(source)
        opt["blend"] = str(source) if source.suffix.lower() == ".blend" else None
        opt["version"] = opt.get("version", source.stem)
        if args.profile:
            profile = absolute(args.profile)
            opt["mapping"] = json_object(profile)
            refs.append(str(profile))
            if opt["mapping"].get("sha256") and digest(source) != opt["mapping"]["sha256"]:
                raise FileExistsError("素材がマッピング記録と一致しない")
        refs.append(str(source))
    else:
        source = absolute(args.blend) if args.blend else folder / (args.from_version + ".blend")
        if source.suffix.lower() != ".blend":
            raise ValueError(".blend プロジェクトを指定すること")
        opt["blend"] = str(source)
        opt.setdefault("version", source.stem)
    if not source.is_file():
        raise FileNotFoundError(source)
    opt["source_hash"] = digest(source)
    if args.expect and args.expect.lower() != opt["source_hash"]:
        raise FileExistsError("ベースモデルが変更されている")
    if opt.get("recipe"):
        path = absolute(args.recipe)
        opt["params"] = json_object(path)
        refs.append(str(path))
    if kind == "deform-check" and args.sheet:
        if not args.sheet.endswith(".png") or not 32 <= args.size <= 4096:
            raise ValueError(".png を使用し、適切な解像度を指定すること")
        if (folder / args.sheet).exists():
            raise FileExistsError(args.sheet)
    for name in ("donor", "reference", "baseline"):
        if opt.get(name):
            value = opt[name]
            path = absolute(value) if Path(value).is_absolute() else folder / (leaf(value) + ".blend")
            if not path.is_file():
                raise FileNotFoundError(path)
            if path.suffix.lower() != ".blend":
                raise ValueError(".blend のみ受付")
            opt[name] = str(path)
            refs.append(str(path))
    opt["ref"] = refs
    return opt
