import SwiftUI

/// 웹(static/index.html)의 색을 그대로 쓴다.
enum Theme {
    static let background = Color(red: 0x11 / 255, green: 0x12 / 255, blue: 0x18 / 255)
    static let surface = Color(red: 0x1E / 255, green: 0x20 / 255, blue: 0x35 / 255)
    static let line = Color(red: 0x3A / 255, green: 0x3E / 255, blue: 0x5C / 255)
    static let gold = Color(red: 0xD9 / 255, green: 0xBF / 255, blue: 0x8E / 255)
    static let text = Color(red: 0xE8 / 255, green: 0xE3 / 255, blue: 0xD8 / 255)
    // 웹의 #7c8090 은 작은 글자에서 대비가 모자라 조금 밝게 쓴다.
    static let dim = Color(red: 0xA3 / 255, green: 0xA7 / 255, blue: 0xB8 / 255)
}

struct PrimaryButton: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(isEnabled ? Theme.background : Theme.dim)
            .frame(maxWidth: .infinity, minHeight: 52)
            .background(isEnabled ? Theme.gold : Theme.surface, in: .rect(cornerRadius: 14))
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

struct SecondaryButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(Theme.gold)
            .frame(maxWidth: .infinity, minHeight: 52)
            .overlay { RoundedRectangle(cornerRadius: 14).strokeBorder(Theme.line) }
            .contentShape(.rect)
            .opacity(configuration.isPressed ? 0.7 : 1)
    }
}

extension View {
    func screen() -> some View {
        foregroundStyle(Theme.text)
            .background(Theme.background.ignoresSafeArea())
            .toolbarBackground(Theme.background, for: .navigationBar)
    }
}

/// 소제목과 본문 한 묶음.
struct TextBlock: View {
    let title: String
    let text: String
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.headline).foregroundStyle(Theme.gold).accessibilityAddTraits(.isHeader)
            Text(text).lineSpacing(6)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
