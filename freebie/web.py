"""Freebie 羊毛目录 Web 服务（零依赖，仅标准库）。

- GET /               平台羊毛目录页（服务端渲染）
- GET /api/platforms  结构化数据 JSON
"""
from __future__ import annotations

import datetime
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import store
from .connect import default_base_url, needs_account_id, probe_key, resolve_base_url
from .registry import DEFAULT_REGISTRY_DIR, STATUS_RANK, enumerable_models, load_platforms

TYPE_LABEL = {
    "free_tier": "长期免费",
    "daily_reset": "每日重置",
    "new_user_credits": "新客赠送",
    "limited_promo": "限时活动",
    "discount": "折扣",
}
STATUS_LABEL = {"active": "有效", "unverified": "未核实", "expired": "已退役"}
CONF_LABEL = {"high": "官方确认", "medium": "第三方来源", "low": "存疑"}
RESET_LABEL = {"none": "不重置", "daily": "每日重置", "monthly": "每月重置"}

CSS = """
:root{--bg:#f5f6f8;--card:#fff;--line:#e3e6ea;--txt:#1c2126;--sub:#5b6570;--acc:#0b6bcb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
.wrap{max-width:960px;margin:0 auto;padding:24px 16px 64px}
header h1{margin:0 0 4px;font-size:26px}
header p.sub{margin:0 0 16px;color:var(--sub);font-size:13px}
.banner{background:#fff8e6;border:1px solid #f0e0b0;border-radius:8px;padding:10px 14px;font-size:13px;color:#7a6520;margin-bottom:16px}
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:18px;position:sticky;top:0;background:var(--bg);padding:10px 0;z-index:5}
.toolbar input[type=search]{flex:1;min-width:200px;padding:8px 12px;border:1px solid var(--line);border-radius:8px;font-size:14px}
.toolbar select{padding:8px;border:1px solid var(--line);border-radius:8px;background:#fff}
.toolbar label{font-size:13px;color:var(--sub);white-space:nowrap}
#count{font-size:13px;color:var(--sub);margin-left:auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:14px}
.card.is-expired{opacity:.6}
.card-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px}
.card-head h2{margin:0;font-size:18px}
.badges{display:flex;gap:6px;flex-wrap:wrap}
.badge{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--line);background:#f0f2f4;color:var(--sub)}
.badge.cn{background:#fdecec;border-color:#f5c2c2;color:#b03a3a}
.badge.intl{background:#e8f1fd;border-color:#bcd4f0;color:#2b5fa8}
.badge.paid{background:#fff0f0;border-color:#e5b8b8;color:#b03a3a}
.st-active{background:#e7f6ec;border-color:#bfe3c9;color:#1e7a3c}
.st-unverified{background:#fff4e0;border-color:#f0d9a8;color:#8a6d1a}
.st-expired{background:#eee;border-color:#ddd;color:#888}
.conf-high{border-color:#bfe3c9;color:#1e7a3c;background:#fff}
.conf-medium{border-color:#f0d9a8;color:#8a6d1a;background:#fff}
.conf-low{border-color:#e5b8b8;color:#b03a3a;background:#fff}
.actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
.btn{display:inline-block;padding:6px 14px;border-radius:8px;border:1px solid var(--acc);background:var(--acc);color:#fff;text-decoration:none;font-size:14px;cursor:pointer}
.btn.ghost{background:#fff;color:var(--acc)}
.baseurl{font-size:12px;color:var(--sub);margin:4px 0;word-break:break-all}
.baseurl code{background:#f0f2f4;padding:1px 6px;border-radius:6px}
.proto{display:inline-block;min-width:52px;font-size:11px;color:var(--sub)}
.reqs{font-size:13px;color:var(--sub);margin:6px 0}
.tag{display:inline-block;background:#f0f2f4;border:1px solid var(--line);border-radius:6px;padding:0 8px;font-size:12px;margin-right:4px}
.offer{border-top:1px dashed var(--line);padding:12px 0 4px;margin-top:12px}
.offer-head{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px}
.offer-head strong{font-size:14px}
.chips{margin:6px 0}
.chip{display:inline-block;background:#f0f4fa;border:1px solid #d8e2f0;color:#33507a;border-radius:6px;padding:0 8px;font-size:12px;margin:2px 4px 2px 0}
.limits{font-size:13px;color:var(--sub)}
details{margin:6px 0;font-size:13px}
summary{cursor:pointer;color:var(--acc)}
details ul{margin:6px 0;padding-left:20px;color:var(--sub)}
details.api{margin-top:10px}
details.api summary{color:var(--sub)}
details.api code{background:#f0f2f4;padding:1px 6px;border-radius:6px;font-size:12px;word-break:break-all}
.src{font-size:12px;color:var(--sub);margin-top:6px;word-break:break-all}
.src a{color:var(--acc)}
.connect{display:flex;gap:8px;align-items:center;margin:10px 0;flex-wrap:wrap}
.connect .key-input{flex:1;min-width:200px;padding:6px 10px;border:1px solid var(--line);border-radius:8px;font-size:13px}
.connect .base-input{flex:0.7;min-width:150px;padding:6px 10px;border:1px solid var(--line);border-radius:8px;font-size:12px}
.conn-status{font-size:12px;color:var(--sub);word-break:break-all}
.conn-status.ok{color:#1e7a3c}
.conn-status.err{color:#b03a3a}
.note{font-size:12px;color:var(--sub);background:#f8f9fb;border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-top:8px}
.steps{background:#eef4fd;border:1px solid #c9dcf5;border-radius:8px;padding:10px 14px;font-size:13px;color:#33507a;margin-bottom:12px}
.steps b{color:#1c2126}
.steps ol{margin:6px 0 0;padding-left:20px}
.steps li{margin:3px 0}
.steps code{background:#fff;border:1px solid #d8e2f0;border-radius:4px;padding:0 4px;font-size:12px}
.guide{font-size:13px;color:var(--sub);margin:8px 0 2px}
.guide b{color:var(--txt)}
.models{display:none;border-top:1px dashed var(--line);margin-top:12px;padding-top:10px}
.models.show{display:block}
.models-head{font-size:13px;font-weight:600;margin-bottom:6px}
.models-head .hint{font-weight:400;color:var(--sub);font-size:12px}
.m-item{display:inline-flex;align-items:center;gap:5px;margin:2px 8px 2px 0;font-size:13px;background:#f8f9fb;border:1px solid var(--line);border-radius:6px;padding:3px 9px;cursor:pointer}
.guide code{background:#f0f2f4;padding:1px 6px;border-radius:6px;font-size:12px}
details.rekey{margin:6px 0}
details.rekey summary{color:var(--sub)}
footer code{background:#f0f2f4;padding:0 4px;border-radius:4px}
footer{color:var(--sub);font-size:12px;margin-top:24px;text-align:center}
footer a{color:var(--acc)}
"""

