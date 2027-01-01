"""Transparent presenter takes. Reuse by immutable take name and evaluated poses."""
import json
import math
import os
from pathlib import Path
import struct
import sys
import time

from project_paths import ROOT, LIBRARY, WORK, leaf

HERE = Path(__file__).resolve().parent


def arguments(parser):
    parser.add_argument("--take", type=leaf, required=True, help="プロジェクト内のカット名。内容変更時は別名を使う")
    parser.add_argument("--profile", help="assets/presenter 内のプリセット名またはカスタム JSON ファイル")
    parser.add_argument("--engine", choices=["webgl", "eevee", "cycles"], help="設定済みキャラクタープリセットに応じてレンダリング方式を選択")
    parser.add_argument("--blend", help="プリセットの代替 Blender プロジェクト（リアルタイム GLB と混用不可）")
    parser.add_argument("--fps", type=int, help="1秒あたりのポーズ数")
    parser.add_argument("--size", nargs=2, metavar=("WIDTH", "HEIGHT"), type=int)
    parser.add_argument("--samples", type=int, help="Blender レンダリングサンプル数")
    parser.add_argument("--frames", nargs="+", type=int, help="指定カットの特定フレームのみ生成（0 始まり）")
    parser.add_argument("--window", nargs=2, type=float, action="append", metavar=("START", "END"),
                        help="出演区間のみ切り出し（秒単位）。元の時系列順に複数指定でき、同一レンダリングセッションを共有")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--poses", help="フレーム順の完全な表情・モーション JSON")
    source.add_argument("--voice", help="確定版ドライ音声 WAV（--cues と併用）")
    source.add_argument("--reuse", action="store_true", help="既存カットを読み取るのみ。欠損フレーム時は即エラー報告")
    parser.add_argument("--cues", help="中国語 SRT、または同期済み [開始秒,終了秒,読み] とモーションイベント JSON")


def load(file):
    return json.loads(Path(file).read_text(encoding="utf-8-sig"))


def stamp(path):
    path = Path(path).resolve(strict=True)
    info = path.stat()
    return [str(path), info.st_size, info.st_mtime_ns]


def input_file(root, name):
    path = (root / name).resolve(strict=True)
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def select(poses, duration, fps, windows):
    """Keep the actual source clock even when only isolated shots are needed."""
    selected, spans = [], []
    previous = 0.
    for start, end in windows or [(0., duration)]:
        if not (previous <= start < end <= duration + 1e-6 and start < duration):
            raise ValueError("--window は素材尺内で重複せず時系列順に指定すること")
        first = math.floor(start * fps + 1e-7)
        final = min(len(poses), math.ceil(end * fps - 1e-7))
        if final <= first:
            raise ValueError("出演範囲がサンプリング可能区間より短い")
        spans.append(dict(first=len(selected), frames=final-first, start=start,
                          trim=max(0., start-first/fps), duration=min(end,duration)-start))
        selected.extend(poses[first:final])
        previous = end
    return selected, spans


def build(folder, args, cfg):
    if not args.profile:
        raise ValueError("初回生成には --profile の指定が必要")
    if bool(args.cues) != bool(args.voice):
        raise ValueError("--voice には --cues の併用が必要。フレーム単位ポーズ指定時は音声解析しない")
    profile = load(Path(args.profile) if args.profile.endswith(".json")
                   else ROOT / "assets/presenter" / (leaf(args.profile) + ".json"))
    fps, size = args.fps or profile["fps"], args.size or profile["size"]
    if (type(fps) is not int or not 1 <= fps <= 120 or args.fps == 0 or len(size) != 2
            or any(type(v) is not int or not 16 <= v <= 8192 for v in size)):
        raise ValueError("無効な出演フレームレートまたは解像度")
    engine = args.engine or ("webgl" if profile.get("webgl") and not args.blend else "cycles")
    spec = dict(version=1, profile=profile, engine=engine, fps=fps, size=size)
    if engine == "webgl":
        if args.samples is not None or args.blend or not profile.get("webgl"):
            raise ValueError("WebGL には対応するスタジオとモデルが必要。Blender 用オプションは指定不可")
        web = profile["webgl"]
        studio = (folder / web["studio"]).resolve(strict=True)
        if type(web["scale"]) is not int or not 1 <= web["scale"] <= 4:
            raise ValueError("WebGL サンプリング倍率は 1〜4 で指定すること")
        path = input_file(studio, web["model"])
        support = (folder / web["support"]).resolve(strict=True)
        files = [HERE / "webgl.mjs", HERE / "stage.mjs", studio / "engine.html",
                 studio / "expressions.json", studio / "gestures11.json"]
        for base in {studio, support}:
            for pattern in ("*.mjs", "*.bin", "*.png"):
                files.extend(base.glob(pattern))
        if web.get("fit"):
            fit = input_file(ROOT / "assets/presenter", leaf(web["fit"]))
            spec.update(fit=str(fit))
            files.append(fit)
        spec.update(studio=str(studio), dependencies=[stamp(p) for p in sorted(files)])
    else:
        path = input_file(folder, args.blend or profile["blend"])
        if path.suffix.lower() != ".blend":
            raise ValueError(".blend プロジェクトを指定すること")
        samples = args.samples if args.samples is not None else (32 if engine == "eevee" else 3)
        if not 1 <= samples <= 4096:
            raise ValueError("無効なサンプル数")
        files = [HERE / "blender.py", *[input_file(folder, f) for f in profile.get("external", [])]]
        spec.update(samples=samples, dependencies=[stamp(p) for p in files])
    spec.update(scene=str(path), model=stamp(path))
    if args.poses:
        poses = load(args.poses)
        if not isinstance(poses, list) or not poses:
            raise ValueError("空でないフレーム単位ポーズのリストが必要")
        duration = len(poses) / fps
        spec["source"] = {"poses": str(Path(args.poses).resolve())}
    else:
        from .speech import track
        poses, duration = track(args.voice, args.cues, fps, profile["motion"], cfg.get("ffmpeg"))
        spec["source"] = {"voice": str(Path(args.voice).resolve()), "cues": str(Path(args.cues).resolve())}
    poses, spans = select(poses, duration, fps, args.window)
    controls = set(profile["motion"])
    for f in poses:
        if (not isinstance(f, dict) or set(f) - controls or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in f.values())):
            raise ValueError("マッピングできないモーション: " + str(f)[:160])
    return dict(spec, start=spans[0]["start"], duration=sum(s["duration"] for s in spans),
                spans=spans, poses=poses)


