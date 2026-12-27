# 快速上手

## 环境要求

- Python 3.10+（`freebie` 本体零依赖，仅标准库）
- 可选：`pip install 'litellm[proxy]'`（统一 API 网关）

## 1. 浏览羊毛目录

```bash
python3 -m freebie web
# 浏览器打开 http://127.0.0.1:9527
```

页面支持搜索平台/模型、按国内/海外筛选、隐藏已退役条目；每个平台附注册入口按钮与 Base URL 一键复制。
页面顶部有「使用流程」四步指引（注册 → 填写保存 → 测试 → 选模型生成配置），每张卡片标注注册要求（手机号/实名/绑卡）与需要填写的信息，全程自助。
命令行等价物：`python3 -m freebie list`（🔑 = 已接入）。

## 2. 注册并接入平台

1. 在目录页挑一个平台，点"前往注册"，完成注册拿到 API Key；
2. 接入并验证：

```bash
python3 -m freebie add zhipu-bigmodel     # 交互粘贴 Key（或 --key 参数）
python3 -m freebie test zhipu-bigmodel    # 调 /models 端点测连通性
```

也可以在网页上完成：每个平台卡片内有"保存/测试"入口——粘贴 Key 保存、点测试看结果，已接入的卡片显示 🔑 徽章。
像 Cloudflare 这类 Base URL 含 `{account_id}` 占位符的平台，卡片的第二个输入框会自动变成"Account ID"——只填 ID，URL 由代码拼接；CLI 对应 `add --account-id`。

测试通过（✅）后，在卡片的「模型选择」区勾选要用的模型并保存——`gen` **只收录勾选的模型**（默认全不勾）；未勾选的平台会被 gen 跳过。CLI 等价：`python3 -m freebie models <platform-id> [模型...]`。

Key 存储在 `~/.config/freebie/keys.json`（目录 0700 / 文件 0600）。
⚠️ v0.1 为明文存储（未加密）：不要把该目录同步到云盘，更不要提交 git。

## 3. 生成统一 API（LiteLLM）

```bash
pip install -e .                           # 安装 freebie 包（litellm 用量回调需 import 它，一次性）
pip install 'litellm[proxy]'
python3 -m freebie gen                     # 生成 litellm-config.yaml（0600）
litellm --config litellm-config.yaml --host 127.0.0.1   # 统一端点 http://127.0.0.1:4000（仅本机，推荐）
```

- 同名 `model_name` 的多个条目自动组成负载均衡 / fallback 渠道池；路由自带失败冷却与自动重试（生成配置里的 `router_settings`），跨模型 fallback 按配置内注释模板人工添加；
- gen 只收录网页/CLI（`freebie models`）勾选的模型，未勾选的平台会跳过；
- 模型清单为 `["all"]` 的平台不会生成条目（registry 未枚举具体模型名），需要时在配置里手动补；
- 生成的配置含明文 Key 与 master key（0600、.gitignore 已排除），勿外传。

你的 Agent/Bot 把 base_url 指向 LiteLLM 端点（`http://127.0.0.1:4000`）、api_key 填固定值 `sk-freebie-local`。model 参数用**统一模型名 `freebie`**——所有勾选渠道在该名下组成池，自动负载均衡/故障切换；也可以传具体模型名（如 `GLM-4.7-Flash`）指定单一渠道。别名可用 `gen --alias` 改（如 `--alias freebie-proxy`），传空串关闭。

```bash
curl http://127.0.0.1:4000/v1/chat/completions \
  -H "Authorization: Bearer sk-freebie-local" -H "Content-Type: application/json" \
  -d '{"model": "freebie", "messages": [{"role": "user", "content": "你好"}]}'
```

> 为何还要鉴权：litellm≥1.115 **无 master_key 拒绝启动**（上游硬门禁，关不掉），不是 freebie 加的。因此 gen 默认写固定 `sk-freebie-local`——客户端零配置、重新 gen 也不用改；对外暴露时才用 `gen --random-key`，且 proxy 只绑内网。

## 4. 更新羊毛数据

平台介绍、注册入口、必填项、免费额度等 registry 数据由维护者集中维护并发布到 GitHub，用户只管拉取：

```bash
python3 -m freebie update   # 拉取维护者发布的最新数据 → 本地缓存（~/.config/freebie/registry），网页刷新即生效
# 仓库安装方式也可：git pull（仓库自带数据随代码更新）
```

update 后缓存数据优先于仓库自带；想回退自带版本，删除 `~/.config/freebie/registry/` 即可。
你本地的 Key、测试结果、模型选择只存在本机，永远不随数据发布。

## 5. 用量台账（温度计）

```bash
python3 -m freebie usage            # 近 7 天
python3 -m freebie usage --days 30  # 近 30 天
```

读 litellm 通过自定义回调落库的用量 JSONL（`~/.config/freebie/usage.jsonl`），按平台/模型聚合调用次数、token 用量与花费，并对照 registry 静态额度。（litellm≥1.115 的 spend tracking 仅支持 PostgreSQL，故改用自带回调落库，保持零数据库依赖。）
注意：这是本地自累计，不是平台实时余量；OpenRouter 等暴露配额 API 的平台后续加实时探测。