"""API Key 连通性探测：CLI 与 Web 共用。"""
from __future__ import annotations

import urllib.error
import urllib.request


def default_base_url(platform: dict) -> str | None:
    """按协议优先级选默认 Base URL：openai > anthropic > gemini > 第一个。"""
    urls = platform.get("base_urls") or {}
    for pref in ("openai", "anthropic", "gemini"):
        if pref in urls:
            return urls[pref]
    return next(iter(urls.values()), None)


ACCOUNT_PLACEHOLDER = "{account_id}"


def needs_account_id(platform: dict) -> bool:
    """平台的 Base URL 模板是否含 {account_id} 占位符（如 Cloudflare）。"""
    return any(
        ACCOUNT_PLACEHOLDER in u for u in (platform.get("base_urls") or {}).values()
    )


def resolve_base_url(template: str | None, account_id: str | None) -> str | None:
    """把模板中的 {account_id} 占位符替换为实际值；无占位符或未提供 ID 时原样返回。"""
    if not template:
        return None
    if account_id and ACCOUNT_PLACEHOLDER in template:
        return template.replace(ACCOUNT_PLACEHOLDER, account_id.strip())
    return template


def _http_get(url: str, headers: dict) -> tuple[bool, str]:
    """GET 探测。返回 (是否 2xx, 详情文本)。"""
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        snippet = e.read(200).decode("utf-8", errors="replace")
        return False, f"HTTP {e.code}: {snippet}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return False, f"网络错误: {e}"


def probe_key(platform: dict, entry: dict) -> tuple[bool, str]:
    """探测已保存的 Key。返回 (ok, message)，message 可直接展示给用户。

    顺序：① 平台级 verify_url 凭据校验（如 Cloudflare /user/tokens/verify）
    → ② Base URL 占位符检查 → ③ 按协议探测端点（anthropic/gemini/openai 兼容的 /models）。
    verify 通过即视为 Token 有效；其后端点探测失败只作提示（部分端点不支持 /models）。
    """
    api_key = entry.get("api_key", "")
    base = entry.get("base_url")
    urls = platform.get("base_urls") or {}

    verify_note = ""
    if platform.get("verify_url"):
        ok, detail = _http_get(
            platform["verify_url"], {"Authorization": f"Bearer {api_key}"}
        )
        if not ok:
            return False, f"Token 校验失败（verify 端点）: {detail}"
        verify_note = "Token 校验通过（verify 端点）。"

    if not base:
        if verify_note:
            return True, verify_note + "未配置 Base URL，实际调用前请补充"
        return False, "没有 Base URL，请重新 add 或手动编辑 keys.json"
    if "{" in base:
        if verify_note:
            return True, verify_note + f"Base URL 含占位符，实际调用前需替换: {base}"
        if urls.get("rest") == base:
            return False, "该平台为 REST 专属接口且无校验端点，请手动 curl 验证"
        return False, f"Base URL 含占位符: {base}"

    if base == urls.get("anthropic"):
        url = base.rstrip("/") + "/v1/models"
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    elif base == urls.get("gemini"):
        url = base.rstrip("/") + "/v1beta/models"
        headers = {"x-goog-api-key": api_key}
    else:
        url = base.rstrip("/") + "/models"
        headers = {"Authorization": f"Bearer {api_key}"}
    ok, detail = _http_get(url, headers)
    if ok:
        msg = f"连通正常: {detail} ({url})"
        return True, (verify_note + msg) if verify_note else msg
    if verify_note:
        return True, verify_note + f"但端点探测失败: {detail}（可能不支持 /models，不影响 Chat 调用）"
    if urls.get("rest") == base:
        return False, f"该平台为 REST 专属接口，探测失败: {detail}，请手动 curl 验证"
    return False, f"探测失败: {detail} ({url})"