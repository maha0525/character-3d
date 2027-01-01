"""Build an approximate Mandarin viseme track on the original audio clock."""
import json
import math
from pathlib import Path
import re
import subprocess

from commands import DependencyError


def timings(path):
    src = Path(path)
    data = src.read_text(encoding="utf-8-sig").strip()
    if src.suffix.lower() == ".srt":
        cues = []

        def seconds(stamp):
            hours, minutes, secs = stamp.replace(",", ".").split(":")
            return int(hours) * 3600 + int(minutes) * 60 + float(secs)

        for chunk in re.split(r"\n\s*\n", data):
            lines = chunk.splitlines()
            if lines[0].isdigit():
                lines = lines[1:]
            if len(lines) < 2 or "-->" not in lines[0]:
                raise ValueError("無効な SRT 字幕ブロック: " + chunk[:60])
            low, high = lines[0].split("-->")
            spoken = [line for line in lines[1:] if re.search(r"[\u3400-\u9fff]", line)]
            cues.append([seconds(low.strip()), seconds(high.split()[0]), "".join(spoken or lines[1:2])])
        return cues, [], {}
    obj = json.loads(data)
    if isinstance(obj, list):
        return obj, [], {}
    return obj["cues"], obj.get("events", []), obj.get("readings", {})


def track(source, path, fps, limits, ffmpeg):
    try:
        import numpy as np
        from pypinyin import lazy_pinyin
    except ImportError as error:
        raise DependencyError("リップシンク推定には numpy と pypinyin が必要（--poses を直接指定することも可能）") from error
    if not ffmpeg or not Path(ffmpeg).is_file():
        raise DependencyError("local.json に ffmpeg のパスを指定すること")
    cues, events, readings = timings(path)
    if not cues:
        raise ValueError("音声区間が1件以上必要")
    # Decode the isolated stem in memory. Preserve every pause, including leading silence.
    result = subprocess.run([str(ffmpeg), "-nostdin", "-v", "error", "-i", str(Path(source).resolve(strict=True)),
                             "-map", "0:a:0", "-vn", "-ar", "16000", "-ac", "1", "-f", "f32le", "-"],
                            capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace")[-500:])
    audio = np.frombuffer(result.stdout, dtype="<f4")
    duration = len(audio) / 16000
    if len(audio) < 1600 or not np.all(np.isfinite(audio)):
        raise ValueError("有効なドライ音声ファイルが必要")
    blocks = np.pad(audio, (0, (-len(audio)) % 160)).reshape(-1, 160)
    rms = np.sqrt(np.mean(blocks ** 2, axis=1))
    level = np.convolve(rms, [.06,.24,.40,.24,.06], mode="same")
    voiced = level[level > max(.001, level.max() * .01)]
    if not voiced.size:
        raise ValueError("ドライ音声に有効な音声信号が含まれていない")
    level = np.clip(level / np.percentile(voiced, 94), 0, 1) ** .65
    # Divide each cue along voiced time, not across silence. Keep the frame's
    # actual energy as an independent guard against mouth movement in gaps.
    count = math.ceil(duration * fps)
    t = (np.arange(count) + .5) / fps
    vol = np.interp(t * 100 - .5, np.arange(len(level)), level)
    jaw, rounded, wide, seal = np.zeros((4, count))
    previous = 0.
    for start, end, text in cues:
        if not (isinstance(text, str) and text.strip() and 0 <= start < end <= duration + 1/fps
                and start >= previous - .001):
            raise ValueError(f"リップシンク区間が音声尺外または重複している: {start}–{end}")
        previous = end
        for written, spoken in readings.items():
            text = text.replace(written, spoken)
        line = "".join(x for x in text if x.isalnum())
        syllables = lazy_pinyin(line, errors=lambda letters: list(letters.lower()))
        lo, hi = round(start*100), min(len(level),round(end*100))
        if not syllables or hi <= lo:
            continue
        weighted = np.r_[0., np.cumsum(np.clip((level[lo:hi]-.055)*5, 0, 1))]
        if weighted[-1] == 0:
            continue
        edges = np.linspace(0, weighted[-1], len(syllables)+1)
        mids = np.interp(edges[:-1] + .56*np.diff(edges), weighted, np.arange(lo,hi+1)) / 100
        width = np.clip(weighted[-1]/len(syllables)*.0036, .035, .09)
        for mid, token in zip(mids, syllables):
            vowel = re.sub(r"^(zh|ch|sh|[bpmfdtnlgkhjqxrzcs])", "", token)
            height = .94 if "a" in vowel else .63 if "e" in vowel or "o" in vowel else .40
            circle = 1 if vowel in ("wu","u","ou","iu","uo","yu","v","ong","un") else .31 if "o" in vowel or "u" in vowel else 0
            spread = 1 if "i" in vowel and "a" not in vowel else .35 if "a" in vowel else 0
            region = slice(max(0,int((mid-.36)*fps)), int((mid+.36)*fps)+1)
            time = t[region]
            weight = np.exp(-.5*((time+.018-mid)/width)**2)
            jaw[region] = np.maximum(jaw[region], weight * height)
            rounded[region] = np.maximum(rounded[region], weight * circle)
            wide[region] = np.maximum(wide[region], weight * spread)
            if token.startswith(("b","p","m")):
                seal[region] = np.maximum(seal[region], np.exp(-.5*((time-mid+1.35*width)/.028)**2))
    gate = np.clip((vol-.04)*6, 0, 1)
    jaw = np.minimum(1, jaw * (.45+.73*vol)) * (1-.95*seal) * gate
    look, turn, nod, blink = np.zeros((4,count))
    moment = 1.60
    while moment < duration:
        blink = np.maximum(blink, np.minimum(1,1.3*np.exp(-.5*((t-moment)/.045)**2)))
        moment += 3.15 + .47 * math.sin(moment*1.71)
    for item in events:
        kind, at = item["type"], item["at"]
        amount = item.get("strength", 1.)
        if kind not in {"nod","look","blink"} or not (0 <= at < duration and -1 <= amount <= 1):
            raise ValueError("モーション種別または強度が無効: " + str(item))
        if kind == "nod":
            nod += amount * np.exp(-.5*((t-at)/.15)**2)
        elif kind == "blink":
            blink = np.maximum(blink, np.minimum(1,1.3*np.exp(-.5*((t-at)/.045)**2)))
        else:
            end = item["end"]
            if not at < end <= duration:
                raise ValueError("有効な注視終了時刻を指定すること")
            def sweep(start, width):
                phase = np.clip((t-start)/width, 0, 1)
                return phase*phase*(3-2*phase)
            look += amount * (sweep(at,.21)-sweep(end,.34))
            turn += amount * (sweep(at+.11,.40)-sweep(end+.11,.46))
    fields = dict(jaw=jaw, roundness=rounded*gate, stretch=wide*gate, seal=seal, blink=blink,
                  nod=nod, yaw=turn, look=look, breath=np.sin(t*1.83), tilt=np.sin(t*1.31)-turn*.5,
                  brow=.62+.30*vol, smile=np.ones(count))
    values = {k:np.round(np.clip(v,-1,1)*limits[k],5).tolist() for k,v in fields.items()}
    return [dict(zip(values,row)) for row in zip(*values.values())], duration
