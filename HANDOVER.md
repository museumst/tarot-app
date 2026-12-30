# 울트라타로(ultratarot.com) 기술 인수인계 문서

> 최종 갱신: 2026-10-02
> 이 문서는 프로젝트를 이어받는 개발자/AI가 **코드를 읽기 전에 먼저 읽어야 할 안내서**입니다.
> ⚠️ **이 저장소는 GitHub Public입니다.** 비밀번호·API 시크릿을 이 문서나 코드에 절대 적지 마세요.

---

## 1. 프로젝트 개요

- **서비스명**: 울트라타로 (https://ultratarot.com)
- **내용**: AI(Claude)가 타로 카드를 해석해주는 웹 서비스. 무료 2회 후 크레딧(유료) 차감 방식
- **사업자**: 회색돌 (대표 박상범) — 사업자·연락처 정보는 `static/index.html` 푸터와 `static/legal.html` 참조
- **저장소**: https://github.com/museumst/tarot-app (main 브랜치 단일 운영, 브랜치 전략 없음)

### 기술 스택
| 영역 | 사용 기술 |
|---|---|
| 백엔드 | Python / FastAPI / uvicorn |
| 프론트엔드 | **단일 HTML 파일** (`static/index.html`, 약 3,400줄). 빌드 도구·프레임워크 없음 |
| AI | Anthropic Claude (`claude-haiku-5-5`, 환경변수 `CLAUDE_MODEL` 로 교체·롤백) |
| 인증 | Firebase Authentication (Google + 익명) |
| DB | Firebase Firestore |
| 결제 | PortOne(포트원) V2 — KG이니시스 / 카카오페이 / PayPal |
| 배포 | Railway (GitHub `main` 푸시 시 자동 배포) |

---

## 2. 실행 방법

### 로컬 실행
```bash
uvicorn app:app --reload --port 8000
```
- `.claude/launch.json`에 `tarot-api` 설정이 있음 (Claude Code preview 용)
- 접속: http://localhost:8000

### 필요한 환경변수
| 변수 | 용도 | 비고 |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude API 호출 | anthropic SDK가 자동으로 읽음 |
| `CLAUDE_MODEL` | (선택) 서비스가 쓰는 Claude 모델 | 기본 `claude-haiku-5-5`(effort 를 low 로 보낸다). 문제가 생기거나 폐기 공지가 오면 Railway 변수만 바꾸면 된다. 예전 모델로 되돌리려면 `claude-haiku-4-5-20251001` (이 모델에는 effort 를 보내지 않는다). 폐기 일정은 https://platform.claude.com/docs/en/about-claude/model-deprecations |
| `PORTONE_API_SECRET` | 결제 검증(서버→포트원 조회) | Railway 대시보드에 설정되어 있음 |
| `PORTONE_WEBHOOK_SECRET` | 환불 자동 처리: 포트원 웹훅 서명 검증 | 포트원 콘솔 웹훅 설정의 시크릿(`whsec_…`). 실연동·테스트 시크릿은 다르므로 둘 다 쓰려면 쉼표로 이어 쓴다. 없으면 웹훅은 503 |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | 환불 자동 처리: 서버가 Firestore 에 접속 | Firebase 콘솔 → 프로젝트 설정 → 서비스 계정 → 새 비공개 키 생성한 JSON 전체. 없으면 웹훅은 503 |
| `NOTIFY_DISCORD_WEBHOOK_URL` | (선택) 환불 처리 결과를 운영자 휴대폰으로 알림 | 디스코드 채널의 웹훅 URL. 환불 회수 성공·확인 필요 건만 알린다(이메일 등 개인정보는 보내지 않음) |
| `NOTIFY_TELEGRAM_BOT_TOKEN`, `NOTIFY_TELEGRAM_CHAT_ID` | (선택) 같은 알림을 텔레그램으로 | BotFather 로 만든 봇 토큰과 내 채팅 ID. 디스코드와 함께 써도 된다 |

> 값은 Railway 환경변수와 로컬 셸에만 존재합니다. **코드에 하드코딩 금지.**

### 배포
- `main`에 push → **Railway 자동 배포**
- `Procfile`: `web: uvicorn app:app --host 0.0.0.0 --port $PORT`
- ⚠️ **과거 사고**: Railway-GitHub 연결이 끊겨 푸시해도 배포가 안 되는데 아무도 몰랐던 적이 있음. 변경이 라이브에 반영 안 되면 **Railway 연결 상태부터 확인**할 것.

---

## 3. 폴더 구조

```
tarot-project/
├── app.py                 # FastAPI 백엔드 (전부 여기에 있음)
├── Procfile               # Railway 실행 명령
├── requirements.txt       # fastapi, uvicorn, anthropic, httpx, python-multipart
├── tarot_i18n.py          # 카드 도감 다국어 공통 정의(언어 목록, UI 원문, 용어집) — app.py/번역 스크립트가 공유
├── translate_cards.py     # 카드 도감 14개 언어 번역 생성 스크립트 (재개 가능)
├── enrich_cards.py        # 카드 해설 보강(seo 필드) 생성 스크립트
├── static/
│   ├── index.html         # 프론트엔드 전체 (SPA, 단일 파일)
│   ├── card-back.webp     # 카드 선택 덱의 카드 뒷면 이미지
│   ├── saved-readings.html # 저장 리딩 목록/상세 전용 페이지
│   ├── legal.html         # 법적 고지 5종 (탭 UI)
│   ├── site-shell.css     # 공통 고정 사이드바/계정바, 반응형 페이지 프레임
│   ├── acct-bar.css       # 공통 계정바 스타일
│   └── acct-bar.js        # 공통 인증/크레딧 계정바 동작
├── output/
│   ├── cards.json         # 타로 카드 75장 데이터 (meaning/symbols + 보강된 seo 필드)
│   ├── spreads.json       # 스프레드 원본 추출 데이터(28항목, 보존용)
│   ├── spreads_active.json # 질문하기 탭에서 실제 쓰는 6종 (scripts/build_active_spreads.py 로 생성)
│   └── i18n/              # 도감 번역 결과: ui_{lang}.json, cards_{lang}.json (14개 언어)
├── tarot_images/          # 카드 이미지 (78개) → /images 로 서빙
├── menual/                # KG이니시스 상점관리자 PDF 매뉴얼 (참고용)
├── extract.py, rewrite_cards.py, apply_cards.py 등
│                          # 초기 데이터 구축용 일회성 스크립트 (운영에 불필요)
└── CLAUDE.md              # 초기 데이터 추출 작업 지침 (과거 이력, 현재 운영과 무관)
```

> `preview_*.html`, `ultrataro-legal.html`, `다운로드도구` 등은 과거 작업 잔여물로 운영에 사용되지 않습니다.

---

## 4. 백엔드 (`app.py`)

정적 파일 서빙 + 4개 API. 전부 단일 파일에 있습니다.

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/` | `static/index.html` 반환 |
| GET | `/saved-readings` | 저장 리딩 전용 페이지 (`static/saved-readings.html`) |
| GET | `/legal.html` | 법적 고지 페이지 |
| GET | `/cards`, `/card/{slug}` | **카드 도감**(한국어, 서버 렌더링 HTML — SEO용) |
| GET | `/{lang}/cards`, `/{lang}/card/{slug}` | 카드 도감 14개 언어판 (`/en/cards` 등). `/ko/...`는 301로 `/cards` |
| GET | `/sitemap.xml`, `/robots.txt` | 번역이 완료된 페이지만 사이트맵에 포함 |
| GET | `/google….html`, `/naver….html` | 검색엔진 소유확인 파일(루트 경로에서 서빙) |
| GET | `/api/cards` | 카드 75장 JSON |
| GET | `/api/spreads` | 스프레드 목록 |
| POST | `/api/select-spread` | 질문 → 적합한 스프레드 선택 (Claude 호출) |
| POST | `/api/reading` | 카드 해석 생성 (Claude 스트리밍, **SSE**) |
| POST | `/api/payment/verify` | 결제 검증 후 지급할 크레딧 수 반환 |

### 마운트
- `/images` → `tarot_images/`
- `/static` → `static/`

### `/api/reading` 특이사항
- **SSE 스트리밍**(`text/event-stream`). 개행을 `\\n`으로 이스케이프해 전송하고 프론트에서 복원
- 종료 신호: `data: [DONE]`

### `/api/payment/verify` (보안상 가장 중요)
1. 포트원 API로 `payment_id` 조회
2. `status == "PAID"` 확인
3. **결제 금액이 클라이언트가 보낸 값과 일치**하는지 확인 (위변조 방지)
4. **통화(KRW/USD) 확인 후 통화별 상품표로 크레딧 산출**
   - `CREDIT_TABLE_KRW = {3000:15, 5000:28, 10000:60}`
   - `CREDIT_TABLE_USD = {299:15, 499:28, 999:60}` ← **센트 단위**
   - 통화를 확인하는 이유: KRW로 299원 결제하고 USD $2.99 상품 크레딧을 받는 **교차 위변조**를 막기 위함
5. 표에 없는 금액은 거부

> ⚠️ 크레딧은 **프론트가 Firestore에 직접 기록**합니다. 서버는 "몇 개 줄지"만 계산합니다. 보안 강화가 필요하면 서버에서 Firestore에 쓰도록 바꾸는 것을 검토하세요(현재는 Firestore 규칙으로 본인만 쓰도록 제한).

---

## 5. 프론트엔드 (`static/index.html`)

**빌드 없는 단일 HTML.** 구조를 반드시 이해하고 수정하세요.

```
<style>          ... 전체 CSS
<body>           ... 전체 마크업 (모달 포함)
<script>         (약 1163~3235줄) 일반 스크립트 — UI/결제/다국어 로직
<script type="module">  (약 3237~3417줄) Firebase (인증/Firestore)
<script src="portone browser-sdk">       포트원 V2 SDK
```

### 두 스크립트의 관계 (중요)
- **일반 스크립트**: `updateCreditBadge`, `openChargeModal`, `startPayment` 등을 **전역 함수**로 정의
- **모듈 스크립트**: Firebase를 다루며, `window.addCredits`, `window.deductCredit`, `window.currentUser` 등을 **window에 노출**해 일반 스크립트와 통신
- 즉 **두 스크립트는 `window` 전역을 통해 느슨하게 결합**되어 있습니다.

### ⚠️⚠️ 가장 중요한 함정 — TDZ (이 프로젝트에서 **두 번** 사고가 남)
일반 스크립트는 **위에서 아래로 동기 실행**됩니다. 최상위에서 즉시 실행되는 코드가 **아래쪽에 선언된 `const`를 참조하면** `ReferenceError`(Temporal Dead Zone)가 나고, **그 아래 모든 코드가 실행되지 않습니다** → 이벤트 핸들러가 전부 등록되지 않아 **버튼이 통째로 먹통**이 됩니다.

- 1차 사고: `NAV_LABELS` → 상수를 스크립트 상단으로 이동해 해결
- 2차 사고: `CONTENT_TEXT` → **부트스트랩 호출을 스크립트 맨 끝으로 이동**해 해결

**현재 규칙: 즉시 실행 코드(`buildLangDropdown(); applyLang(); window.t = t; init();`)는 스크립트 맨 아래에 있어야 합니다. 절대 위로 올리지 마세요.**

증상이 의심되면 브라우저 콘솔에서 `ReferenceError: Cannot access 'X' before initialization`을 확인하세요.

### 주요 전역 함수
| 함수 | 역할 |
|---|---|
| `init()` | 카드 로드 및 초기화 |
| `applyLang()` / `t(key)` | 다국어 UI 적용 |
| `selectCard()` / `buildDeck()` | 카드 뽑기 |
| `startReading()` | `/api/reading` SSE 수신 및 렌더링 |
| `canStartReading()` | 무료/크레딧/관리자 판정 |
| `openChargeModal()` | 충전 모달 열기 |
| `selectPayMethod(m)` | `'card'` / `'kakao'` / `'paypal'` 전환 |
| `startPayment(krw)` | 카드·카카오 결제 (포트원 `requestPayment`) |
| `initPaypalUI()` / `handlePaypalSuccess()` | PayPal SPB 결제 |
| `loadCreditHistory()` | 크레딧 이용내역 조회 |

---

## 6. 인증 (Firebase Authentication)

Firebase 프로젝트: **`tarot-7bad9`** (설정값은 `index.html`에 그대로 있음 — 공개되어도 되는 값)

### 로그인 방식 2가지
1. **Google 로그인** (`signInWithPopup`) — 일반 사용자
2. **익명 로그인** (`signInAnonymously`) — 헤더의 **"🛒 비회원 결제"** 버튼

### 익명(비회원) 로그인이 존재하는 이유 (중요)
- Google 계정은 **낯선 기기/위치에서 로그인하면 Google이 SMS 본인인증을 요구**합니다. 이건 우리가 끌 수 없습니다.
- 그 결과 **카카오페이 심사자가 테스트 계정으로 로그인할 수 없었습니다.**
- 그래서 **로그인 없이 결제창까지 도달하는 경로**로 익명 로그인을 도입했습니다.
- 부수 효과: 외국인 고객도 로그인 없이 결제 가능

### 익명 사용자 처리 시 주의
- `user.email`, `user.displayName`이 **`null`** 입니다.
- **KG이니시스 V2 카드결제는 구매자 이메일이 필수**이므로, 익명 사용자에게는 `guest_<uid앞16자>@ultratarot.com` 형태의 **placeholder 이메일**을 만들어 넘깁니다. (`startPayment` 참조)
- 표시 이름은 `'비회원'`

### 관리자
- `ADMIN_EMAILS = ['museumst@gmail.com']`
- 관리자는 **무료 무제한**(크레딧 차감 없음). 단, 크레딧 잔액은 정상 로드되어 결제 테스트가 가능합니다.

---

## 7. 데이터베이스 (Firestore)

### 스키마
```
users/{uid}
  ├─ email:      string | null(익명)
  ├─ free_used:  number   # 사용한 무료 리딩 횟수
  ├─ credits:    number   # 보유 크레딧
  └─ created_at: timestamp

users/{uid}/creditHistory/{autoId}     # 크레딧 이용내역
  ├─ type:       'charge' | 'use'
  ├─ credits:    number    # 충전 +N, 사용 -1
  ├─ currency:   'KRW' | 'USD'
  ├─ amount:     number    # 실제 결제 금액 (KRW는 3000, USD는 2.99)
  ├─ amount_krw: number|null  # 구버전 호환 필드
  ├─ purpose:    string
  └─ date:       serverTimestamp

users/{uid}/readings/{autoId}           # 사용자가 저장한 리딩
  ├─ question:   string
  ├─ spreadName: string
  ├─ cards:      array                  # 카드 이름, 이미지 파일명, 포지션 의미
  ├─ reading:    string                 # 해석 전문
  ├─ language:   string                 # 저장 당시 UI 언어
  └─ createdAt:  serverTimestamp
```

> `currency`/`amount`는 나중에 추가된 필드입니다. **`currency`가 없는 과거 기록은 KRW로 간주**해 표시합니다 (`fmtHistoryAmount()`).

### 모바일 상단바 (600px 이하)
- 1행: 로고 + 남은 횟수·충전 + ☰, 2행: 핵심 메뉴 4개(질문하기·오늘의 타로·양자택일·나의 생일수). 이용내역·저장한 리딩·타로카드 도감·언어·로그아웃은 ☰ 메뉴 안(`static/mobile-menu.js`).
- 메인 화면(`#top-bar`)과 서버가 만드는 페이지(`#acct-bar`: 도감·생일수·저장한 리딩·약관)가 같은 스크립트·같은 공통 CSS(`site-shell.css` 맨 아래)를 쓴다. 화면별 차이(요소 id)는 `index.html` 의 모바일 블록과 `acct-bar.css` 에만 있다.
- 메뉴 항목은 열 때마다 만든다: 이용내역·로그아웃은 원래 버튼의 `click()`을 대신 눌러 주고, 도감·저장한 리딩은 상단 메뉴의 보조 링크(`.site-brand`·`.site-mode` 가 아닌 링크)를 복사한다 → **상단 메뉴에 보조 링크를 추가하면 모바일에서는 자동으로 ☰ 메뉴에 들어간다.** 언어 선택기는 모바일에서만 메뉴로 옮기고 넓어지면 제자리로 돌려놓는다.
- CSS 주의: `index.html` 의 모바일 규칙은 앞쪽(media query)에 있어서 뒤쪽의 같은 우선순위 규칙에 덮인다 → 배지 크기처럼 겹치는 규칙은 `#top-bar #free-badge` 처럼 선택자를 더 구체적으로 쓴다.

### 법적 고지 문서 유지 (`static/legal.html`)
- 이용약관·개인정보처리방침·환불정책·이용요금은 모두 이 파일 하나다. 고치면 해당 문서의 **시행일**도 갱신하고, 개인정보처리방침은 시행 전 이용자 공지를 고려한다.
- **해외 업체(Google, Anthropic, Railway, PayPal)가 바뀌거나 늘면** 개인정보처리방침 **제4조의2(개인정보의 국외 이전)** 표를 고친다. 업체명은 이 표에만 있고, 위탁 표(제4조)에는 업무 내용만 적는다.
- 결제수단·가격·무료 횟수를 바꾸면 이용요금 페이지와 환불정책(제2조의3 USD 조항)도 함께 맞춘다.
- 크레딧 유효기간(충전일로부터 1년) 문구는 KG이니시스 사전심사 대응으로 넣은 것이라 약관·충전창에 그대로 둔다. **실제로는 1년이 지나도 크레딧을 소멸시키지 않는 것이 운영 방침**이다(소멸 기능·소멸 안내 이메일은 만들지 않기로 했고, 이메일 안내 문구는 약관에서 삭제함, 2026-11-14).

### 환불 자동 처리 (`refunds.py`, `POST /api/portone/webhook`)
포트원에서 결제를 취소(전액/부분)하면 웹훅이 와서 **해당 사용자의 크레딧을 자동 회수**하고 내역을 남긴다.
- 사용자는 결제 때 입력한 구매자 **이메일**로 찾는다(0명/2명 이상이면 회수하지 않고 `refundIssues` 에 기록).
- 회수 크레딧 = 환불정책과 같은 규칙: 사용분을 뺀 잔여 크레딧(원화는 수수료 300원, USD 는 수수료 없음). 전액 환불이면 구매 크레딧 전부.
- `refundLedger/{paymentId}` 에 처리한 누적 취소 금액·회수 크레딧을 기록해 같은 웹훅이 다시 와도 두 번 회수하지 않는다(여러 번 부분 환불도 누적으로 계산).
- 잔액이 모자라면 가능한 만큼만 회수하고 `needsReview: true` 로 표시한다(잔액이 음수가 되지 않음). `refundIssues`·`needsReview` 항목은 사람이 확인한다.
- 내역은 `users/{uid}/creditHistory` 에 `type: 'refund'`(크레딧 −N, `paymentId` 포함)로 남는다.
- 설정: 포트원 콘솔에 웹훅 URL `https://ultratarot.com/api/portone/webhook` 등록 + 위 환경변수 2개. 이 컬렉션들은 서버(서비스 계정)만 쓰며 `firestore.rules` 에 규칙이 없으므로 클라이언트는 접근 불가.

### 크레딧은 서버가 관리한다 (`credits.py`)
`users/{uid}` 의 `free_used`·`credits` 와 `creditHistory` 는 **서버(서비스 계정)만** 바꾼다. 브라우저는 읽기만 한다.
- **결제 지급**: `POST /api/payment/verify` 가 포트원 결제를 확인한 뒤 `grant_purchase` 로 크레딧을 지급한다.
  결제번호당 1번만(`payments/{paymentId}`), 결제자 이메일이 로그인 계정과 같아야 한다. 요청의 `uid` 는 무시하고 로그인 토큰의 uid 를 쓴다.
- **리딩 차감**: `POST /api/reading` 이 시작할 때 `consume_reading` 으로 무료 2회 → 크레딧 순으로 차감한다(관리자 제외, 모자라면 402).
  글이 한 글자도 나가기 전에 실패하면 `restore_reading` 으로 되돌린다. 응답 헤더 `X-Entitlement`·`X-Free-Used`·`X-Credits` 로 남은 값을 알려 주고 화면은 `window.applyBalance()` 로 갱신한다.
- **환불 회수**: `refunds.py` (위 환불 자동 처리).
- 관리자 이메일은 환경변수 `ADMIN_EMAILS`(기본 `museumst@gmail.com`, 쉼표 구분)이고 이메일이 인증된 계정이어야 한다. 클라이언트의 `ADMIN_EMAILS` 는 표시용(무제한 배지)일 뿐이다.
- ⚠️ 새로 만든 클라이언트 코드는 Firestore 의 크레딧을 쓰지 않는다. 크레딧을 바꾸는 기능은 서버에 추가할 것.

### 보안 규칙 (`firestore.rules`; Firebase 콘솔에도 게시 필요)
```
users/{uid}          읽기: 본인 / 생성: 본인, 0 으로 시작할 때만 / 수정·삭제: 불가
  creditHistory      읽기: 본인 / 쓰기: 불가(서버 전용)
  readings           읽기·쓰기: 본인
그 밖의 컬렉션(payments, refundLedger, refundIssues)은 규칙이 없어 클라이언트 접근 불가
```
전체 규칙은 `firestore.rules` 파일을 보고, **Firebase 콘솔 → Firestore → 규칙**에 그대로 붙여 넣어 게시한다. 게시는 서버·클라이언트 코드를 배포한 **뒤에** 한다(예전 클라이언트가 크레딧을 직접 쓰다가 막히지 않도록).

⚠️ **Firestore 규칙은 하위 컬렉션에 자동 상속되지 않습니다.** `creditHistory` 또는 `readings` 규칙을 빠뜨리면 해당 기능에서 "Missing or insufficient permissions" 오류가 납니다. 새 하위 컬렉션을 추가할 때 Firebase 콘솔의 규칙도 함께 갱신하세요. Firebase 콘솔에서 `firestore.rules` 내용을 게시해야 실제 서비스에 적용됩니다.

저장 리딩은 `users/{uid}/readings`에 보관하며 소유 계정만 읽고 쓸 수 있습니다. 익명 계정은 기기별 Firebase UID를 사용하지만, 저장 리딩 화면의 Google 계정 연결 기능으로 익명 UID를 Google 계정에 연결하면 기존 데이터와 크레딧을 유지하면서 다른 기기에서도 접근할 수 있습니다.

---

## 8. 크레딧 / 무료 정책

- **무료 2회** (`FREE_LIMIT = 2`) — `credits.py`, `static/acct-bar.js`, `static/index.html`(일반 스크립트·모듈 스크립트 두 곳)에 각각 선언되어 있으니 **바꿀 때 모두** 수정. "무료 N회" 문구(meta, `gate_badge` 15개 언어, `app.py` `LOGIN_CTA`, `legal.html`)도 함께 고친다.
- **헤더 배지는 하나** (`#credit-badge` / 서버 페이지는 `#acct-credit`): 무료만 남으면 "무료 N회", 유료가 있으면 무료 남은 횟수를 더한 "N회", 합계 0이면 "충전하기". 잔액을 읽기 전에는 글자를 숨긴다(`pending`). 규칙은 `renderBalanceBadge()`(index.html)와 `setBalance()`(acct-bar.js)에 같은 모양으로 있다.
- 무료 소진 후 크레딧 차감 (**1크레딧 = 리딩 1회**, 가격은 상품별 상이: 회당 약 333원 / 294원 / 278원)
- 크레딧 유효기간 **1년**은 법적 고지에 명시돼 있으나 **실제로는 소멸시키지 않는다**(운영 방침, 소멸 로직 없음)
- 관리자는 차감 없음

### 현재 판매 상품
| 상품 | 크레딧 | USD(PayPal) |
|---|---|---|
| 3,000원 | 9회 | $2.99 (299센트) |
| 5,000원 | 17회 | $4.99 (499센트) |
| 10,000원 | 36회 | $9.99 (999센트) |

> 📌 2026-12-31 가격 재조정(9/17/36회, 금액은 그대로). 이전 개편(2026-11-09, 15/28/60회)은 아래 12번 참조.

---

## 9. 결제 (PortOne V2)

**상점 ID**: `store-62ed5f10-8b20-4a78-90f1-8b1bd9d6b313`
채널키는 `static/index.html` 상단 "포트원 v2 설정" 블록에 모여 있습니다. (클라이언트에 노출되는 값이라 비밀이 아님)

| 수단 | PG | 상태 | 비고 |
|---|---|---|---|
| 신용카드 | KG이니시스 (`inicis_v2`) | ✅ **실연동 운영 중** | MID `MOI4572511` |
| 카카오페이 | kakaopay | ✅ **실연동 키 적용 (2026-11-09)** | CID `CA86433044`, 아래 참고 |
| PayPal | `paypal_v2` (SPB) | ✅ **실연동 완료** | 해외 전용 |

### 카카오페이 실연동
`PORTONE_KAKAO_KEY`는 **실연동 채널키**(2026-11-09 교체, CID `CA86433044`)입니다. 이전 테스트 채널키(`channel-key-97b2196f-…`)는 사용하지 않습니다. 배포 후 3,000원 실결제 → 크레딧 15회 지급 확인 → 포트원 콘솔에서 취소하는 순서로 점검합니다.

### 결제 흐름 A — 카드 / 카카오페이
`startPayment(krw)` → `PortOne.requestPayment()` → 성공 시 `/api/payment/verify` → `window.addCredits()`

- 카드 결제는 **휴대폰 번호 필수**(이니시스). 번호 없이 누르면 입력창이 흔들리며 안내
- 충전 버튼은 **항상 활성화 상태로 표시**합니다 (카카오페이 심사에서 "결제버튼 활성화" 요건 때문). 검증은 클릭 시 수행

### 결제 흐름 B — PayPal (완전히 다름)
PayPal은 `requestPayment`가 **아니라** 버튼을 미리 렌더링하는 방식입니다.

- `PortOne.loadPaymentUI({ uiType: 'PAYPAL_SPB', ... })` → `<div class="portone-ui-container">`에 PayPal 버튼 렌더
- 금액 변경 시 재렌더링하지 않고 **`PortOne.updateLoadPaymentUIRequest()`** 로 갱신
- 콜백 `onPaymentSuccess` / `onPaymentFail`
- **통화는 `'CURRENCY_USD'`**, **금액은 최소단위(센트)** — `$0.99 → 99`
- 성공 시 `handlePaypalSuccess()` → 서버 검증 → 크레딧 지급

### ⚠️ PayPal 정책 제약 (중요)
1. **판매자·구매자가 모두 한국이면 결제 불가** (PayPal 정책). 그래서 **한국어가 아닐 때만 PayPal 탭을 노출**합니다 (`updateChargeLangUI()`).
2. 따라서 **한국 카드·한국 PayPal 계정으로는 테스트 자체가 불가능**합니다.
   - 테스트하려면: 포트원 **테스트 채널키**(`channel-key-46fd9e40-55b1-4e8d-bfb1-7aa990108d22`) + **국가가 US인 PayPal 샌드박스 구매자 계정**
3. 수수료 **4.4% + 고정 $0.30** (+환전 4%) → **$0.99는 수수료 비중이 약 35%**. 소액 상품에 불리
4. PayPal이 디지털 상품에 **STC API(판매자 보호)** 연동을 권장 — **미구현**

---

## 10. 다국어 (15개 언어)

`ko, en, ja, es, fr, de, pt, th, ru, zh, it, id, vi, tr, pl`

- **`TRANSLATIONS`**: UI 레이블 (`t('key')`)
- **`CONTENT_TEXT`**: 충전 모달·안내 콘텐츠 (`getCT()`)
- 리딩 결과는 백엔드에서 `LANG_NAMES`로 언어를 지정해 **Claude가 해당 언어로 생성**

> ⚠️ 스프레드의 `positions` 의미는 **한국어일 때만** 원문을 사용하고, 다른 언어는 "Card 1" 같은 일반 레이블을 씁니다. 그래서 다국어 해석 품질은 **리딩 프롬프트**에 의존합니다.

### 카드 도감 다국어 (서버 렌더링)

도감(`/cards`)은 메인 앱(클라이언트 렌더링)과 별개로 **서버가 HTML을 직접 만듭니다**(검색엔진이 본문을 읽어야 하므로).

- **URL 규칙**: 한국어는 기존 그대로 `/cards`, `/card/{slug}`. 나머지 14개 언어는 `/{lang}/cards`, `/{lang}/card/{slug}`.
  언어는 **쿠키/브라우저 설정이 아니라 URL로 결정**합니다(검색엔진 색인과 hreflang 때문). 자동 리다이렉트는 하지 않습니다.
- **hreflang**: 각 페이지 `<head>`에 번역이 존재하는 모든 언어판을 `rel="alternate"`로 나열, `x-default`는 영어.
- **번역이 없는 카드**는 한국어/영어 폴백으로 보여주되 `noindex`가 붙습니다(미완성 페이지가 색인되지 않도록). 사이트맵에도 제외.
- **언어 연동**: 메인 앱은 `localStorage['tarot-lang']`를 쓰고, 도감의 언어 선택기도 같은 키에 저장합니다.
  도감 → 메인 앱 이동은 `/?lang=xx`로 넘기며 `detectLang()`이 이 값을 우선 적용합니다.
  메인 앱 메뉴/푸터의 도감 링크는 `cardsHref()`가 현재 언어에 맞게 만듭니다.
- **공개 기준**: 한 언어의 78장 번역이 **모두** 끝난 경우에만 그 언어를 공개합니다(`lang_ready`). 미완성 언어는 영어판으로
  302 이동하고 사이트맵·hreflang·언어선택기에서 제외됩니다. **2026-10 현재 공개: 전 언어(ko, en, ja, es, fr, de, pt, zh, ru, th, it, vi, id, tr, pl) 번역 완료·공개** (미완성 언어가 생기면 영어판으로 302).
- **번역 방법 두 가지**
  1. API: `python3 translate_cards.py --cards-only --workers 10` — ANTHROPIC_API_KEY 크레딧을 소모합니다(실시간 AI 리딩과 같은 크레딧).
  2. **구독 플랜(대화 세션)**: `python3 merge_translations.py LANG --show 6` 으로 영어 원문을 보고, 번역문을 `--merge` 에 stdin 으로 넣습니다
     (`=== slug ===` 다음에 `###name###`, `###meaning###`, `###sym_person###`, `###sym_symbol###`, `###sym_bg###`, `###upright###`, `###reversed###`,
     `###love###`, `###career###`, `###money###`, `###advice###`). 영어 원문에 없는 sym_* 항목은 넣지 않습니다. API 호출이 없습니다.
     `--status` 로 언어별 진행 현황을 봅니다. 거부된 입력은 `output/i18n/_inbox/` 에 남습니다(git 제외).
- **소수 아르카나 이름**은 번역이 아니라 `tarot_i18n.MINOR_NAMES` 규칙(숫자+수트)으로 렌더링 시점에 생성됩니다(14개 언어 모두). 번역 파일의 name 은 메이저 아르카나에만 쓰입니다.
- **데이터 생성**: `python3 translate_cards.py` (UI 문구만: `--ui-only --force`, 일부 언어: `--langs en ja`, 파일럿: `--limit 2`).
  이미 번역된 항목은 건너뛰므로 중단 후 재실행해도 안전합니다.
- **원문 수정 시**: `output/cards.json`의 `meaning/symbols/seo`를 고치면 `--force`로 다시 번역해야 하고,
  `tarot_i18n.UI_KO` 문구를 고치면 `--ui-only --force`로 다시 번역해야 합니다. 둘 다 **서버 재시작**이 필요합니다(캐시).
- **용어 통일**: 수트 용어(컵/완드/소드/펜타클)는 `tarot_i18n.SUIT_TERMS`에 언어별로 고정해 번역 프롬프트와 UI에 모두 강제합니다.
  어색한 UI 문구는 `UI_OVERRIDES`로 고정하며, 번역 파일보다 우선 적용됩니다(`app.get_ui`).
- **번역 품질 검증**: 번역 결과에 해당 언어에 없어야 할 문자(한글·한자 등)가 섞이면 자동 재시도합니다(`check_scripts`).
  Haiku로 시험했을 때 태국어 본문에 중국어 글자가 섞인 실제 사례가 있어 추가했고, 기본 모델은 `claude-sonnet-5`입니다(`TRANSLATE_MODEL`로 변경).

---

## 11. 타로 도메인 로직

### 스프레드 선택 (`/api/select-spread`)
질문을 Claude에게 보내 `spreads_active.json` 의 6종(3카드·기초 3카드·교차 3카드·관계 3카드·호스슈 7카드·켈트 십자가)과 선택 비교 스프레드 중 적합한 것을 고르게 합니다. 목록 변경은 `scripts/build_active_spreads.py` 를 고치고 다시 실행합니다. 종류와 답변 구성 전체는 `SPREADS.md` 참고.

### 양자택일(선택) 질문 특별 처리
"A vs B", "이직할까 말까", "제주도·부산·강릉 중 어디" 같은 **선택 질문**을 감지해 **비교 스프레드**를 동적으로 생성합니다.

- `is_binary_question()` — 키워드 기반 1차 감지 (한/영/일/중)
- `count_options()` — 번호목록(`1. 2. 3.`)·기호(`①②③`)·구분자(`vs`) 로 선택지 개수 추정
- **AI 의미 판단** — 스프레드 선택 Claude 호출이 `options_count`를 함께 반환 (자유서술 "A, B, C 중" 대응)
- `build_comparison_spread(n)` — **선택지 n개 + 종합 조언 1장 = n+1장** 스프레드 동적 생성 (최대 5지선다)
- 리딩 프롬프트에 "마지막 카드 제외 각 카드 = 사용자가 나열한 선택지(순서대로)" 지시 추가 (질문하기에서 선택 질문이 감지된 경우의 3장 비교)

#### 양자택일 메뉴 = 5장 스프레드 (`CHOICE_SPREAD_NAME`)
- 양자택일 메뉴(`mode=choice`)는 `/api/select-spread` 가 `build_choice_spread()` 로 **항상 5장**을 돌려준다. 선택지는 A·B 두 칸 고정.
- 카드 자리: 1 현재 상황(공통) · 2 A의 가까운 미래(1개월 이내) · 3 A의 결과 · 4 B의 가까운 미래 · 5 B의 결과. 시나리오 A는 1-2-3번, B는 1-4-5번.
- 배치는 스프레드의 `layout: "choice"` 로 구분하며 `static/index.html` 의 `CHOICE_LAYOUT`(V자, 왼쪽 A·오른쪽 B)을 쓴다. 좁은 화면(5칸이 안 들어가면)에서는 카드를 줄여 폭에 맞춘다.
- `/api/reading` 은 `spread_name == CHOICE_SPREAD_NAME` 일 때 전용 지침을 쓴다(카드 1번부터 시작, 마지막에 `<최종 판단>`, 단정 표현 금지, 우열이 없으면 억지로 고르지 않음). 이름을 바꾸면 클라이언트·서버를 함께 바꿀 것.
- 이전의 "깊이 있게 보기" 6장 옵션은 제거된 이력이 있다(bdd1038). 지금은 선택 옵션 없이 5장 하나뿐이다.

---

## 12. 현재 진행 상황 & 다음 할 일

### 진행 중
| 항목 | 상태 |
|---|---|
| KG이니시스 | ✅ 완료 — 실결제 정상 |
| PayPal | ✅ 완료 — 샌드박스 검증 완료, 실연동키 적용 |
| **카카오페이** | ⏳ **심사 중** (9/1 보완서류 회신, 영업일 2~3주) |
| 한국결제네트웍스(퍼스트페이) | 🗑️ 불필요 — 방치 시 자동 취소 |

### 즉시 해야 할 일
1. **카카오페이 실연동 채널키 교체** (승인 완료, CID `CA86433044`) — 콘솔에서 실 연동 채널 추가 후 `PORTONE_KAKAO_KEY` 교체
2. **결제·환불 테스트** — 포트원이 서비스 오픈 전 필수로 요구. 환불은 앱에 기능이 없으므로 **포트원 콘솔 결제내역에서 취소**

### 가격 개편 (2026-11-09 적용)
회당 **200원**으로 인상하고 1,000원 티어 폐지:

| 상품 | 크레딧 | 회당 |
|---|---|---|
| 3,000원 | 15회 | 200원 |
| 5,000원 | 28회 | 178.6원 |
| 10,000원 | 60회 | 166.7원 |

- USD: $2.99→15회, $4.99→28회, $9.99→60회 (원화와 같은 비율)
- 수정한 곳: `CREDIT_TABLE_JS`, `KRW_TO_USD_CENTS`, `USD_LABEL`, 충전 모달 금액 옵션(`data-krw`, `opt-amt-*`), 15개 언어 문구, `app.py`의 `CREDIT_TABLE_KRW`/`CREDIT_TABLE_USD`, `legal.html` 이용요금 페이지

### 검토 과제
- 크레딧 1년 소멸은 **의도적으로 구현하지 않음**(문구만 유지)
- PayPal **STC API** 미연동
- 결제 **웹훅** 미연동 (PayPal은 pending 상태가 있어 포트원이 웹훅을 권장)
- 크레딧 지급을 **서버 주도**로 옮길지 검토

---

## 13. 과거에 실제로 겪은 함정 모음 (재발 방지)

| 증상 | 원인 | 해결 |
|---|---|---|
| **버튼이 전부 먹통** | TDZ — 아래에 선언된 `const`를 위에서 참조해 스크립트 전체 중단 | 부트스트랩 호출을 스크립트 **맨 끝**으로 |
| 결제창 `V016 signkey 오류` | 포트원 콘솔의 signkey가 KG 원본과 **한 글자(대문자 I ↔ 소문자 l)** 달랐음 | KG 값을 **복사-붙여넣기**로 교체 (타이핑 금지) |
| 이용내역 `Missing or insufficient permissions` | Firestore 규칙이 **하위 컬렉션에 상속되지 않음** | `creditHistory` 규칙 별도 추가 |
| 비회원 결제 시 `customer.email` 오류 | 익명 사용자는 email이 `null`인데 **이니시스는 이메일 필수** | placeholder 이메일 생성 |
| PayPal "한국 계정 간 결제 불가" | PayPal 정책 (판매자·구매자 모두 한국) | 비한국어에만 노출 + 샌드박스로 테스트 |
| 배포해도 반영 안 됨 | **Railway-GitHub 연결 끊김** | Railway 연결 상태 확인 |
| 심사자가 로그인 불가 | Google의 낯선 기기 본인인증 (우리가 못 끔) | 익명 로그인(비회원 결제) 도입 |
| 번역이 중간에 멈추고 이후 호출이 전부 `400 invalid_request_error` | **Anthropic API 크레딧 잔액 소진**(메시지: credit balance is too low). 운영 사이트의 AI 호출도 같은 계정이면 같이 막힘(HTTP 500) | Console → Plans & Billing 에서 충전. 로그 메시지가 80자에서 잘려 원인이 안 보이니 작은 호출 1건으로 실제 메시지 확인 |
| 번역 스크립트를 `pkill -f translate_cards.py`로 끄면 감시 셸도 같이 죽음 | 감시 명령어 안에 같은 문자열이 들어 있어 `-f` 매칭에 걸림 | 백그라운드 작업은 **PID 파일**로 추적 |
| 번역문에 다른 나라 글자가 섞임(태국어 본문에 `剑`) | 모델이 저자원 언어에서 코드 스위칭 | `check_scripts` 자동 재시도 + 더 강한 모델 |
| 카드 데이터를 고쳤는데 도감 페이지에 반영 안 됨 | `load_deck()`이 `cards.json`을 **최초 1회만 읽고 캐시** | **서버 재시작(재배포)** 필요. 로컬은 프로세스 재시작 |

---

## 14. 비밀정보 위치 (값은 여기 적지 말 것)

| 항목 | 위치 |
|---|---|
| `ANTHROPIC_API_KEY` | Railway 환경변수 / 로컬 셸 |
| `PORTONE_API_SECRET` | Railway 환경변수 |
| PayPal API 자격증명 | PayPal 비즈니스 계정 (V2/SPB에서는 사용 안 함) |
| KG이니시스 signkey 등 | KG 상점관리자 ↔ 포트원 콘솔 채널 설정 |
| 심사용 테스트 계정 | **별도 전달** (저장소에 기록 금지) |
| Firestore 보안 규칙 | Firebase 콘솔 (저장소에 파일 없음) |

### 외부 콘솔
- Firebase: 프로젝트 `tarot-7bad9`
- 포트원: admin.portone.io
- KG이니시스 상점관리자: iniweb.inicis.com (MID `MOI4572511`)
- 카카오페이 파트너어드민: pg.kakao.com (심사 통과 후 로그인 가능)
- Railway: 배포

---

## 15. 인수인계 받은 사람에게 권하는 첫 작업 순서

1. 로컬에서 `uvicorn app:app --reload --port 8000` 실행해 동작 확인
2. `static/index.html`의 **스크립트 2개 블록 경계**와 `window.*` 결합 구조 파악
3. `app.py`의 `/api/payment/verify` 로직 이해 (돈이 걸린 부분)
4. **13번 함정 목록**을 반드시 읽을 것 — 같은 실수가 두 번 난 적이 있음
5. 카카오페이 심사 결과 확인 → 실연동 채널키 교체 → 결제·환불 테스트
6. 그 다음 가격 개편 적용
