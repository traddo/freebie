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


if __name__ == "__main__":
    unittest.main()