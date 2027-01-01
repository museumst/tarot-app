"""아이폰 앱의 인앱결제: 거래 확인 → 크레딧 지급, 환불 알림 → 크레딧 회수.

흐름
  1. 앱이 App Store 가 서명한 거래(JWS)를 POST /api/apple/purchase 로 보낸다.
  2. 서버가 Apple 루트 인증서로 서명을 확인하고, 상품표에 따라 크레딧을 지급한다(거래번호당 1번만).
  3. 고객이 Apple 에서 환불받으면 Apple 이 POST /api/apple/notifications 로 알려 주고, 서버가 그 크레딧을 회수한다.

앱이 보낸 금액이나 크레딧 수는 믿지 않는다. 서명된 거래 안의 상품 번호만 쓴다.

환경변수
  APPLE_APP_ID : App Store Connect 의 앱 ID(숫자). 없으면 Sandbox(심사·TestFlight) 거래만 확인할 수 있다.
"""
import hashlib
import os
import uuid
from typing import Optional

BUNDLE_ID = "com.ultratarot.app"
# 상품 번호 → 크레딧. ios/UltraTarot/Core/AppConfig.swift 의 products 와 같다.
PRODUCTS = {f"{BUNDLE_ID}.credits.{n}": n for n in (9, 17, 36)}
_CERT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs", "AppleRootCA-G3.cer")


class AppleError(Exception):
    """서명·상품이 올바르지 않은 거래."""


class AppleTemporaryError(Exception):
    """Apple 인증서 상태 확인 등이 일시적으로 실패했다. 나중에 다시 시도하면 된다."""


class WrongAccountError(Exception):
    """구매한 계정과 로그인한 계정이 다르다."""


def account_token(uid: str) -> str:
    """구매할 때 앱이 거래에 넣는 계정 표시. 앱의 Shop.accountToken 과 같은 계산이다."""
    digest = hashlib.sha1(f"{BUNDLE_ID}:{uid}".encode()).digest()[:16]
    return str(uuid.UUID(bytes=digest, version=5))


def payment_id(transaction_id: str) -> str:
    return f"apple_{transaction_id}"


def money(transaction) -> tuple:
    """(통화, 최소단위 금액). Apple 은 가격을 1/1000 단위로 준다. USD 는 센트, 그 밖은 통화 단위로 기록한다."""
    currency = (transaction.currency or "").upper()
    price = int(transaction.price or 0)
    if currency == "USD":
        return currency, round(price / 10)
    amount = price / 1000
    return currency, int(amount) if amount == int(amount) else round(amount, 2)


class Verifier:
    """App Store 서명 확인. 출시된 앱의 거래와 심사·TestFlight(Sandbox) 거래를 모두 받는다."""

    def __init__(self):
        from appstoreserverlibrary.models.Environment import Environment
        from appstoreserverlibrary.signed_data_verifier import SignedDataVerifier
        with open(_CERT, "rb") as f:
            roots = [f.read()]
        self._verifiers = []
        app_id = os.environ.get("APPLE_APP_ID", "").strip()
        if app_id:
            self._verifiers.append(SignedDataVerifier(roots, True, Environment.PRODUCTION, BUNDLE_ID, int(app_id)))
        self._verifiers.append(SignedDataVerifier(roots, True, Environment.SANDBOX, BUNDLE_ID))

    def _first(self, method: str, signed: str):
        from appstoreserverlibrary.signed_data_verifier import VerificationException, VerificationStatus
        temporary = False
        for verifier in self._verifiers:
            try:
                return getattr(verifier, method)(signed)
            except VerificationException as exc:
                temporary = temporary or exc.status == VerificationStatus.RETRYABLE_VERIFICATION_FAILURE
        raise AppleTemporaryError() if temporary else AppleError("verification failed")

    def transaction(self, signed: str):
        return self._first("verify_and_decode_transaction", signed)

    def notification(self, signed: str):
        return self._first("verify_and_decode_notification", signed)


def grant(verifier, credit_store, signed: str, uid: str, email: str) -> dict:
    """거래를 확인하고 크레딧을 지급한다. 이미 다른 계정에 지급된 거래면 PermissionError."""
    tx = verifier.transaction(signed)
    credits = PRODUCTS.get(tx.productId)
    if credits is None or not tx.transactionId:
        raise AppleError("unknown product")
    if tx.revocationDate:
        raise AppleError("refunded transaction")
    if tx.appAccountToken and str(tx.appAccountToken).lower() != account_token(uid):
        raise WrongAccountError()
    credits *= max(1, int(tx.quantity or 1))
    currency, amount = money(tx)
    result = credit_store.grant_purchase(uid, email, payment_id(tx.transactionId), credits, currency, amount)
    return {"credits": credits, "balance": result["credits"], "already": result["already"]}


def process_notification(verifier, credit_store, refund_store, signed: str) -> Optional[dict]:
    """Apple 서버 알림. 환불이면 지급했던 크레딧을 회수하고 결과를 돌려준다. 그 밖의 알림은 None."""
    note = verifier.notification(signed)
    kind = getattr(note.notificationType, "value", note.notificationType)
    if kind not in ("REFUND", "REFUND_REVERSED") or not note.data or not note.data.signedTransactionInfo:
        return None
    tx = verifier.transaction(note.data.signedTransactionInfo)
    pid = payment_id(tx.transactionId)
    if kind == "REFUND_REVERSED":
        return {"status": "reversed", "payment_id": pid}
    owner = credit_store.purchase(pid)
    if owner is None:
        return {"status": "not_granted", "payment_id": pid}
    currency, amount = money(tx)
    plan = refund_store.apply_refund(owner["uid"], pid, max(1, amount), int(owner["credits"]),
                                     {"currency": currency, "total": amount})
    return {"status": "noop" if plan["noop"] else "ok", "payment_id": pid,
            "remove_now": plan["remove_now"], "shortfall": plan["shortfall"]}


def build_notification(result: Optional[dict]) -> Optional[str]:
    """운영자에게 보낼 한 줄 알림. 개인정보는 넣지 않는다."""
    if not result:
        return None
    ref = f"앱 결제 …{result['payment_id'][-8:]}"
    if result["status"] == "ok" and result["shortfall"]:
        return (f"⚠️ 앱 환불, 확인 필요: {ref}. 크레딧 {result['remove_now']}개를 회수했지만 "
                f"{result['shortfall']}개는 이미 사용해 회수하지 못했습니다.")
    if result["status"] == "ok":
        return f"💸 앱 환불: {ref} → 크레딧 {result['remove_now']}개 회수"
    if result["status"] == "reversed":
        return f"⚠️ 앱 환불 취소, 확인 필요: {ref}. Apple 이 환불을 되돌렸으므로 회수한 크레딧을 다시 넣어 주세요."
    if result["status"] == "not_granted":
        return f"⚠️ 앱 환불, 확인 필요: {ref}. 크레딧을 지급한 기록이 없어 회수하지 않았습니다."
    return None
