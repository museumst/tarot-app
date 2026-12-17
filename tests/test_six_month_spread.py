import re
import unittest
from unittest import mock

import app
from test_choice_spread import FakeMessages


class SixMonthSpreadTest(unittest.TestCase):
    def test_korean_spread_has_six_monthly_positions_in_order(self):
        spread = app.build_six_month_spread("ko", mock.Mock(side_effect=AssertionError("no AI call for ko")))
        self.assertEqual(spread["card_count"], 6)
        self.assertEqual(spread["name"], app.SIX_MONTH_SPREAD_NAME)
        self.assertNotIn("layout", spread)                     # 6장 기본 배치(3×2)를 쓴다
        self.assertEqual([p["label"] for p in spread["positions"]],
                         ["첫 번째 달", "두 번째 달", "세 번째 달", "네 번째 달", "다섯 번째 달", "여섯 번째 달"])
        self.assertEqual([p["position"] for p in spread["positions"]], [1, 2, 3, 4, 5, 6])

    def test_labels_have_no_digits(self):
        # 결과 화면은 제목 속 숫자를 카드 번호로 읽으므로 자리 제목에 숫자가 있으면 안 된다
        for p in app.SIX_MONTH_SPREAD_POSITIONS:
            self.assertIsNone(re.search(r"\d", p["label"]), p["label"])

    def test_other_languages_get_translated_name(self):
        reply = mock.Mock(content=[mock.Mock(type="text", text='{"name": "6-Month Outlook Spread", "reason": "Because."}')])
        client = mock.Mock(messages=mock.Mock(create=mock.Mock(return_value=reply)))
        spread = app.build_six_month_spread("en", client)
        self.assertEqual(spread["name_translated"], "6-Month Outlook Spread")
        self.assertEqual(spread["name"], app.SIX_MONTH_SPREAD_NAME)

    def test_positions_are_copied_not_shared(self):
        a = app.build_six_month_spread("ko", None)
        a["positions"][0]["meanings"].append("x")
        b = app.build_six_month_spread("ko", None)
        self.assertEqual(len(b["positions"][0]["meanings"]), 1)

    def test_six_month_link_is_in_the_site_nav(self):
        nav = app.render_site_nav("ko")
        self.assertIn('mode=six', nav)
        self.assertIn('6개월 운세', nav)
        self.assertLess(nav.index('mode=choice'), nav.index('mode=six'))
        self.assertLess(nav.index('mode=six'), nav.index('mode=today'))

    def test_client_spread_matches_server(self):
        # 화면은 서버에 묻지 않고 6장 배치를 직접 만든다: 이름이 같아야 리딩에 6개월 전용 지침이 붙는다
        from pathlib import Path
        html = (Path(app.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f"const SIX_MONTH_SPREAD_NAME = '{app.SIX_MONTH_SPREAD_NAME}';", html)
        self.assertIn("const SIX_MONTH_ORDINALS = " + str(app._MONTH_ORDINALS) + ";", html)
        self.assertIn("label: `${word} 번째 달`", html)


class SixMonthEndpointTest(unittest.IsolatedAsyncioTestCase):
    async def test_six_mode_returns_the_six_card_spread_without_choosing(self):
        req = app.SpreadSelectRequest(question="앞으로 6개월의 전반적인 운세", language="ko", mode="six")
        with mock.patch.object(app.anthropic, "Anthropic", return_value=mock.Mock()):
            spread = await app.select_spread(req, user={"sub": "u1"})
        self.assertEqual((spread["card_count"], spread["name"]), (6, app.SIX_MONTH_SPREAD_NAME))

    async def test_reading_prompt_uses_six_month_instructions(self):
        messages = FakeMessages()
        client = type("Client", (), {"messages": messages})()
        request = app.ReadingRequest(
            question="연애 vs 일", spread_name=app.SIX_MONTH_SPREAD_NAME, language="ko",
            cards=[app.DrawnCard(name_ko="바보", name_en="THE FOOL", meaning="m", reversed=False)] * 6)
        store = type("Store", (), {"consume_reading": lambda self, *a: {"kind": "free", "free_used": 1, "credits": 0}})()
        with mock.patch.object(app.anthropic, "AsyncAnthropic", return_value=client), \
                mock.patch.object(app, "get_credit_store", return_value=store):
            response = await app.tarot_reading(request, user={"sub": "u1", "email": "reader@example.test"})
            [_ async for _ in response.body_iterator]
        prompt = messages.prompt["system"]
        self.assertIn("SIX-MONTH OUTLOOK", prompt)
        self.assertIn("Do not name calendar months", prompt)
        for heading in ("<카드들의 연결과 흐름>", "<종합 메시지>", "<구체적인 조언>"):
            self.assertIn(heading, prompt)
        self.assertNotIn("<최종 판단>", prompt)          # 질문에 'vs'가 있어도 선택 지침이 섞이지 않는다


if __name__ == "__main__":
    unittest.main()
