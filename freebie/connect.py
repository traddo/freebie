"""API Key 连通性探测：CLI 与 Web 共用。"""
from __future__ import annotations

import urllib.error
import urllib.request


def probe_key(platform: dict, entry: dict) -> tuple[bool, str]:
    """探测已保存的 Key。返回 (ok, message)，message 可直接展示给用户。

    按 Base URL 所属协议选择鉴权方式：
    - anthropic 端点：x-api-key + /v1/models
    - gemini 端点：x-goog-api-key + /v1beta/models
    - 其余（openai 兼容）：Bearer + /models
    - rest 专属端点：无法通用探测，提示手动验证
    """
    base = entry.get("base_url")
    if not base:
        return False, "没有 Base URL，请重新 add 或手动编辑 keys.json"
    urls = platform.get("base_urls") or {}
    if urls.get("rest") == base:
        return False, "该平台为 REST 专属接口，暂不支持自动测试，请手动 curl 验证"

    if base == urls.get("anthropic"):
        url = base.rstrip("/") + "/v1/models"
        headers = {"x-api-key": entry["api_key"], "anthropic-version": "2023-06-01"}
    elif base == urls.get("gemini"):
        url = base.rstrip("/") + "/v1beta/models"
        headers = {"x-goog-api-key": entry["api_key"]}
    else:
        url = base.rstrip("/") + "/models"
        headers = {"Authorization": f"Bearer {entry['api_key']}"}

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return True, f"连通正常（HTTP {r.status}）: {url}"
    except urllib.error.HTTPError as e:
        snippet = e.read(200).decode("utf-8", errors="replace")
        return False, f"HTTP {e.code}: {url}\n{snippet}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return False, f"网络错误: {e}"


def default_base_url(platform: dict) -> str | None:
    """按协议优先级选默认 Base URL：openai > anthropic > gemini > 第一个。"""
    urls = platform.get("base_urls") or {}
    for pref in ("openai", "anthropic", "gemini"):
        if pref in urls:
            return urls[pref]
    return next(iter(urls.values()), None)