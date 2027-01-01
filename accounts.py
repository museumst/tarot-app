"""계정 삭제. App Store 심사 지침은 계정을 만드는 앱이 앱 안에서 계정 삭제도 제공하도록 요구한다.

지우는 것: 저장한 리딩, 크레딧 이용내역, 사용자 문서(잔액), Firebase 로그인 계정.
남기는 것: payments·refundLedger 의 결제 기록(거래 기록 보존과 환불 처리에 필요).
"""
import json
import os

_BATCH = 200


class AccountStore:
    def __init__(self, db, http=None, project: str = ""):
        self.db = db
        self._http = http
        self._project = project

    @classmethod
    def from_env(cls, db):
        info = json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT_JSON"])
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/identitytoolkit"])
        return cls(db, AuthorizedSession(credentials), info["project_id"])

    def delete(self, uid: str) -> None:
        """여러 번 불러도 안전하다. 중간에 실패하면 다시 시도해 남은 것을 지운다."""
        user = self.db.collection("users").document(uid)
        for name in ("readings", "creditHistory"):
            while True:
                docs = list(user.collection(name).limit(_BATCH).stream())
                for doc in docs:
                    doc.reference.delete()
                if len(docs) < _BATCH:
                    break
        user.delete()
        response = self._http.post(
            f"https://identitytoolkit.googleapis.com/v1/projects/{self._project}/accounts:delete",
            json={"localId": uid}, timeout=10)
        if response.status_code != 200 and "USER_NOT_FOUND" not in response.text:
            raise RuntimeError(f"auth delete failed: {response.status_code}")
