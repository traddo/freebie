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
        self.assertEqual(html.count("前往注册"), n_homepage)


class TestHelpers(unittest.TestCase):
    def test_yq_escape(self):
        self.assertEqual(_yq('a"b\\c'), '"a\\"b\\\\c"')

    def test_litellm_proto(self):
        urls = {"openai": "u1", "anthropic": "u2", "gemini": "u3", "rest": "u4"}
        self.assertEqual(_litellm_proto("u2", urls), "anthropic")
        self.assertEqual(_litellm_proto("u3", urls), "gemini")
        self.assertEqual(_litellm_proto("u1", urls), "openai")
        self.assertIsNone(_litellm_proto("u4", urls))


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
                json.dumps({"testplat": {"api_key": "sk-x", "base_url": "https://example.com/v1"}}),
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
            self.assertIn("database_url", text)
            self.assertIn("router_settings", text)


class TestUsage(unittest.TestCase):
    """usage 聚合逻辑（合成 sqlite，不依赖真实 litellm）。"""

    def _make_db(self, path):
        import sqlite3

        con = sqlite3.connect(path)
        con.execute(
            """CREATE TABLE LiteLLM_SpendLogs (
                 api_base TEXT, model_group TEXT, model TEXT, status TEXT,
                 prompt_tokens INT, completion_tokens INT, total_tokens INT,
                 spend REAL, startTime TEXT)"""
        )
        con.executemany(
            "INSERT INTO LiteLLM_SpendLogs VALUES (?,?,?,?,?,?,?,?,?)",
            [
                ("https://a.example/v1", "m1", "openai/m1", "success", 10, 5, 15, 0.01, "2099-01-02 00:00:00"),
                ("https://a.example/v1", "m1", "openai/m1", "failed", 0, 0, 0, 0.0, "2099-01-02 00:00:00"),
                ("https://b.example/v1", "m2", "openai/m2", "success", 100, 0, 100, 0.5, "2020-01-01 00:00:00"),
            ],
        )
        con.commit()
        con.close()

    def test_aggregate_filters_and_totals(self):
        import tempfile
        from pathlib import Path

        from freebie.usage import aggregate

        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "u.db"
            self._make_db(db)
            rows = aggregate(db, days=7)
            self.assertEqual(len(rows), 1)  # 2020 年的旧记录被 days 过滤
            m1 = rows[0]
            self.assertEqual(m1["model"], "m1")
            self.assertEqual(m1["calls"], 2)
            self.assertEqual(m1["statuses"], {"success": 1, "failed": 1})
            self.assertEqual(m1["tokens"], 15)
            self.assertAlmostEqual(m1["spend"], 0.01)

    def test_aggregate_missing_db(self):
        from pathlib import Path

        from freebie.usage import aggregate

        self.assertIsNone(aggregate(Path("/nonexistent/freebie-test.db"), days=1))


if __name__ == "__main__":
    unittest.main()