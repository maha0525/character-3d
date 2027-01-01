"""Options shared by the Blender and offline delivery tools."""
import json
import math
from pathlib import Path

from commands import DependencyError
from project_paths import ROOT, LIBRARY, leaf


def arguments(op, s):
    if op == "check-uv":
        s.add_argument("--pixels", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"))
        s.add_argument("--padding", type=float, default=0, help="アイランド間およびタイル境界の最小ピクセル余白")
        s.add_argument("--atlas", action="store_true", help="選択メッシュが同一テクスチャを共有")
        s.add_argument("--reuse", nargs=2, action="append", default=[], metavar=("FROM", "TO"),
                       help="重なりを明示的に許可する2オブジェクトまたはオブジェクト#アイランド番号")
    if op == "check-mesh":
        s.add_argument("--frame", type=int)
        s.add_argument("--only", nargs="+", default=[])
        s.add_argument("--region", help="この頂点グループの局所エッジフローとウェイトのみ検査")
        s.add_argument("--influences", type=int, default=4)
        s.add_argument("--closed", action="store_true", help="オープンエッジなしを要求")
        s.add_argument("--connected", action="store_true",
                       help="各オブジェクトで編集面が共有エッジで連結していることを要求（頂点グループ指定時はグループ内の完全な面のみ対象）")
        s.add_argument("--profile", type=int, nargs=2, metavar=("START","END"),
                       help="フレーム切替とメッシュ評価の所要時間を順次計測（描画は含まない）")
        for key in ("triangles", "vertices", "materials", "slots", "bones", "texture-mib"):
            s.add_argument("--max-"+key, type=int)
    if op == "check-motion":
        s.add_argument("--rig", required=True)
        s.add_argument("--root", help="ルートボーン名（省略時はアーマチュアオブジェクトを使用）")
        s.add_argument("--frames", type=int, nargs=2, metavar=("START","END"))
        s.add_argument("--contact", nargs=3, action="append", default=[], metavar=("BONE","START","END"))
        s.add_argument("--pair", nargs=2, action="append", default=[], metavar=("BODY","CLOTH"))
        s.add_argument("--loop", choices=["stationary","travel"])
        s.add_argument("--tolerance", type=float, default=.001, help="シーン単位・ラジアン・シェイプキー値の許容誤差")
    if op == "render-passes":
        s.add_argument("--frame", type=int, required=True)
        s.add_argument("--out", type=leaf, required=True)
        s.add_argument("--crypto-depth", type=int, choices=list(range(2,17,2)), default=6)
        s.add_argument("--opaque", action="store_true")
    if op == "export":
        s.add_argument("--target", choices=["unity","unreal","godot","glb","vrm"], required=True)
        s.add_argument("--out", type=leaf, required=True)
        s.add_argument("--only", nargs="+", default=[], help="明示的に対象オブジェクトを選択（アーマチュアやスロットも含める）")
        s.add_argument("--motion", action="store_true", help="現在のタイムラインのモーションを含める")
        s.add_argument("--mapping", type=leaf, help="プロジェクト内の VRM 1.0 ヒューマノイドボーン・表情・作者情報 JSON")
        s.add_argument("--addon", help="VRM Add-on の Python パッケージ絶対ディレクトリ（現在の Blender セッションのみ有効化）")
    if op in ("check-runtime", "reduce"):
        s.add_argument("--source", required=True, help="プロジェクト内ファイル名または絶対パス")
        s.add_argument("--modules", help="node_modules を含む依存プロジェクトの絶対ディレクトリ")
        if op == "reduce":
            s.add_argument("--out", type=leaf, required=True)
            s.add_argument("--ratio", type=float, required=True, help="目標の残存三角形比率")
            s.add_argument("--error", type=float, default=.01, help="相対簡略化誤差の上限")
            s.add_argument("--keep", nargs="+", default=[], help="そのまま保持する glTF mesh 名")
        else:
            s.add_argument("--poses", type=leaf, help="プロジェクト内の正規化ボーンモーション JSON")
            s.add_argument("--settle", type=int, default=24)
            s.add_argument("--require", nargs="+", default=[], help="メッシュ変化が生じるべき表情名")
            s.add_argument("--max-drift", type=float, help="スプリング静止期間の最大許容角度変位（度）")


def path_in(folder, name):
    path = (folder / leaf(name)).resolve()
    if path.parent != folder or not path.is_file():
        raise FileNotFoundError(path)
    return path


def destination(folder, name, ext):
    if folder == LIBRARY or Path(name).suffix.lower() != ext:
        raise ValueError(f"通常プロジェクト内の新規 {ext} ファイルを指定すること")
    if (folder / name).exists():
        raise FileExistsError(folder / name)


def prepare(a, folder, cfg):
    if a.command == "check-uv":
        if a.pixels is None and (a.padding or a.atlas or a.reuse):
            raise ValueError("アトラス検査には --pixels 幅 高さ が必要")
        if (a.pixels and min(a.pixels)<1) or not 0 <= a.padding < math.inf:
            raise ValueError("テクスチャサイズまたは余白が無効")
    elif a.command == "check-mesh":
        if a.profile and a.profile[0]>a.profile[1]:
            raise ValueError("無効なパフォーマンス計測区間")
        if a.influences<1 or any(v is not None and v<0 for k,v in vars(a).items() if k.startswith("max_")):
            raise ValueError("ウェイト数とリソース上限を確認すること")
    elif a.command == "check-motion":
        if not 0 < a.tolerance < math.inf:
            raise ValueError("許容誤差は正の数であること")
        a.contact = [[n,int(x),int(y)] for n,x,y in a.contact]
    elif a.command == "render-passes":
        destination(folder, a.out, ".exr")
    elif a.command == "export":
        ext = {"unity":".fbx","unreal":".fbx","vrm":".vrm"}.get(a.target, ".glb")
        destination(folder, a.out, ext)
        if a.target == "vrm":
            if a.motion or not a.mapping:
                raise ValueError("VRM には --mapping が必要（モーションは別途納品）")
            addon = Path(a.addon or cfg.get("vrm_addon") or "")
            if not addon.is_absolute() or not (addon / "__init__.py").is_file():
                raise DependencyError("--addon で VRM Add-on パッケージディレクトリを指定すること")
            a.addon = str(addon)
            path_in(folder, a.mapping)
        elif a.mapping or a.addon:
            raise ValueError("--mapping と --addon は VRM 専用")


def runtime(a, folder, cfg, execute):
    modules = Path(a.modules or cfg.get("modules") or "")
    if not modules.is_absolute() or not (modules/"node_modules").is_dir():
        raise DependencyError("--modules で node_modules を含む依存プロジェクトディレクトリを指定すること")
    source = Path(a.source)
    source = source.resolve(strict=True) if source.is_absolute() else path_in(folder, a.source)
    ext = source.suffix.lower()
    if not source.is_file() or ext not in (".glb",".vrm"):
        raise ValueError(".glb または .vrm が必要")
    if a.command == "reduce":
        destination(folder, a.out, ext)
        if not 0 < a.ratio < 1 or not 0 < a.error <= 1:
            raise ValueError("残存比率 (0,1) と誤差 (0,1] を確認すること")
        deps = ["meshoptimizer"]
    else:
        if a.poses:
            path_in(folder, a.poses)
        if a.settle < 1 or (a.max_drift is not None and not 0 <= a.max_drift < math.inf):
            raise ValueError("静止計測フレーム数または角度が無効")
        deps = ["three", "@pixiv/three-vrm", "pngjs", "gltf-validator"]
    for dep in deps:
        if not (modules/"node_modules"/dep/"package.json").is_file():
            raise DependencyError("Node 依存パッケージが不足: " + dep)
    options = {**vars(a), "source":str(source), "modules":str(modules), "ffmpeg":cfg.get("ffmpeg")}
    data = execute([cfg["node"], ROOT/"scripts"/"avatar.mjs", json.dumps(options)], folder)
    return json.loads(data.strip().splitlines()[-1])
