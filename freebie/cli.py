"""Freebie CLI 子命令实现。"""
from __future__ import annotations

import argparse
import datetime
import os
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import store
from .registry import DEFAULT_REGISTRY_DIR, load_platforms
from .usage import cmd_usage
from .web import STATUS_LABEL, TYPE_LABEL, serve


def _find_platform(platform_id: str, registry_dir) -> dict | None:
    for p in load_platforms(registry_dir):
        if p["id"] == platform_id:
            return p
    return None


def cmd_web(args) -> int:
    serve(args.host, args.port, args.registry)
    return 0


def cmd_list(args) -> int:
    keys = store.load_keys()
    platforms = load_platforms(args.registry)
    for p in platforms:
        mark = "🔑" if p["id"] in keys else "  "
        print(f"{mark} {p['id']:<26} {p['platform']}  [{p['country']}]")
        for o in p["offers"]:
            desc = (o.get("quota") or {}).get("description", "")
            st = STATUS_LABEL.get(o.get("status"), o.get("status"))
            tp = TYPE_LABEL.get(o.get("type"), o.get("type"))
            print(f"     · [{st}] {tp}: {desc[:90]}")
    print(f"\n共 {len(platforms)} 个平台；🔑 = 已接入。add 保存 Key，gen 生成 LiteLLM 配置。")
    return 0


def cmd_add(args) -> int:
    p = _find_platform(args.platform_id, args.registry)
    if not p:
        print(f"未知平台 '{args.platform_id}'，查看: python3 -m freebie list")
        return 1
    print(f"平台: {p['platform']}")
    for o in p["offers"]:
        desc = (o.get("quota") or {}).get("description", "")
        print(f"  · {TYPE_LABEL.get(o.get('type'), o.get('type'))}: {desc}")
    if p.get("homepage"):
        print(f"注册入口: {p['homepage']}")

    api_key = args.key
    if not api_key:
        api_key = input("粘贴 API Key: ").strip()
    if not api_key:
        print("Key 为空，已取消")
        return 1

    base_url = args.base_url
    if not base_url:
        urls = p.get("base_urls") or {}
        for pref in ("openai", "anthropic", "gemini"):
            if pref in urls:
                base_url = urls[pref]
                break
        else:
            base_url = next(iter(urls.values()), None)

    store.save_key(p["id"], api_key, base_url)
    print(f"✅ 已保存到 {store.KEY_FILE}（权限 0600）")
    if base_url:
        print(f"   Base URL: {base_url}")
    print(f"下一步: python3 -m freebie test {p['id']} 测连通性")
    return 0


def cmd_remove(args) -> int:
    if store.remove_key(args.platform_id):
        print(f"已移除 {args.platform_id} 的 Key")
        return 0
    print(f"{args.platform_id} 未接入")
    return 1


def cmd_test(args) -> int:
    p = _find_platform(args.platform_id, args.registry)
    if not p:
        print(f"未知平台 '{args.platform_id}'")
        return 1
    entry = store.load_keys().get(args.platform_id)
    if not entry:
        print(f"{args.platform_id} 未接入，先执行 add")
        return 1
    base = entry.get("base_url")
    if not base:
        print("没有 Base URL，请重新 add 或手动编辑 keys.json")
        return 1

    urls = p.get("base_urls") or {}
    if urls.get("rest") == base:
        print("该平台为 REST 专属接口，暂不支持自动测试，请手动 curl 验证")
        return 1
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
            print(f"✅ 连通正常（HTTP {r.status}）: {url}")
            store.update_entry(
                args.platform_id,
                last_tested_at=datetime.date.today().isoformat(),
                last_test_ok=True,
            )
            return 0
    except urllib.error.HTTPError as e:
        snippet = e.read(200).decode("utf-8", errors="replace")
        print(f"❌ HTTP {e.code}: {url}\n   {snippet}")
        store.update_entry(
            args.platform_id,
            last_tested_at=datetime.date.today().isoformat(),
            last_test_ok=False,
        )
        return 1
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"❌ 网络错误: {e}")
        return 1


def _litellm_proto(base: str, urls: dict) -> str | None:
    """把 Base URL 映射到 LiteLLM 的模型前缀；REST 专属接口返回 None。

    注意：rest 与 openai 共用同一 URL 时（如 Cloudflare）优先按 openai 处理。
    """
    for proto in ("anthropic", "gemini", "openai"):
        if base == urls.get(proto):
            return proto
    if base == urls.get("rest"):
        return None
    return "openai"


def _yq(s) -> str:
    """YAML 双引号字符串转义。"""
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def cmd_gen(args) -> int:
    keys = store.load_keys()
    if not keys:
        print("还没有接入任何平台，先执行: python3 -m freebie add <platform-id>")
        return 1
    store.KEY_DIR.mkdir(parents=True, exist_ok=True)
    platforms = {p["id"]: p for p in load_platforms(args.registry)}

    entries: list[tuple[str, str, str, str]] = []  # (model_name, model, api_key, base)
    notes: list[str] = []
    n_expired = 0
    for pid in sorted(keys):
        entry = keys[pid]
        p = platforms.get(pid)
        if not p:
            notes.append(f"{pid}: registry 中不存在，跳过")
            continue
        urls = p.get("base_urls") or {}
        base = entry.get("base_url") or next(iter(urls.values()), "")
        if not base:
            notes.append(f"{pid}: 无 Base URL，跳过")
            continue
        proto = _litellm_proto(base, urls)
        if proto is None:
            notes.append(f"{pid}: REST 专属接口，LiteLLM 暂不支持直连，跳过")
            continue
        models: list[str] = []
        today = datetime.date.today().isoformat()
        for o in p.get("offers", []):
            if o.get("status") == "expired":
                continue
            vu = o.get("valid_until")
            if vu and vu < today:  # ISO 日期字符串可直接比较
                n_expired += 1
                continue
            for m in o.get("models") or []:
                # "all" 或带说明性括号的不是可枚举模型名
                if m.strip().lower() == "all" or "（" in m or "(" in m:
                    continue
                if m not in models:
                    models.append(m)
        if not models:
            notes.append(f"{pid}: 模型清单未枚举（all），需要在 LiteLLM 配置中手动补充，跳过")
            continue
        for m in models:
            entries.append((m, f"{proto}/{m}", entry["api_key"], base))

    if n_expired:
        notes.append(f"另有 {n_expired} 条优惠因 valid_until 已过期被自动剔除")
    if not entries:
        print("没有可生成的模型条目：")
        for n in notes:
            print(" -", n)
        return 1

    master_key = "sk-freebie-" + secrets.token_hex(16)
    out = Path(args.output)
    lines = [
        "# 由 `python3 -m freebie gen` 生成 —— 勿手动编辑，改 Key/平台后重新 gen",
        "# 同名 model_name 的多条目 = LiteLLM 自动负载均衡 / fallback 渠道池",
        "# ⚠️ 本文件含明文 API Key（已设 0600 权限）：勿提交 git、勿外传",
        f"# 启动: pip install 'litellm[proxy]' && litellm --config {args.output}",
        "model_list:",
    ]
    for model_name, model, api_key, base in entries:
        lines += [
            f"  - model_name: {_yq(model_name)}",
            "    litellm_params:",
            f"      model: {_yq(model)}",
            f"      api_key: {_yq(api_key)}",
            f"      api_base: {_yq(base)}",
        ]
    lines += [
        "",
        "# 路由：渠道失败（429/5xx）自动重试/冷却，同名模型多渠道自动切换",
        "router_settings:",
        "  routing_strategy: simple-shuffle",
        "  cooldown_time: 60",
        "  allowed_fails: 3",
        "# 跨模型 fallback 需人工配置（模型等价无法自动推断），格式示例：",
        "# fallbacks:",
        "#   - model: glm-4.7-flash",
        "#     fallbacks: [\"deepseek-v3\"]",
        "",
        "# 用量落库：litellm>=1.115 数据库功能仅支持 PostgreSQL，改用自定义回调落 JSONL（freebie usage 读取）",
        "# 前提：在仓库根执行 pip install -e .（litellm 进程需能 import freebie 包）",
        "litellm_settings:",
        '  callbacks: ["freebie.litellm_callback.freebie_logger"]',
        "",
        "# 本地网关鉴权：litellm>=1.115 无 master key 拒绝启动；客户端须带此值作 Bearer token",
        "# 注意：重新 gen 会生成新 key，客户端 Authorization 需同步更新",
        "general_settings:",
        f"  master_key: {_yq(master_key)}",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(out, 0o600)
    uniq = len({e[0] for e in entries})
    print(f"✅ 已生成 {out}（{len(entries)} 个渠道、{uniq} 个模型名）")
    for n in notes:
        print(" - 注意:", n)
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(
        prog="python3 -m freebie",
        description="Freebie 羊毛封装器：目录页 / Key 管理 / 连通性测试 / LiteLLM 配置生成",
    )
    sub = ap.add_subparsers(dest="cmd")

    p_web = sub.add_parser("web", help="启动羊毛目录 Web 服务（默认子命令）")
    p_web.add_argument("--host", default="127.0.0.1")
    p_web.add_argument("--port", type=int, default=9527)
    p_web.add_argument("--registry", default=str(DEFAULT_REGISTRY_DIR))

    p_list = sub.add_parser("list", help="列出全部平台与优惠")
    p_list.add_argument("--registry", default=str(DEFAULT_REGISTRY_DIR))

    p_add = sub.add_parser("add", help="保存某平台的 API Key")
    p_add.add_argument("platform_id")
    p_add.add_argument("--key", help="Key（缺省时交互输入）")
    p_add.add_argument("--base-url", dest="base_url", help="覆盖默认 Base URL")
    p_add.add_argument("--registry", default=str(DEFAULT_REGISTRY_DIR))

    p_rm = sub.add_parser("remove", help="移除已保存的 Key")
    p_rm.add_argument("platform_id")

    p_test = sub.add_parser("test", help="测试已保存 Key 的连通性")
    p_test.add_argument("platform_id")
    p_test.add_argument("--registry", default=str(DEFAULT_REGISTRY_DIR))

    p_gen = sub.add_parser("gen", help="生成 LiteLLM 配置（litellm-config.yaml）")
    p_gen.add_argument("--output", default="litellm-config.yaml")
    p_gen.add_argument("--registry", default=str(DEFAULT_REGISTRY_DIR))

    p_usage = sub.add_parser("usage", help="本地用量台账（读用量 JSONL 日志）")
    p_usage.add_argument("--log", default=None, help="JSONL 日志路径（默认 ~/.config/freebie/usage.jsonl）")
    p_usage.add_argument("--days", type=int, default=7, help="聚合最近 N 天（默认 7）")
    p_usage.add_argument("--registry", default=str(DEFAULT_REGISTRY_DIR))

    if not argv:
        argv = ["web"]
    args = ap.parse_args(argv)
    dispatch = {
        "web": cmd_web,
        "list": cmd_list,
        "add": cmd_add,
        "remove": cmd_remove,
        "test": cmd_test,
        "gen": cmd_gen,
        "usage": cmd_usage,
    }
    return dispatch[args.cmd](args)