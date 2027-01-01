# 울트라타로 아이폰 앱

SwiftUI, iOS 18 이상, 아이폰 전용, 외부 라이브러리 없음. `UltraTarot.xcodeproj` 를 열고 실행한다.
카드 그림과 도감·오늘의 타로·생일수 글은 웹과 같은 파일(`tarot_images/`, `output/`)을 참조하므로 복사하지 않는다.
스프레드 선택과 해설은 웹 서버(ultratarot.com)의 API 를 쓰고, 계정과 크레딧도 웹과 같다.

- `UltraTarot/Core` 데이터·통신·로그인·결제, `UltraTarot/Views` 화면
- 서버 쪽 코드: `apple_iap.py`(인앱결제), `accounts.py`(계정 삭제)

## 가짜 서버로 확인하기 (AI·크레딧을 쓰지 않음)

    python3 ios/devserver.py
    SIMCTL_CHILD_UT_DEV_SERVER=http://localhost:8787 xcrun simctl launch booted com.ultratarot.app

DEBUG 빌드에서만 동작한다. 질문에 "7장", "10장"을 쓰면 그 장수의 배열이 나온다.
가짜 상점(`UltraTarotTests/Products.storekit`)은 Xcode 에서 실행(⌘R)할 때만 적용된다.

## 출시 전 설정

1. Apple Developer: 앱 ID `com.ultratarot.app` 에 Sign in with Apple 켜기
2. Firebase Authentication: Apple 로그인 켜기, iOS 앱(`com.ultratarot.app`) 등록
3. Google Cloud: iOS OAuth 클라이언트 ID 를 만들어 `Core/AppConfig.swift` 의 `googleClientID` 에 입력 (비어 있으면 Google 버튼이 숨는다)
4. App Store Connect: 유료 앱 계약, 소모성 상품 3개 `com.ultratarot.app.credits.9` / `.17` / `.36`
5. App Store Connect: 서버 알림 V2 URL(운영·Sandbox) `https://ultratarot.com/api/apple/notifications`
6. Railway 환경변수: `APPLE_APP_ID` = App Store Connect 의 앱 ID 숫자 (없으면 실제 구매가 거부된다)
