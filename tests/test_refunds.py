import base64
import hashlib
import hmac
import json
import time
import unittest
from unittest import mock

from fastapi import HTTPException
from starlette.requests import Request

import app
import refunds


class MemoryStore:
    """FirestoreStore 와 같은 인터페이스의 메모리 구현(계산은 refunds.plan_refund 를 그대로 쓴다)."""

    def __init__(self, users=None, purchases=None):
        self.users = users or {}          # uid -> {"email", "credits"}
        self.purchases = purchases or {}  # payment_id -> {"uid", "credits"}
        self.ledgers = {}                 # payment_id -> dict
        self.history = []
        self.issues = []

    def purchase(self, payment_id):
        return self.purchases.get(payment_id)

    def user_exists(self, uid):
        return uid in self.users

    def record_issue(self, payment_id, kind, detail):
        self.issues.append((payment_id, kind, detail))

    def apply_refund(self, uid, payment_id, cancelled_total, target_remove, meta):
        plan = refunds.plan_refund(balance=self.users[uid]["credits"], ledger=self.ledgers.get(payment_id, {}),
                                   cancelled_total=cancelled_total, target_remove=target_remove)
        if not plan["noop"]:
            self.users[uid]["credits"] -= plan["remove_now"]
            self.ledgers[payment_id] = plan["ledger"]
            if plan["remove_now"] or plan["shortfall"]:
                self.history.append((uid, -plan["remove_now"], payment_id))
        return plan


def payment(status="PARTIAL_CANCELLED", currency="KRW", total=3000, cancelled=2500, email="a@example.com", pid="t_1"):
    return {"id": pid, "status": status, "currency": currency,
            "amount": {"total": total, "cancelled": cancelled}, "customer": {"email": email}}


class CreditsToRemoveTest(unittest.TestCase):
    def test_krw_partial_refund_matches_policy_example(self):
        # 예전 구매: 3,000원(15) 결제, 1크레딧 사용 → 환불 2,500원(수수료 300원 공제) → 14크레딧 회수
        self.assertEqual(refunds.credits_to_remove(15, "KRW", 3000, 2500), 14)
        # 현재 구매: 3,000원(9) 결제, 1크레딧 사용 → 환불 2,367원(수수료 300원 공제) → 8크레딧 회수
        self.assertEqual(refunds.credits_to_remove(9, "KRW", 3000, 2367), 8)

    def test_full_refunds_remove_every_credit(self):
        for credits in (15, 9):
            self.assertEqual(refunds.credits_to_remove(credits, "KRW", 3000, 3000), credits)    # 서비스 장애 등 전액 환불
            self.assertEqual(refunds.credits_to_remove(credits, "KRW", 3000, 2700), credits)    # 미사용 전액(수수료 공제)
            self.assertEqual(refunds.credits_to_remove(credits, "USD", 299, 299), credits)
        self.assertEqual(refunds.credits_to_remove(36, "CURRENCY_USD", 999, 999), 36)

    def test_usd_partial_refund_has_no_fee(self):
        # $2.99 결제, 1크레딧 사용 → 환불 $2.79(예전 15개) / $2.66(현재 9개)
        self.assertEqual(refunds.credits_to_remove(15, "USD", 299, 279), 14)
        self.assertEqual(refunds.credits_to_remove(9, "USD", 299, 266), 8)

    def test_nothing_granted_or_no_cancellation_removes_nothing(self):
        self.assertEqual(refunds.credits_to_remove(0, "KRW", 3000, 3000), 0)
        self.assertEqual(refunds.credits_to_remove(15, "KRW", 3000, 0), 0)

    def test_result_is_clamped_to_purchased_credits(self):
        self.assertEqual(refunds.credits_to_remove(15, "KRW", 3000, 2999), 15)


