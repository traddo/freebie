"""freebie usage — 本地用量台账（token 型"自累计"温度计）。

litellm>=1.115 数据库功能（含 spend tracking）仅支持 PostgreSQL，
用量数据改由 litellm 自定义回调（freebie/litellm_callback.py）落
~/.config/freebie/usage.jsonl。本模块读取并聚合该日志，对照 registry 静态额度。
零依赖（stdlib）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import store
from .registry import load_platforms

DEFAULT_LOG = store.KEY_DIR / "usage.jsonl"


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def aggregate(log_path, days: int = 7) -> list[dict] | None:
    """聚合用量日志。日志不存在返回 None；否则返回按调用数降序的聚合行。"""
    log_path = Path(log_path)
    if not log_path.exists():
        return None
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    agg: dict[tuple[str, str], dict] = {}
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = _parse_ts(rec.get("ts"))
            if ts and ts < cutoff:
                continue
            key = (
                (rec.get("api_base") or "").rstrip("/"),
                rec.get("model_group") or rec.get("model") or "?",
            )
            a = agg.setdefault(
                key,
                {
                    "calls": 0,
                    "statuses": {},
                    "pt": 0,
                    "ct": 0,
                    "tokens": 0,
                    "spend": 0.0,
                    "last": None,
                    "last_error": "",
                },
            )
            a["calls"] += 1
            st = rec.get("status") or "unknown"
            a["statuses"][st] = a["statuses"].get(st, 0) + 1
            a["pt"] += rec.get("prompt_tokens") or 0
            a["ct"] += rec.get("completion_tokens") or 0
            a["tokens"] += rec.get("total_tokens") or 0
            a["spend"] += float(rec.get("spend") or 0)
            if st == "failed" and rec.get("error"):
                a["last_error"] = str(rec["error"])[:120]
            if ts and (a["last"] is None or ts > a["last"]):
                a["last"] = ts

    out = [{"api_base": b, "model": m, **a} for (b, m), a in agg.items()]
    out.sort(key=lambda x: (-x["calls"], x["model"]))
    return out


def cmd_usage(args) -> int:
    log = Path(args.log) if args.log else DEFAULT_LOG
    rows = aggregate(log, days=args.days)
    if rows is None:
        print(f"未找到用量日志：{log}")
        print("请先启动 litellm 并产生请求（gen 配置已内置用量回调；需先在仓库根 pip install -e .）。")
        return 1

    keys = store.load_keys()
    platforms = load_platforms(args.registry)
    idx: dict[str, str] = {}
    for p in platforms:
        for url in (p.get("base_urls") or {}).values():
            idx[url.rstrip("/")] = p.get("platform") or p.get("id", "")
    for pid, entry in keys.items():
        if entry.get("base_url"):
            idx.setdefault(entry["base_url"].rstrip("/"), pid)

    print(f"用量聚合（近 {args.days} 天 · {log}）")
    if not rows:
        print("暂无使用记录。")
    else:
        for r in rows:
            label = idx.get(r["api_base"], r["api_base"] or "?")
            status_str = ", ".join(f"{k}×{v}" for k, v in sorted(r["statuses"].items()))
            last = r["last"].strftime("%m-%d %H:%M") if r["last"] else "-"
            print(f"  {label}")
            print(
                f"    {r['model']}: {r['calls']} 次（{status_str}）"
                f" | tokens {r['pt']:,} 入 / {r['ct']:,} 出"
                f" | spend {r['spend']:.4f} | 最近 {last}"
            )
            if r.get("last_error"):
                print(f"      最近错误: {r['last_error']}")

    ref = []
    for p in platforms:
        if p["id"] not in keys:
            continue
        for o in p["offers"]:
            if o.get("status") == "expired" or o.get("paid"):
                continue
            q = o.get("quota") or {}
            if q.get("amount"):
                ref.append(f"  · {p['platform']}: {str(q.get('description', ''))[:60]}")
    if ref:
        print("\n额度参考（registry 静态数据，非实时余量）：")
        print("\n".join(ref))
    return 0