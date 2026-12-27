"""本地 Key 存储：~/.config/freebie/keys.json（目录 0700 / 文件 0600）。

注意：明文存储，仅靠文件权限保护（未加密）。免费档平台的 Key 敏感度较低，
但仍属凭据；后续可升级为系统钥匙串（keyring）。
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

KEY_DIR = Path.home() / ".config" / "freebie"
KEY_FILE = KEY_DIR / "keys.json"
REGISTRY_CACHE_DIR = KEY_DIR / "registry"  # freebie update 本地缓存（优先于仓库自带数据）


def load_keys() -> dict:
    try:
        with open(KEY_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _write(keys: dict) -> None:
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(KEY_DIR, 0o700)
    tmp = KEY_DIR / "keys.json.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(keys, f, ensure_ascii=False, indent=2)
    os.replace(tmp, KEY_FILE)
    os.chmod(KEY_FILE, 0o600)


def save_key(platform_id: str, api_key: str, base_url: str | None = None) -> dict:
    keys = load_keys()
    entry = keys.get(platform_id, {})
    entry["api_key"] = api_key
    entry.setdefault("added_at", datetime.date.today().isoformat())
    if base_url:
        entry["base_url"] = base_url
    keys[platform_id] = entry
    _write(keys)
    return entry


def update_entry(platform_id: str, **fields) -> None:
    keys = load_keys()
    if platform_id in keys:
        keys[platform_id].update(fields)
        _write(keys)


def remove_key(platform_id: str) -> bool:
    keys = load_keys()
    if platform_id in keys:
        del keys[platform_id]
        _write(keys)
        return True
    return False