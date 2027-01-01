import json
import os
import re
import time
import html as _html
import anthropic
import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import MutableHeaders
from starlette.staticfiles import NotModifiedResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, PlainTextResponse, Response, RedirectResponse, JSONResponse
from pydantic import BaseModel
from typing import List, Optional

import accounts
import apple_iap
import credits as credit_ledger
import refunds
from tarot_i18n import SITE_LANGS, LANG_LABELS, OG_LOCALE, UI_KO, ui_overrides, minor_name

app = FastAPI(title="AI Tarot Reading")

LANG_NAMES = {
    'ko': '한국어', 'en': 'English', 'ja': 'Japanese',
    'es': 'Spanish', 'fr': 'French', 'de': 'German',
    'pt': 'Portuguese', 'th': 'Thai', 'ru': 'Russian',
    'zh': 'Chinese', 'it': 'Italian', 'id': 'Indonesian',
    'vi': 'Vietnamese', 'tr': 'Turkish', 'pl': 'Polish',
}

# 서비스가 쓰는 Claude 모델. 폐기 공지가 오거나 문제가 생기면 코드 수정 없이
# Railway 변수 CLAUDE_MODEL(예: claude-haiku-4-5-20251001)만 바꿔서 되돌리거나 교체할 수 있다.
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")


def claude_kwargs(max_tokens: int) -> dict:
    """모든 Claude 호출이 공유하는 모델·토큰 인자.

    Haiku 5.5 는 생각(thinking)이 기본으로 켜져 있어 첫 글자까지 10초 넘게 걸리고 비용도 늘어난다.
    그래서 effort 를 low 로 낮춘다(생각이 거의 생기지 않고 바로 답한다). effort 를 지원하지 않는
    이전 모델(Haiku 4.5 등)에는 보내지 않는다.
    """
    kwargs = {"model": CLAUDE_MODEL, "max_tokens": max_tokens}
    if CLAUDE_MODEL.startswith("claude-haiku-5"):
        kwargs["extra_body"] = {"output_config": {"effort": "low"}}
    return kwargs


def first_text(message) -> str:
    """응답에서 첫 text 블록의 글만 꺼낸다. Haiku 5.5 는 앞에 thinking 블록이 올 수 있어 content[0] 을 믿으면 안 된다."""
    return next((b.text for b in message.content if getattr(b, "type", "") == "text"), "")


# ── 양자택일(선택) 질문 감지 ──
# 두 선택지 중 하나를 고르는 질문이면 비교 스프레드 + 비교 프롬프트로 분기한다.
_BINARY_MARKERS = [
    "vs", "versus", "v.s",
    "아니면", "둘 중", "둘중", "중 하나", "중하나", "중 어느", "중 어떤",
    "중 어디", "중에서", "중에 어떤", "중에 어느", "중에 뭐", "중에 무엇",
    "어느 쪽", "어느쪽", "어느 것", "어떤 걸",
    "어떤 게 나", "어떤게 나", "어느 게 나", "어느게 나",
    "어떤 게 좋", "어떤게 좋", "어느 게 좋", "어느게 좋",
    "뭐가 나", "뭐가 좋", "무엇이 나", "무엇이 좋",
    "더 나은", "더 나을", "더 좋은", "더 좋을", "더 나은지",
    "할까 말까", "할까말까", "갈까 말까", "살까 말까", "그만둘까", "말까",
    "either", " or not",
    "それとも", "どっち", "どちら",
    "还是", "哪个", "哪一个", "或者", "还是不",
]


def is_binary_question(text: str) -> bool:
    """A vs B 형태의 양자택일/선택 질문인지 판별."""
    import re
    t = (text or "").lower()
    if any(m in t for m in _BINARY_MARKERS):
        return True
    # 영어: "should I X or Y", "X or Y?" 등 (or + 질문/비교 신호가 함께일 때만)
    if re.search(r'\bor\b', t) and ('?' in t or 'should' in t or 'better' in t):
        return True
    return False


# 코드로 정의하는 선택 비교 스프레드 (spreads.json에는 없음). Haiku 후보 목록 표시용 기본형.
COMPARISON_SPREAD = {
    "name": "선택 비교 스프레드",
    "card_count": 3,
    "positions": [
        {"position": 1, "meanings": ["선택지 1의 흐름과 예상 결과"]},
        {"position": 2, "meanings": ["선택지 2의 흐름과 예상 결과"]},
        {"position": 3, "meanings": ["종합 조언과 결정을 위한 핵심"]},
    ],
    "when_to_use": "여러 선택지(2개 이상) 중 하나를 결정해야 할 때",
    "how_to_read": "각 선택지를 카드에 대응시켜 비교한 뒤 종합적으로 판단한다",
}
COMPARISON_MAX_OPTIONS = 5  # 카드가 너무 많아지지 않도록 상한


def count_options(text: str) -> int:
    """질문에 제시된 선택지 개수를 추정 (번호목록/동그라미숫자/구분자 기반). 기본 2, 최대 5."""
    import re
    t = text or ""
    circled = "①②③④⑤⑥⑦⑧⑨"
    nums = set()
    if any(c in t for c in circled):
        for c in t:
            if c in circled:
                nums.add(circled.index(c) + 1)
    else:
        for m in re.findall(r'(?:^|[\s(])([1-9])[.)．、]', t):
            nums.add(int(m))
    # 1,2,3... 연속으로 몇 개인지
    seq = 0
    i = 1
    while i in nums:
        seq += 1
        i += 1
    # 구분자(vs, or, 또는) 기반 추정
    low = t.lower()
    sep = sum(low.count(s) for s in [" vs ", "vs.", " or ", "또는"])
    by_sep = sep + 1 if sep >= 1 else 0
    n = max(seq if seq >= 2 else 0, by_sep if by_sep >= 2 else 0, 2)
    return min(n, COMPARISON_MAX_OPTIONS)


def build_comparison_spread(n_options: int, language: str, client) -> dict:
    """선택지 개수(n)에 맞춰 카드 n+1장짜리 비교 스프레드를 생성 (마지막 1장은 종합 조언)."""
    n = max(2, min(int(n_options), COMPARISON_MAX_OPTIONS))
    positions = [
        {"position": i + 1, "meanings": [f"선택지 {i + 1}의 흐름과 예상 결과"]}
        for i in range(n)
    ]
    positions.append({"position": n + 1, "meanings": ["종합 조언과 결정을 위한 핵심"]})
    name = "양자택일 비교 스프레드" if n == 2 else f"{n}가지 선택 비교 스프레드"
    spread = {
        "name": name,
        "card_count": n + 1,
        "positions": positions,
        "when_to_use": "여러 선택지 중 하나를 결정해야 할 때",
        "how_to_read": "각 선택지를 카드에 대응시켜 비교한 뒤 종합적으로 판단한다",
    }
    if language == 'ko':
        spread["name_translated"] = name
        spread["reason"] = f"{n}가지 선택지를 각각 카드에 대응시켜 비교·판단하기 위해 선택했습니다."
    else:
        d = _translate_spread_texts(
            f"Comparison Spread for {n} Options",
            f"Chosen to compare your {n} options side by side, each mapped to a card, then reach a conclusion.",
            language, client)
        spread["name_translated"] = d.get("name") or name
        spread["reason"] = d.get("reason") or ""
    return spread


def _translate_spread_texts(name_en: str, reason_en: str, language: str, client) -> dict:
    """스프레드 이름과 선택 이유를 해당 언어로 번역한다(실패하면 빈 dict)."""
    import re as _re
    try:
        tr = client.messages.create(
            **claude_kwargs(600),
            messages=[{"role": "user", "content": f"""Translate these JSON values into {LANG_NAMES.get(language, 'English')}. Respond ONLY with JSON, no other text:
{{"name": {json.dumps(name_en)}, "reason": {json.dumps(reason_en)}}}"""}]
        )
        m = _re.search(r'\{.*\}', first_text(tr), _re.DOTALL)
        return json.loads(m.group()) if m else {}
    except Exception:
        return {}


# 양자택일 메뉴의 5장 스프레드: 현재 상황 1장 + 선택지 A·B 각각의 가까운 미래·결과.
# 시나리오는 A가 1-2-3번, B가 1-4-5번 카드다. 클라이언트는 layout="choice" 로 V자 배치를 그리고,
# /api/reading 은 같은 name 일 때 이 스프레드 전용 해설 지침을 쓴다. 이름을 바꾸면 둘 다 함께 바꿔야 한다.
CHOICE_SPREAD_NAME = "양자택일 5장 스프레드"
CHOICE_SPREAD_POSITIONS = [
    {"position": 1, "label": "현재 상황",
     "meanings": ["두 선택지 앞에 선 지금의 상황 (A·B 공통 출발점)"]},
    {"position": 2, "label": "선택지 A의 가까운 미래",
     "meanings": ["선택지 A를 택했을 때 1개월 이내에 맞이하게 될 가능성이 높은 미래"]},
    {"position": 3, "label": "선택지 A의 결과",
     "meanings": ["선택지 A를 택했을 때 최종적으로 맞이하게 될 가능성이 높은 결과"]},
    {"position": 4, "label": "선택지 B의 가까운 미래",
     "meanings": ["선택지 B를 택했을 때 1개월 이내에 맞이하게 될 가능성이 높은 미래"]},
    {"position": 5, "label": "선택지 B의 결과",
     "meanings": ["선택지 B를 택했을 때 최종적으로 맞이하게 될 가능성이 높은 결과"]},
]


def build_choice_spread(language: str, client) -> dict:
    spread = {
        "name": CHOICE_SPREAD_NAME,
        "card_count": 5,
        "layout": "choice",
        "positions": [dict(p, meanings=list(p["meanings"])) for p in CHOICE_SPREAD_POSITIONS],
        "when_to_use": "A와 B 중 어떤 선택을 할지 고민될 때",
        "how_to_read": "현재 상황에서 출발해 A(1-2-3번)와 B(1-4-5번) 각각의 가까운 미래와 결과를 나란히 비교한다",
    }
    if language == 'ko':
        spread["name_translated"] = CHOICE_SPREAD_NAME
        spread["reason"] = "현재 상황에서 출발해 선택지 A·B 각각의 가까운 미래와 결과를 나란히 비교해 보기 위해 선택했습니다."
    else:
        d = _translate_spread_texts(
            "Two-Option Spread (5 cards)",
            "Chosen to compare both options side by side: your present situation, then the near future and the outcome of each option.",
            language, client)
        spread["name_translated"] = d.get("name") or CHOICE_SPREAD_NAME
        spread["reason"] = d.get("reason") or ""
    return spread


