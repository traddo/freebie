"""加载 registry/platforms/*.json 种子数据。"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_REGISTRY_DIR = Path(__file__).resolve().parent.parent / "registry" / "platforms"

# 优惠状态排序权重
STATUS_RANK = {"active": 0, "unverified": 1, "expired": 2}
# 来源置信度权重
CONF_RANK = {"high": 0, "medium": 1, "low": 2}


def _card_key(p: dict):
    """平台优先级排序键。

    大组：0=有免费可用优惠，1=只有付费可用优惠，2=全部已退役；
    组内：状态（有效>未核实>已退役）→ 置信度（官方>第三方>存疑）→ 已实测多者优先 → id 字母序。
    """
    offers = p.get("offers", [])

    def st(o):
        return STATUS_RANK.get(o.get("status"), 3)

    usable = [o for o in offers if st(o) < 2]
    free = [o for o in usable if not o.get("paid")]
    if free:
        group, pool = 0, free
    elif usable:
        group, pool = 1, usable
    else:
        group, pool = 2, offers

    best_st = min((st(o) for o in pool), default=3)
    confs = [CONF_RANK.get(o.get("confidence"), 3) for o in pool if st(o) == best_st]
    min_conf = min(confs, default=3)
    n_verified = sum(1 for o in offers if o.get("verified"))
    return (group, best_st, min_conf, -n_verified, p.get("id", ""))


def load_platforms(registry_dir: Path = DEFAULT_REGISTRY_DIR) -> list[dict]:
    platforms = []
    for path in sorted(Path(registry_dir).glob("*.json")):
        with open(path, encoding="utf-8") as f:
            platforms.append(json.load(f))
    platforms.sort(key=_card_key)
    return platforms