# 贡献指南

Freebie 的核心资产是 `registry/platforms/` 下的公共羊毛数据。欢迎贡献新平台、修正过期信息、补充实测结果。

## 添加 / 修改平台记录

1. Fork 本仓库，新建分支；
2. 在 `registry/platforms/` 下创建或编辑 `<platform-id>.json`（一个平台一个文件，文件名必须等于 `id` 字段）；
3. 字段定义见 [Schema 说明](schema.md)；提交前本地跑校验：

```bash
pip install jsonschema
python3 scripts/validate_registry.py
```

4. 提 PR，描述里写清：信息来源、查证方式、查证日期。

## 数据质量铁律

- **不许编造**：查不到就标 `confidence: "low"` 并在 pitfalls 注明，或不收录；额度数字必须有出处。
- **来源分级**：官方文档/官网直接确认 = `high`；第三方转载 = `medium`；旧信息或传闻 = `low`。`source_url` 必须是真实可访问的链接。
- **时效性**：`updated_at`、`source_date` 填实际查证日期；活动类信息（限时折扣、秒杀）务必填 `valid_until`。
- **过期不删**：已结束的活动改 `status: "expired"` 保留——这是防误导资产（参考 `github-models.json`），比删除更有价值。
- **实测升级**：实际注册并调用成功后，把 `verified` 改为 `true`、填 `verified_date`，PR 里说明测试方式（测了哪个端点、返回什么）。
- **模型清单准入口径**：`models` 只放能经网关（chat/completions）真实调用的模型名；图像生成/嵌入/重排/语音/训练等非对话产品一律不进 `models`（写进 `quota.description` 说明即可），防止混入网页勾选与 gen；无法确认可调用时用 `["all"]`。

## 数据发布（维护者）

`registry/platforms/` 是唯一数据源，经 PR 合并进 main 后，需同步发布到 GitHub Releases，供 `freebie update` 用户拉取：

```bash
python3 scripts/build_registry.py                                    # 生成 dist/freebie-registry.json
gh release upload registry dist/freebie-registry.json --clobber      # 覆盖固定 tag 的资产
```

首次初始化（仅一次）：

```bash
gh release create registry dist/freebie-registry.json --target main \
  -t "Registry 数据" -n "freebie update 拉取的整合数据，随 registry 更新覆盖"
```

固定下载 URL（`freebie/cli.py` 的 `REGISTRY_URL` 引用）：
`https://github.com/traddo/freebie/releases/download/registry/freebie-registry.json`

## 代码贡献

- 运行时保持零依赖（仅 Python 标准库）；新增依赖先在 issue 里讨论；
- 改动 `freebie/` 代码后请自测：`python3 -m freebie list`、`python3 -m freebie web` 能正常跑；
- 跑单元测试：`python3 -m unittest discover -s tests -t .`（stdlib unittest，零依赖）。

## CI

PR 触发 `ci` 工作流，两个 job：registry 数据校验（`registry/**`：Schema + 文件名/id 一致性 + id 唯一性）与单元测试（`freebie/**`、`tests/**`，仅标准库零依赖）；人工评审抽查 `source_url` 真实性。