class ProcessCancellationTest(unittest.TestCase):
    def store(self, credits=15, granted=15):
        return MemoryStore({"u1": {"email": "a@example.com", "credits": credits}},
                           {"t_1": {"uid": "u1", "credits": granted}})

    def test_full_refund_removes_the_credits_actually_granted(self):
        prices = [("KRW", 3000), ("KRW", 5000), ("KRW", 10000), ("USD", 299), ("USD", 499), ("USD", 999)]
        for quantities in ((15, 28, 60), (9, 17, 36)):              # 예전 수량, 현재 수량
            for (currency, total), granted in zip(prices, quantities * 2):
                with self.subTest(currency=currency, total=total, granted=granted):
                    store = self.store(credits=100, granted=granted)
                    result = refunds.process_cancellation(
                        store, payment(status="CANCELLED", currency=currency, total=total, cancelled=total))
                    self.assertEqual(result["remove_now"], granted)
                    self.assertEqual(store.users["u1"]["credits"], 100 - granted)

    def test_partial_duplicate_then_full_refund_of_current_quantity(self):
        store = self.store(credits=20, granted=9)
        refunds.process_cancellation(store, payment(cancelled=1367))            # (1,367+300) ÷ 333.3 = 5크레딧
        self.assertEqual(store.users["u1"]["credits"], 15)
        again = refunds.process_cancellation(store, payment(cancelled=1367))    # 같은 웹훅 중복 수신
        self.assertEqual(again["status"], "noop")
        self.assertEqual(store.users["u1"]["credits"], 15)
        refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000))
        self.assertEqual(store.users["u1"]["credits"], 11)                      # 합계 9크레딧
        self.assertEqual(store.ledgers["t_1"]["creditsRemoved"], 9)

    def test_partial_refund_removes_remaining_credits(self):
        store = self.store(credits=14)
        result = refunds.process_cancellation(store, payment())
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["remove_now"], 14)
        self.assertEqual(store.users["u1"]["credits"], 0)
        self.assertEqual(store.history, [("u1", -14, "t_1")])

    def test_repeated_webhook_does_not_remove_twice(self):
        store = self.store(credits=30)
        refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000))
        again = refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000))
        self.assertEqual(again["status"], "noop")
        self.assertEqual(store.users["u1"]["credits"], 15)

    def test_multiple_partial_refunds_use_cumulative_amount(self):
        store = self.store(credits=15)
        refunds.process_cancellation(store, payment(currency="USD", total=299, cancelled=150))   # 8크레딧
        first = store.users["u1"]["credits"]
        refunds.process_cancellation(store, payment(status="CANCELLED", currency="USD", total=299, cancelled=299))
        self.assertEqual(first, 7)
        self.assertEqual(store.users["u1"]["credits"], 0)          # 합계 15크레딧, 두 번째에 나머지 7개 회수

    def test_insufficient_balance_removes_what_is_left_and_flags_review(self):
        store = self.store(credits=3)
        result = refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000))
        self.assertEqual(result["remove_now"], 3)
        self.assertEqual(result["shortfall"], 12)
        self.assertEqual(store.users["u1"]["credits"], 0)            # 음수가 되지 않는다
        self.assertTrue(store.ledgers["t_1"]["needsReview"])

    def test_non_cancelled_payment_is_ignored(self):
        store = self.store()
        self.assertEqual(refunds.process_cancellation(store, payment(status="PAID", cancelled=0))["status"], "ignored")
        self.assertEqual(store.users["u1"]["credits"], 15)

    def test_credits_are_removed_from_the_account_that_received_them(self):
        store = self.store()
        store.users["u2"] = {"email": "a@example.com", "credits": 5}            # 같은 이메일의 다른 계정
        for email in ("a@example.com", "other@example.com", ""):                # 구매자 이메일과 무관하다
            store.users["u1"]["credits"] = 15
            store.ledgers = {}
            result = refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000, email=email))
            self.assertEqual((result["status"], result["uid"]), ("ok", "u1"))
            self.assertEqual(store.users["u1"]["credits"], 0)
        self.assertEqual(store.users["u2"]["credits"], 5)

    def test_deleted_account_is_reported_and_rejoined_account_is_untouched(self):
        store = self.store()
        store.users = {"u_new": {"email": "a@example.com", "credits": 9}}       # 삭제 후 같은 이메일로 재가입
        result = refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000))
        self.assertEqual(result["status"], "user_not_found")
        self.assertEqual(store.issues[0][:2], ("t_1", "user_not_found"))
        self.assertEqual(store.users["u_new"]["credits"], 9)
        self.assertEqual(store.history, [])

    def test_payment_without_grant_record_is_reported_not_guessed(self):
        for record in (None, {"uid": "u1"}, {"credits": 9}):        # 기록 없음, 수량·uid 가 빠진 기록
            with self.subTest(record=record):
                store = self.store()
                store.purchases = {"t_1": record}
                for _ in range(2):                                  # 중복 수신해도 회수하지 않는다
                    result = refunds.process_cancellation(store, payment(status="CANCELLED", cancelled=3000))
                    self.assertEqual(result["status"], "not_granted")
                self.assertEqual(store.issues[0][:2], ("t_1", "not_granted"))
                self.assertEqual(store.users["u1"]["credits"], 15)
                self.assertEqual(store.ledgers, {})
                self.assertIn("확인 필요", refunds.build_notification(result, "t_1"))

    def test_firestore_store_reads_purchase_from_payments(self):
        db = mock.Mock()
        db.collection.return_value.document.return_value.get.return_value.to_dict.return_value = {"uid": "u1", "credits": 9}
        self.assertEqual(refunds.FirestoreStore(db).purchase("t_1")["credits"], 9)
        db.collection.assert_called_once_with("payments")
        db.collection.return_value.document.assert_called_once_with("t_1")
        self.assertIsNone(refunds.FirestoreStore(db).purchase(""))

    def test_cancelled_total_falls_back_to_cancellation_list(self):
        pay = payment()
        pay["amount"] = {"total": 3000}
        pay["cancellations"] = [{"status": "SUCCEEDED", "totalAmount": 2500}, {"status": "FAILED", "totalAmount": 500}]
        self.assertEqual(refunds.cancelled_total_of(pay), 2500)


