"""The published contributions, loaded once. Tests here run on the real recordings."""

from functools import lru_cache
import json
from pathlib import Path

from silicon_shader.library import build
from silicon_shader.workload import WORKLOAD_ID

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def entries():
    files = sorted((ROOT / "contributions").glob("*.json"))
    return [json.loads(f.read_text()) for f in files]


@lru_cache(maxsize=1)
def library():
    return build(
        [e for e in entries() if e["bundle"].get("workload_id") == WORKLOAD_ID]
    )


def setup(name):
    return next(s for s in library()["setups"] if s["name"] == name)


def pair(a, b):
    """The stored result, turned so that positive means `a` is ahead."""
    a, b = setup(a)["id"], setup(b)["id"]
    pairs = library()["pairs"]
    if f"{a}:{b}" in pairs:
        return pairs[f"{a}:{b}"]
    result = pairs[f"{b}:{a}"]
    where = [{**w, "lead": -w["lead"]} for w in result["where"]]
    return {**result, "delta": -result["delta"], "where": where}
