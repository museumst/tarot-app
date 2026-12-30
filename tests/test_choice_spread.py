import unittest
from unittest import mock

import app


class FakeStream:
    stop_reason = "end_turn"

    async def get_final_message(self):
        return type("Final", (), {"stop_reason": self.stop_reason})()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    @property
    def text_stream(self):
        async def chunks():
            yield "reading"
        return chunks()


class FakeMessages:
    def stream(self, **kwargs):
        self.prompt = kwargs
        return FakeStream()


class ChoiceSpreadTest(unittest.TestCase):
    def test_korean_spread_has_five_fixed_positions_in_draw_order(self):
        spread = app.build_choice_spread("ko", mock.Mock(side_effect=AssertionError("no AI call for ko")))
        self.assertEqual(spread["card_count"], 5)
        self.assertEqual(spread["layout"], "choice")
        self.assertEqual(spread["name"], app.CHOICE_SPREAD_NAME)
        self.assertEqual([p["label"] for p in spread["positions"]],
                         ["현재 상황", "선택지 A의 가까운 미래", "선택지 A의 결과",
                          "선택지 B의 가까운 미래", "선택지 B의 결과"])
        self.assertTrue(all(p["meanings"] for p in spread["positions"]))

    def test_other_languages_get_translated_name_and_reason(self):
        reply = mock.Mock(content=[mock.Mock(type="text", text='{"name": "Two-Option Spread (5 cards)", "reason": "Because."}')])
        client = mock.Mock(messages=mock.Mock(create=mock.Mock(return_value=reply)))
        spread = app.build_choice_spread("en", client)
        self.assertEqual(spread["name_translated"], "Two-Option Spread (5 cards)")
        self.assertEqual(spread["name"], app.CHOICE_SPREAD_NAME)       # 서버가 구분하는 이름은 한국어 그대로

    def test_translation_failure_falls_back_instead_of_breaking(self):
        client = mock.Mock(messages=mock.Mock(create=mock.Mock(side_effect=RuntimeError("down"))))
        spread = app.build_choice_spread("ja", client)
        self.assertEqual(spread["name_translated"], app.CHOICE_SPREAD_NAME)

    def test_positions_are_copied_not_shared(self):
        a = app.build_choice_spread("ko", None)
        a["positions"][0]["meanings"].append("x")
        b = app.build_choice_spread("ko", None)
        self.assertEqual(len(b["positions"][0]["meanings"]), 1)

    def test_question_mode_comparison_spread_is_unchanged(self):
        spread = app.build_comparison_spread(2, "ko", None)
        self.assertEqual(spread["card_count"], 3)
        self.assertNotIn("layout", spread)


class SelectSpreadEndpointTest(unittest.IsolatedAsyncioTestCase):
    async def test_choice_mode_returns_the_five_card_spread(self):
        req = app.SpreadSelectRequest(question="선택지 A: 가 vs 선택지 B: 나", language="ko", mode="choice")
        with mock.patch.object(app.anthropic, "Anthropic", return_value=mock.Mock()):
            spread = await app.select_spread(req, user={"sub": "u1"})
        self.assertEqual((spread["card_count"], spread["layout"]), (5, "choice"))


class QuestionModeRoutingTest(unittest.IsolatedAsyncioTestCase):
    def ai_answer(self, options_count):
        text = '{"index": 1, "name_translated": "", "reason": "r", "options_count": %d}' % options_count
        block = mock.Mock(type="text", text=text)
        return mock.Mock(messages=mock.Mock(create=mock.Mock(return_value=mock.Mock(content=[block]))))

    async def select(self, question, options_count):
        req = app.SpreadSelectRequest(question=question, language="ko", mode="reading")
        with mock.patch.object(app.anthropic, "Anthropic", return_value=self.ai_answer(options_count)):
            return await app.select_spread(req, user={"sub": "u1"})

    async def test_two_option_question_gets_the_five_card_spread(self):
        spread = await self.select("새 프로젝트를 할지 말지 고민돼", 2)
        self.assertEqual((spread["card_count"], spread["layout"]), (5, "choice"))
        self.assertEqual(spread["name"], app.CHOICE_SPREAD_NAME)

    async def test_three_option_question_keeps_the_comparison_spread(self):
        spread = await self.select("제주도, 부산, 강릉 중 어디로 갈까", 3)
        self.assertEqual(spread["card_count"], 4)
        self.assertNotIn("layout", spread)

    async def test_five_options_still_get_a_six_card_spread(self):
        spread = await self.select("망원, 연남, 성수, 문래, 을지로 중 어디가 좋을까", 5)
        self.assertEqual(spread["card_count"], 6)

    async def test_more_than_five_options_asks_to_narrow_down(self):
        spread = await self.select("영어, 일본어, 중국어, 스페인어, 프랑스어, 독일어 중 뭐가 좋을까", 6)
        self.assertEqual(spread, {"too_many_options": True, "options_count": 6, "max_options": 5})


class ReadingPromptTest(unittest.IsolatedAsyncioTestCase):
    async def system_prompt(self, spread_name, question, card_count=1):
        messages = FakeMessages()
        client = type("Client", (), {"messages": messages})()
        request = app.ReadingRequest(
            question=question, spread_name=spread_name, language="ko",
            cards=[app.DrawnCard(name_ko="바보", name_en="THE FOOL", meaning="m", reversed=False)] * card_count)
        store = type("Store", (), {"consume_reading": lambda self, *a: {"kind": "free", "free_used": 1, "credits": 0}})()
        with mock.patch.object(app.anthropic, "AsyncAnthropic", return_value=client), \
                mock.patch.object(app, "get_credit_store", return_value=store):
            response = await app.tarot_reading(request, user={"sub": "u1", "email": "reader@example.test"})
            [_ async for _ in response.body_iterator]
        return messages.prompt["system"]

    async def test_five_card_spread_uses_its_own_instructions_only(self):
        prompt = await self.system_prompt(app.CHOICE_SPREAD_NAME, "선택지 A: 가 vs 선택지 B: 나")
        self.assertIn("fixed 5-card layout", prompt)
        self.assertIn("Scenario A is cards 1-2-3 and scenario B is cards 1-4-5", prompt)
        self.assertIn("do NOT force a winner", prompt)
        self.assertNotIn("Treat EACH card except the last one", prompt)       # 3장 비교 지침과 섞이지 않는다

    async def test_ordinary_spread_has_a_fixed_closing_structure(self):
        prompt = await self.system_prompt("기초 3카드 스프레드 - 미래를 향한 조언", "내년 상반기 일 전망", card_count=3)
        for heading in ("<카드들의 연결과 흐름>", "<종합 메시지>", "<구체적인 조언>"):
            self.assertIn(heading, prompt)
        self.assertLess(prompt.index("<카드들의 연결과 흐름>"), prompt.index("<종합 메시지>"))
        self.assertLess(prompt.index("<종합 메시지>"), prompt.index("<구체적인 조언>"))
        self.assertNotIn("<최종 판단>", prompt)                               # 선택 질문 지침과 섞이지 않는다

    async def test_single_card_reading_skips_the_connections_section(self):
        prompt = await self.system_prompt("1카드 스프레드", "오늘의 흐름", card_count=1)
        self.assertNotIn("<카드들의 연결과 흐름>", prompt)
        self.assertIn("<종합 메시지>", prompt)

    async def test_choice_readings_do_not_get_the_ordinary_structure(self):
        for name in (app.CHOICE_SPREAD_NAME, "양자택일 비교 스프레드"):
            prompt = await self.system_prompt(name, "선택지 A: 가 vs 선택지 B: 나", card_count=3)
            self.assertNotIn("<카드들의 연결과 흐름>", prompt)
            self.assertIn("<최종 판단>", prompt)

    async def test_three_card_comparison_keeps_the_original_instructions(self):
        prompt = await self.system_prompt("양자택일 비교 스프레드", "선택지 A: 가 vs 선택지 B: 나")
        self.assertIn("Treat EACH card except the last one", prompt)
        self.assertNotIn("fixed 5-card layout", prompt)


if __name__ == "__main__":
    unittest.main()
