import importlib.util
import unittest
from types import SimpleNamespace
from unittest import mock

import accounts
import apple_iap
import app
import refunds
from tests.test_credits import make_store

UID = "u1"


def tx(**overrides):
    data = dict(productId="com.ultratarot.app.credits.17", transactionId="2000001", revocationDate=None, quantity=1,
                appAccountToken=apple_iap.account_token(UID), currency="KRW", price=5000000)
    return SimpleNamespace(**{**data, **overrides})


class FakeVerifier:
    def __init__(self, transaction, kind="REFUND"):
        self._tx, self._kind = transaction, kind

    def transaction(self, signed):
        return self._tx

    def notification(self, signed):
        return SimpleNamespace(notificationType=self._kind, data=SimpleNamespace(signedTransactionInfo="jws"))


class FakeRefundStore:
    """refunds.FirestoreStore.apply_refund 와 같은 계산을 메모리에서 한다."""
    def __init__(self, db):
        self.db, self.ledger = db, {}

    def apply_refund(self, uid, payment_id, cancelled_total, target_remove, meta):
        user = self.db.docs[("users", uid)]
        plan = refunds.plan_refund(balance=user["credits"], ledger=self.ledger.get(payment_id, {}),
                                   cancelled_total=cancelled_total, target_remove=target_remove)
        if not plan["noop"]:
            user["credits"] -= plan["remove_now"]
            self.ledger[payment_id] = plan["ledger"]
        return plan


class GrantTest(unittest.TestCase):
    def grant(self, store, transaction, uid=UID):
        return apple_iap.grant(FakeVerifier(transaction), store, "jws", uid, "a@example.com")

    def test_grants_once_per_transaction(self):
        db, store = make_store()
        self.assertEqual(self.grant(store, tx()), {"credits": 17, "balance": 17, "already": False})
        self.assertEqual(self.grant(store, tx()), {"credits": 17, "balance": 17, "already": True})
        self.assertEqual(db.history(UID)[0]["amount"], 5000)

    def test_products_match_the_web_price_table(self):
        self.assertEqual(sorted(apple_iap.PRODUCTS.values()), [9, 17, 36])

    def test_rejects_unknown_product_refund_and_other_account(self):
        _, store = make_store()
        with self.assertRaises(apple_iap.AppleError):
            self.grant(store, tx(productId="com.other.app.credits.99"))
        with self.assertRaises(apple_iap.AppleError):
            self.grant(store, tx(revocationDate=1))
        with self.assertRaises(apple_iap.WrongAccountError):
            self.grant(store, tx(), uid="u2")

    def test_transaction_without_account_mark_cannot_be_claimed_twice(self):
        _, store = make_store()
        self.grant(store, tx(appAccountToken=None))
        with self.assertRaises(PermissionError):
            self.grant(store, tx(appAccountToken=None), uid="u2")

    def test_money_units(self):
        self.assertEqual(apple_iap.money(tx()), ("KRW", 5000))
        self.assertEqual(apple_iap.money(tx(currency="USD", price=4990)), ("USD", 499))
        self.assertEqual(apple_iap.money(tx(currency="EUR", price=4990)), ("EUR", 4.99))

    def test_account_token_matches_the_app(self):
        # ios/UltraTarotTests 의 accountToken 테스트와 같은 값이어야 한다
        self.assertEqual(apple_iap.account_token("test-user"), "b28f55a5-c74c-5ede-854d-91a7f94582bb")


