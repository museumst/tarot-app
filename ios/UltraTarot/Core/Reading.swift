import Foundation

enum ReadingMode: String, CaseIterable, Identifiable {
    case ask = "reading", choice, six
    var id: String { rawValue }
    var title: String {
        switch self {
        case .ask: L("질문하기", "Ask a question")
        case .choice: L("양자택일", "Either or")
        case .six: L("6개월 운세", "6-month tarot")
        }
    }
}

struct Spread: Decodable, Hashable {
    struct Position: Decodable, Hashable {
        var label: String?
        var meaning: String?
        var meanings: [String]?
    }
    var name: String
    var cardCount: Int
    var positions: [Position]
    var layout: String?
    var reason: String?
    var nameTranslated: String?

    enum CodingKeys: String, CodingKey {
        case name, positions, layout, reason
        case cardCount = "card_count", nameTranslated = "name_translated"
    }

    var title: String { nameTranslated.flatMap { $0.isEmpty ? nil : $0 } ?? name }
    func positionMeaning(_ index: Int) -> String {
        guard positions.indices.contains(index) else { return L("\(index + 1)번 카드", "Card \(index + 1)") }
        let position = positions[index]
        return position.meanings?.first ?? position.meaning ?? L("\(index + 1)번 카드", "Card \(index + 1)")
    }
    func positionLabel(_ index: Int) -> String {
        (positions.indices.contains(index) ? positions[index].label : nil) ?? positionMeaning(index)
    }

    /// 이름은 서버의 SIX_MONTH_SPREAD_NAME 과 같아야 한다. 서버가 이 이름으로 6개월 전용 지침을 고른다.
    static let sixMonth = Spread(
        name: "6개월 운세 스프레드", cardCount: 6,
        positions: ["첫", "두", "세", "네", "다섯", "여섯"].enumerated().map { index, word in
            Position(label: "\(word) 번째 달", meanings: ["지금부터 \(word) 번째 달(약 \(index + 1)개월 차)의 흐름과 분위기"])
        },
        reason: L("지금부터 한 달에 한 장씩, 앞으로 여섯 달의 흐름을 차례로 살펴봅니다.",
                  "One card for each month from now, to follow how the next six months unfold."),
        nameTranslated: L("6개월 운세 스프레드", "6-Month Outlook Spread")
    )
    static let daily = Spread(name: "오늘의 타로", cardCount: 1, positions: [Position(meanings: ["오늘의 메시지"])],
                              nameTranslated: L("오늘의 타로", "Today's Tarot"))
}

struct DrawnCard: Identifiable, Hashable {
    let deckIndex: Int
    let card: TarotCard
    let positionLabel: String
    let positionMeaning: String
    var id: Int { deckIndex }
}

/// AI 해설 글을 화면 조각으로 나눈다. 서버는 소제목을 <...> 로 보낸다.
struct ReadingSection: Identifiable, Equatable {
    let id: Int
    var heading: String?
    var cardIndex: Int?
    var body: String

    static func parse(_ text: String, cardCount: Int) -> [ReadingSection] {
        var sections: [ReadingSection] = []
        var used = Set<Int>()
        var heading: String?
        var cardIndex: Int?
        var lines: [Substring] = []

        func flush() {
            let body = lines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
            if heading != nil || !body.isEmpty {
                sections.append(ReadingSection(id: sections.count, heading: heading, cardIndex: cardIndex, body: body))
            }
            heading = nil; cardIndex = nil; lines = []
        }

        for line in text.split(separator: "\n", omittingEmptySubsequences: false) {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            guard trimmed.count > 2, trimmed.first == "<", trimmed.last == ">",
                  !trimmed.dropFirst().dropLast().contains(where: { $0 == "<" || $0 == ">" }) else {
                lines.append(line)
                continue
            }
            flush()
            let title = trimmed.dropFirst().dropLast().trimmingCharacters(in: .whitespaces)
            heading = title
            // 숫자가 든 제목은 카드 구간이다. 번호가 어긋나면 아직 쓰지 않은 카드를 순서대로 배정한다.
            if let match = title.firstMatch(of: /\d+/) {
                var index = (Int(match.output) ?? 0) - 1
                if !(0..<cardCount).contains(index) || used.contains(index) {
                    index = (0..<cardCount).first { !used.contains($0) } ?? cardCount
                }
                if index < cardCount { cardIndex = index; used.insert(index) }
            }
        }
        flush()
        return sections
    }

    /// 한국어 해설의 카드 소제목과 "오개의 컵" 같은 표현을 바로잡는다(웹의 normalizeKoreanReading).
    static func normalizeKorean(_ text: String, cards: [DrawnCard]) -> String {
        let headings = /<\s*(?:(\d+)\s*번?\s*카드|카드\s*(\d+)\s*번?)\s*[:：\-][^>]*>/
        let fixed = text.split(separator: "\n", omittingEmptySubsequences: false).map { line -> String in
            guard let match = line.wholeMatch(of: headings),
                  let number = Int(match.output.1 ?? match.output.2 ?? ""),
                  cards.indices.contains(number - 1) else { return String(line) }
            let item = cards[number - 1]
            return "<\(number)번 카드: \(item.card.nameKo) - \(item.positionLabel)>"
        }.joined(separator: "\n")
        let counts: [Substring: String] = ["일": "한", "이": "두", "삼": "세", "사": "네", "오": "다섯", "육": "여섯",
                                           "칠": "일곱", "팔": "여덟", "구": "아홉", "십": "열"]
        return fixed.replacing(/(^|[^가-힣])(십|[일이삼사오육칠팔구])\s*개(?:의)?\s*(컵|잔|검|소드|지팡이|완드|동전|펜타클)/) { match in
            "\(match.output.1)\(counts[match.output.2] ?? String(match.output.2)) 개의 \(match.output.3)"
        }
    }
}
