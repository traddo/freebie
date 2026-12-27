"""基础单元测试（stdlib unittest，零依赖）。

运行：python3 -m unittest discover -s tests -t .
"""
import unittest

from freebie.cli import _litellm_proto, _yq
from freebie.registry import load_platforms
from freebie.web import render_page


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.platforms = load_platforms()

    def test_loads_all(self):
        self.assertGreaterEqual(len(self.platforms), 27)

    def test_ids_unique(self):
        ids = [p["id"] for p in self.platforms]
        self.assertEqual(len(ids), len(set(ids)))

    def test_free_active_platforms_first(self):
        first = self.platforms[0]
        self.assertTrue(
            any(o["status"] == "active" and not o.get("paid") for o in first["offers"]),
            "排在最前的平台应有免费且有效的优惠",
        )

    def test_all_expired_platform_last(self):
        last = self.platforms[-1]
        self.assertTrue(all(o["status"] == "expired" for o in last["offers"]))

    def test_discount_offers_are_paid(self):
        for p in self.platforms:
            for o in p["offers"]:
                if o["type"] == "discount":
                    self.assertTrue(o.get("paid"), f"{p['id']}: discount 优惠应标记 paid")


class TestRender(unittest.TestCase):
    def test_page_smoke(self):
        platforms = load_platforms()
        html = render_page(platforms)
        self.assertIn("hidePaid", html)
        self.assertIn("API 接入信息", html)
        n_homepage = sum(1 for p in platforms if p.get("homepage"))
        self.assertEqual(html.count("前往注册 ↗"), n_homepage)


class TestHelpers(unittest.TestCase):
    def test_yq_escape(self):
        self.assertEqual(_yq('a"b\\c'), '"a\\"b\\\\c"')

    def test_litellm_proto(self):
        urls = {"openai": "u1", "anthropic": "u2", "gemini": "u3", "rest": "u4"}
        self.assertEqual(_litellm_proto("u2", urls), "anthropic")
        self.assertEqual(_litellm_proto("u3", urls), "gemini")
        self.assertEqual(_litellm_proto("u1", urls), "openai")
        self.assertIsNone(_litellm_proto("u4", urls))
        shared = {"openai": "u5", "rest": "u5"}  # rest/openai 同 URL 时优先 openai（Cloudflare 场景）
        self.assertEqual(_litellm_proto("u5", shared), "openai")

    def test_resolve_base_url(self):
        from freebie.connect import resolve_base_url

        t = "https://x/client/v4/accounts/{account_id}/ai/v1"
        self.assertEqual(
            resolve_base_url(t, "abc123"), "https://x/client/v4/accounts/abc123/ai/v1"
        )
        self.assertEqual(resolve_base_url(t, None), t)
        self.assertEqual(resolve_base_url("https://y/v1", "abc"), "https://y/v1")


