import Foundation

struct TarotCard: Decodable, Identifiable, Hashable {
    let nameKo: String
    let nameEn: String
    let symbols: [String: String]
    let meaning: String
    let imageFile: String?
    let seo: Guide?

    struct Guide: Decodable, Hashable {
        let upright, reversed, love, career, money, advice: String
    }

    enum CodingKeys: String, CodingKey {
        case nameKo = "name_ko", nameEn = "name_en", symbols, meaning, imageFile = "image_file", seo
    }

    var id: String { slug }
    var slug: String { Self.slug(nameEn) }
    var name: String { AppLanguage.isKorean ? nameKo : (CardLibrary.shared.english[slug]?["name"] ?? nameEn.capitalized) }
    var imageName: String { ((imageFile ?? "") as NSString).deletingPathExtension }

    /// 웹의 cardSlug 와 같은 규칙. 저장된 해설을 찾는 열쇠다.
    static func slug(_ name: String) -> String {
        name.lowercased().split { !($0.isASCII && ($0.isLetter || $0.isNumber)) }.joined(separator: "-")
    }

    var suit: Suit {
        Suit.allCases.first { $0 != .major && nameEn.uppercased().contains($0.rawValue) } ?? .major
    }

    enum Suit: String, CaseIterable, Identifiable {
        case major = "MAJOR", cups = "CUPS", wands = "WANDS", swords = "SWORDS", pentacles = "PENTACLES"
        var id: String { rawValue }
        var title: String {
            switch self {
            case .major: L("메이저 아르카나", "Major Arcana")
            case .cups: L("컵", "Cups")
            case .wands: L("지팡이", "Wands")
            case .swords: L("검", "Swords")
            case .pentacles: L("동전", "Pentacles")
            }
        }
    }

    struct Section: Identifiable {
        let title, body: String
        var id: String { title }
    }

    var guideMeaning: String { AppLanguage.isKorean ? meaning : (CardLibrary.shared.english[slug]?["meaning"] ?? meaning) }

    var guideSections: [Section] {
        let ko = AppLanguage.isKorean
        let en = CardLibrary.shared.english[slug] ?? [:]
        let rows: [(String, String?)] = [
            (L("정방향", "Upright"), ko ? seo?.upright : en["upright"]),
            (L("역방향", "Reversed"), ko ? seo?.reversed : en["reversed"]),
            (L("연애", "Love"), ko ? seo?.love : en["love"]),
            (L("일과 진로", "Career"), ko ? seo?.career : en["career"]),
            (L("돈", "Money"), ko ? seo?.money : en["money"]),
            (L("조언", "Advice"), ko ? seo?.advice : en["advice"]),
        ]
        return rows.compactMap { title, body in body.map { Section(title: title, body: $0) } }
    }

    var symbolSections: [Section] {
        if AppLanguage.isKorean {
            return ["핵심인물", "주요상징", "배경"].compactMap { key in symbols[key].map { Section(title: key, body: $0) } }
        }
        let en = CardLibrary.shared.english[slug] ?? [:]
        return [("Figure", "sym_person"), ("Symbols", "sym_symbol"), ("Background", "sym_bg")]
            .compactMap { title, key in en[key].flatMap { $0.isEmpty ? nil : Section(title: title, body: $0) } }
    }
}

/// 앱에 담긴 카드 데이터. 인터넷 없이도 오늘의 타로, 생일수, 도감을 볼 수 있다.
final class CardLibrary {
    static let shared = CardLibrary()

    let cards: [TarotCard]
    let english: [String: [String: String]]
    let daily: DailyDeck
    let birth: [Int: BirthCard]
    let birthDisclaimer: String
    private let bySlug: [String: TarotCard]

    private init() {
        cards = Self.load([TarotCard].self, "cards").filter { $0.imageFile != nil }
        english = Self.load([String: [String: String]].self, "cards_en")
        daily = Self.load(DailyDeck.self, "daily_cards_\(AppLanguage.code)")
        bySlug = Dictionary(uniqueKeysWithValues: cards.map { ($0.slug, $0) })
        // 번호는 한국어 자료에만 있으므로 영어 해설은 slug 로 이어 붙인다.
        let ko = Self.load(BirthFile<[BirthCard]>.self, "birth_cards_ko")
        if AppLanguage.isKorean {
            birth = Dictionary(uniqueKeysWithValues: ko.cards.map { ($0.id ?? 0, $0) })
            birthDisclaimer = ko.meta.disclaimer
        } else {
            let en = Self.load(BirthFile<[String: BirthCard]>.self, "birth_cards_en")
            birth = Dictionary(uniqueKeysWithValues: ko.cards.compactMap { card in
                en.cards[card.slug ?? ""].map { (card.id ?? 0, $0) }
            })
            birthDisclaimer = en.meta.disclaimer
        }
        birthSlugs = Dictionary(uniqueKeysWithValues: ko.cards.map { ($0.id ?? 0, $0.slug ?? "") })
    }

    private let birthSlugs: [Int: String]

    func card(slug: String) -> TarotCard? { bySlug[slug] }
    func card(named nameEn: String) -> TarotCard? { bySlug[TarotCard.slug(nameEn)] }
    func major(_ number: Int) -> TarotCard? { birthSlugs[number].flatMap { bySlug[$0] } }

    private static func load<T: Decodable>(_ type: T.Type, _ name: String) -> T {
        guard let url = Bundle.main.url(forResource: name, withExtension: "json") else {
            fatalError("missing bundled file: \(name).json")
        }
        do { return try JSONDecoder().decode(type, from: Data(contentsOf: url)) }
        catch { fatalError("bad bundled file \(name).json: \(error)") }
    }
}

struct DailyDeck: Decodable {
    struct Meta: Decodable { let title: String; let labels: [String: String] }
    struct Entry: Decodable { let headline, message, action, watch: String }
    let meta: Meta
    let cards: [String: Entry]
    enum CodingKeys: String, CodingKey { case meta = "_meta", cards }
}

struct BirthFile<Cards: Decodable>: Decodable {
    struct Meta: Decodable { let disclaimer: String }
    let meta: Meta
    let cards: Cards
    enum CodingKeys: String, CodingKey { case meta = "_meta", cards }
}

struct BirthCard: Decodable {
    struct Career: Decodable { let style: String?; let fields: [String]?; let caution: String? }
    let id: Int?
    let slug: String?
    let tagline: String
    let keywords: [String]
    let personality: String
    let strengths: [String]
    let shadow: [String]
    let lifeLesson: String
    let relationships: String
    let career: Career?
    let soulNote: String?
    enum CodingKeys: String, CodingKey {
        case id, slug, tagline, keywords, personality, strengths, shadow, relationships, career
        case lifeLesson = "life_lesson", soulNote = "soul_note"
    }
}
