#!/usr/bin/env python3
"""校验 registry/platforms/*.json：Schema + 文件名与 id 一致 + id 唯一。

本地运行: pip install jsonschema && python3 scripts/validate_registry.py
CI（.github/workflows/registry.yml）使用同一入口，校验失败退出码非 0。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = ROOT / "registry" / "schema" / "freebie.schema.json"
PLATFORM_DIR = ROOT / "registry" / "platforms"


def main() -> int:
    try:
        import jsonschema
    except ImportError:
        print("缺少 jsonschema：pip install jsonschema")
        return 2

    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)

    files = sorted(PLATFORM_DIR.glob("*.json"))
    if not files:
        print("✗ registry/platforms/ 下没有数据文件")
        return 1

    errors: list[str] = []
    seen_ids: dict[str, str] = {}
    for path in files:
        name = path.name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append(f"{name}: JSON 解析失败 -> {e}")
            continue
        for err in validator.iter_errors(data):
            loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
            errors.append(f"{name}: [{loc}] {err.message}")
        pid = data.get("id", "")
        if pid and f"{pid}.json" != name:
            errors.append(f"{name}: 文件名应与 id 一致（应为 {pid}.json）")
        if pid in seen_ids:
            errors.append(f"{name}: id '{pid}' 与 {seen_ids[pid]} 重复")
        seen_ids[pid] = name

    if errors:
        print(f"✗ 发现 {len(errors)} 个问题：")
        for e in errors:
            print(" -", e)
        return 1
    print(f"✓ {len(files)} 个平台文件全部通过校验")
    return 0


if __name__ == "__main__":
    sys.exit(main())