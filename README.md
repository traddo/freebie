# Freebie — 羊毛封装器

[![ci](https://github.com/traddo/freebie/actions/workflows/ci.yml/badge.svg)](https://github.com/traddo/freebie/actions/workflows/ci.yml)

本地统一 API 封装器：聚合各大模型平台的免费/优惠额度（"羊毛"），
为个人的 Agent/Bot 提供一个 OpenAI 兼容的本地端点。路由层复用 LiteLLM。

设计与 v0.1 范围见 [docs/design.md](docs/design.md)。

## 目录结构

```
freebie/
├── docs/                  快速上手 / 贡献指南 / Schema 说明 / 设计概要
├── registry/              公共羊毛信息仓库（核心资产）
│   ├── schema/            freebie.schema.json
│   └── platforms/         平台羊毛数据（27 个平台）
├── freebie/               本地封装器（Web 目录服务 + CLI：list / add / remove / test / gen / web）
├── scripts/               registry 校验脚本（CI 同款入口）
└── .github/workflows/     registry-ci（PR 自动校验）
```

## 使用（在仓库根目录运行，零依赖）

```bash
python3 -m freebie web      # 羊毛目录页 http://127.0.0.1:9527
python3 -m freebie list     # 列出全部平台与优惠（🔑 = 已接入）
python3 -m freebie add <platform-id>    # 粘贴 Key，存到 ~/.config/freebie/keys.json（0600）
python3 -m freebie test <platform-id>   # 测连通性
python3 -m freebie models <platform-id> [模型 ...]  # 勾选进 gen 的模型（默认全不勾，只收勾选项）
python3 -m freebie gen      # 生成 litellm-config.yaml（同名模型自动组成 fallback 渠道池）
python3 -m freebie usage    # 用量台账：token 聚合 + 实时配额探测（OpenRouter）
python3 -m freebie update   # 拉取维护者发布的最新羊毛数据（GitHub Releases → 本地缓存）
```

## 文档

- [快速上手](docs/quickstart.md)
- [贡献指南](docs/contributing.md) —— 如何添加或修正平台羊毛记录
- [Schema 说明](docs/schema.md)
- [设计概要与范围](docs/design.md)
- [ROADMAP / 开发 backlog](docs/ROADMAP.md)

## 当前状态

- [x] 范围定义（v0.1，见 design.md）
- [x] JSON Schema 定稿（registry/schema/freebie.schema.json）
- [x] 国内种子数据：12 个平台（verified=false，待注册实测）
- [x] 海外种子数据：15 个平台（另确认 xAI / Anthropic 无免费档，未入库）
- [x] Web 目录页：`python3 -m freebie web`（默认 http://127.0.0.1:9527，零依赖）
- [x] 封装器 CLI 基础版：`add / test / gen`（Key 存储为 0600 明文，keyring 加密待升级）
- [x] 单元测试：`tests/`（stdlib unittest，零依赖）
- [x] 文档三件套（docs/）+ registry CI 校验 + MIT LICENSE

## v0.1 明确不做

X 自动抓取、额度探测、智能路由打分、Telegram/微信机器人、云端共享 Key 服务。（Web UI 已于 2026-12-27 移入范围）

## 许可证

[MIT](LICENSE)