# 6개월 운세 메뉴의 6장 스프레드: 지금부터 한 달씩, 여섯 달의 흐름을 카드 1~6번에 놓는다.
# 자리 제목에 숫자를 쓰지 않는다: 클라이언트(splitReadingSections)는 제목 속 숫자를 카드 번호로 읽는다.
# 화면 배치는 6장 기본 배치(3×2)를 쓴다. /api/reading 은 같은 name 일 때 이 스프레드 전용 지침을 덧붙인다.
SIX_MONTH_SPREAD_NAME = "6개월 운세 스프레드"
_MONTH_ORDINALS = ["첫", "두", "세", "네", "다섯", "여섯"]
SIX_MONTH_SPREAD_POSITIONS = [
    {"position": i + 1, "label": f"{word} 번째 달",
     "meanings": [f"지금부터 {word} 번째 달(약 {i + 1}개월 차)의 흐름과 분위기"]}
    for i, word in enumerate(_MONTH_ORDINALS)
]


def build_six_month_spread(language: str, client) -> dict:
    spread = {
        "name": SIX_MONTH_SPREAD_NAME,
        "card_count": 6,
        "positions": [dict(p, meanings=list(p["meanings"])) for p in SIX_MONTH_SPREAD_POSITIONS],
        "when_to_use": "앞으로 6개월의 흐름을 한 달씩 보고 싶을 때",
        "how_to_read": "카드 1~6번을 지금부터 한 달씩 순서대로 읽고, 여섯 달 전체의 흐름과 전환점을 함께 본다",
    }
    if language == 'ko':
        spread["name_translated"] = SIX_MONTH_SPREAD_NAME
        spread["reason"] = "지금부터 한 달에 한 장씩, 앞으로 여섯 달의 흐름을 차례로 살펴보기 위한 배열입니다."
    else:
        d = _translate_spread_texts(
            "6-Month Outlook Spread (6 cards)",
            "One card for each month from now, to follow how the next six months unfold.",
            language, client)
        spread["name_translated"] = d.get("name") or SIX_MONTH_SPREAD_NAME
        spread["reason"] = d.get("reason") or ""
    return spread


# ── Firebase 로그인 확인 ─────────────────────────────────────────────────────
# 리딩 API 는 AI 호출 비용이 들기 때문에 로그인한 사용자(Firebase ID 토큰)만 쓸 수 있다.
# - 구글 등 일반 계정: 통과 (무료 횟수·크레딧 차감은 클라이언트가 Firestore 에 기록한다)
# - 익명 계정: 비회원 결제를 없앴으므로 거절한다 (옛 세션이 남아 있어도 리딩은 쓸 수 없다)
FIREBASE_PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "tarot-7bad9")
_FIREBASE_JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
_JWKS_CACHE = {"keys": {}, "expires": 0.0}


async def _get_signing_key(kid: str):
    """토큰 서명 검증용 구글 공개키. 모르는 kid 가 오면 한 번 더 받아온다(키 교체 대응)."""
    now = time.time()
    if kid not in _JWKS_CACHE["keys"] or now > _JWKS_CACHE["expires"]:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(_FIREBASE_JWKS_URL)
        resp.raise_for_status()
        m = re.search(r"max-age=(\d+)", resp.headers.get("cache-control", ""))
        _JWKS_CACHE["keys"] = {k["kid"]: jwt.PyJWK.from_dict(k).key for k in resp.json().get("keys", [])}
        _JWKS_CACHE["expires"] = now + (int(m.group(1)) if m else 3600)
    return _JWKS_CACHE["keys"].get(kid)


async def verify_firebase_token(token: str) -> dict:
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        key = await _get_signing_key(kid) if kid else None
        if key is None:
            raise jwt.InvalidTokenError("unknown key id")
        claims = jwt.decode(
            token, key, algorithms=["RS256"],
            audience=FIREBASE_PROJECT_ID, issuer=f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}",
            options={"require": ["exp", "iat", "sub"]}, leeway=30,   # 서버·구글 시계 오차 허용
        )
    except (jwt.PyJWTError, httpx.HTTPError):
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    if not claims.get("sub"):
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    return claims


async def require_user(request: Request) -> dict:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    token = token.strip()
    claims = await verify_firebase_token(token)
    if (claims.get("firebase") or {}).get("sign_in_provider") == "anonymous":
        raise HTTPException(status_code=403, detail="Google 로그인이 필요합니다.")
    return claims


