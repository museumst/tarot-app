import Foundation

/// 공개되어도 되는 값만 둔다. 저장소가 공개되어 있으므로 비밀 키는 절대 적지 않는다.
enum AppConfig {
    static let siteURL = URL(string: "https://ultratarot.com")!
    static let firebaseProject = "tarot-7bad9"
    static let firebaseKey = "AIzaSyDJ8KP4yPw_VcblGMtO-tTTkukhdwP6Ifg"

    /// Google Cloud 콘솔에서 만든 iOS OAuth 클라이언트 ID ("….apps.googleusercontent.com").
    /// 비어 있으면 Google 로그인 버튼이 보이지 않는다.
    static let googleClientID = ""

    /// 인앱결제 상품. 서버 apple_iap.py 의 PRODUCTS 와 같아야 한다.
    static let products = ["com.ultratarot.app.credits.9", "com.ultratarot.app.credits.17", "com.ultratarot.app.credits.36"]
    static let freeLimit = 2

    #if DEBUG
    // 개발용: 시뮬레이터에서 가짜 서버(ios/devserver.py)로 전체 흐름을 확인할 때만 쓴다. 출시용 빌드에는 들어가지 않는다.
    static let devServer = ProcessInfo.processInfo.environment["UT_DEV_SERVER"].flatMap(URL.init(string:))
    static let apiURL = devServer ?? siteURL
    static let firestoreURL = (devServer ?? URL(string: "https://firestore.googleapis.com")!).appending(path: "v1")
    #else
    static let devServer: URL? = nil
    static let apiURL = siteURL
    static let firestoreURL = URL(string: "https://firestore.googleapis.com/v1")!
    #endif
}
