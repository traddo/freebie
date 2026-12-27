#!/usr/bin/env python3
"""构建整合版 registry 数据（维护者发布用，产物走 GitHub Releases）。

registry/platforms/*.json 是唯一数据源；本脚本只做合并与排序，
产出单文件供 `freebie update` 一键拉取。

用法：python3 scripts/build_registry.py [--out dist/freebie-registry.json]
发布：gh release upload registry dist/freebie-registry.json --clobber
"""
from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "dist" / "freebie-registry.json"))
    args = ap.parse_args()

    platforms = []
    for path in sorted((ROOT / "registry" / "platforms").glob("*.json")):
        with open(path, encoding="utf-8") as f:
            platforms.append(json.load(f))
    platforms.sort(key=lambda p: p.get("id", ""))

    data = {
        "generated_at": datetime.date.today().isoformat(),
        "source_repo": "https://github.com/traddo/freebie",
        "count": len(platforms),
        "platforms": platforms,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✅ {out}（{len(platforms)} 个平台，{out.stat().st_size // 1024} KB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())