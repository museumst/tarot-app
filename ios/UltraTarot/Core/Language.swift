import Foundation

/// 앱 화면은 한국어와 영어를 지원한다. 그 밖의 언어로 쓰는 기기에서는 영어로 보인다.
enum AppLanguage {
    static let code: String = {
        let preferred = Locale.preferredLanguages.first ?? "en"
        return preferred.hasPrefix("ko") ? "ko" : "en"
    }()
    static var isKorean: Bool { code == "ko" }
}

func L(_ ko: String, _ en: String) -> String { AppLanguage.isKorean ? ko : en }
