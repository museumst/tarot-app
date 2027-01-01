"""앱 개발용 가짜 서버. AI·Firebase·결제 없이 전체 화면 흐름을 시뮬레이터에서 확인한다.

    python3 ios/devserver.py
    SIMCTL_CHILD_UT_DEV_SERVER=http://localhost:8787 xcrun simctl launch booted com.ultratarot.app

DEBUG 빌드에서만 연결되며, 이때 앱은 가짜 계정으로 로그인된 상태로 시작한다. 데이터는 메모리에만 있다.
"""
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SPREADS = json.load(open(os.path.join(ROOT, "output", "spreads_active.json"), encoding="utf-8"))
STATE = {"free_used": int(os.environ.get("FREE_USED", 0)), "credits": int(os.environ.get("CREDITS", 0)), "readings": []}
CHOICE = {"name": "양자택일 5장 스프레드", "card_count": 5, "layout": "choice", "reason": "두 선택지를 나란히 비교하기 위해 선택했습니다.",
          "positions": [{"position": i + 1, "label": l, "meanings": [l]} for i, l in enumerate(
              ["현재 상황", "선택지 A의 가까운 미래", "선택지 A의 결과", "선택지 B의 가까운 미래", "선택지 B의 결과"])]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        print(self.command, self.path)

    def reply(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.endswith("/readings"):
            self.reply({"documents": STATE["readings"][::-1]})
        elif path.endswith("/creditHistory"):
            self.reply({"documents": [{"name": "x/h1", "fields": {
                "purpose": {"stringValue": "타로 리딩"}, "credits": {"integerValue": "-1"},
                "date": {"timestampValue": "2026-12-31T03:00:00.123Z"}}}]})
        else:
            self.reply({"fields": {k: {"integerValue": str(STATE[k])} for k in ("free_used", "credits")}})

    def do_DELETE(self):
        STATE["readings"] = [r for r in STATE["readings"] if not self.path.endswith(r["name"].split("/")[-1])]
        self.reply({})

    def do_POST(self):
        path, body = urlsplit(self.path).path, self.body()
        if path == "/api/select-spread":
            time.sleep(1)
            if body["mode"] == "choice":
                return self.reply(CHOICE)
            count = int((re.search(r"(\d+)장", body["question"]) or [0, 3])[1])   # 질문에 "7장", "10장"을 쓰면 그 배열
            spread = next((s for s in SPREADS if s["card_count"] == count), SPREADS[0])
            return self.reply({**spread, "reason": "질문의 흐름을 살펴보기에 알맞은 배열이라 선택했습니다."})
        if path == "/api/reading":
            return self.reading(body)
        if path == "/api/apple/purchase":
            STATE["credits"] += 9
            return self.reply({"ok": True, "credits": 9, "balance": STATE["credits"], "already": False})
        if path.endswith("/readings"):
            STATE["readings"].append({"name": f"x/r{time.time_ns()}", "fields": body["fields"]})
            return self.reply({})
        self.reply({}, 404)

    def reading(self, body):
        if STATE["free_used"] < 2:
            STATE["free_used"] += 1
        elif STATE["credits"] > 0:
            STATE["credits"] -= 1
        else:
            return self.reply({"detail": "no_credit"}, 402)
        self.send_response(200)
        for key, value in (("Content-Type", "text/event-stream"), ("X-Entitlement", "free"),
                           ("X-Free-Used", STATE["free_used"]), ("X-Credits", STATE["credits"])):
            self.send_header(key, str(value))
        self.end_headers()
        filler = "지금의 상황을 차분히 바라보게 하는 카드입니다. 서두르기보다 이미 가진 것을 하나씩 확인해 보세요. 작은 변화가 다음 걸음을 분명하게 해 줍니다."
        text = "".join(f"<{i}번 카드: {c['name_ko']} - {c['position_label']}>\n{c['name_ko']} 카드는 {filler}\n\n"
                       for i, c in enumerate(body["cards"], 1))
        text += f"<종합 메시지>\n{filler}\n\n<구체적인 조언>\n1) 오늘 할 수 있는 일을 하나 정해 보세요.\n2) 믿는 사람과 이야기해 보세요."
        for i in range(0, len(text), 6):
            self.wfile.write(f"data: {text[i:i + 6]}".replace("\n", "\\n").encode() + b"\n\n")
            self.wfile.flush()
            time.sleep(0.02)
        self.wfile.write(b"data: [DONE]\n\n")


if __name__ == "__main__":
    print("http://localhost:8787")
    ThreadingHTTPServer(("127.0.0.1", 8787), Handler).serve_forever()
