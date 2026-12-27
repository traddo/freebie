# Schema 说明

数据文件：`registry/platforms/<id>.json`，一个平台一个文件。
Schema：`registry/schema/freebie.schema.json`（JSON Schema draft 2020-12）。

## 顶层字段

| 字段 | 必填 | 说明 |
|------|------|------|
| `id` | ✅ | 平台唯一 slug（小写字母/数字/连字符），必须与文件名一致 |
| `platform` | ✅ | 平台展示名 |
| `homepage` | | 官网 / 注册入口 |
| `country` | ✅ | `CN` = 国内，`INTL` = 海外 |
| `base_urls` | | 按协议区分的 Base URL，键为 `openai` / `anthropic` / `gemini` / `rest`。平台未公开 API 地址时可省略，核实后补 |
| `protocols` | ✅ | 协议兼容列表（枚举同上） |
| `verify_url` | | 可选：平台级凭据校验端点（GET + Bearer），如 Cloudflare `/user/tokens/verify`；`probe_key` 优先用它验证 Token 有效性，通过即视为 Key 有效 |
| `registration` | ✅ | 注册要求，见下 |
| `offers` | ✅ | 优惠条目数组，至少 1 条 |
| `updated_at` | ✅ | 最近一次核对日期（YYYY-MM-DD） |

## registration

| 字段 | 说明 |
|------|------|
| `requires_phone` / `requires_realname` / `requires_card` | 是否需要手机号 / 实名认证 / 绑卡 |
| `new_users_only` | 优惠是否仅限新用户 |
| `region_restriction` | 地域限制说明（无则 null） |
| `notes` | 其他注册注意事项（多账号判定、额度领取方式等） |

## offers[]（每条优惠）

| 字段 | 必填 | 说明 |
|------|------|------|
| `type` | ✅ | `free_tier` 长期免费档 / `daily_reset` 每日重置 / `new_user_credits` 新用户赠送 / `limited_promo` 限时活动 / `discount` 折扣 |
| `models` | ✅ | 适用模型数组；通用填 `["all"]`。注意：CLI `gen` 只枚举具体模型名，含括号说明的条目会被跳过 |
| `quota` | ✅ | `amount` + `unit`（tokens / requests / credits / usd，可空）+ 人类可读 `description` |
| `valid_until` | | 到期日（YYYY-MM-DD）；长期有效或未确认填 null |
| `reset` | | `none` / `daily` / `monthly` |
| `rate_limits` | | `rpm` / `rpd` / `notes` |
| `pitfalls` | | 已知坑点数组（扣费陷阱、名单变动、地域限制等）——本库最有价值的字段，尽量写全 |
| `status` | ✅ | `active` 已核对当前有效 / `unverified` 未核对 / `expired` 已结束（保留防误导，勿删） |
| `source_url` | ✅ | 来源链接，官方文档优先，必须真实可访问 |
| `source_date` | ✅ | 查证日期 |
| `confidence` | ✅ | `high` 官方直接确认 / `medium` 第三方转载 / `low` 旧信息或传闻 |
| `verified` | ✅ | 是否有人实际注册并调用成功（新记录一律 false） |
| `verified_date` | | 实测日期 |
| `paid` | | 是否需要付费才能使用（折扣/绑卡/首充/付费订阅前提等）；缺省 false = 免费。网页"隐藏收费服务"筛选依赖此字段 |

## 三个"可信度"字段的分工

- `status`：这条优惠**现在还有没有**（生命周期）；
- `confidence`：信息**来源质量**（官方 vs 传闻）；
- `verified`：**有没有人真跑通过**（实测背书）。

三者相互独立：一条 `active` + `high` 的记录若没人实测，`verified` 仍是 false。Web 页与 CLI 都按这三个字段向用户提示风险。