JS = """
const q = document.getElementById('q');
const cs = document.getElementById('country');
const hx = document.getElementById('hideExpired');
const hp = document.getElementById('hidePaid');
const ct = document.getElementById('count');
const cards = Array.from(document.querySelectorAll('.card'));
function apply() {
  const t = q.value.trim().toLowerCase();
  let n = 0;
  for (const card of cards) {
    const cardHidden = hx.checked && card.dataset.status === 'expired';
    let visible = 0;
    for (const off of card.querySelectorAll('.offer')) {
      const hide = hp.checked && off.dataset.paid === '1';
      off.style.display = hide ? 'none' : '';
      if (!hide) visible++;
    }
    const show = !cardHidden && visible > 0
      && (!t || card.dataset.search.includes(t))
      && (!cs.value || card.dataset.country === cs.value);
    card.style.display = show ? '' : 'none';
    if (show) n++;
  }
  ct.textContent = '显示 ' + n + ' / ' + cards.length;
}
q.addEventListener('input', apply);
cs.addEventListener('change', apply);
hx.addEventListener('change', apply);
hp.addEventListener('change', apply);
for (const b of document.querySelectorAll('button.copy')) {
  b.addEventListener('click', () => {
    navigator.clipboard.writeText(b.dataset.url).then(() => {
      const old = b.textContent;
      b.textContent = '已复制';
      setTimeout(() => { b.textContent = old; }, 1200);
    });
  });
}
function markConnected(card) {
  const b = card.querySelector('.badges');
  if (b && !b.querySelector('.conned')) {
    const s = document.createElement('span');
    s.className = 'badge st-active conned';
    s.textContent = '🔑 已接入';
    b.appendChild(s);
  }
  const ms = card.querySelector('.models');
  if (ms) ms.classList.add('show');
}
async function postJSON(url, body) {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return r.json();
}
document.addEventListener('click', async (ev) => {
  const btn = ev.target.closest('button[data-act]');
  if (!btn) return;
  const card = btn.closest('.card');
  const pid = card.dataset.pid;
  const status = card.querySelector('.conn-status');
  status.className = 'conn-status';
  if (btn.dataset.act === 'save') {
    const input = card.querySelector('.key-input');
    const api_key = input.value.trim();
    if (!api_key) { status.textContent = '请先粘贴 Key'; status.className = 'conn-status err'; return; }
    status.textContent = '保存中…';
    try {
      const extra = card.querySelector('.base-input').value.trim();
      const body = { platform_id: pid, api_key };
      if (card.dataset.needsAccount === '1') { if (extra) body.account_id = extra; }
      else if (extra) body.base_url = extra;
      const j = await postJSON('/api/keys', body);
      status.textContent = j.message || '';
      status.className = 'conn-status ' + (j.ok ? 'ok' : 'err');
      if (j.ok) { input.value = ''; markConnected(card); }
    } catch (e) { status.textContent = '请求失败: ' + e; status.className = 'conn-status err'; }
  } else if (btn.dataset.act === 'test') {
    status.textContent = '测试中…';
    try {
      const j = await postJSON('/api/test', { platform_id: pid });
      status.textContent = j.message || '';
      status.className = 'conn-status ' + (j.ok ? 'ok' : 'err');
    } catch (e) { status.textContent = '请求失败: ' + e; status.className = 'conn-status err'; }
  } else if (btn.dataset.act === 'savemodels') {
    const ms = card.querySelector('.m-status');
    const checked = Array.from(card.querySelectorAll('.models input[type=checkbox]:checked')).map(i => i.value);
    if (!checked.length) { ms.textContent = '请至少勾选一个模型'; ms.className = 'conn-status err'; return; }
    ms.textContent = '保存中…'; ms.className = 'conn-status';
    try {
      const j = await postJSON('/api/models', { platform_id: pid, models: checked });
      ms.textContent = j.message || '';
      ms.className = 'conn-status ' + (j.ok ? 'ok' : 'err');
    } catch (e) { ms.textContent = '请求失败: ' + e; ms.className = 'conn-status err'; }
  }
});
async function refreshKeys() {
  try {
    const r = await fetch('/api/keys');
    const list = await r.json();
    for (const it of list) {
      const card = document.querySelector('.card[data-pid="' + it.platform_id + '"]');
      if (!card) continue;
      markConnected(card);
      if (it.models && it.models.length) {
        const sel = new Set(it.models);
        for (const cb of card.querySelectorAll('.models input[type=checkbox]')) cb.checked = sel.has(cb.value);
      }
      if (it.last_tested_at) {
        const st = card.querySelector('.conn-status');
        st.textContent = (it.last_test_ok ? '✅' : '❌') + ' 最近测试 ' + it.last_tested_at;
        st.className = 'conn-status ' + (it.last_test_ok ? 'ok' : 'err');
      }
    }
  } catch (e) { /* 忽略 */ }
}
apply();
refreshKeys();
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def _render_offer(offer: dict) -> str:
    otype = offer.get("type", "")
    status = offer.get("status", "")
    conf = offer.get("confidence", "")
    quota = offer.get("quota", {}) or {}
    limits = offer.get("rate_limits", {}) or {}
    paid = bool(offer.get("paid"))
    paid_badge = '<span class="badge paid">收费</span>' if paid else ""

    bits = []
    if limits.get("rpm"):
        bits.append(f"{limits['rpm']} RPM")
    if limits.get("rpd"):
        bits.append(f"{limits['rpd']} 请求/天")
    if limits.get("notes"):
        bits.append(esc(limits["notes"]))
    limits_html = f'<div class="limits">限速：{"；".join(bits)}</div>' if bits else ""

    facts = []
    if offer.get("valid_until"):
        facts.append(f"到期 {esc(offer['valid_until'])}")
    reset = offer.get("reset", "none")
    if reset and reset != "none":
        facts.append(RESET_LABEL.get(reset, reset))
    facts_html = f'<div class="limits">{" · ".join(facts)}</div>' if facts else ""

    pitfalls = offer.get("pitfalls") or []
    pit_html = ""
    if pitfalls:
        items = "".join(f"<li>{esc(p)}</li>" for p in pitfalls)
        pit_html = f"<details><summary>坑点（{len(pitfalls)}）</summary><ul>{items}</ul></details>"

    chips = "".join(f'<span class="chip">{esc(m)}</span>' for m in (offer.get("models") or []))

    src = offer.get("source_url", "")
    src_html = ""
    if src:
        verified = "已实测" if offer.get("verified") else "未实测"
        src_html = (
            f'<div class="src">来源：<a href="{esc(src)}" target="_blank" rel="noopener">{esc(src)}</a>'
            f' · 查证于 {esc(offer.get("source_date", "?"))}'
            f' · {esc(CONF_LABEL.get(conf, conf))} · {verified}</div>'
        )

    return f"""
    <div class="offer" data-paid="{'1' if paid else '0'}">
      <div class="offer-head">
        <span class="badge type">{esc(TYPE_LABEL.get(otype, otype))}</span>
        <span class="badge st-{esc(status)}">{esc(STATUS_LABEL.get(status, status))}</span>
        {paid_badge}
        <strong>{esc(quota.get("description", ""))}</strong>
      </div>
      <div class="chips">{chips}</div>
      {facts_html}
      {limits_html}
      {pit_html}
      {src_html}
    </div>"""


def _render_platform(p: dict, connected: dict | None = None) -> str:
    offers = p.get("offers", [])
    offers_html = "".join(_render_offer(o) for o in offers)

    best = min((STATUS_RANK.get(o.get("status"), 3) for o in offers), default=3)
    best_status = {v: k for k, v in STATUS_RANK.items()}.get(best, "unknown")

    req = p.get("registration", {}) or {}
    tags = []
    if req.get("requires_phone"):
        tags.append("手机号")
    if req.get("requires_realname"):
        tags.append("实名")
    if req.get("requires_card"):
        tags.append("绑卡")
    if req.get("new_users_only"):
        tags.append("限新用户")
    tags_html = "".join(f'<span class="tag">{esc(t)}</span>' for t in tags)

    base_html = ""
    for proto, url in (p.get("base_urls") or {}).items():
        base_html += (
            f'<div class="baseurl"><span class="proto">{esc(proto)}</span> '
            f'<code>{esc(url)}</code> '
            f'<button class="btn ghost copy" data-url="{esc(url)}">复制</button></div>'
        )
    api_html = ""
    if base_html:
        api_html = (
            '<details class="api"><summary>API 接入信息（注册拿到 Key 后使用）</summary>'
            + base_html
            + f'<div class="limits">CLI 接入：<code>python3 -m freebie add {esc(p.get("id", ""))}</code>'
            " → <code>test</code> → <code>gen</code></div></details>"
        )

    notes = []
    if req.get("region_restriction"):
        notes.append(f"地域限制：{esc(req['region_restriction'])}")
    if req.get("notes"):
        notes.append(f"备注：{esc(req['notes'])}")
    notes_html = f'<div class="note">{"<br>".join(notes)}</div>' if notes else ""

    homepage = p.get("homepage", "")
    reg_btn = (
        f'<a class="btn" href="{esc(homepage)}" target="_blank" rel="noopener">前往注册 ↗</a>'
        if homepage
        else ""
    )

    models_all = " ".join(m for o in offers for m in (o.get("models") or []))
    search = esc(f'{p.get("id", "")} {p.get("platform", "")} {models_all}').lower()

    is_cn = p.get("country") == "CN"
    country_cls = "cn" if is_cn else "intl"
    country_label = "国内" if is_cn else "海外"
    expired_cls = " is-expired" if best_status == "expired" else ""

    conned = (
        '<span class="badge st-active conned">🔑 已接入</span>'
        if connected and p.get("id") in connected
        else ""
    )
    needs_acct = needs_account_id(p)
    acct_ph = "Account ID（自动拼接 URL）" if needs_acct else "Base URL 覆盖（可选）"
    entry = (connected or {}).get(p.get("id"))
    tested_ok = bool(entry and entry.get("last_test_ok"))
    tested_at = (entry or {}).get("last_tested_at")

    if entry and tested_ok:
        # 已接入且测试通过：不再展示注册/填 Key 流程，模型选择是主操作
        reg_btn = ""
        test_badge = '<span class="badge st-active">✅ 测试通过</span>'
        guide = (
            '<div class="guide">已接入且测试通过——勾选下方「模型选择」保存后，'
            "命令行运行 <code>freebie gen</code> 生成网关配置即可使用。</div>"
        )
        connect_html = f"""
    <details class="rekey"><summary>更换 Key / 重新接入</summary>
      <div class="connect">
        <input type="password" class="key-input" placeholder="粘贴新 API Key（覆盖旧值）">
        <input type="text" class="base-input" placeholder="{acct_ph}">
        <button class="btn" data-act="save">保存</button>
        <button class="btn ghost" data-act="test">测试</button>
        <span class="conn-status ok">✅ 测试通过（{esc(tested_at)}）</span>
      </div>
    </details>"""
    else:
        test_badge = ""
        if entry:
            guide = (
                '<div class="guide">Key 已保存。点「测试」验证连通性，通过后勾选下方模型并保存。</div>'
            )
            status_init = (
                f'<span class="conn-status err">❌ 最近测试 {esc(tested_at)}</span>'
                if tested_at
                else '<span class="conn-status"></span>'
            )
        elif needs_acct:
            guide = (
                '<div class="guide">需要填写：<b>API Key</b>（第一个输入框）+ <b>Account ID</b>'
                "（第二个输入框，平台控制台首页可找到）——URL 由 Freebie 自动拼接；Key 仅存本机。</div>"
            )
            status_init = '<span class="conn-status"></span>'
        else:
            guide = (
                '<div class="guide">需要填写：<b>API Key</b>（下面第一个输入框即可，Base URL 自动用平台默认值）；'
                "Key 仅存本机（~/.config/freebie，权限 0600），不会上传。</div>"
            )
            status_init = '<span class="conn-status"></span>'
        connect_html = f"""
    <div class="connect">
      <input type="password" class="key-input" placeholder="粘贴 API Key（仅存本机 ~/.config/freebie）">
      <input type="text" class="base-input" placeholder="{acct_ph}">
      <button class="btn" data-act="save">保存</button>
      <button class="btn ghost" data-act="test">测试</button>
      {status_init}
    </div>"""

    sel = set((entry or {}).get("models") or [])
    models_list = enumerable_models(p)
    models_html = ""
    if models_list:
        boxes = "".join(
            f'<label class="m-item"><input type="checkbox" value="{esc(m)}"'
            f'{" checked" if m in sel else ""}> {esc(m)}</label>'
            for m in models_list
        )
        models_html = f"""
    <div class="models{' show' if entry else ''}">
      <div class="models-head">模型选择 <span class="hint">勾选你要用的模型（默认全不勾，未勾选的平台不会进配置）；保存后在命令行运行 freebie gen 生成网关配置</span></div>
      {boxes}
      <div class="actions"><button class="btn ghost" data-act="savemodels">保存模型选择</button><span class="m-status conn-status"></span></div>
    </div>"""
    return f"""
  <section class="card{expired_cls}" data-country="{esc(p.get('country', ''))}" data-status="{best_status}" data-pid="{esc(p.get('id', ''))}" data-needs-account="{1 if needs_acct else 0}" data-search="{search}">
    <div class="card-head">
      <h2>{esc(p.get("platform", p.get("id", "")))}</h2>
      <div class="badges">
        <span class="badge {country_cls}">{country_label}</span>
        <span class="badge st-{best_status}">{STATUS_LABEL.get(best_status, best_status)}</span>
        {conned}{test_badge}
      </div>
    </div>
    <div class="actions">{reg_btn}</div>
    {guide}
    {connect_html}
    {f'<div class="reqs">注册要求：{tags_html}</div>' if tags_html else ""}
    {notes_html}
    {offers_html}
    {models_html}
    {api_html}
  </section>"""


def render_page(platforms: list[dict], connected: dict | None = None) -> str:
    cards = "".join(_render_platform(p, connected) for p in platforms)
    n_offers = sum(len(p.get("offers", [])) for p in platforms)
    stat = {"active": 0, "unverified": 0, "expired": 0}
    n_verified = 0
    for p in platforms:
        for o in p.get("offers", []):
            if o.get("status") in stat:
                stat[o["status"]] += 1
            if o.get("verified"):
                n_verified += 1
    latest = max((p.get("updated_at", "") for p in platforms), default="")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Freebie · 羊毛目录</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>🐑 Freebie 羊毛目录</h1>
    <p class="sub">各大模型平台免费 / 优惠额度一览 · 共 {len(platforms)} 个平台、{n_offers} 条优惠（{stat['active']} 有效 / {stat['unverified']} 未核实 / {stat['expired']} 已退役）<br>
    排序：免费可用 → 付费可用 → 已退役；组内按 有效 &gt; 未核实、官方确认 &gt; 第三方 &gt; 存疑、已实测优先</p>
  </header>
  <div class="steps">📖 <b>使用流程</b>（全程在本页自助完成）：
    <ol>
      <li><b>注册</b>：点卡片上「前往注册」去平台官网（是否需手机号/实名/绑卡卡片已标注），在控制台生成 API Key</li>
      <li><b>填写保存</b>：把 Key 粘贴进卡片输入框（个别平台还需 Account ID），点「保存」——仅存本机，不上传</li>
      <li><b>测试</b>：点「测试」，显示 ✅ 即接入成功</li>
      <li><b>选模型·生成配置</b>：在卡片「模型选择」勾选要用的模型并保存，然后命令行 <code>freebie gen</code> 生成网关配置，<code>litellm --config litellm-config.yaml</code> 启动；Agent/Bot 指向网关，model 传 <code>freebie</code> 即可（也可传具体模型名）</li>
    </ol>
  </div>
  <div class="banner">⚠️ 羊毛活动变化快：{len(platforms)} 个平台中已有 {n_verified} 条优惠经实测验证，其余请以平台实时页面为准；每条数据附来源链接与查证日期（{esc(latest)}）。</div>
  <div class="toolbar">
    <input id="q" type="search" placeholder="搜索平台 / 模型 / id…">
    <select id="country">
      <option value="">全部地区</option>
      <option value="CN">国内</option>
      <option value="INTL">海外</option>
    </select>
    <label><input type="checkbox" id="hideExpired"> 隐藏已退役</label>
    <label><input type="checkbox" id="hidePaid"> 隐藏收费服务</label>
    <span id="count"></span>
  </div>
  {cards}
  <footer>Freebie · 数据由维护者维护并发布：仓库自带 + GitHub Releases（<code>freebie update</code> 拉取最新，缓存优先）· Schema：registry/schema/freebie.schema.json · API：<a href="/api/platforms">/api/platforms</a></footer>
</div>
<script>{JS}</script>
</body>
</html>"""