# 포트원 API Secret (Render 대시보드에서도 PORTONE_API_SECRET 환경변수를 설정해야 합니다)
PORTONE_API_SECRET = os.environ.get("PORTONE_API_SECRET", "")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class HtmlNoCacheMiddleware:
    """HTML 응답에 Cache-Control: no-cache 를 붙인다.

    캐시 설정이 없으면 브라우저가 Last-Modified 만 보고 예전 HTML 을 한동안 그대로 써서, 배포 직후에도
    방문자가 옛 화면을 볼 수 있다. no-cache 는 '저장은 하되 쓰기 전에 서버에 확인'이라는 뜻이라
    파일 응답(ETag)은 바뀐 게 없으면 304 로 가볍게 끝난다. 헤더만 고치므로 스트리밍 응답(AI 리딩)에는 영향이 없고,
    이미 Cache-Control 이 있는 응답과 HTML 이 아닌 응답(이미지·JSON 등)은 건드리지 않는다.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_cache_header(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if headers.get("content-type", "").startswith("text/html") and "cache-control" not in headers:
                    headers["Cache-Control"] = "no-cache"
            await send(message)

        await self.app(scope, receive, send_with_cache_header)


app.add_middleware(HtmlNoCacheMiddleware)

# 스테이징 서버(Railway 변수 SITE_ENV=staging)는 검색엔진에 잡히지 않게 한다. 운영 서버에는 아무 영향이 없다.
IS_STAGING = os.environ.get("SITE_ENV", "").strip().lower() == "staging"

if IS_STAGING:
    @app.middleware("http")
    async def staging_noindex(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Mount static files
class CachedImageStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=604800"
        return response


app.mount("/images", CachedImageStaticFiles(directory=os.path.join(BASE_DIR, "tarot_images")), name="images")
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")


_static_files = StaticFiles(directory=os.path.join(BASE_DIR, "static"))


def html_file_response(request: Request, filename: str):
    """static/ 의 HTML 파일을 내려준다. 브라우저가 가진 사본과 같으면(ETag·수정시각) 본문 없이 304 로 답한다.

    HtmlNoCacheMiddleware 가 'no-cache'(쓰기 전에 확인)를 붙이므로, 이 확인이 가볍게 끝나야 한다.
    FileResponse 는 라우트에서 쓰면 304 를 스스로 판단하지 않아서 직접 확인한다.
    """
    path = os.path.join(BASE_DIR, "static", filename)
    response = FileResponse(path, stat_result=os.stat(path))
    if _static_files.is_not_modified(response.headers, request.headers):
        return NotModifiedResponse(response.headers)
    return response


@app.get("/")
async def index(request: Request):
    return html_file_response(request, "index.html")


@app.get("/saved-readings")
async def saved_readings_page(request: Request):
    return html_file_response(request, "saved-readings.html")


# ── 검색엔진 소유권 확인 파일 (루트 경로에서 그대로 서빙되어야 함) ──
@app.get("/googlefa1b26a823641718.html")
async def google_site_verification():
    return FileResponse(os.path.join(BASE_DIR, "static", "googlefa1b26a823641718.html"))


@app.get("/naverbecce9a4943175d5c9badc65c8e9e828.html")
async def naver_site_verification():
    return FileResponse(os.path.join(BASE_DIR, "static", "naverbecce9a4943175d5c9badc65c8e9e828.html"))


@app.get("/legal.html")
async def legal(request: Request):
    return html_file_response(request, "legal.html")


@app.get("/api/cards")
async def get_cards():
    with open(os.path.join(BASE_DIR, "output", "cards.json"), encoding="utf-8") as f:
        cards = json.load(f)
    # Filter out non-card entries (MINOR ARCANA header)
    valid_cards = [c for c in cards if c.get("image_file") is not None]
    return valid_cards


_DAILY_FIELDS = ("headline", "message", "action", "watch")
_DAILY_CACHE: dict = {}


def load_daily_cards(lang: str):
    """오늘의 타로 저장 해설(output/daily_cards_{lang}.json).
    78장이 모두 있고 제목·항목 이름이 갖춰진 언어만 돌려준다(없으면 None → 화면이 기존 AI 리딩으로 대체)."""
    if lang not in LANG_NAMES:
        return None
    if lang not in _DAILY_CACHE:
        data = _read_json(os.path.join(BASE_DIR, "output", f"daily_cards_{lang}.json"), {})
        meta = data.get("_meta") or {}
        labels = meta.get("labels") or {}
        cards = data.get("cards") or {}
        slugs = [c["slug"] for c in load_deck()]
        ok = (
            bool(meta.get("title"))
            and all(labels.get(k) for k in _DAILY_FIELDS)
            and all(all((cards.get(s) or {}).get(k) for k in _DAILY_FIELDS) for s in slugs)
        )
        _DAILY_CACHE[lang] = (
            {"lang": lang, "title": meta["title"], "labels": {k: labels[k] for k in _DAILY_FIELDS},
             "cards": {s: {k: cards[s][k] for k in _DAILY_FIELDS} for s in slugs}}
            if ok else None
        )
    return _DAILY_CACHE[lang]


@app.get("/api/daily-cards")
async def get_daily_cards(lang: str = "ko"):
    data = load_daily_cards(lang)
    if data is None:
        raise HTTPException(status_code=404, detail="daily cards not available")
    return JSONResponse(data, headers={"Cache-Control": "public, max-age=3600"})


def load_active_spreads() -> list:
    """질문하기 탭에서 쓰는 스프레드 목록. 원본 추출 데이터(spreads.json)에서 고른 것은
    output/spreads_active.json 이며 scripts/build_active_spreads.py 로 만든다."""
    with open(os.path.join(BASE_DIR, "output", "spreads_active.json"), encoding="utf-8") as f:
        spreads = json.load(f)
    return [s for s in spreads if s.get("card_count") and s.get("positions") and s.get("name")]


@app.get("/api/spreads")
async def get_spreads():
    return load_active_spreads()


# ──────────────────────────────────────────────────────────────
# 타로 카드 도감 (SEO 유입용, 15개 언어)
#   /cards, /card/{slug}                : 한국어 (기본, 기존 URL 유지)
#   /{lang}/cards, /{lang}/card/{slug}  : 그 외 14개 언어
#   /sitemap.xml, /robots.txt
# 검색엔진이 읽을 수 있도록 서버에서 HTML을 직접 렌더링한다.
# 번역 데이터는 translate_cards.py 가 output/i18n/ 에 생성한다.
# ──────────────────────────────────────────────────────────────
SITE_URL = "https://ultratarot.com"
I18N_DIR = os.path.join(BASE_DIR, "output", "i18n")
_CARDS_CACHE = None
_I18N_CACHE = {}

_SUIT_KEYS = {"CUPS": "cups", "WANDS": "wands", "SWORDS": "swords", "PENTACLES": "pentacles"}
_SUIT_ORDER = ["CUPS", "WANDS", "SWORDS", "PENTACLES"]

# 메인 앱 네비게이션 라벨과 동일하게 맞춘다 (모델 번역보다 우선)
NAV_CARDS = {
    "ko": "전체 보기", "en": "Card Guide", "ja": "カード図鑑", "zh": "塔罗牌图鉴",
    "es": "Guía de Cartas", "fr": "Guide des Cartes", "de": "Kartenführer", "pt": "Guia de Cartas",
    "it": "Guida alle Carte", "ru": "Справочник карт", "th": "สารานุกรมไพ่", "id": "Panduan Kartu",
    "vi": "Từ điển bài", "tr": "Kart Rehberi", "pl": "Przewodnik po kartach",
}

# 도감의 공식 이름: 상단 메뉴·푸터·도감 페이지 제목에 모두 이 이름을 쓴다 (한국어는 NAV_CARDS 가 '전체 보기' 라서 따로 둔다)
CARDS_NAME = dict(NAV_CARDS, ko="타로카드 도감")


def _slugify(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-')


def _suit_of(name_en: str) -> str:
    for key in _SUIT_ORDER:
        if key in (name_en or '').upper():
            return key
    return "MAJOR"


def load_deck():
    """카드 데이터를 슬러그/수트 정보와 함께 로드 (최초 1회 캐시)."""
    global _CARDS_CACHE
    if _CARDS_CACHE is None:
        with open(os.path.join(BASE_DIR, "output", "cards.json"), encoding="utf-8") as f:
            raw = json.load(f)
        deck = []
        for c in raw:
            if not c.get("image_file"):
                continue
            c = dict(c)
            c["slug"] = _slugify(c.get("name_en"))
            c["suit"] = _suit_of(c.get("name_en"))
            deck.append(c)
        _CARDS_CACHE = deck
    return _CARDS_CACHE


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def get_ui(lang: str) -> dict:
    """도감 UI 문구. 번역이 없는 키는 한국어 원문으로 대체한다."""
    key = ("ui", lang)
    if key not in _I18N_CACHE:
        ui = dict(UI_KO)
        if lang != "ko":
            ui.update(_read_json(os.path.join(I18N_DIR, f"ui_{lang}.json"), {}))
            ui.update(ui_overrides(lang))          # 수트 용어·어색한 문구는 고정값이 번역보다 우선
        ui["nav_cards"] = NAV_CARDS.get(lang, ui["nav_cards"])
        ui["index_title"] = CARDS_NAME.get(lang, ui["index_title"])   # 도감 제목은 메뉴 이름과 같게
        _I18N_CACHE[key] = ui
    return _I18N_CACHE[key]


def get_cards_i18n(lang: str) -> dict:
    key = ("cards", lang)
    if key not in _I18N_CACHE:
        _I18N_CACHE[key] = {} if lang == "ko" else _read_json(os.path.join(I18N_DIR, f"cards_{lang}.json"), {})
    return _I18N_CACHE[key]


def lang_ready(lang: str) -> bool:
    """언어 단위로 '모든 카드의 번역이 끝난' 경우에만 공개한다.
    일부만 번역된 언어는 한글/영문 본문이 섞여 보이므로 공개하지 않는다
    (sitemap·hreflang·언어선택기에서 제외하고, 접근 시 영어판으로 보낸다)."""
    if lang == "ko":
        return True
    key = ("ready", lang)
    if key not in _I18N_CACHE:
        has_ui = os.path.exists(os.path.join(I18N_DIR, f"ui_{lang}.json"))
        tr = get_cards_i18n(lang)
        _I18N_CACHE[key] = has_ui and all(c["slug"] in tr for c in load_deck())
    return _I18N_CACHE[key]


def card_ready(lang: str, slug: str) -> bool:
    return lang_ready(lang)


def _fallback_url(path_for) -> str:
    """번역이 없는 언어로 들어온 경우의 대체 주소: 영어판 → (없으면) 한국어판."""
    return path_for("en") if lang_ready("en") else path_for("ko")


def _prefix(lang: str) -> str:
    return "" if lang == "ko" else f"/{lang}"


def cards_path(lang: str) -> str:
    return f"{_prefix(lang)}/cards"


def card_path(lang: str, slug: str) -> str:
    return f"{_prefix(lang)}/card/{slug}"


def home_path(lang: str) -> str:
    # 메인 앱은 ?lang= 값을 읽어 해당 언어로 열린다
    return "/" if lang == "ko" else f"/?lang={lang}"


def brand_of(lang: str) -> str:
    return "울트라타로" if lang == "ko" else "Ultra Tarot"


SITE_NAV = {
    "ko": ("앱 소개", "타로카드란?", "타로카드 도감", "저장한 리딩"),
    "en": ("About", "What is Tarot?", "Card Guide", "Saved Readings"),
    "ja": ("アプリについて", "タロットとは？", "カード図鑑", "保存したリーディング"),
    "es": ("Sobre la app", "¿Qué es el tarot?", "Guía de cartas", "Lecturas guardadas"),
    "fr": ("À propos", "Qu'est-ce que le tarot ?", "Guide des cartes", "Lectures enregistrées"),
    "de": ("Über die App", "Was ist Tarot?", "Kartenführer", "Gespeicherte Legungen"),
    "pt": ("Sobre o app", "O que é Tarot?", "Guia de cartas", "Leituras salvas"),
    "th": ("เกี่ยวกับแอป", "ไพ่ทาโรต์คืออะไร?", "คู่มือไพ่", "รายการที่บันทึกไว้"),
    "ru": ("О приложении", "Что такое Таро?", "Справочник карт", "Сохранённые расклады"),
    "zh": ("关于应用", "什么是塔罗？", "塔罗牌图鉴", "已保存的解读"),
    "it": ("Informazioni", "Cos'è il Tarot?", "Guida alle carte", "Letture salvate"),
    "id": ("Tentang aplikasi", "Apa itu Tarot?", "Panduan kartu", "Bacaan tersimpan"),
    "vi": ("Giới thiệu", "Tarot là gì?", "Hướng dẫn lá bài", "Bài đọc đã lưu"),
    "tr": ("Hakkında", "Tarot nedir?", "Kart rehberi", "Kaydedilen açılımlar"),
    "pl": ("O aplikacji", "Czym jest Tarot?", "Przewodnik po kartach", "Zapisane rozkłady"),
}
SITE_NAV = {lang: (v[0], v[1], CARDS_NAME.get(lang, v[2]), v[3]) for lang, v in SITE_NAV.items()}   # 도감 이름 통일


# 상단 메뉴의 리딩 모드 4개 (질문하기 · 오늘의 타로 · 양자택일 · 나의 생일수). index.html 의 MODE_COPY 와 같은 문구.
# 로그인 안내 상자(생일수 결과 아래 등): (무료 횟수 문구, 버튼 문구) — index.html 의 gate_badge / login_need_title 과 같다
LOGIN_CTA = {
    'ko': ('무료 2회 제공', '로그인하고 시작하기'),
    'en': ('2 free readings', 'Sign in to begin'),
    'ja': ('無料2回提供', 'ログインして始める'),
    'es': ('2 lecturas gratuitas', 'Inicia sesión para empezar'),
    'fr': ('2 lectures gratuites', 'Connectez-vous pour commencer'),
    'de': ('2 kostenlose Legungen', 'Zum Starten anmelden'),
    'pt': ('2 leituras gratuitas', 'Entre para começar'),
    'th': ('ฟรี 2 ครั้ง', 'เข้าสู่ระบบเพื่อเริ่ม'),
    'ru': ('2 бесплатных расклада', 'Войдите, чтобы начать'),
    'zh': ('免费2次', '登录后开始'),
    'it': ('2 letture gratuite', 'Accedi per iniziare'),
    'id': ('2 pembacaan gratis', 'Masuk untuk memulai'),
    'vi': ('2 lần đọc miễn phí', 'Đăng nhập để bắt đầu'),
    'tr': ('2 ücretsiz okuma', 'Başlamak için giriş yapın'),
    'pl': ('2 bezpłatne czytania', 'Zaloguj się, aby zacząć'),
}


MODE_NAV = {
    "ko": ("질문하기", "오늘의 타로", "양자택일", "나의 생일수", "6개월 운세"),
    "en": ("Ask a Question", "Today's Tarot", "Either or", "Birthday Number", "6-Month Tarot"),
    "ja": ("質問する", "今日のタロット", "二者択一", "誕生数", "6か月の運勢"),
    "es": ("Hacer una pregunta", "Tarot de hoy", "A o B", "Número de nacimiento", "Tarot de 6 meses"),
    "fr": ("Poser une question", "Tarot du jour", "A ou B", "Nombre de naissance", "Tarot sur 6 mois"),
    "de": ("Frage stellen", "Tarot des Tages", "A oder B", "Geburtszahl", "6-Monats-Tarot"),
    "pt": ("Fazer uma pergunta", "Tarot de hoje", "A ou B", "Número de nascimento", "Tarot de 6 meses"),
    "th": ("ถามคำถาม", "ไพ่ทาโรต์วันนี้", "เลือก A หรือ B", "เลขวันเกิด", "ดวง 6 เดือน"),
    "ru": ("Задать вопрос", "Таро на сегодня", "А или Б", "Число рождения", "Таро на 6 месяцев"),
    "zh": ("提问", "今日塔罗", "二选一", "生日数字", "6个月运势"),
    "it": ("Fai una domanda", "Tarocchi di oggi", "A o B", "Numero di nascita", "Tarocchi dei 6 mesi"),
    "id": ("Ajukan pertanyaan", "Tarot hari ini", "A atau B", "Angka kelahiran", "Tarot 6 bulan"),
    "vi": ("Đặt câu hỏi", "Tarot hôm nay", "A hay B", "Con số ngày sinh", "Tarot 6 tháng"),
    "tr": ("Soru sor", "Günün tarotu", "A mı B mi", "Doğum sayısı", "6 aylık tarot"),
    "pl": ("Zadaj pytanie", "Tarot na dziś", "A czy B", "Liczba urodzenia", "Tarot na 6 miesięcy"),
}


def render_site_nav(lang: str, active: str = "") -> str:
    labels = SITE_NAV.get(lang, SITE_NAV["en"])
    modes = MODE_NAV.get(lang, MODE_NAV["en"])
    home = home_path(lang)
    sep = "&" if "?" in home else "?"
    items = f'<a class="site-brand" href="{_e(home)}">✨ {_e(brand_of(lang))}</a>'
    mode_links = (
        (f"{home}{sep}mode=reading", modes[0], "reading"),
        (f"{home}{sep}mode=choice", modes[2], "choice"),
        (f"{home}{sep}mode=six", modes[4], "six"),
        (f"{home}{sep}mode=today", modes[1], "today"),
        (birth_card_path(lang), modes[3], "birth"),
    )
    for url, name, key in mode_links:
        current = ' aria-current="page"' if key == active else ""
        items += f'<a class="site-mode" href="{_e(url)}"{current}>{_e(name)}</a>'
    for url, name, key in ((cards_path(lang), labels[2], "cards"), (f"/saved-readings?lang={lang}", labels[3], "saved")):
        current = ' aria-current="page"' if key == active else ""
        items += f'<a href="{_e(url)}"{current}>{_e(name)}</a>'
    return f'<nav class="site-primary-nav" aria-label="Site">{items}</nav>'


def render_site_footer(lang: str) -> str:
    labels = SITE_NAV.get(lang, SITE_NAV["en"])
    home = home_path(lang)
    about = home + ("&" if "?" in home else "?") + "open=about"
    tarot = home + ("&" if "?" in home else "?") + "open=tarot"
    return f"""<footer class="site-footer">
  <div class="footer-inner">
    <div class="footer-links">
      <a href="{_e(about)}">{_e(labels[0])}</a>
      <a href="{_e(tarot)}">{_e(labels[1])}</a>
      <a href="/legal.html#pricing" target="_blank" data-sc="pricing">이용요금</a>
      <a href="/legal.html#terms" target="_blank" data-sc="terms">이용약관</a>
      <a href="/legal.html#privacy" target="_blank" data-sc="privacy">개인정보처리방침</a>
      <a href="/legal.html#refund" target="_blank" data-sc="refund">환불정책</a>
    </div>
    <div class="footer-biz">
      <span data-sc="company">상호명</span>: 회색돌 &nbsp;|&nbsp; <span data-sc="ceo">대표자</span>: 박상범 &nbsp;|&nbsp; <span data-sc="bizno">사업자등록번호</span>: 247-08-03432<br/>
      <span data-sc="address">주소</span>: 경기도 남양주시 다산중앙로82번안길 166-46, 2층 207호 가34호 &nbsp;|&nbsp; <span data-sc="phone">전화</span>: 010-6786-8812<br/>
      <span data-sc="mailorder">통신판매업 신고번호</span>: 2026-진접오남-0322 &nbsp;|&nbsp; <span data-sc="contact">문의</span>: ashoshostudio@gmail.com<br/>
      <span style="color:rgba(196,169,107,.7);font-size:.78rem;"><span data-sc="resp_pre">모든 거래에 대한 책임과 환불, 민원 등은 </span><strong>회색돌</strong><span data-sc="resp_post">에서 진행합니다.</span> &nbsp;|&nbsp; <span data-sc="cs">민원담당자</span>: 박상범 (010-6786-8812)</span>
    </div>
    <div class="footer-copy">© 2027 <span data-sc="brand">울트라타로</span>. All rights reserved.</div>
  </div>
