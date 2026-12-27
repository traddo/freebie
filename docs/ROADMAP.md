# ROADMAP / 开发 backlog

> 2026-12-27 用户授权夜间自主开发：继续开发直到核心功能全部完成并通过测试。
> 每轮 loop 勾选已完成项；标 [HUMAN] 的需要用户参与，不阻塞其余工作。

## 温度计（用户指定方案：限速多家并用 / 限时到点换 / token 尽量取、不能则自累计）

- [x] 限速型多家并用：gen 生成同名多渠道 + LiteLLM 路由（routing_strategy/cooldown/allowed_fails 已写入配置）
- [x] 限时型到点换：gen 自动剔除 valid_until 已过期的优惠（TestGenExpiry 覆盖）
- [x] gen 配置接用量落库（原计划 sqlite `database_url`，因 litellm≥1.115 不支持而改为自定义回调，见下）
- [x] 新增 `freebie usage` 命令：读用量 JSONL 日志，按平台/模型聚合 token 用量（api_base 归因平台），对照 registry 额度显示（token 型自累计）
- [x] 关键发现：litellm 1.115.1 的数据库功能（spend tracking）仅支持 PostgreSQL → 放弃落库方案，改为 `freebie/litellm_callback.py`（CustomLogger）落 JSONL；新增 pyproject.toml，`pip install -e .` 后可被 litellm import
- [x] 端到端验证通过：litellm 1.115.1 真实 proxy 启动 → 假 Key 401 请求 → 回调落 JSONL（api_base 平台归因正确）→ `freebie usage` 聚合正确
  - 踩坑 1：litellm≥1.115 无 master key 拒绝启动 → gen 自动生成随机 master_key
  - 踩坑 2：CustomLogger 的 async 方法不委托 sync，proxy 只触发 `async_log_*_event` → 已两套都覆写
- [x] `usage` 对 OpenRouter 做 key API 实时探测（GET /api/v1/key）——"能取就取"第一家；PROBES 表按平台 id 扩展，探测失败只提示不中断

## 接口完善（所有供应商接口设计完）

- [x] Cloudflare Workers AI OpenAI 兼容端点经官方文档确认（Chat Completions + Embeddings，Responses 仅 GPT-OSS），base_urls 已补 openai 键；协议映射同步修复（同 URL 优先 openai）
- [ ] Jina OpenAI 兼容性：官网/API 本网络不可达（POST 无响应），暂缓，registry 已注明
- [ ] 复核 medium 置信度条目（Gemini/Groq/Mistral/Jina 官方文档）：2026-12-27 重试仍不可达（ai.google.dev / docs.mistral.ai 连接失败，console.groq.com 403），待网络条件改善再试
- [HUMAN] scnet（超算互联网）API Base URL：公开页面未公布，需注册后在控制台确认

## 质量与发布

- [x] 新功能单元测试（TestGenExpiry 过期剔除、TestUsage JSONL 聚合、协议映射含共用 URL 用例）
- [x] Web 接入入口（2026-12-27 用户需求）：卡片内粘贴 Key / 保存 / 测试；新增 GET·POST·DELETE /api/keys 与 POST /api/test；探测逻辑抽到 freebie/connect.py 供 CLI 与 Web 共用；NVIDIA/Cloudflare 注册入口 URL 已核实并写入 registry
- [x] Cloudflare 类平台自动测试：schema 新增 verify_url（平台级凭据校验端点），probe_key 优先 verify、占位符 Base URL 不再卡死；gen 跳过含占位符的条目；网页卡片支持 Base URL 覆盖输入
- [x] quickstart 已更新（usage 台账、pip install -e .、master_key 说明、醒来启用流程）；README 补 usage 命令
- [ ] 终检：全量测试 + registry 校验 + 推送 GitHub
- [x] Web 自助接入引导（2026-12-27 用户需求）：页顶「使用流程」四步指引；卡片标注注册要求与"需要填写哪些信息"；横幅改为动态实测计数（不再写死"全部未经实测"）
- [x] 模型选择：已接入卡片勾选模型 → 保存（POST /api/models，按免费清单校验）→ gen 只收录勾选模型；`enumerable_models()` 口径由 gen 与网页共用（含过期/"all"剔除）；默认全不勾（2026-12-27 用户要求）：未勾选平台被 gen 跳过，新增 `freebie models` CLI 命令
- [x] 数据发布/缓存分离（2026-12-27 用户定分工：数据由维护者更新，用户拉取）：`freebie update` 拉 GitHub Releases 整合数据 → `~/.config/freebie/registry` 缓存优先于仓库自带；`scripts/build_registry.py` 构建；发布流程写入 contributing.md
- [x] 已接入卡片状态：测试通过不再展示注册/填 Key 流程（✅ 徽章 + 更换 Key 折叠区 + 模型选择为主操作）
- [x] Cloudflare 模型可选（2026-12-27）：目录页 57 模型 → 两级筛选（任务类型 + 免费计划实测）收录 12 个可用模型；litellm E2E 实测 chat 调用成功并落 usage 台账；整合数据已重新发布
- [x] gen 统一模型名（2026-12-27 用户要求）：`--alias` 默认 `freebie`，全部勾选渠道在该名下组成池（自动负载均衡/故障切换），具体模型名仍可用；实测池路由成功，并暴露智谱高峰 429 拥塞（已入 pitfalls，建议多渠道并用）
- [x] 模型清单准入审计（2026-12-27 用户口径：列表只放能用的）：CF 实测 18→12；智谱剔 CogView-3-Flash（图像生成）；jina/fireworks/deepseek 非对话条目改 ["all"] 防误勾；contributing 补准入铁律
- [x] gen master_key 改固定 `sk-freebie-local`（无 key 拒启动是 litellm≥1.115 上游门禁，去不掉）；`--random-key` 供对外暴露——客户端零配置
- [x] Cloudflare 实测 verified（2026-12-27，全库第一条：真实 chat 调用成功，gemma-4-26b 耗 0.65 neurons）
- [x] 智谱实测 verified（2026-12-27，第二条：GLM-4.7-Flash 真实 chat 调用成功）
- [HUMAN-受阻] NVIDIA NIM：收不到手机验证码，暂缓（可换时段/找语音验证码重试；不影响核心功能）
- [HUMAN] 旧提交（75aa5e4、d6e7143）署名是否从 Claude Code 改写为 Qwen4（需强推，待确认）

## 醒来后的启用流程（预告）

1. 注册想用的平台，拿 API Key；
2. `python3 -m freebie add <platform-id>` → `python3 -m freebie test <platform-id>`；
3. （可选）网页卡片「模型选择」勾选要用的模型并保存；
4. `python3 -m freebie gen` → `litellm --config litellm-config.yaml`；
5. Agent/Bot 指向 `http://127.0.0.1:4000`（LiteLLM 端点）即可，用量看 `python3 -m freebie usage`。