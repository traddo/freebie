"""LiteLLM 用量落库回调：把每次请求的用量追加到 ~/.config/freebie/usage.jsonl。

litellm>=1.115 的数据库功能（含 spend tracking）仅支持 PostgreSQL，
零依赖的本地工具改用自定义回调落库。gen 生成的配置通过
`litellm_settings.callbacks: ["freebie.litellm_callback.freebie_logger"]` 引用。
"""
from __future__ import annotations

import datetime
import json

from . import store

try:
    from litellm.integrations.custom_logger import CustomLogger
except ImportError:  # 无 litellm 环境（如单元测试）下仍可导入本模块
    class CustomLogger:  # type: ignore[no-redef]
        pass

USAGE_FILE = store.KEY_DIR / "usage.jsonl"


def _append(record: dict) -> None:
    try:
        USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(USAGE_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass  # 落库失败绝不影响请求本身


def _extract(kwargs: dict) -> dict:
    params = kwargs.get("litellm_params") or {}
    return {
        "model_group": params.get("model_group") or kwargs.get("model") or "",
        "model": kwargs.get("model") or "",
        "api_base": params.get("api_base") or "",
    }


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class FreebieUsageLogger(CustomLogger):
    def log_success_event(self, kwargs, response_obj, start_time, end_time):
        usage = (response_obj or {}).get("usage") or {}
        rec = {
            "ts": _now(),
            "status": "success",
            **_extract(kwargs),
            "prompt_tokens": usage.get("prompt_tokens") or 0,
            "completion_tokens": usage.get("completion_tokens") or 0,
            "total_tokens": usage.get("total_tokens") or 0,
        }
        cost = kwargs.get("response_cost")
        if cost is not None:
            rec["spend"] = cost
        _append(rec)

    def log_failure_event(self, kwargs, response_obj, start_time, end_time):
        rec = {
            "ts": _now(),
            "status": "failed",
            **_extract(kwargs),
            "error": str(kwargs.get("original_exception") or "")[:200],
        }
        _append(rec)


freebie_logger = FreebieUsageLogger()