</footer>
<script src="/static/site-copy.js?v=1"></script>
<script>applySiteCopy({json.dumps(lang)});</script>"""


def _fmt(text: str, **kw) -> str:
    for k, v in kw.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def _fmt_name(tpl: str, name: str, name_en: str, **kw) -> str:
    """{name}({name_en}) 형태 문구에서, 이름이 영문명과 같으면 괄호 부분을 생략한다."""
    if name.strip().lower() == name_en.strip().lower():
        tpl = re.sub(r"\s*[（(]\{name_en\}[）)]", "", tpl)
    return _fmt(tpl, name=name, name_en=name_en, **kw)


def suit_text(ui: dict, key: str) -> str:
    if key == "MAJOR":
        return ui["major"]
    return _fmt(ui["suit_label"], suit=ui[_SUIT_KEYS[key]])


def localize(c: dict, lang: str) -> dict:
    """카드 한 장을 해당 언어의 표시용 dict 로 변환. 번역이 없으면 ok=False 로 한국어 대체."""
    ui = get_ui(lang)
    seo = c.get("seo") or {}
    sym = c.get("symbols") or {}
    t = get_cards_i18n(lang).get(c["slug"]) if lang != "ko" else None
    if lang == "ko" or not t:
        name = c["name_ko"] if lang == "ko" else c["name_en"]
        meaning, up = (c.get("meaning") or "").strip(), (seo.get("upright") or "").strip()
        rest = {k: (seo.get(k) or "").strip() for k in ("love", "career", "money", "advice")}
        syms = [(ui["sym_person"], sym.get("핵심인물")), (ui["sym_symbol"], sym.get("주요상징")), (ui["sym_bg"], sym.get("배경"))]
        ok = lang == "ko"
    else:
        name = minor_name(lang, c["slug"]) or t["name"]      # 소수 아르카나는 규칙 이름 우선(표기 통일)
        meaning, up = t["meaning"], t["upright"]
        rest = {k: t.get(k, "") for k in ("love", "career", "money", "advice")}
        syms = [(ui["sym_person"], t.get("sym_person")), (ui["sym_symbol"], t.get("sym_symbol")), (ui["sym_bg"], t.get("sym_bg"))]
        ok = True
    return {"name": name, "meaning": meaning, "upright": up, "syms": [(l, v) for l, v in syms if v], "ok": ok, **rest}


def _e(s) -> str:
    return _html.escape(str(s or ''))


def _page(lang: str, title: str, desc: str, path: str, body: str, og_image: str,
          alt_paths: dict, noindex: bool = False, extra_head: str = "", active_nav: str = "cards",
          language_paths: dict | None = None) -> str:
    """도감 페이지 공통 HTML 껍데기 (본 사이트와 동일한 다크/골드 테마)."""
    ui = get_ui(lang)
    canonical = f"{SITE_URL}{path}"
    hreflangs = "".join(
        f'<link rel="alternate" hreflang="{code}" href="{SITE_URL}{p}">' for code, p in alt_paths.items()
    )
    if "en" in alt_paths:
        hreflangs += f'<link rel="alternate" hreflang="x-default" href="{SITE_URL}{alt_paths["en"]}">'
    options = "".join(
        f'<option value="{_e(p)}" data-code="{code}"{" selected" if code == lang else ""}>{_e(LANG_LABELS[code])}</option>'
        for code, p in (language_paths or alt_paths).items()
    )
    robots = "noindex, follow" if noindex else "index, follow"
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_e(title)}</title>
<meta name="description" content="{_e(desc)}">
<link rel="canonical" href="{_e(canonical)}">
{hreflangs}
<meta name="robots" content="{robots}">
<meta name="theme-color" content="#0d0d1a">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{_e(brand_of(lang))}">
<meta property="og:locale" content="{OG_LOCALE[lang]}">
<meta property="og:url" content="{_e(canonical)}">
<meta property="og:title" content="{_e(title)}">
<meta property="og:description" content="{_e(desc)}">
<meta property="og:image" content="{_e(og_image)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_e(title)}">
<meta name="twitter:description" content="{_e(desc)}">
<meta name="twitter:image" content="{_e(og_image)}">
<link rel="icon" href="/static/favicon.png" type="image/png">
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/site-shell.css?v=18">
<link rel="stylesheet" href="/static/acct-bar.css?v=7">
<script src="/static/mobile-menu.js?v=5" defer></script>
<style>
  *,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:#0d0d1a;color:#e8e3d8;font-family:'Noto Sans KR','Noto Sans',system-ui,sans-serif;font-weight:300;line-height:1.75}}
  a{{color:#c4a96b;text-decoration:none}} a:hover{{color:#d9bf8e}}
  .wrap{{flex:1 0 auto;width:100%;max-width:900px;margin:0 auto;padding:24px 20px 80px}}
  #lang-select{{background:rgba(255,255,255,.05);color:#e8e3d8;border:1px solid rgba(196,169,107,.35);
               border-radius:7px;padding:5px 8px;font-size:.82rem;font-family:inherit;cursor:pointer}}
  #lang-select option{{background:#16122a;color:#e8e3d8}}
  @media (max-width:600px){{ .wrap{{padding-left:16px;padding-right:16px}} }}
  h1{{font-size:clamp(1.7rem,4.6vw,2.5rem);font-weight:700;color:#d9bf8e;margin-bottom:6px;line-height:1.3}}
  h2{{font-size:1.1rem;color:#c4a96b;margin:34px 0 12px;font-weight:500}}
  .sub{{color:#7c8090;font-size:.92rem;margin-bottom:26px}}
  .card-head{{display:flex;gap:28px;flex-wrap:wrap;align-items:flex-start}}
  .card-img{{width:210px;flex-shrink:0}}
  .card-img img{{width:100%;border-radius:10px;border:1px solid rgba(196,169,107,.45);display:block}}
  .card-body{{flex:1;min-width:250px}}
  p{{margin-bottom:14px}}
  .sym{{border:1px solid rgba(196,169,107,.2);border-radius:10px;padding:16px 18px;background:rgba(255,255,255,.02)}}
  .sym div{{margin-bottom:10px}} .sym div:last-child{{margin-bottom:0}}
  .sym b{{color:#c4a96b;font-weight:500;display:block;font-size:.86rem;margin-bottom:2px}}
  .cta{{display:inline-block;margin:30px 0 8px;background:linear-gradient(135deg,#8a6d2f,#c4a96b);
       color:#1a1626;font-weight:700;padding:14px 30px;border-radius:9px}}
  .cta:hover{{color:#1a1626;filter:brightness(1.08)}}
  .pager{{display:flex;justify-content:space-between;gap:12px;margin-top:40px;
         border-top:1px solid rgba(196,169,107,.18);padding-top:18px;font-size:.9rem}}
  .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(132px,1fr));gap:16px}}
  .tile{{display:block;text-align:center}}
  .tile img{{width:100%;height:auto;aspect-ratio:auto 3 / 5;border-radius:8px;border:1px solid rgba(196,169,107,.3);display:block;margin-bottom:7px}}
  #card-search{{width:100%;padding:13px 16px;margin-bottom:8px;border-radius:9px;
    background:rgba(255,255,255,.04);border:1px solid rgba(196,169,107,.3);
    color:#e8e3d8;font-family:inherit;font-size:.95rem}}
  #card-search:focus{{outline:none;border-color:#c4a96b}}
  #card-search::placeholder{{color:#7c8090}}
  .tile span{{font-size:.84rem;color:#e8e3d8}}
  .tile small{{display:block;color:#7c8090;font-size:.72rem}}
</style>
{extra_head}
<script src="/static/analytics.js?v=1"></script>
</head>
<body class="site-shell">
<div id="acct-bar" class="site-topbar" data-lang="{_e(lang)}">
    {render_site_nav(lang, active_nav)}
    <select id="lang-select" aria-label="{_e(ui['lang_label'])}" onchange="switchLang(this)">{options}</select>
    <button id="acct-login" type="button"></button>
    <div id="acct-user">
      <a id="acct-credit" href="/"></a>
      <a id="acct-history" href="/"></a>
      <img id="acct-avatar" src="" alt="">
      <span id="acct-name"></span>
      <button id="acct-logout" type="button"></button>
    </div>
  </div>
<main class="wrap">
  {body}
</main>
{render_site_footer(lang)}
<script>
function switchLang(sel){{
  var o=sel.options[sel.selectedIndex];
  try{{localStorage.setItem('tarot-lang',o.dataset.code)}}catch(e){{}}
  location.href=o.value;
}}
</script>
<script type="module" src="/static/acct-bar.js?v=8"></script>
</body>
</html>"""