class TestGenExpiry(unittest.TestCase):
    """限时型优惠到点自动剔除：gen 应跳过 valid_until 已过去的 offer。"""

    def test_expired_offer_skipped(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli, store

        platform = {
            "id": "testplat",
            "platform": "测试平台",
            "country": "CN",
            "base_urls": {"openai": "https://example.com/v1"},
            "protocols": ["openai"],
            "registration": {"new_users_only": False},
            "offers": [
                {
                    "type": "limited_promo",
                    "models": ["m-dead"],
                    "quota": {"description": "已过期优惠"},
                    "status": "active",
                    "valid_until": "2020-01-01",
                    "source_url": "https://example.com",
                    "source_date": "2026-01-01",
                    "confidence": "high",
                    "verified": False,
                },
                {
                    "type": "free_tier",
                    "models": ["m-alive"],
                    "quota": {"description": "有效优惠"},
                    "status": "active",
                    "valid_until": None,
                    "source_url": "https://example.com",
                    "source_date": "2026-01-01",
                    "confidence": "high",
                    "verified": False,
                },
            ],
            "updated_at": "2026-12-27",
        }
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            reg = tdp / "platforms"
            reg.mkdir()
            (reg / "testplat.json").write_text(json.dumps(platform), encoding="utf-8")
            keys = tdp / "keys.json"
            keys.write_text(
                json.dumps(
                    {
                        "testplat": {
                            "api_key": "sk-x",
                            "base_url": "https://example.com/v1",
                            "models": ["m-alive"],
                        }
                    }
                ),
                encoding="utf-8",
            )
            out = tdp / "out.yaml"
            args = SimpleNamespace(registry=str(reg), output=str(out))
            with mock.patch.object(store, "KEY_FILE", keys):
                rc = cli.cmd_gen(args)
            self.assertEqual(rc, 0)
            text = out.read_text(encoding="utf-8")
            self.assertNotIn("m-dead", text)
            self.assertIn("m-alive", text)
            self.assertIn("freebie_logger", text)
            self.assertIn("router_settings", text)
            self.assertIn("master_key", text)


class TestModelSelection(unittest.TestCase):
    """模型选择：enumerable_models 口径 + gen 只收勾选模型 + 网页渲染。"""

    def _platform(self):
        return {
            "id": "testplat",
            "platform": "测试平台",
            "country": "CN",
            "base_urls": {"openai": "https://example.com/v1"},
            "protocols": ["openai"],
            "registration": {},
            "offers": [
                {
                    "type": "free_tier",
                    "models": ["m1", "m2", "all"],
                    "quota": {"description": "免费"},
                    "status": "active",
                    "valid_until": None,
                    "source_url": "https://example.com",
                    "source_date": "2026-01-01",
                    "confidence": "high",
                    "verified": False,
                },
            ],
            "updated_at": "2026-12-27",
        }

    def test_enumerable_models_filters(self):
        from freebie.registry import enumerable_models

        self.assertEqual(enumerable_models(self._platform()), ["m1", "m2"])

    def test_gen_uses_selected_models(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli, store

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            reg = tdp / "platforms"
            reg.mkdir()
            (reg / "testplat.json").write_text(
                json.dumps(self._platform()), encoding="utf-8"
            )
            keys = tdp / "keys.json"
            keys.write_text(
                json.dumps(
                    {
                        "testplat": {
                            "api_key": "sk-x",
                            "base_url": "https://example.com/v1",
                            "models": ["m2"],
                        }
                    }
                ),
                encoding="utf-8",
            )
            out = tdp / "out.yaml"
            args = SimpleNamespace(registry=str(reg), output=str(out))
            with mock.patch.object(store, "KEY_FILE", keys):
                rc = cli.cmd_gen(args)
            self.assertEqual(rc, 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn('"m2"', text)
            self.assertNotIn('"m1"', text)

    def test_render_models_section(self):
        from freebie.web import render_page

        html = render_page(
            [self._platform()], {"testplat": {"api_key": "x", "models": ["m1"]}}
        )
        self.assertIn("模型选择", html)
        self.assertIn('class="models show"', html)
        self.assertIn('value="m1" checked', html)
        self.assertIn('value="m2">', html)
        self.assertNotIn('value="m2" checked', html)

        html2 = render_page([self._platform()])
        self.assertIn('class="models"', html2)
        self.assertNotIn('class="models show"', html2)
        self.assertNotIn(" checked>", html2)  # 默认全不勾

    def test_gen_skips_platform_without_selection(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli, store

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            reg = tdp / "platforms"
            reg.mkdir()
            (reg / "testplat.json").write_text(
                json.dumps(self._platform()), encoding="utf-8"
            )
            keys = tdp / "keys.json"
            keys.write_text(
                json.dumps(
                    {"testplat": {"api_key": "sk-x", "base_url": "https://example.com/v1"}}
                ),
                encoding="utf-8",
            )
            out = tdp / "out.yaml"
            args = SimpleNamespace(registry=str(reg), output=str(out))
            with mock.patch.object(store, "KEY_FILE", keys):
                rc = cli.cmd_gen(args)
            self.assertEqual(rc, 1)  # 未选模型 → 无渠道 → 拒绝生成
            self.assertFalse(out.exists())

    def test_gen_alias_pool(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli, store

        def gen(alias):
            with tempfile.TemporaryDirectory() as td:
                tdp = Path(td)
                reg = tdp / "platforms"
                reg.mkdir()
                (reg / "testplat.json").write_text(
                    json.dumps(self._platform()), encoding="utf-8"
                )
                keys = tdp / "keys.json"
                keys.write_text(
                    json.dumps(
                        {
                            "testplat": {
                                "api_key": "sk-x",
                                "base_url": "https://example.com/v1",
                                "models": ["m1", "m2"],
                            }
                        }
                    ),
                    encoding="utf-8",
                )
                out = tdp / "out.yaml"
                args = SimpleNamespace(registry=str(reg), output=str(out), alias=alias)
                with mock.patch.object(store, "KEY_FILE", keys):
                    self.assertEqual(cli.cmd_gen(args), 0)
                return out.read_text(encoding="utf-8")

        t = gen("freebie")
        self.assertEqual(t.count('model_name: "freebie"'), 2)
        self.assertIn("sk-freebie-local", t)  # 固定本地 key，客户端零配置
        self.assertEqual(gen("my-pool").count('model_name: "my-pool"'), 2)
        text3 = gen("")
        self.assertEqual(text3.count('model_name: "'), 2)  # 空别名关闭，只剩原模型名

    def test_models_command_views_and_sets(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli, store

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            reg = tdp / "platforms"
            reg.mkdir()
            (reg / "testplat.json").write_text(
                json.dumps(self._platform()), encoding="utf-8"
            )
            keys = tdp / "keys.json"
            keys.write_text(
                json.dumps(
                    {"testplat": {"api_key": "sk-x", "base_url": "https://example.com/v1"}}
                ),
                encoding="utf-8",
            )
            with mock.patch.object(store, "KEY_FILE", keys):
                # 列出可用模型与当前勾选
                self.assertEqual(
                    cli.cmd_models(
                        SimpleNamespace(registry=str(reg), platform_id="testplat", models=[])
                    ),
                    0,
                )
                # 设置勾选
                self.assertEqual(
                    cli.cmd_models(
                        SimpleNamespace(
                            registry=str(reg), platform_id="testplat", models=["m1"]
                        )
                    ),
                    0,
                )
                self.assertEqual(store.load_keys()["testplat"]["models"], ["m1"])
                # 不在清单中的模型被拒绝
                self.assertEqual(
                    cli.cmd_models(
                        SimpleNamespace(
                            registry=str(reg), platform_id="testplat", models=["nope"]
                        )
                    ),
                    1,
                )


class TestUsage(unittest.TestCase):
    """usage 聚合逻辑（合成 JSONL，不依赖真实 litellm）。"""

    def _make_log(self, path):
        import json

        records = [
            {"ts": "2099-01-02T00:00:00+00:00", "status": "success", "api_base": "https://a.example/v1", "model_group": "m1", "model": "openai/m1", "prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "spend": 0.01},
            {"ts": "2099-01-02T00:00:00+00:00", "status": "failed", "api_base": "https://a.example/v1", "model_group": "m1", "model": "openai/m1", "error": "AuthenticationError"},
            {"ts": "2020-01-01T00:00:00+00:00", "status": "success", "api_base": "https://b.example/v1", "model_group": "m2", "model": "openai/m2", "total_tokens": 100, "spend": 0.5},
        ]
        path.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")

    def test_aggregate_filters_and_totals(self):
        import tempfile
        from pathlib import Path

        from freebie.usage import aggregate

        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "usage.jsonl"
            self._make_log(log)
            rows = aggregate(log, days=7)
            self.assertEqual(len(rows), 1)  # 2020 年的旧记录被 days 过滤
            m1 = rows[0]
            self.assertEqual(m1["model"], "m1")
            self.assertEqual(m1["calls"], 2)
            self.assertEqual(m1["statuses"], {"success": 1, "failed": 1})
            self.assertEqual(m1["tokens"], 15)
            self.assertAlmostEqual(m1["spend"], 0.01)
            self.assertEqual(m1["last_error"], "AuthenticationError")

    def test_aggregate_missing_log(self):
        from pathlib import Path

        from freebie.usage import aggregate

        self.assertIsNone(aggregate(Path("/nonexistent/freebie-test.jsonl"), days=1))


class TestConnectedState(unittest.TestCase):
    """已接入卡片状态：测试通过的不应再要求走注册/填 Key 流程。"""

    def _platform(self):
        return {
            "id": "testplat",
            "platform": "测试平台",
            "country": "CN",
            "homepage": "https://example.com/signup",
            "base_urls": {"openai": "https://example.com/v1"},
            "protocols": ["openai"],
            "registration": {},
            "offers": [
                {
                    "type": "free_tier",
                    "models": ["m1", "m2"],
                    "quota": {"description": "免费"},
                    "status": "active",
                    "valid_until": None,
                    "source_url": "https://example.com",
                    "source_date": "2026-01-01",
                    "confidence": "high",
                    "verified": False,
                },
            ],
            "updated_at": "2026-12-27",
        }

    def test_connected_tested_hides_onboarding(self):
        from freebie.web import render_page

        html = render_page(
            [self._platform()],
            {
                "testplat": {
                    "api_key": "x",
                    "last_test_ok": True,
                    "last_tested_at": "2026-12-27",
                }
            },
        )
        self.assertNotIn("前往注册 ↗", html)  # 注册按钮不再出现（页顶流程指引的文案不算）
        self.assertIn("更换 Key / 重新接入", html)
        self.assertIn("✅ 测试通过", html)
        self.assertIn('class="models show"', html)

    def test_connected_untested_keeps_flow(self):
        from freebie.web import render_page

        html = render_page([self._platform()], {"testplat": {"api_key": "x"}})
        self.assertIn("点「测试」验证连通性", html)
        self.assertIn("前往注册 ↗", html)  # 未测试通过前保留注册入口


class TestUpdateCommand(unittest.TestCase):
    """freebie update：拉发布数据 → 写缓存 → resolve_registry_dir 缓存优先。"""

    def test_update_writes_cache_and_resolves(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli, store
        from freebie.registry import (
            DEFAULT_REGISTRY_DIR,
            load_platforms,
            resolve_registry_dir,
        )

        plats = [
            {"id": "p-b", "platform": "B", "country": "US", "offers": []},
            {"id": "p-a", "platform": "A", "country": "CN", "offers": []},
        ]
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "registry"
            with mock.patch.object(
                cli, "fetch_json", return_value={"generated_at": "2026-12-27", "platforms": plats}
            ), mock.patch.object(store, "REGISTRY_CACHE_DIR", cache):
                rc = cli.cmd_update(SimpleNamespace(url=None))
                self.assertEqual(rc, 0)
                self.assertEqual(
                    sorted(p.name for p in cache.glob("*.json")), ["p-a.json", "p-b.json"]
                )
                self.assertEqual(resolve_registry_dir(None), cache)
                self.assertEqual(
                    {p["id"] for p in load_platforms(resolve_registry_dir(None))},
                    {"p-a", "p-b"},
                )
                self.assertEqual(resolve_registry_dir("/explicit"), Path("/explicit"))
                # 缓存不存在时回退仓库自带
                with mock.patch.object(store, "REGISTRY_CACHE_DIR", Path(td) / "empty"):
                    self.assertEqual(resolve_registry_dir(None), DEFAULT_REGISTRY_DIR)

    def test_update_rejects_bad_payload(self):
        from types import SimpleNamespace
        from unittest import mock

        from freebie import cli

        with mock.patch.object(cli, "fetch_json", return_value={"nope": 1}):
            self.assertEqual(cli.cmd_update(SimpleNamespace(url=None)), 1)


if __name__ == "__main__":
    unittest.main()