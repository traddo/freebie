"""加载 registry/platforms/*.json 种子数据。"""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from . import store

DEFAULT_REGISTRY_DIR = Path(__file__).resolve().parent.parent / "registry" / "platforms"

# 优惠状态排序权重
STATUS_RANK = {"active": 0, "unverified": 1, "expired": 2}
# 来源置信度权重
CONF_RANK = {"high": 0, "medium": 1, "low": 2}


def resolve_registry_dir(explicit: str | None = None) -> Path:
    """registry 数据目录解析：显式指定 > freebie update 本地缓存 > 仓库自带。"""
    if explicit:
        return Path(explicit)
    cache = store.REGISTRY_CACHE_DIR
    if cache.is_dir() and any(cache.glob("*.json")):
        return cache
    return DEFAULT_REGISTRY_DIR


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


def enumerable_models(p: dict, today: str | None = None) -> list[str]:
    """平台可自动写入配置（gen）的模型名清单。

    剔除：expired 优惠、valid_until 已过的优惠、"all" 及带说明括号的未枚举项。
    gen 与网页「模型选择」共用，避免两处口径漂移。
    """
    today = today or datetime.date.today().isoformat()
    models: list[str] = []
    for o in p.get("offers", []):
        if o.get("status") == "expired":
            continue
        vu = o.get("valid_until")
        if vu and vu < today:
            continue
        for m in o.get("models") or []:
            if m.strip().lower() == "all" or "（" in m or "(" in m:
                continue
            if m not in models:
                models.append(m)
    return models