def sign(secret, body, msg_id="msg_1", ts=None):
    ts = str(int(ts if ts is not None else time.time()))
    key = base64.b64decode(secret.split("_", 1)[1])
    sig = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"webhook-id": msg_id, "webhook-timestamp": ts, "webhook-signature": f"v1,{sig}"}


SECRET = "whsec_" + base64.b64encode(b"super-secret-key").decode()


class WebhookSignatureTest(unittest.TestCase):
    def test_valid_signature_passes(self):
        body = b'{"type":"x"}'
        refunds.verify_webhook(SECRET, sign(SECRET, body), body)

    def test_any_of_several_secrets_may_match(self):
        body = b'{"type":"x"}'
        other = "whsec_" + base64.b64encode(b"another-key").decode()
        refunds.verify_webhook(f"{other}, {SECRET}", sign(SECRET, body), body)       # 실연동+테스트 시크릿을 함께 설정
        refunds.verify_webhook(f"{SECRET} {other}", sign(other, body), body)
        with self.assertRaises(refunds.WebhookError):
            refunds.verify_webhook(f"{other}", sign(SECRET, body), body)

    def test_tampered_body_wrong_secret_and_old_timestamp_fail(self):
        body = b'{"type":"x"}'
        headers = sign(SECRET, body)
        with self.assertRaises(refunds.WebhookError):
            refunds.verify_webhook(SECRET, headers, b'{"type":"y"}')
        other = "whsec_" + base64.b64encode(b"another-key").decode()
        with self.assertRaises(refunds.WebhookError):
            refunds.verify_webhook(other, headers, body)
        with self.assertRaises(refunds.WebhookError):
            refunds.verify_webhook(SECRET, sign(SECRET, body, ts=time.time() - 3600), body)
        with self.assertRaises(refunds.WebhookError):
            refunds.verify_webhook(SECRET, {}, body)


def make_request(body: bytes, headers: dict):
    raw = [(k.encode(), v.encode()) for k, v in headers.items()]
    sent = {"done": False}

    async def receive():
        if sent["done"]:
            return {"type": "http.disconnect"}
        sent["done"] = True
        return {"type": "http.request", "body": body, "more_body": False}

    return Request({"type": "http", "method": "POST", "path": "/api/portone/webhook", "headers": raw}, receive)


class NotificationTest(unittest.TestCase):
    def test_messages_for_each_outcome(self):
        ok = {"status": "ok", "remove_now": 14, "shortfall": 0, "currency": "KRW", "cancelled": 2500}
        self.assertIn("크레딧 14개 회수", refunds.build_notification(ok, "t_abcdefghij123456"))
        self.assertIn("2,500원", refunds.build_notification(ok, "t_1"))
        usd = {"status": "ok", "remove_now": 14, "shortfall": 0, "currency": "USD", "cancelled": 279}
        self.assertIn("$2.79", refunds.build_notification(usd, "t_1"))
        short = {**ok, "remove_now": 3, "shortfall": 12}
        self.assertIn("확인 필요", refunds.build_notification(short, "t_1"))
        for status in ("user_not_found", "not_granted"):
            self.assertIn("확인 필요", refunds.build_notification({"status": status}, "t_1"))

    def test_nothing_to_report_when_noop_or_ignored(self):
        self.assertIsNone(refunds.build_notification({"status": "noop"}, "t_1"))
        self.assertIsNone(refunds.build_notification({"status": "ignored"}, "t_1"))
        self.assertIsNone(refunds.build_notification({"status": "ok", "remove_now": 0, "shortfall": 0,
                                                      "currency": "KRW", "cancelled": 0}, "t_1"))

    def test_message_contains_no_email(self):
        text = refunds.build_notification({"status": "user_not_found", "email": "a@example.com"}, "t_1")
        self.assertNotIn("@", text)