def _keys_overview() -> list[dict]:
    """已接入平台列表（Key 只回传掩码，绝不回传全文）。"""
    out = []
    for pid, e in sorted(store.load_keys().items()):
        k = e.get("api_key", "")
        masked = (k[:6] + "…" + k[-4:]) if len(k) > 12 else "***"
        out.append(
            {
                "platform_id": pid,
                "masked_key": masked,
                "base_url": e.get("base_url"),
                "added_at": e.get("added_at"),
                "last_tested_at": e.get("last_tested_at"),
                "last_test_ok": e.get("last_test_ok"),
                "models": e.get("models"),
            }
        )
    return out


class Handler(BaseHTTPRequestHandler):
    registry_dir = DEFAULT_REGISTRY_DIR

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            body = render_page(
                load_platforms(self.registry_dir), store.load_keys()
            ).encode("utf-8")
            self._respond(200, "text/html; charset=utf-8", body)
        elif path == "/api/platforms":
            body = json.dumps(
                load_platforms(self.registry_dir), ensure_ascii=False, indent=2
            ).encode("utf-8")
            self._respond(200, "application/json; charset=utf-8", body)
        elif path == "/api/keys":
            body = json.dumps(_keys_overview(), ensure_ascii=False).encode("utf-8")
            self._respond(200, "application/json; charset=utf-8", body)
        else:
            self._respond(404, "text/plain; charset=utf-8", b"404 Not Found")

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        payload = self._read_json()
        if payload is None:
            self._json_ok(False, "请求体无效")
            return
        platforms = {p["id"]: p for p in load_platforms(self.registry_dir)}
        if path == "/api/keys":
            pid = str(payload.get("platform_id", ""))
            api_key = str(payload.get("api_key", "")).strip()
            if pid not in platforms:
                self._json_ok(False, f"未知平台 '{pid}'")
            elif not api_key:
                self._json_ok(False, "Key 为空")
            else:
                template = (
                    str(payload.get("base_url") or "").strip()
                    or default_base_url(platforms[pid])
                )
                account_id = str(payload.get("account_id") or "").strip() or None
                store.save_key(pid, api_key, resolve_base_url(template, account_id))
                self._json_ok(True, f"已保存 {platforms[pid].get('platform', pid)}（0600）")
        elif path == "/api/test":
            pid = str(payload.get("platform_id", ""))
            entry = store.load_keys().get(pid)
            if not entry:
                self._json_ok(False, "未接入，请先保存 Key")
            else:
                ok, msg = probe_key(platforms.get(pid, {}), entry)
                store.update_entry(
                    pid,
                    last_tested_at=datetime.date.today().isoformat(),
                    last_test_ok=ok,
                )
                self._json_ok(ok, msg)
        elif path == "/api/models":
            pid = str(payload.get("platform_id", ""))
            models = payload.get("models")
            if pid not in platforms:
                self._json_ok(False, f"未知平台 '{pid}'")
            elif (
                not isinstance(models, list)
                or not models
                or not all(isinstance(m, str) and m.strip() for m in models)
            ):
                self._json_ok(False, "请至少勾选一个模型（不想用该平台可移除接入）")
            elif pid not in store.load_keys():
                self._json_ok(False, "未接入，请先保存 Key")
            else:
                allowed = set(enumerable_models(platforms[pid]))
                bad = [m for m in models if m not in allowed]
                if bad:
                    self._json_ok(False, "以下模型不在该平台免费清单中：" + "、".join(bad[:5]))
                else:
                    store.update_entry(pid, models=models)
                    self._json_ok(True, f"已保存 {len(models)} 个模型选择，freebie gen 时生效")
        else:
            self._respond(404, "text/plain; charset=utf-8", b"404 Not Found")

    def do_DELETE(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/keys/"):
            pid = path.rsplit("/", 1)[-1]
            if store.remove_key(pid):
                self._json_ok(True, f"已移除 {pid}")
            else:
                self._json_ok(False, f"'{pid}' 未接入")
        else:
            self._respond(404, "text/plain; charset=utf-8", b"404 Not Found")

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return None

    def _json_ok(self, ok: bool, message: str):
        body = json.dumps(
            {"ok": ok, "message": message}, ensure_ascii=False
        ).encode("utf-8")
        self._respond(200, "application/json; charset=utf-8", body)

    def _respond(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass  # 保持控制台安静


def serve(host: str = "127.0.0.1", port: int = 9527, registry_dir=DEFAULT_REGISTRY_DIR) -> None:
    Handler.registry_dir = registry_dir
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Freebie 羊毛目录已启动: http://{host}:{port}（registry: {registry_dir}）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass