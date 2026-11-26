import unittest
from unittest import mock

import app


class ClaudeKwargsTest(unittest.TestCase):
    def test_haiku_55_gets_low_effort(self):
        with mock.patch.object(app, "CLAUDE_MODEL", "claude-haiku-5-5"):
            kwargs = app.claude_kwargs(1234)
        self.assertEqual(kwargs["model"], "claude-haiku-5-5")
        self.assertEqual(kwargs["max_tokens"], 1234)
        self.assertEqual(kwargs["extra_body"], {"output_config": {"effort": "low"}})

    def test_older_model_does_not_send_effort(self):
        with mock.patch.object(app, "CLAUDE_MODEL", "claude-haiku-4-5-20251001"):
            kwargs = app.claude_kwargs(300)
        self.assertEqual(kwargs, {"model": "claude-haiku-4-5-20251001", "max_tokens": 300})


class FirstTextTest(unittest.TestCase):
    def test_skips_a_leading_thinking_block(self):
        thinking = mock.Mock(type="thinking", spec=["type"])
        text = mock.Mock(type="text", text="{\"index\": 1}")
        message = mock.Mock(content=[thinking, text])
        self.assertEqual(app.first_text(message), '{"index": 1}')

    def test_no_text_block_gives_empty_string(self):
        self.assertEqual(app.first_text(mock.Mock(content=[mock.Mock(type="thinking", spec=["type"])])), "")


class RefusedStream:
    stop_reason = "refusal"

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    @property
    def text_stream(self):
        async def chunks():
            return
            yield  # 글이 한 글자도 없는 스트림
        return chunks()

    async def get_final_message(self):
        return type("Final", (), {"stop_reason": self.stop_reason})()


class RefusalTest(unittest.IsolatedAsyncioTestCase):
    async def test_refusal_without_text_restores_the_credit(self):
        messages = type("Messages", (), {"stream": lambda self, **kw: RefusedStream()})()
        client = type("Client", (), {"messages": messages})()
        restore = mock.Mock()
        store = type("Store", (), {
            "consume_reading": lambda self, *a: {"kind": "credit", "free_used": 2, "credits": 4},
            "restore_reading": restore,
        })()
        request = app.ReadingRequest(
            question="q", spread_name="s", language="ko",
            cards=[app.DrawnCard(name_ko="바보", name_en="THE FOOL", meaning="m", reversed=False)])
        with mock.patch.object(app.anthropic, "AsyncAnthropic", return_value=client), \
                mock.patch.object(app, "get_credit_store", return_value=store):
            response = await app.tarot_reading(request, user={"sub": "u1", "email": "reader@example.test"})
            with self.assertRaises(RuntimeError):
                [_ async for _ in response.body_iterator]
        restore.assert_called_once_with("u1", "credit")


if __name__ == "__main__":
    unittest.main()
