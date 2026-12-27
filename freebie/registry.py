"""加载 registry/platforms/*.json 种子数据。"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_REGISTRY_DIR = Path(__file__).resolve().parent.parent / "registry" / "platforms"

# 排序用：有效 > 未核实 > 已退役
STATUS_RANK = {"active": 0, "unverified": 1, "expired": 2}


def load_platforms(registry_dir: Path = DEFAULT_REGISTRY_DIR) -> list[dict]:
    platforms = []
    for path in sorted(Path(registry_dir).glob("*.json")):
        with open(path, encoding="utf-8") as f:
            platforms.append(json.load(f))

    def best_status_rank(p: dict) -> int:
        return min((STATUS_RANK.get(o.get("status"), 3) for o in p.get("offers", [])), default=3)

    platforms.sort(key=lambda p: (best_status_rank(p), p.get("id", "")))
    return platforms