def _alt_paths_index() -> dict:
    return {code: cards_path(code) for code in SITE_LANGS if lang_ready(code)}


def _alt_paths_card(slug: str) -> dict:
    return {code: card_path(code, slug) for code in SITE_LANGS if card_ready(code, slug)}


def render_cards_index(lang: str) -> str:
    ui = get_ui(lang)
    deck = load_deck()
    n = len(deck)
    groups = [("MAJOR", _fmt(ui["major_heading"], n=sum(1 for c in deck if c["suit"] == "MAJOR")))]
    for key in _SUIT_ORDER:
        cnt = sum(1 for c in deck if c["suit"] == key)
        groups.append((key, _fmt(ui["suit_heading"], suit=ui[_SUIT_KEYS[key]], n=cnt)))

    sections = []
    for key, heading in groups:
        items = [c for c in deck if c["suit"] == key]
        if not items:
            continue
        tiles = ""
        for c in items:
            L = localize(c, lang)
            sub = "" if L["name"].strip().lower() == c["name_en"].strip().lower() else f'<small>{_e(c["name_en"])}</small>'
            thumbnail = os.path.splitext(c["image_file"])[0] + ".webp"
            tiles += (
                f'<a class="tile" href="{_e(card_path(lang, c["slug"]))}">'
                f'<img src="/images/thumbs/{_e(thumbnail)}" alt="{_e(_fmt(ui["alt_tile"], name=L["name"]))}" width="600" height="1000" loading="lazy" decoding="async">'
                f'<span>{_e(L["name"])}</span>{sub}</a>'
            )
        sections.append(f'<section class="suit-sec"><h2>{_e(heading)}</h2><div class="grid">{tiles}</div></section>')

    search = (
        f'<input id="card-search" type="search" placeholder="{_e(ui["search_ph"])}" '
        'oninput="filterCards(this.value)" autocomplete="off">'
        f'<p id="no-result" style="display:none;color:#7c8090">{_e(ui["no_result"])}</p>'
        "<script>\n"
        "function filterCards(q){\n"
        "  q=(q||'').trim().toLowerCase();\n"
        "  var shown=0;\n"
        "  document.querySelectorAll('.tile').forEach(function(el){\n"
        "    var hit=!q||el.textContent.toLowerCase().indexOf(q)>-1;\n"
        "    el.style.display=hit?'':'none'; if(hit)shown++;\n"
        "  });\n"
        "  document.querySelectorAll('.suit-sec').forEach(function(sec){\n"
        "    var any=sec.querySelectorAll('.tile:not([style*=\"none\"])').length;\n"
        "    sec.style.display=any?'':'none';\n"
        "  });\n"
        "  document.getElementById('no-result').style.display=shown?'none':'';\n"
        "}\n"
        "</script>"
    )
    body = (
        f'<header class="page-header"><h1>{_e(ui["index_title"])}</h1><div class="divider"></div>'
        f'<p class="sub">{_e(_fmt(ui["index_sub"], n=n))}</p></header>'
        + search + "".join(sections)
        + f'<p style="text-align:center"><a class="cta" href="{_e(home_path(lang))}">{_e(ui["cta_index"])}</a></p>'
    )
    return _page(
        lang,
        _fmt(ui["title_index"], n=n, brand=brand_of(lang)),
        _fmt(ui["desc_index"], n=n),
        cards_path(lang), body, f"{SITE_URL}/static/og-image.jpg", _alt_paths_index(),
    )


