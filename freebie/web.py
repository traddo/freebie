"""Freebie 羊毛目录 Web 服务（零依赖，仅标准库）。

- GET /               平台羊毛目录页（服务端渲染）
- GET /api/platforms  结构化数据 JSON
"""
from __future__ import annotations

import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .registry import DEFAULT_REGISTRY_DIR, STATUS_RANK, load_platforms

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
.note{font-size:12px;color:var(--sub);background:#f8f9fb;border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-top:8px}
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
apply();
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


def _render_platform(p: dict) -> str:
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

    return f"""
  <section class="card{expired_cls}" data-country="{esc(p.get('country', ''))}" data-status="{best_status}" data-search="{search}">
    <div class="card-head">
      <h2>{esc(p.get("platform", p.get("id", "")))}</h2>
      <div class="badges">
        <span class="badge {country_cls}">{country_label}</span>
        <span class="badge st-{best_status}">{STATUS_LABEL.get(best_status, best_status)}</span>
      </div>
    </div>
    <div class="actions">{reg_btn}</div>
    {f'<div class="reqs">注册要求：{tags_html}</div>' if tags_html else ""}
    {notes_html}
    {offers_html}
    {api_html}
  </section>"""


def render_page(platforms: list[dict]) -> str:
    cards = "".join(_render_platform(p) for p in platforms)
    n_offers = sum(len(p.get("offers", [])) for p in platforms)
    stat = {"active": 0, "unverified": 0, "expired": 0}
    for p in platforms:
        for o in p.get("offers", []):
            if o.get("status") in stat:
                stat[o["status"]] += 1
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
  <div class="banner">⚠️ 所有条目均未经实测（verified=false），羊毛活动变化快，注册与调用前请以平台实时页面为准；每条数据附来源链接与查证日期（{esc(latest)}）。</div>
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
  <footer>Freebie · 数据：registry/platforms/*.json · Schema：registry/schema/freebie.schema.json · API：<a href="/api/platforms">/api/platforms</a></footer>
</div>
<script>{JS}</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    registry_dir = DEFAULT_REGISTRY_DIR

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            body = render_page(load_platforms(self.registry_dir)).encode("utf-8")
            self._respond(200, "text/html; charset=utf-8", body)
        elif path == "/api/platforms":
            body = json.dumps(
                load_platforms(self.registry_dir), ensure_ascii=False, indent=2
            ).encode("utf-8")
            self._respond(200, "application/json; charset=utf-8", body)
        else:
            self._respond(404, "text/plain; charset=utf-8", b"404 Not Found")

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