"""Freebie CLI 子命令实现。"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import store
from .connect import default_base_url, needs_account_id, probe_key, resolve_base_url
from .registry import enumerable_models, load_platforms, resolve_registry_dir
from .usage import cmd_usage
from .web import STATUS_LABEL, TYPE_LABEL, serve


def _find_platform(platform_id: str, registry_dir) -> dict | None:
    for p in load_platforms(registry_dir):
        if p["id"] == platform_id:
            return p
    return None


def cmd_web(args) -> int:
    serve(args.host, args.port, resolve_registry_dir(args.registry))
    return 0


def cmd_list(args) -> int:
    keys = store.load_keys()
    platforms = load_platforms(resolve_registry_dir(args.registry))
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
    p = _find_platform(args.platform_id, resolve_registry_dir(args.registry))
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

    base_url = resolve_base_url(args.base_url or default_base_url(p), args.account_id)
    if needs_account_id(p) and base_url and "{" in base_url:
        print("提示: 该平台 URL 含 {account_id} 占位符，可用 --account-id 自动拼接")

    store.save_key(p["id"], api_key, base_url)
    print(f"✅ 已保存到 {store.KEY_FILE}（权限 0600）")
    if base_url:
        print(f"   Base URL: {base_url}")
    print(f"下一步: python3 -m freebie test {p['id']} 测连通性；网页或 freebie models {p['id']} 勾选要用的模型（只收勾选项）")
    return 0


def cmd_remove(args) -> int:
    if store.remove_key(args.platform_id):
        print(f"已移除 {args.platform_id} 的 Key")
        return 0
    print(f"{args.platform_id} 未接入")
    return 1


def cmd_test(args) -> int:
    p = _find_platform(args.platform_id, resolve_registry_dir(args.registry))
    if not p:
        print(f"未知平台 '{args.platform_id}'")
        return 1
    entry = store.load_keys().get(args.platform_id)
    if not entry:
        print(f"{args.platform_id} 未接入，先执行 add")
        return 1
    ok, msg = probe_key(p, entry)
    print(("✅ " if ok else "❌ ") + msg)
    store.update_entry(
        args.platform_id,
        last_tested_at=datetime.date.today().isoformat(),
        last_test_ok=ok,
    )
    return 0 if ok else 1


REGISTRY_URL = (
    "https://github.com/traddo/freebie/releases/download/"
    "registry/freebie-registry.json"
)


def fetch_json(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": "freebie-update"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def cmd_update(args) -> int:
    """拉取维护者发布的 registry 数据到本地缓存；web/CLI 自动优先用缓存。"""
    url = args.url or REGISTRY_URL
    print(f"拉取: {url}")
    try:
        data = fetch_json(url)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        print(f"❌ 拉取失败: {e}")
        print("   也可 git pull 更新（仓库安装方式）；或用 --url 指定其他数据源")
        return 1
    platforms = data.get("platforms") if isinstance(data, dict) else None
    if not isinstance(platforms, list) or not platforms:
        print("❌ 数据格式错误：缺 platforms 列表")
        return 1
    if not all(isinstance(p, dict) and p.get("id") for p in platforms):
        print("❌ 数据格式错误：有条目缺 id")
        return 1
    cache = store.REGISTRY_CACHE_DIR
    cache.mkdir(parents=True, exist_ok=True)
    for old in cache.glob("*.json"):
        old.unlink()  # 整体替换，避免新旧混杂
    for p in platforms:
        (cache / f"{p['id']}.json").write_text(
            json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"✅ 已更新 {len(platforms)} 个平台（数据版本 {data.get('generated_at', '?')}）→ {cache}")
    print("网页与 CLI 将自动使用最新数据；想回退仓库自带版本，删除上述缓存目录即可")
    return 0


def cmd_models(args) -> int:
    """查看 / 设置某平台进 gen 的模型（与网页「模型选择」等价）。"""
    p = _find_platform(args.platform_id, resolve_registry_dir(args.registry))
    if not p:
        print(f"未知平台 '{args.platform_id}'")
        return 1
    available = enumerable_models(p)
    if not args.models:
        entry = store.load_keys().get(args.platform_id) or {}
        cur = entry.get("models") or []
        print(f"可用模型（{len(available)} 个）：")
        for m in available:
            print(f"  [{'✓' if m in cur else ' '}] {m}")
        print(f"当前勾选：{'、'.join(cur) if cur else '（无——gen 会跳过该平台）'}")
        return 0
    if args.platform_id not in store.load_keys():
        print("该平台未接入，先执行 add")
        return 1
    bad = [m for m in args.models if m not in available]
    if bad:
        print(f"以下模型不在免费清单中：{'、'.join(bad)}")
        return 1
    store.update_entry(args.platform_id, models=list(args.models))
    print(f"✅ 已勾选 {len(args.models)} 个模型：{'、'.join(args.models)}")
    return 0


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
    platforms = {p["id"]: p for p in load_platforms(resolve_registry_dir(args.registry))}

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
        if "{" in base:
            notes.append(f"{pid}: Base URL 含占位符，先用 add --base-url 填完整地址，跳过")
            continue
        proto = _litellm_proto(base, urls)
        if proto is None:
            notes.append(f"{pid}: REST 专属接口，LiteLLM 暂不支持直连，跳过")
            continue
        today = datetime.date.today().isoformat()
        for o in p.get("offers", []):
            vu = o.get("valid_until")
            if o.get("status") != "expired" and vu and vu < today:  # ISO 日期字符串可直接比较
                n_expired += 1
        available = enumerable_models(p, today)
        if not available:
            notes.append(f"{pid}: 模型清单未枚举（all），需要在 LiteLLM 配置中手动补充，跳过")
            continue
        sel = entry.get("models") or []  # 模型选择（网页勾选 / freebie models）；未选=不收录
        if not sel:
            notes.append(f"{pid}: 未选择模型（网页勾选或 freebie models {pid}），跳过")
            continue
        models = [m for m in available if m in set(sel)]
        if not models:
            notes.append(f"{pid}: 勾选的模型均不可用（已过期或未枚举），跳过")
            continue
        notes.append(f"{pid}: 按勾选使用 {len(models)} 个模型")
        for m in models:
            entries.append((m, f"{proto}/{m}", entry["api_key"], base))

    if n_expired:
        notes.append(f"另有 {n_expired} 条优惠因 valid_until 已过期被自动剔除")
    if not entries:
        print("没有可生成的模型条目：")
        for n in notes:
            print(" -", n)
        return 1

    alias = (getattr(args, "alias", "freebie") or "").strip()
    alias_entries = (
        [(alias, model, api_key, base) for _, model, api_key, base in entries]
        if alias
        else []
    )

    if getattr(args, "random_key", False):
        master_key = "sk-freebie-" + secrets.token_hex(16)  # 对外暴露时用
    else:
        master_key = "sk-freebie-local"  # 固定本地 key：litellm≥1.115 无 master_key 拒绝启动（上游硬门禁）
    out = Path(args.output)

    def entry_block(model_name, model, api_key, base):
        return [
            f"  - model_name: {_yq(model_name)}",
            "    litellm_params:",
            f"      model: {_yq(model)}",
            f"      api_key: {_yq(api_key)}",
            f"      api_base: {_yq(base)}",
        ]

    lines = [
        "# 由 `python3 -m freebie gen` 生成 —— 勿手动编辑，改 Key/平台后重新 gen",
        "# 同名 model_name 的多条目 = LiteLLM 自动负载均衡 / fallback 渠道池",
    ]
    if alias_entries:
        lines.append(
            f"# 统一模型名 '{alias}'：客户端 model 传 '{alias}' 即用全部勾选渠道池"
            "（gen --alias 改名，传空串关闭）"
        )
    lines += [
        "# ⚠️ 本文件含明文 API Key（已设 0600 权限）：勿提交 git、勿外传",
        f"# 启动: pip install 'litellm[proxy]' && litellm --config {args.output}",
        "model_list:",
    ]
    for e in entries:
        lines += entry_block(*e)
    if alias_entries:
        lines.append(
            f"  # ↓ '{alias}' 统一模型名渠道池（与上方渠道相同，客户端只需传 '{alias}'）"
        )
        for e in alias_entries:
            lines += entry_block(*e)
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
        "# 本地网关鉴权：litellm>=1.115 无 master_key 拒绝启动（上游硬性门禁，无法关闭），非 freebie 添加",
        "# 默认固定 sk-freebie-local（客户端零配置）；建议 proxy 绑定 --host 127.0.0.1 仅本机可达",
        "# 对外暴露请 gen --random-key 重新生成，并同步客户端 Authorization",
        "general_settings:",
        f"  master_key: {_yq(master_key)}",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(out, 0o600)
    uniq = len({e[0] for e in entries})
    msg = f"✅ 已生成 {out}（{len(entries)} 个渠道、{uniq} 个模型名）"
    if alias_entries:
        msg += f"；统一模型名 '{alias}' 池 {len(alias_entries)} 条"
    print(msg)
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
    p_web.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_list = sub.add_parser("list", help="列出全部平台与优惠")
    p_list.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_add = sub.add_parser("add", help="保存某平台的 API Key")
    p_add.add_argument("platform_id")
    p_add.add_argument("--key", help="Key（缺省时交互输入）")
    p_add.add_argument("--base-url", dest="base_url", help="覆盖默认 Base URL")
    p_add.add_argument("--account-id", dest="account_id", help="Account ID（自动拼接 URL 中的 {account_id} 占位符）")
    p_add.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_rm = sub.add_parser("remove", help="移除已保存的 Key")
    p_rm.add_argument("platform_id")

    p_test = sub.add_parser("test", help="测试已保存 Key 的连通性")
    p_test.add_argument("platform_id")
    p_test.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_mod = sub.add_parser("models", help="查看/设置进 gen 的模型（与网页「模型选择」等价）")
    p_mod.add_argument("platform_id")
    p_mod.add_argument("models", nargs="*", help="模型名；缺省 = 列出可用模型与当前勾选")
    p_mod.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_gen = sub.add_parser("gen", help="生成 LiteLLM 配置（litellm-config.yaml）")
    p_gen.add_argument("--output", default="litellm-config.yaml")
    p_gen.add_argument("--alias", default="freebie", help="统一模型名（客户端 model 参数），全部勾选渠道在该名下组成池；空串关闭")
    p_gen.add_argument("--random-key", dest="random_key", action="store_true", help="生成随机 master_key（对外暴露时用；默认固定 sk-freebie-local）")
    p_gen.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_usage = sub.add_parser("usage", help="本地用量台账（读用量 JSONL 日志）")
    p_usage.add_argument("--log", default=None, help="JSONL 日志路径（默认 ~/.config/freebie/usage.jsonl）")
    p_usage.add_argument("--days", type=int, default=7, help="聚合最近 N 天（默认 7）")
    p_usage.add_argument("--registry", default=None, help="registry 数据目录（默认：freebie update 缓存优先，否则仓库自带）")

    p_up = sub.add_parser(
        "update", help="拉取维护者发布的最新羊毛数据（GitHub Releases → 本地缓存）"
    )
    p_up.add_argument("--url", default=None, help="数据 URL（默认官方 Releases 地址）")

    if not argv:
        argv = ["web"]
    args = ap.parse_args(argv)
    dispatch = {
        "web": cmd_web,
        "list": cmd_list,
        "add": cmd_add,
        "remove": cmd_remove,
        "test": cmd_test,
        "models": cmd_models,
        "gen": cmd_gen,
        "usage": cmd_usage,
        "update": cmd_update,
    }
    return dispatch[args.cmd](args)