def render_card_detail(lang: str, slug: str) -> str:
    deck = load_deck()
    idx = next((i for i, c in enumerate(deck) if c["slug"] == slug), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Card not found")
    ui = get_ui(lang)
    c = deck[idx]
    L = localize(c, lang)
    prev_c = deck[idx - 1] if idx > 0 else None
    next_c = deck[idx + 1] if idx < len(deck) - 1 else None

    sym_html = "".join(f"<div><b>{_e(k)}</b>{_e(v)}</div>" for k, v in L["syms"])
    sym_block = f'<h2>{_e(ui["h_symbols"])}</h2><div class="sym">{sym_html}</div>' if sym_html else ""
    topic_block = "".join(
        f'<h2>{_e(ui[hk])}</h2><p>{_e(L[k])}</p>'
        for k, hk in (("love", "h_love"), ("career", "h_career"), ("money", "h_money")) if L[k]
    )
    advice_block = (
        f'<h2>{_e(ui["h_advice"])}</h2><div class="sym"><p style="margin:0">{_e(L["advice"])}</p></div>'
        if L["advice"] else ""
    )

    def pager_link(card, arrow_left):
        name = localize(card, lang)["name"]
        label = f"← {name}" if arrow_left else f"{name} →"
        return f'<a href="{_e(card_path(lang, card["slug"]))}">{_e(label)}</a>'
    pager = '<div class="pager">'
    pager += pager_link(prev_c, True) if prev_c else "<span></span>"
    pager += pager_link(next_c, False) if next_c else "<span></span>"
    pager += "</div>"

    intro = f"<p>{_e(L['meaning'])}</p>" + (f"<p>{_e(L['upright'])}</p>" if L["upright"] else "")
    en_sub = "" if L["name"].strip().lower() == c["name_en"].strip().lower() else f"{_e(c['name_en'])} · "
    medium_image = os.path.splitext(c["image_file"])[0] + ".webp"
    body = f"""
  <div class="card-head">
    <div class="card-img">
      <img src="/images/medium/{_e(medium_image)}" alt="{_e(_fmt_name(ui['alt_card'], L['name'], c['name_en']))}">
    </div>
    <div class="card-body">
      <h1>{_e(L['name'])}</h1>
      <p class="sub">{en_sub}{_e(suit_text(ui, c['suit']))}</p>
      <h2 style="margin-top:8px">{_e(ui['h_meaning'])}</h2>
      {intro}
    </div>
  </div>
  {sym_block}
  {topic_block}
  {advice_block}
  <p style="text-align:center;font-size:.85rem"><a href="{_e(cards_path(lang))}">{_e(ui['back_all'])}</a></p>
  {pager}
"""
    desc_src = L["upright"] or L["meaning"]
    limit = 100 if lang in ("ja", "zh", "th") else 150
    desc = (desc_src[:limit] + "…") if len(desc_src) > limit else desc_src
    return _page(
        lang,
        _fmt_name(ui["title_card"], L["name"], c["name_en"], brand=brand_of(lang)),
        desc or _fmt(ui["desc_fallback"], name=L["name"]),
        card_path(lang, slug), body, f"{SITE_URL}/images/{c['image_file']}", _alt_paths_card(slug),
        noindex=not L["ok"],
    )


@app.get("/cards", response_class=HTMLResponse)
async def cards_index():
    return render_cards_index("ko")


@app.get("/card/{slug}", response_class=HTMLResponse)
async def card_detail(slug: str):
    return render_card_detail("ko", slug)


@app.get("/{lang}/cards", response_class=HTMLResponse)
async def cards_index_lang(lang: str):
    if lang == "ko":
        return RedirectResponse("/cards", status_code=301)
    if lang not in SITE_LANGS:
        raise HTTPException(status_code=404, detail="Not found")
    if not lang_ready(lang):      # 번역 준비 중 → 임시(302) 이동이라 색인에 영향 없음
        return RedirectResponse(_fallback_url(cards_path), status_code=302)
    return render_cards_index(lang)


@app.get("/{lang}/card/{slug}", response_class=HTMLResponse)
async def card_detail_lang(lang: str, slug: str):
    if lang == "ko":
        return RedirectResponse(f"/card/{slug}", status_code=301)
    if lang not in SITE_LANGS:
        raise HTTPException(status_code=404, detail="Not found")
    if not lang_ready(lang):
        return RedirectResponse(_fallback_url(lambda l: card_path(l, slug)), status_code=302)
    return render_card_detail(lang, slug)


def birth_card_path(lang: str) -> str:
    return "/birth-card" if lang == "ko" else f"/birth-card?lang={lang}"


def birth_translation(lang: str, source: dict) -> tuple[dict, dict] | None:
    if lang == "ko":
        return {card["slug"]: card for card in source.get("cards", [])}, source.get("_meta", {})
    translated = _read_json(os.path.join(BASE_DIR, "output", f"birth_cards_{lang}.json"), {})
    cards = translated.get("cards")
    meta = translated.get("_meta")
    required = {"tagline", "keywords", "personality", "strengths", "shadow", "life_lesson", "relationships", "career", "soul_note"}
    required_labels = {"personality", "strengths", "shadow", "life_lesson", "relationships", "career", "soul_note"}
    slugs = {card["slug"] for card in source.get("cards", [])}
    if (not isinstance(cards, dict) or set(cards) != slugs or not isinstance(meta, dict)
            or not isinstance(meta.get("labels"), dict)
            or not required_labels.issubset(meta["labels"])
            or not meta.get("disclaimer") or not meta.get("calculation")
            or any(not isinstance(card, dict) or not required.issubset(card) for card in cards.values())):
        return None
    return cards, meta


def render_birth_card_page(lang: str) -> str:
    source = _read_json(os.path.join(BASE_DIR, "output", "birth_cards_ko.json"), {})
    birth_cards = source.get("cards", [])
    deck = {card["slug"]: card for card in load_deck()}
    if (len(birth_cards) != 22 or {card.get("id") for card in birth_cards} != set(range(22))
            or any(card.get("slug") not in deck for card in birth_cards)):
        raise HTTPException(status_code=500, detail="Birth card data is incomplete")

    translated = birth_translation(lang, source)
    details, meta = translated if translated else ({}, {})
    guide_lang = lang if lang_ready(lang) else ("en" if lang_ready("en") else "ko")
    cards = []
    for card in birth_cards:
        deck_card = deck[card["slug"]]
        item = {
            "id": card["id"],
            "slug": card["slug"],
            "name": localize(deck_card, lang)["name"],
            "image": os.path.splitext(deck_card["image_file"])[0] + ".webp",
            "guide": card_path(guide_lang, card["slug"]),
        }
        if translated:
            item.update({key: details[card["slug"]].get(key) for key in (
                "tagline", "keywords", "personality", "strengths", "shadow",
                "life_lesson", "relationships", "career", "soul_note",
            )})
        cards.append(item)

    labels = ({"personality": "성격·성향", "strengths": "강점", "shadow": "약점·그림자",
               "life_lesson": "인생 과제", "relationships": "관계 스타일", "career": "직업 성향",
               "soul_note": "내면의 의미"} if lang == "ko" else meta.get("labels", {}))
    data = json.dumps({"cards": cards, "lang": lang, "detailed": bool(translated), "labels": labels},
                      ensure_ascii=False).replace("<", "\\u003c")
    korean = lang == "ko"
    title = ("나의 생일수 | 울트라타로" if korean else
             f"{meta.get('title', 'Birth Cards')} | Ultra Tarot")
    desc = ("생년월일로 성격 카드와 영혼 카드를 계산하고, 나를 상징하는 타로 카드를 알아보세요."
            if korean else next(iter(meta.get("calculation", [])),
                                "Find your personality and soul tarot cards from your birth date."))
    disclaimer = meta.get("disclaimer") or "This symbolic reading is for self-reflection, not a scientific personality test or a substitute for important decisions."
    body = f"""
<div id="birth-app" data-lang="{_e(lang)}">
  <header class="page-header">
    <h1 id="birth-title">{'나의 생일수' if korean else 'My Birth Cards'}</h1>
    <div class="divider"></div>
    <p class="sub" id="birth-intro">{_e(desc)}</p>
  </header>
  <form id="birth-form" class="birth-form">
    <div id="birth-date-label" class="birth-date-label">{'생년월일' if korean else 'Date of birth'}</div>
    <div class="birth-wheel-labels" aria-hidden="true">
      <span id="birth-year-label">연도</span><span id="birth-month-label">월</span><span id="birth-day-label">일</span>
    </div>
    <div class="birth-wheel-picker" role="group" aria-labelledby="birth-date-label">
      <div id="birth-year-wheel" class="birth-wheel" role="listbox" tabindex="0" aria-labelledby="birth-year-label"></div>
      <div id="birth-month-wheel" class="birth-wheel" role="listbox" tabindex="0" aria-labelledby="birth-month-label"></div>
      <div id="birth-day-wheel" class="birth-wheel" role="listbox" tabindex="0" aria-labelledby="birth-day-label"></div>
    </div>
    <input id="birth-date" type="hidden">
    <div class="birth-controls">
      <button type="submit" id="birth-submit">{'내 카드 보기' if korean else 'Find my cards'}</button>
    </div>
    <p id="birth-privacy" class="birth-privacy">{'생년월일은 서버에 전송하거나 저장하지 않습니다.' if korean else 'Your birth date stays in this browser.'}</p>
    <p id="birth-error" role="alert" hidden></p>
  </form>
  <div id="birth-result" hidden aria-live="polite"></div>
  <div id="birth-cta" class="login-cta" data-login-cta>
    <div class="cta-title">{_e(MODE_NAV.get(lang, MODE_NAV["en"])[0])}</div>
    <div class="cta-badge">{_e(LOGIN_CTA.get(lang, LOGIN_CTA["en"])[0])}</div>
    <button type="button" class="cta-btn"><svg viewBox="0 0 48 48" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.18 1.48-4.97 2.31-8.16 2.31-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg><span>{_e(LOGIN_CTA.get(lang, LOGIN_CTA["en"])[1])}</span></button>
  </div>
  <p class="birth-disclaimer">{_e(disclaimer)}</p>
</div>
<script id="birth-data" type="application/json">{data}</script>
<script src="/static/birth-card.js?v=4" defer></script>
"""
    return _page(lang, title, desc, birth_card_path(lang), body,
                 f"{SITE_URL}/static/og-image.jpg",
                 {code: birth_card_path(code) for code in SITE_LANGS if birth_translation(code, source)},
                 noindex=not translated,
                 extra_head='<link rel="stylesheet" href="/static/birth-card.css?v=3">',
                 active_nav="birth",
                 language_paths={code: birth_card_path(code) for code in SITE_LANGS})


@app.get("/birth-card", response_class=HTMLResponse)
async def birth_card_page(lang: str = "ko"):
    if lang not in SITE_LANGS:
        raise HTTPException(status_code=404, detail="Not found")
    return render_birth_card_page(lang)


@app.get("/sitemap.xml")
async def sitemap():
    urls = [f"{SITE_URL}/", f"{SITE_URL}/legal.html"]
    birth_source = _read_json(os.path.join(BASE_DIR, "output", "birth_cards_ko.json"), {})
    for code in SITE_LANGS:
        if birth_translation(code, birth_source):
            urls.append(f"{SITE_URL}{birth_card_path(code)}")
    for code in SITE_LANGS:
        if lang_ready(code):
            urls.append(f"{SITE_URL}{cards_path(code)}")
    for c in load_deck():
        for code in SITE_LANGS:
            if card_ready(code, c["slug"]):          # 번역이 완료된 페이지만 제출
                urls.append(f"{SITE_URL}{card_path(code, c['slug'])}")
    items = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
    return Response(content=xml, media_type="application/xml")


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots():
    if IS_STAGING:
        return "User-agent: *\nDisallow: /\n"
    return f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n"


class PaymentVerifyRequest(BaseModel):
    payment_id: str
    amount: int
    uid: Optional[str] = None      # 예전 클라이언트가 보내던 값. 이제는 로그인 토큰의 uid 만 믿는다


@app.post("/api/payment/verify")
async def verify_payment(request: PaymentVerifyRequest, user: dict = Depends(require_user)):
    # 포트원 API로 결제 정보 조회
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://api.portone.io/payments/{request.payment_id}",
            headers={"Authorization": f"PortOne {PORTONE_API_SECRET}"}
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=400, detail="결제 정보 조회 실패")

    data = resp.json()

    # 결제 상태 확인
    if data.get("status") != "PAID":
        raise HTTPException(status_code=400, detail="결제가 완료되지 않았습니다.")

    # 금액 위변조 검증
    paid = data.get("amount", {}).get("total", 0)
    if paid != request.amount:
        raise HTTPException(status_code=400, detail="결제 금액이 일치하지 않습니다.")

    # 통화 확인 (KRW 금액으로 USD 크레딧을 받는 식의 교차 위변조 방지)
    currency = (data.get("currency") or data.get("amount", {}).get("currency") or "").upper()
    if currency.startswith("CURRENCY_"):
        currency = currency[len("CURRENCY_"):]

    # 통화별 상품표 (USD는 최소 단위=센트 기준: $2.99 -> 299)
    CREDIT_TABLE_KRW = {3000: 9, 5000: 17, 10000: 36}
    CREDIT_TABLE_USD = {299: 9, 499: 17, 999: 36}

    if currency == "USD":
        credits = CREDIT_TABLE_USD.get(paid)
    elif currency == "KRW":
        credits = CREDIT_TABLE_KRW.get(paid)
    else:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 결제 통화입니다: {currency or 'unknown'}")

    if credits is None:
        raise HTTPException(status_code=400, detail="유효하지 않은 결제 금액입니다.")

    # 결제한 사람과 로그인한 사람이 같은지 확인한다 (다른 사람의 결제번호로 크레딧을 받는 것을 막는다).
    # 결제 때 구매자 이메일을 로그인 이메일로 보내므로 같아야 하고, 포트원이 이메일을 돌려주지 않는 예외에는
    # 결제번호 앞부분(t_<uid 14자>_)으로 대신 확인한다.
    token_email = (user.get("email") or "").strip().lower()
    pay_email = ((data.get("customer") or {}).get("email") or "").strip().lower()
    prefix_ok = request.payment_id.startswith(f"t_{user['sub'][:14]}_")
    if not token_email or not (pay_email == token_email or (not pay_email and prefix_ok)):
        raise HTTPException(status_code=403, detail="결제자 정보가 로그인 계정과 일치하지 않습니다.")

    # 크레딧 지급은 서버가 한다(결제번호당 1번만 — 같은 결제를 다시 확인해도 중복 지급되지 않는다)
    store = get_credit_store()
    try:
        result = await run_in_threadpool(store.grant_purchase, user["sub"], token_email, request.payment_id,
                                         credits, currency, paid)
    except PermissionError:
        raise HTTPException(status_code=403, detail="이미 다른 계정에 지급된 결제입니다.")
    print(f"[payment-verify] {request.payment_id}: +{credits} credits already={result['already']}")
    return {"ok": True, "credits": credits, "balance": result["credits"], "already": result["already"]}


# ── 환불 자동 처리: 포트원 웹훅 → 크레딧 회수 ──────────────────────────────────
# 필요한 환경변수: PORTONE_WEBHOOK_SECRET(포트원 콘솔의 웹훅 시크릿), FIREBASE_SERVICE_ACCOUNT_JSON(서비스 계정 키 JSON),
# PORTONE_API_SECRET(이미 있음). 포트원 콘솔 웹훅 URL: https://<도메인>/api/portone/webhook
_REFUND_STORE = None


def get_refund_store():
    global _REFUND_STORE
    if _REFUND_STORE is None:
        try:
            _REFUND_STORE = refunds.FirestoreStore.from_env()
        except RuntimeError:
            raise HTTPException(status_code=503, detail="Refund automation is not configured")
    return _REFUND_STORE


ADMIN_EMAILS = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "museumst@gmail.com").split(",") if e.strip()}


def is_admin(claims: dict) -> bool:
    """관리자(크레딧·무료 횟수 차감 없음): 이메일이 인증된 구글 계정이어야 한다."""
    return bool(claims.get("email_verified")) and (claims.get("email") or "").lower() in ADMIN_EMAILS


_CREDIT_STORE = None


def get_credit_store():
    global _CREDIT_STORE
    if _CREDIT_STORE is None:
        _CREDIT_STORE = credit_ledger.CreditStore(get_refund_store().db)   # 같은 서비스 계정·Firestore 연결을 쓴다
    return _CREDIT_STORE


async def fetch_portone_payment(payment_id: str) -> dict:
    """웹훅 본문 대신 포트원 API 에서 결제 정보를 다시 조회한다."""
    if not PORTONE_API_SECRET:
        raise HTTPException(status_code=503, detail="PORTONE_API_SECRET is not configured")
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"https://api.portone.io/payments/{payment_id}",
                                headers={"Authorization": f"PortOne {PORTONE_API_SECRET}"})
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail="Failed to fetch payment")
    return resp.json()


