"""Resolve project names identically in the launcher and Blender."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts"
LIBRARY = ROOT / "assets" / "bases"


def leaf(name):
    if not re.fullmatch(r"[\w-][\w.-]*", name) or name.endswith("."):
        raise ValueError("ディレクトリを含まない単一のプロジェクト名またはファイル名を指定すること")
    return name


def project_dir(name):
    path = LIBRARY if leaf(name) == "bases" else WORK / name
    folder = path.resolve()
    if folder.parent != path.parent:
        raise ValueError(str(folder))
    return folder