class RefundTest(unittest.TestCase):
    def run_refund(self, balance_used=0, repeat=1, kind="REFUND"):
        db, store = make_store()
        apple_iap.grant(FakeVerifier(tx()), store, "jws", UID, "a@example.com")
        db.docs[("users", UID)]["credits"] -= balance_used
        store.purchase = lambda pid: db.docs.get(("payments", pid))
        refund_store = FakeRefundStore(db)
        for _ in range(repeat):
            result = apple_iap.process_notification(FakeVerifier(tx(), kind), store, refund_store, "jws")
        return db.docs[("users", UID)]["credits"], result

    def test_refund_removes_the_purchased_credits_once(self):
        self.assertEqual(self.run_refund()[0], 0)
        credits, result = self.run_refund(repeat=2)
        self.assertEqual((credits, result["status"]), (0, "noop"))

    def test_refund_after_use_never_goes_negative_and_warns(self):
        credits, result = self.run_refund(balance_used=5)
        self.assertEqual((credits, result["remove_now"], result["shortfall"]), (0, 12, 5))
        self.assertIn("확인 필요", apple_iap.build_notification(result))

    def test_other_notifications_are_ignored(self):
        self.assertEqual(self.run_refund(kind="CONSUMPTION_REQUEST"), (17, None))


@unittest.skipUnless(importlib.util.find_spec("appstoreserverlibrary"), "app-store-server-library 가 설치된 환경에서만")
class RealVerifierTest(unittest.TestCase):
    def test_forged_transaction_is_rejected(self):
        with mock.patch.dict("os.environ", {"APPLE_APP_ID": "123"}):
            verifier = apple_iap.Verifier()
        self.assertEqual(len(verifier._verifiers), 2)
        for forged in ("not-a-jws", "eyJhbGciOiJub25lIn0.eyJwcm9kdWN0SWQiOiJ4In0."):
            with self.assertRaises(apple_iap.AppleError):
                verifier.transaction(forged)
            with self.assertRaises(apple_iap.AppleError):
                verifier.notification(forged)


class AccountDeleteTest(unittest.TestCase):
    def make(self, status=200, text=""):
        db = mock.MagicMock()
        docs = {"readings": [mock.Mock(), mock.Mock()], "creditHistory": [mock.Mock()]}
        user = db.collection.return_value.document.return_value
        user.collection.side_effect = lambda name: mock.Mock(
            limit=lambda n: mock.Mock(stream=lambda: iter(docs[name])))
        http = mock.Mock()
        http.post.return_value = mock.Mock(status_code=status, text=text)
        return accounts.AccountStore(db, http, "proj"), user, docs, http

    def test_deletes_data_and_login(self):
        store, user, docs, http = self.make()
        store.delete(UID)
        for doc in docs["readings"] + docs["creditHistory"]:
            doc.reference.delete.assert_called_once()
        user.delete.assert_called_once()
        self.assertEqual(http.post.call_args.kwargs["json"], {"localId": UID})

    def test_reports_failure_but_accepts_already_deleted_login(self):
        with self.assertRaises(RuntimeError):
            self.make(500, "error")[0].delete(UID)
        self.make(400, "USER_NOT_FOUND")[0].delete(UID)


class RouteTest(unittest.TestCase):
    def test_login_is_required(self):
        from fastapi.testclient import TestClient
        client = TestClient(app.app)
        self.assertEqual(client.post("/api/apple/purchase", json={"signed_transaction": "x"}).status_code, 401)
        self.assertEqual(client.delete("/api/account").status_code, 401)

    def test_wrong_account_and_duplicate_have_distinct_codes(self):
        from fastapi.testclient import TestClient
        app.app.dependency_overrides[app.require_user] = lambda: {"sub": UID, "email": "a@example.com"}
        self.addCleanup(app.app.dependency_overrides.clear)
        client = TestClient(app.app)
        for error, status in ((apple_iap.WrongAccountError(), 403), (PermissionError(), 409),
                              (apple_iap.AppleError(), 400), (apple_iap.AppleTemporaryError(), 503)):
            with mock.patch.object(app, "get_apple_verifier"), mock.patch.object(app, "get_credit_store"), \
                 mock.patch.object(apple_iap, "grant", side_effect=error):
                self.assertEqual(client.post("/api/apple/purchase", json={"signed_transaction": "x"}).status_code, status)


if __name__ == "__main__":
    unittest.main()
