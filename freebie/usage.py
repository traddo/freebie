"""freebie usage — 本地用量台账（token 型"自累计"温度计）。

读 LiteLLM 的 spend 数据库（LiteLLM_SpendLogs 表，定义见 litellm/proxy/schema.prisma），
按平台与模型聚合调用/token/花费，并对照 registry 静态额度。
零依赖（stdlib sqlite3）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import store
from .registry import load_platforms

DEFAULT_DB = store.KEY_DIR / "litellm-usage.db"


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


def aggregate(db_path, days: int = 7) -> list[dict] | None:
    """聚合 spend 日志。库不存在返回 None；否则返回按调用数降序的聚合行。"""
    db_path = Path(db_path)
    if not db_path.exists():
        return None
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """SELECT api_base, model_group, model, status,
                      prompt_tokens, completion_tokens, total_tokens, spend, startTime
               FROM LiteLLM_SpendLogs"""
        ).fetchall()
    finally:
        con.close()

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    agg: dict[tuple[str, str], dict] = {}
    for r in rows:
        ts = _parse_ts(r["startTime"])
        if ts and ts < cutoff:
            continue
        key = ((r["api_base"] or "").rstrip("/"), r["model_group"] or r["model"] or "?")
        a = agg.setdefault(
            key,
            {"calls": 0, "statuses": {}, "pt": 0, "ct": 0, "tokens": 0, "spend": 0.0, "last": None},
        )
        a["calls"] += 1
        st = r["status"] or "unknown"
        a["statuses"][st] = a["statuses"].get(st, 0) + 1
        a["pt"] += r["prompt_tokens"] or 0
        a["ct"] += r["completion_tokens"] or 0
        a["tokens"] += r["total_tokens"] or 0
        a["spend"] += float(r["spend"] or 0)
        if ts and (a["last"] is None or ts > a["last"]):
            a["last"] = ts

    out = [{"api_base": base, "model": model, **a} for (base, model), a in agg.items()]
    out.sort(key=lambda x: (-x["calls"], x["model"]))
    return out


def cmd_usage(args) -> int:
    db = Path(args.db) if args.db else DEFAULT_DB
    rows = aggregate(db, days=args.days)
    if rows is None:
        print(f"未找到数据库：{db}")
        print("请先启动 litellm（freebie gen 生成的配置已内置 database_url），产生请求后即有用量。")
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

    print(f"用量聚合（近 {args.days} 天 · {db}）")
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