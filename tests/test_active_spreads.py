import json
import os
import unittest
from unittest import mock

import app


class ActiveSpreadsDataTest(unittest.TestCase):
    def setUp(self):
        self.spreads = app.load_active_spreads()

    def test_the_active_set_is_small_and_complete(self):
        names = [s["name"] for s in self.spreads]
        self.assertEqual(len(names), 6)
        for part in ("3 카드 스프레드", "기초 3카드", "교차 3카드", "관계 3카드", "호스슈 7카드", "켈트 십자가"):
            self.assertTrue(any(part in n for n in names), part)

    def test_every_position_has_a_short_label_and_a_meaning(self):
        for spread in self.spreads:
            self.assertEqual(len(spread["positions"]), spread["card_count"], spread["name"])
            for position in spread["positions"]:
                label = position.get("label") or (position.get("meanings") or [""])[0]
                self.assertTrue(label and len(label) <= 20, (spread["name"], position))

    def test_each_spread_has_a_one_line_use_that_fits_the_selection_prompt(self):
        for spread in self.spreads:
            self.assertTrue(0 < len(spread["when_to_use"]) <= 60, spread["name"])

    def test_the_raw_extraction_data_is_untouched(self):
        with open(os.path.join(app.BASE_DIR, "output", "spreads.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)), 28)

    def test_horseshoe_is_marked_for_its_own_layout(self):
        horseshoe = next(s for s in self.spreads if "호스슈" in s["name"])
        self.assertEqual((horseshoe["card_count"], horseshoe["layout"]), (7, "horseshoe"))


class SelectSpreadCandidatesTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_active_spreads_and_the_comparison_spread_are_offered(self):
        seen = {}

        def create(**kwargs):
            seen["prompt"] = kwargs["messages"][0]["content"]
            text = '{"index": 5, "name_translated": "", "reason": "r", "options_count": 0}'
            return mock.Mock(content=[mock.Mock(type="text", text=text)])

        client = mock.Mock(messages=mock.Mock(create=create))
        req = app.SpreadSelectRequest(question="내년 상반기 일 전망이 궁금해", language="ko", mode="reading")
        with mock.patch.object(app.anthropic, "Anthropic", return_value=client):
            spread = await app.select_spread(req, user={"sub": "u1"})
        lines = [l for l in seen["prompt"].splitlines() if l[:2] in {f"{i}." for i in range(1, 10)}]
        self.assertEqual(len(lines), 7)                                   # 활성 6종 + 선택 비교 1개
        self.assertIn("호스슈 7카드 스프레드", seen["prompt"])
        self.assertNotIn("전차", seen["prompt"])                           # 좁은 용도의 카드별 스프레드는 빠졌다
        self.assertEqual(spread["name"], "호스슈 7카드 스프레드")


if __name__ == "__main__":
    unittest.main()