async def notify_operator(text: str) -> None:
    """운영자 휴대폰 알림(선택). 디스코드 웹훅 URL 또는 텔레그램 봇이 설정돼 있으면 보낸다.
    알림이 실패해도 환불 처리 자체에는 영향이 없도록 오류는 삼킨다."""
    discord = os.environ.get("NOTIFY_DISCORD_WEBHOOK_URL", "").strip()
    tg_token = os.environ.get("NOTIFY_TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("NOTIFY_TELEGRAM_CHAT_ID", "").strip()
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            if discord:
                await client.post(discord, json={"content": text})
            if tg_token and tg_chat:
                await client.post(f"https://api.telegram.org/bot{tg_token}/sendMessage",
                                  json={"chat_id": tg_chat, "text": text})
    except Exception as exc:   # noqa: BLE001 — 알림 실패는 무시하고 로그만 남긴다
        print(f"[notify] failed: {type(exc).__name__}")


@app.post("/api/portone/webhook")
async def portone_webhook(request: Request):
    secret = os.environ.get("PORTONE_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook is not configured")
    body = await request.body()
    try:
        refunds.verify_webhook(secret, request.headers, body)
        event = json.loads(body)
    except (refunds.WebhookError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid webhook")
    if event.get("type") not in refunds.CANCEL_EVENTS:
        return {"ok": True, "ignored": event.get("type")}
    payment_id = (event.get("data") or {}).get("paymentId")
    if not payment_id:
        return {"ok": True, "ignored": "no paymentId"}
    payment = await fetch_portone_payment(payment_id)
    store = get_refund_store()
    result = await run_in_threadpool(refunds.process_cancellation, store, payment)
    print(f"[refund-webhook] {payment_id}: {result}")   # Railway 로그에서 확인
    message = refunds.build_notification(result, payment_id)
    if message:
        await notify_operator(message)
    return {"ok": True, **result}


# ── 아이폰 앱: 인앱결제와 계정 삭제 ─────────────────────────────────────────────
# App Store Connect 의 'App Store 서버 알림'(버전 2) URL: https://<도메인>/api/apple/notifications
_APPLE_VERIFIER = None
_ACCOUNT_STORE = None


def get_apple_verifier():
    global _APPLE_VERIFIER
    if _APPLE_VERIFIER is None:
        _APPLE_VERIFIER = apple_iap.Verifier()
    return _APPLE_VERIFIER


def get_account_store():
    global _ACCOUNT_STORE
    if _ACCOUNT_STORE is None:
        _ACCOUNT_STORE = accounts.AccountStore.from_env(get_refund_store().db)
    return _ACCOUNT_STORE


class ApplePurchaseRequest(BaseModel):
    signed_transaction: str


@app.post("/api/apple/purchase")
async def apple_purchase(request: ApplePurchaseRequest, user: dict = Depends(require_user)):
    try:
        result = await run_in_threadpool(apple_iap.grant, get_apple_verifier(), get_credit_store(),
                                         request.signed_transaction, user["sub"], user.get("email") or "")
    except apple_iap.AppleTemporaryError:
        raise HTTPException(status_code=503, detail="잠시 후 다시 시도해 주세요.")
    except apple_iap.AppleError:
        raise HTTPException(status_code=400, detail="확인할 수 없는 결제입니다.")
    except apple_iap.WrongAccountError:
        raise HTTPException(status_code=403, detail="구매한 계정으로 로그인해 주세요.")
    except PermissionError:
        raise HTTPException(status_code=409, detail="이미 다른 계정에 지급된 결제입니다.")
    print(f"[apple-purchase] +{result['credits']} credits already={result['already']}")
    return {"ok": True, **result}


class AppleNotificationRequest(BaseModel):
    signedPayload: str


@app.post("/api/apple/notifications")
async def apple_notifications(request: AppleNotificationRequest):
    try:
        result = await run_in_threadpool(apple_iap.process_notification, get_apple_verifier(), get_credit_store(),
                                         get_refund_store(), request.signedPayload)
    except apple_iap.AppleTemporaryError:
        raise HTTPException(status_code=503, detail="Try again later")   # Apple 이 나중에 다시 보낸다
    except apple_iap.AppleError:
        raise HTTPException(status_code=401, detail="Invalid notification")
    print(f"[apple-notification] {result}")
    message = apple_iap.build_notification(result)
    if message:
        await notify_operator(message)
    return {"ok": True}


@app.delete("/api/account")
async def delete_account(user: dict = Depends(require_user)):
    try:
        await run_in_threadpool(get_account_store().delete, user["sub"])
    except RuntimeError as exc:
        print(f"[account-delete] {exc}")
        raise HTTPException(status_code=502, detail="계정을 삭제하지 못했습니다. 다시 시도해 주세요.")
    return {"ok": True}


class SpreadSelectRequest(BaseModel):
    question: str
    language: str = 'ko'
    mode: str = 'reading'


@app.post("/api/select-spread")
async def select_spread(request: SpreadSelectRequest, user: dict = Depends(require_user)):
    if request.mode == 'choice':
        return build_choice_spread(request.language, anthropic.Anthropic())
    if request.mode == 'six':
        return build_six_month_spread(request.language, anthropic.Anthropic())
    valid_spreads = load_active_spreads()

    # 비교 스프레드를 후보 마지막에 포함(선택 질문의 의미 기반 폴백)
    candidates = valid_spreads + [COMPARISON_SPREAD]
    comp_num = len(candidates)  # 비교 스프레드의 1-based 번호

    spread_list = "\n".join([
        f"{i+1}. {s.get('name','')} ({s.get('card_count',3)}장) - {(s.get('when_to_use') or '')[:60]}"
        for i, s in enumerate(candidates)
    ])

    lang_name = LANG_NAMES.get(request.language, 'Korean')
    client = anthropic.Anthropic()
    response = client.messages.create(
        **claude_kwargs(1000),
        messages=[{"role": "user", "content": f"""내담자의 질문: {request.question}

사용 가능한 타로 스프레드 목록:
{spread_list}

위 질문에 가장 적합한 스프레드 하나를 선택하고 이유를 한 문장으로 설명하세요.
[중요] 질문이 두 개 이상의 구체적인 선택지(예: A vs B, 제품 A와 제품 B 중 어느 것, 세 가지 중 뭐가 좋을지, 이직할까 말까) 중 하나를 고르는 '선택 질문'이라면, 반드시 '선택 비교 스프레드'({comp_num}번)를 선택하세요.
또한 사용자가 고민하는 '선택지(보기)의 개수'를 정확히 세어 options_count에 담으세요. 선택 질문이 아니면 options_count는 0입니다. (번호목록·기호뿐 아니라 "제주도, 부산, 강릉 중" 같은 자유서술도 개수를 세어야 합니다.)
반드시 아래 JSON 형식으로만 응답하세요 (다른 텍스트 없이):
{{"index": 1, "name_translated": "스프레드 이름 번역", "reason": "선택 이유", "options_count": 0}}
index는 1부터 시작합니다.
name_translated는 선택한 스프레드의 이름을 {lang_name}으로 번역한 것입니다.
reason 값과 name_translated 값은 반드시 {lang_name}으로 작성하세요."""}]
    )

    import re
    text = first_text(response).strip()
    m = re.search(r'\{.*\}', text, re.DOTALL)
    if not m:
        result = {"index": 1, "name_translated": "", "reason": "질문에 균형 잡힌 시각을 제공하기 위해 선택했습니다.", "options_count": 0}
    else:
        try:
            result = json.loads(m.group())
        except Exception:
            result = {"index": 1, "name_translated": "", "reason": "질문에 균형 잡힌 시각을 제공하기 위해 선택했습니다.", "options_count": 0}

    idx = max(0, min(int(result.get("index", 1)) - 1, len(candidates) - 1))
    chosen = candidates[idx]

    # 선택 질문 여부: 키워드 감지 또는 AI가 비교 스프레드 선택 또는 AI가 선택지 2개 이상으로 판단
    try:
        ai_n = int(result.get("options_count") or 0)
    except (TypeError, ValueError):
        ai_n = 0
    is_choice = is_binary_question(request.question) or (chosen is COMPARISON_SPREAD) or ai_n >= 2

    if is_choice:
        # 선택지 개수: AI 판단(우선) → 실패 시 정규식 폴백
        n = ai_n if ai_n >= 2 else count_options(request.question)
        if n > COMPARISON_MAX_OPTIONS:
            # 상한을 넘는 선택지를 말없이 빼지 않도록, 카드를 뽑기 전에 줄여 달라고 안내한다
            return {"too_many_options": True, "options_count": n,
                    "max_options": COMPARISON_MAX_OPTIONS}
        if n == 2:
            # 두 갈래 선택은 양자택일 메뉴와 같은 5장 스프레드로 본다
            return build_choice_spread(request.language, client)
        return build_comparison_spread(n, request.language, client)

    spread = dict(chosen)
    spread["reason"] = result.get("reason", "")
    spread["name_translated"] = result.get("name_translated", "") or spread.get("name", "")
    return spread


class DrawnCard(BaseModel):
    name_ko: str
    name_en: str
    meaning: str
    symbols: Optional[dict] = None
    reversed: bool
    position_meaning: Optional[str] = None
    position_label: Optional[str] = None
    image_file: Optional[str] = None


class ReadingRequest(BaseModel):
    question: str
    cards: List[DrawnCard]
    spread_name: str
    language: str = 'ko'


@app.post("/api/reading")
async def tarot_reading(request: ReadingRequest, user: dict = Depends(require_user)):
    # 리딩 시작 시 서버가 무료 횟수 → 크레딧 순으로 차감한다(관리자는 차감 없음). 모자라면 402.
    store = get_credit_store()
    grant = await run_in_threadpool(store.consume_reading, user["sub"], user.get("email") or "", is_admin(user))
    if grant["kind"] == "none":
        raise HTTPException(status_code=402, detail="no_credit")

    async def generate():
        client = anthropic.AsyncAnthropic()

        # Build the user prompt
        cards_text = ""
        for i, card in enumerate(request.cards, 1):
            position_text = f"\n  - 위치 의미: {card.position_meaning}" if card.position_meaning else ""
            position_label = card.position_label or card.position_meaning
            label_text = f"\n  - 고정 자리 제목: {position_label}" if position_label else ""

            # Extract key symbols
            symbols_text = ""
            if card.symbols:
                key_symbols = list(card.symbols.items())[:3]
                symbols_text = ", ".join([f"{k}: {v[:50]}..." if len(v) > 50 else f"{k}: {v}" for k, v in key_symbols])
                symbols_text = f"\n  - 주요 상징: {symbols_text}"

            # Truncate meaning to key parts
            meaning_preview = card.meaning[:200] + "..." if len(card.meaning) > 200 else card.meaning

            cards_text += f"""
카드 {i}: {card.name_ko} ({card.name_en}){position_text}{label_text}{symbols_text}
  - 핵심 의미: {meaning_preview}
"""

        user_prompt = f"""질문: {request.question}

스프레드: {request.spread_name}

뽑힌 카드들:
{cards_text}

위 카드들을 바탕으로 내담자의 질문에 대한 깊이 있는 타로 리딩을 해주세요.

각 카드의 위치 의미와 카드들 사이의 연결과 흐름을 분석하여 종합적인 메시지를 전달해주세요. 내담자의 상황에 공감하며 구체적이고 실용적인 조언을 포함해주세요."""

        lang_name = LANG_NAMES.get(request.language, 'Korean')
        system_prompt = f"""CRITICAL INSTRUCTION: You MUST write your ENTIRE response in {lang_name}. Every single word must be in {lang_name}. Do not use any other language.

You are a professional tarot reader with 20 years of experience. You have deep insight and a balanced perspective, helping clients face their situations clearly and see the bigger picture.

Reading approach:
- Keep each card's position meaning fixed; adapt the interpretation, not the position, to the user's question
- Title each card section with its supplied fixed position label. In Korean, copy that label exactly. In other languages, translate that label faithfully into the response language. Never invent a poetic or question-specific subtitle for a card position
- Analyze the energy flow and connections between cards
- Interpret what the cards show without exaggeration or minimization
- For difficult cards: honestly address the challenge, but also mention lessons or growth potential within the situation
- For positive cards: acknowledge the positive energy, but also note blind spots or cautions
- Do not sugarcoat results; help the client see multiple perspectives of their situation
- Provide realistic and specific advice
- Use a professional yet warm tone
- Structure paragraphs clearly for each card

Formatting rules (strictly follow):
- Do NOT use markdown symbols (**, *, #, ##, ### are forbidden)
- Use angle brackets for section titles. Example: <Card Reading>, <Overall Message>
- For each card section, use <card number: card name - fixed position label> in the response language. The heading must contain only these three elements; discuss the question-specific meaning in the paragraph below it
- Use numbers for sub-items. Example: 1) Current situation, 2) Advice
- Express emphasis naturally through sentences, not symbols

REMINDER: Your entire response must be written in {lang_name}."""

        if request.language == 'ko':
            system_prompt += "\nFor Korean card sections, use the exact heading format <1번 카드: 카드 이름 - 고정 자리 제목>, changing only the number, supplied card name, and supplied fixed label. Use native Korean counters such as '다섯 개의 컵', '여섯 개의 검', and '일곱 개의 지팡이'; never write '오개의', '육개의', or '칠개의'."

        # 양자택일 5장: 위치마다 역할이 정해져 있으므로 전용 지침을 쓴다(아래 일반 비교 지침과 섞지 않는다)
        if request.spread_name == CHOICE_SPREAD_NAME:
            system_prompt += """

IMPORTANT - This is a TWO-OPTION decision reading with a fixed 5-card layout. The client is torn between Option A and Option B and wants help deciding. The cards are in this exact order:
1) the present situation - the shared starting point of both options
2) Option A - the near future: what is likely to happen within about one month if the client chooses A
3) Option A - the outcome: where choosing A is likely to end up
4) Option B - the near future: what is likely to happen within about one month if the client chooses B
5) Option B - the outcome: where choosing B is likely to end up
Option A and Option B are the first and second options named in the user's question, in that order. Refer to them by the user's own wording (for example "A (the startup)"), never only "option A" or "card 2". If the question is a yes/no decision (for example "whether to take it or not", "할지 말지"), Option A is going ahead with it and Option B is not doing it (keeping the current course).
- Scenario A is cards 1-2-3 and scenario B is cards 1-4-5. Read card 1 as the starting point of both. Let each scenario read as one story: starting point, then near future, then outcome. In the outcome sections, connect back to the near-future card of the same option.
- Present the near future and the outcome as what is MOST LIKELY to happen if the client takes no special action, and as a tendency, never as a fixed fate or a certainty.
- Compare real contrasts between A and B (for example a rocky start with a good outcome versus a smooth start that plateaus) instead of describing each card in isolation.
- Judge honestly from what the cards show. Do not default to the first option, the safer option, or the option the question sounds like it favors, and do NOT force a winner. If one scenario looks better overall, even slightly, say which one in a soft, suggestive tone ("A looks more favorable for you" / "A가 당신에게 유리해 보입니다", "slightly ahead", "somewhat favorable"). If the two scenarios genuinely do not separate, say plainly that the cards show no meaningful difference, either path can work, and describe the different character of each path. Never invent a preference to sound decisive.
- Never give commands such as "choose A" / "A를 선택하세요", and avoid absolute words such as clearly, obviously, definitely, undoubtedly, must (in Korean: 명백히, 명확하게, 분명히, 확실히, 반드시, 틀림없이).

Structure: use ONLY these sections, in this order, with angle-bracket headings and NO other sections:
1) Begin directly with the section for card 1. Do not write any introduction, summary or verdict before it, and never repeat a paragraph.
2) One section per card in the order 1 to 5, using the required heading format. Keep each section to at most 4 sentences: what the card shows for that stage, one concrete upside and one concrete risk where they apply. Do not lecture about card symbolism, and do not add a separate section about the connections between cards.
3) LAST, a section <최종 판단> (Korean) / <Final Judgment> that: (a) states the overall reading in one sentence in the soft tone above (which scenario looks more favorable, or that the cards show no meaningful difference), (b) gives two or three concrete reasons, each tied to a specific card, comparing the near future and the outcome of A and B, (c) if the margin is slim or there is no difference, gives one concrete tie-breaker question the client can ask themselves, (d) ends with ONE short sentence saying this is guidance for reflection and the final decision is the client's."""
        # 6개월 운세: 카드 1~6번이 한 달씩이다. 마무리 구성은 일반 스프레드와 같게 둔다.
        elif request.spread_name == SIX_MONTH_SPREAD_NAME:
            system_prompt += """

IMPORTANT - This is a SIX-MONTH OUTLOOK reading with a fixed 6-card layout. Card 1 is the first month from today (roughly the next 30 days), card 2 the second month, and so on up to card 6, the sixth month. Read the six cards as one timeline.
- If the question names a focus (for example love, career, money), read every month through that focus. If it asks for the general outlook, cover the areas the cards actually point to (work, relationships, money, wellbeing) without forcing every area into every month.
- Refer to each month only by its supplied fixed label. Do not name calendar months or dates.
- Present each month as a tendency of what is likely to unfold, never as fixed fate or a certainty. Avoid absolute words such as definitely, certainly, must (in Korean: 반드시, 틀림없이, 확실히).
- Keep each month's section to at most 4 sentences: the main energy of that month, one opportunity, one thing to watch out for. Do not lecture about card symbolism.
- In the connections section, describe how the six months flow as a whole: the turning points, which months look smoother or harder, and how earlier months lead into later ones.

Structure: use ONLY these sections, in this order, with angle-bracket headings and NO other sections:
1) Begin directly with the section for card 1. Do not write an introduction or summary before it, and never repeat a paragraph.
2) One section per card in card order, using the required heading format.
3) <카드들의 연결과 흐름> (Korean) / <Connections and Flow> : the six-month flow described above.
4) <종합 메시지> (Korean) / <Overall Message> : the single main message of the next six months, answering the client's question.
5) <구체적인 조언> (Korean) / <Practical Advice> : concrete, realistic steps for the coming months, as a numbered list (1), 2), 3)).
Use exactly these three closing headings, in the response language (in Korean copy them exactly)."""
        # 선택 질문이거나 비교 스프레드가 선택된 경우 비교/종합판단 지시를 추가
        elif is_binary_question(request.question) or "비교 스프레드" in (request.spread_name or ""):
            system_prompt += """

IMPORTANT - This is a CHOICE question. The client is torn between options and wants HELP DECIDING. Handle it as a COMPARISON reading that ends in an honest judgment:
- Treat EACH card except the last one as one of the options the user listed, in the SAME order (1st card = the user's first option, 2nd card = second option, and so on). The LAST card is the synthesis/advice.
- Refer to the options by the user's own wording (for example "A (the startup)"), never only "option 1".
- Judge honestly from what the cards actually show (their energy, outcome, and how the advice card tips the balance). Do not default to the first option, the safer option, or the option the question sounds like it favors. Do NOT force a winner: the outcome must follow the cards.
  * If one option is ahead, even only slightly, say which one in a soft, suggestive tone. Express the strength of the lean with calibrated wording ("slightly ahead", "somewhat favorable", "looks more favorable"), never with absolutes.
  * If the cards genuinely do not separate the options, say so plainly: the cards show no meaningful difference between them, either path can work, and what differs is the character of each path (one sentence each). Do not invent a preference to sound decisive. Then give one concrete question the client can ask themselves to decide.
- Tone: gentle and suggestive, like "A looks more favorable for you" / "A가 당신에게 유리해 보입니다". Never write commands such as "choose A" / "A를 선택하세요", and avoid absolute words such as clearly, obviously, definitely, undoubtedly, must (in Korean: 명백히, 명확하게, 분명히, 확실히, 반드시, 틀림없이).
- Keep explanations tight: each option's card section is at most 4 sentences (what the card says about that path, one upside, one risk); the advice card section is at most 3 sentences. Do not lecture about card symbolism.

Structure: use ONLY these sections, in this order, with angle-bracket headings and NO other sections (no opening summary or verdict before the first card section, and no separate section about connections between cards):
1) The card sections, one per card, in card order (in Korean use the exact heading format specified above).
2) LAST, a section <최종 판단> (Korean) / <Final Judgment> that: (a) states the overall reading in one sentence, in the soft tone above (which option looks more favorable, or that the cards show no meaningful difference), (b) gives two or three concrete reasons, each tied to a specific card, (c) one sentence on what to keep in mind if the client goes the other way (or, if there is no difference, one sentence on what each path asks of them), (d) if the margin is slim or there is no difference, one concrete tie-breaker question for the client, (e) ends with ONE short sentence saying this is guidance for reflection and the final decision is the client's."""
        else:
            # 일반 스프레드: 카드별 섹션 뒤의 구성을 고정한다(호출마다 소제목이 달라지지 않도록)
            if len(request.cards) > 1:
                system_prompt += """

Structure: use ONLY these sections, in this order, with angle-bracket headings and NO other sections:
1) Begin directly with the section for card 1. Do not write an introduction or summary before it, and never repeat a paragraph.
2) One section per card in card order, using the required heading format.
3) <카드들의 연결과 흐름> (Korean) / <Connections and Flow> : how the cards relate to each other and what story they tell together.
4) <종합 메시지> (Korean) / <Overall Message> : the single main message of the whole reading, answering the client's question.
5) <구체적인 조언> (Korean) / <Practical Advice> : concrete, realistic steps the client can take, as a numbered list (1), 2), 3)).
Use exactly these three closing headings, in the response language (in Korean copy them exactly)."""
            else:
                system_prompt += """

Structure: use ONLY these sections, in this order, with angle-bracket headings and NO other sections:
1) Begin directly with the section for the card, using the required heading format. Do not write an introduction before it.
2) <종합 메시지> (Korean) / <Overall Message> : the single main message of the reading, answering the client's question.
3) <구체적인 조언> (Korean) / <Practical Advice> : concrete, realistic steps the client can take, as a numbered list (1), 2), 3)).
Use exactly these two closing headings, in the response language (in Korean copy them exactly)."""

        sent = False
        try:
            async with client.messages.stream(
                **claude_kwargs(8000),
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}]
            ) as stream:
                async for text in stream.text_stream:
                    sent = True
                    # Escape newlines for SSE
                    escaped = text.replace("\n", "\\n")
                    yield f"data: {escaped}\n\n"
                final = await stream.get_final_message()
            # Haiku 5.5 의 안전 분류기가 거절하면 글이 한 글자도 없이 끝난다 → 실패로 보고 차감을 되돌린다
            if final.stop_reason == "refusal" and not sent:
                raise RuntimeError("model refused the request")
        except Exception:
            if not sent and grant["kind"] in ("free", "credit"):
                # 한 글자도 못 보내고 실패했으면 차감을 되돌린다
                await run_in_threadpool(store.restore_reading, user["sub"], grant["kind"])
            raise

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            # 차감 후 잔액: 클라이언트가 배지(무료 n회 남음·크레딧)를 갱신하는 데 쓴다
            "X-Entitlement": grant["kind"],
            "X-Free-Used": str(grant["free_used"]),
            "X-Credits": str(grant["credits"]),
        }
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