def intervals(indices):
    """Compact ranges keep long renders below the platform command-line limit."""
    result = []
    for idx in indices:
        if not result or idx != result[-1][1]:
            result.append([idx, idx+1])
        else:
            result[-1][1] += 1
    return result


def present(path, size):
    if not path.exists():
        return False
    with path.open("rb") as f:
        head = f.read(26)
        if len(head) == 26 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[25] == 6:
            f.seek(-12, 2)
            if list(struct.unpack(">II", head[16:24])) == size and f.read(8) == b"\0\0\0\0IEND":
                return True
    raise FileExistsError(f"フレームが不完全か所定の透過画像ではない。現場を保持するため別のカット名を使用すること: {path}")


def render(folder, args, cli):
    if folder == LIBRARY:
        raise ValueError("出演カットはキャラクタープロジェクト内に保存する必要がある")
    root = folder / "presenter"
    dest = root / args.take
    if root.resolve().parent != folder or dest.resolve().parent != root:
        raise ValueError("プロジェクト内の通常の presenter ディレクトリを使用すること")
    manifest = dest / "take.json"
    cfg = cli.settings()
    if args.reuse:
        if any(getattr(args, name) is not None for name in
               ("profile", "engine", "blend", "fps", "size", "samples", "window", "cues")):
            raise ValueError("--reuse は既存設定をそのまま使用するため、追加指定できるのは --frames のみ")
        spec = load(manifest)
        if "spans" not in spec and spec.get("version") == 1:
            start, fps = spec["start"], spec["fps"]
            spec["spans"] = [dict(first=0, frames=len(spec["poses"]), start=start,
                                  trim=max(0., start-math.floor(start*fps+1e-7)/fps), duration=spec["duration"])]
    else:
        spec = build(folder, args, cfg)
        if manifest.exists():
            if spec != load(manifest):
                raise FileExistsError("既存カットとモデル・モーション・出演設定が異なるため、別の --take 名を指定すること")
        elif dest.exists():
            raise FileExistsError(dest)
    count = len(spec["poses"])
    indices = sorted(set(args.frames)) if args.frames else list(range(count))
    if min(indices) < 0 or max(indices) >= count:
        raise ValueError(f"フレーム番号は 0〜{count - 1} の範囲で指定すること")
    pattern = str(dest / "%06d.png")
    missing = [i for i in indices if not present(Path(pattern % i), spec["size"])]
    timing = {}
    if missing:
        if args.reuse:
            raise FileNotFoundError(f"既存カットに {len(missing)} フレーム欠損あり（先頭欠損: {missing[0]}）")
        if spec["engine"] == "webgl":
            cfg["headless"] = (cfg.get("headless") or os.environ.get("NYXIE_WEBGL")
                               or os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"))
            if not cfg["headless"]:
                tools = Path(sys.executable).resolve().parents[1]
                found = sorted((tools / "playwright").glob("chromium_headless_shell-*/**/chrome-headless-shell.exe"))
                if found:
                    cfg["headless"] = str(found[-1])
            cli.need(cfg, "node", "headless")
            work = WORK / ".temp" / "presenter"
            work.mkdir(parents=True, exist_ok=True)
            cmd = [cfg["node"], HERE / "webgl.mjs", manifest, cfg["headless"], work]
        else:
            cli.need(cfg, "blender")
            cmd = [cfg["blender"], "-b", "--factory-startup", "--disable-autoexec", spec["scene"],
                   "--python-exit-code", "1", "--python", HERE / "blender.py", "--", manifest]
        if not manifest.exists():
            dest.mkdir(parents=True)
            with manifest.open("x", encoding="utf8") as stream:
                json.dump(spec, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        started = time.perf_counter()
        log = cli.execute([*cmd, json.dumps(intervals(missing), separators=(",", ":"))], dest)
        results = [json.loads(line[10:]) for line in log.splitlines() if line.startswith("PRESENTER ")]
        if len(results) != 1 or not all(present(Path(pattern % i), spec["size"]) for i in missing):
            raise RuntimeError("出演エンジンで欠損フレームが発生したか、結果が返されなかった: " + log[-1200:])
        timing = dict(results[0], elapsed=time.perf_counter()-started)
    return dict(scene=spec["scene"], engine=spec["engine"], manifest=str(manifest), pattern=pattern,
                fps=spec["fps"], frames=count, start=spec["start"], duration=spec["duration"],
                spans=spec["spans"], indices=indices, rendered=len(missing),
                reused=len(indices)-len(missing), timing=timing)