class NotifyOperatorTest(unittest.IsolatedAsyncioTestCase):
    async def test_failure_does_not_raise(self):
        with mock.patch.dict("os.environ", {"NOTIFY_DISCORD_WEBHOOK_URL": "https://discord.invalid/x"}), \
                mock.patch("httpx.AsyncClient.post", mock.AsyncMock(side_effect=RuntimeError("down"))):
            await app.notify_operator("hello")          # 예외 없이 끝나야 한다

    async def test_sends_to_discord_and_telegram_when_configured(self):
        env = {"NOTIFY_DISCORD_WEBHOOK_URL": "https://discord.invalid/x",
               "NOTIFY_TELEGRAM_BOT_TOKEN": "tok", "NOTIFY_TELEGRAM_CHAT_ID": "42"}
        with mock.patch.dict("os.environ", env), \
                mock.patch("httpx.AsyncClient.post", mock.AsyncMock()) as post:
            await app.notify_operator("hello")
        urls = [c.args[0] for c in post.await_args_list]
        self.assertEqual(urls, ["https://discord.invalid/x", "https://api.telegram.org/bottok/sendMessage"])

    async def test_does_nothing_without_configuration(self):
        with mock.patch.dict("os.environ", {"NOTIFY_DISCORD_WEBHOOK_URL": "", "NOTIFY_TELEGRAM_BOT_TOKEN": "",
                                            "NOTIFY_TELEGRAM_CHAT_ID": ""}), \
                mock.patch("httpx.AsyncClient.post", mock.AsyncMock()) as post:
            await app.notify_operator("hello")
        post.assert_not_awaited()


class WebhookEndpointTest(unittest.IsolatedAsyncioTestCase):
    async def test_not_configured_returns_503(self):
        with mock.patch.dict("os.environ", {"PORTONE_WEBHOOK_SECRET": ""}):
            with self.assertRaises(HTTPException) as caught:
                await app.portone_webhook(make_request(b"{}", {}))
        self.assertEqual(caught.exception.status_code, 503)

    async def test_bad_signature_returns_401(self):
        with mock.patch.dict("os.environ", {"PORTONE_WEBHOOK_SECRET": SECRET}):
            with self.assertRaises(HTTPException) as caught:
                await app.portone_webhook(make_request(b'{"type":"Transaction.Cancelled"}', {"webhook-id": "a"}))
        self.assertEqual(caught.exception.status_code, 401)

    async def test_other_event_types_are_ignored(self):
        body = json.dumps({"type": "Transaction.Paid", "data": {"paymentId": "t_1"}}).encode()
        with mock.patch.dict("os.environ", {"PORTONE_WEBHOOK_SECRET": SECRET}):
            result = await app.portone_webhook(make_request(body, sign(SECRET, body)))
        self.assertEqual(result["ignored"], "Transaction.Paid")

    async def test_cancel_event_refetches_payment_and_removes_credits(self):
        body = json.dumps({"type": "Transaction.PartialCancelled", "data": {"paymentId": "t_1"}}).encode()
        store = MemoryStore({"u1": {"email": "a@example.com", "credits": 14}}, {"t_1": {"uid": "u1", "credits": 15}})
        with mock.patch.dict("os.environ", {"PORTONE_WEBHOOK_SECRET": SECRET}), \
                mock.patch.object(app, "fetch_portone_payment", mock.AsyncMock(return_value=payment())) as fetch, \
                mock.patch.object(app, "get_refund_store", return_value=store), \
                mock.patch.object(app, "notify_operator", mock.AsyncMock()) as notify:
            result = await app.portone_webhook(make_request(body, sign(SECRET, body)))
        fetch.assert_awaited_once_with("t_1")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(store.users["u1"]["credits"], 0)
        notify.assert_awaited_once()
        self.assertIn("크레딧 14개 회수", notify.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
