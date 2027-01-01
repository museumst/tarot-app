import Foundation
import Observation

/// 오늘의 타로는 하루에 한 장이다. 뽑은 카드는 자정까지 그대로 남는다.
@MainActor @Observable
final class DailyDraw {
    private(set) var card: TarotCard?
    private let defaults: UserDefaults

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        refresh()
    }

    static func key(_ date: Date, calendar: Calendar = .current) -> String {
        let day = calendar.dateComponents([.year, .month, .day], from: date)
        return "\(day.year ?? 0)-\(day.month ?? 0)-\(day.day ?? 0)"
    }

    func refresh(now: Date = .now) {
        card = defaults.string(forKey: "dailyDate") == Self.key(now)
            ? defaults.string(forKey: "dailyCard").flatMap(CardLibrary.shared.card(slug:)) : nil
    }

    func draw(_ card: TarotCard, now: Date = .now) {
        defaults.set(Self.key(now), forKey: "dailyDate")
        defaults.set(card.slug, forKey: "dailyCard")
        self.card = card
    }
}
