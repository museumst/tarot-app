import Foundation
import Observation
import UIKit

/// 질문 한 번의 진행 상태: 카드 고르기 → 해설.
@MainActor @Observable
final class ReadingFlow: Identifiable, Hashable {
    enum Phase: Equatable { case drawing, waiting, streaming, done, failed(APIError) }

    let mode: ReadingMode
    let question: String
    let choices: [String]?
    let spread: Spread
    private(set) var deck: [TarotCard] = CardLibrary.shared.cards.shuffled()
    private(set) var drawn: [DrawnCard] = []
    private(set) var phase = Phase.drawing
    private(set) var text = ""
    private(set) var sections: [ReadingSection] = []
    private(set) var isSaved = false

    nonisolated let id = UUID()
    nonisolated static func == (a: ReadingFlow, b: ReadingFlow) -> Bool { a.id == b.id }
    nonisolated func hash(into hasher: inout Hasher) { hasher.combine(id) }

    init(mode: ReadingMode, question: String, choices: [String]? = nil, spread: Spread) {
        self.mode = mode
        self.question = question
        self.choices = choices
        self.spread = spread
    }

    var isComplete: Bool { drawn.count >= spread.cardCount }
    var isBusy: Bool { phase == .waiting || phase == .streaming }

    func draw(_ index: Int) {
        guard phase == .drawing, !isComplete, deck.indices.contains(index), !drawn.contains(where: { $0.deckIndex == index }) else { return }
        drawn.append(DrawnCard(deckIndex: index, card: deck[index], positionLabel: spread.positionLabel(drawn.count),
                               positionMeaning: spread.positionMeaning(drawn.count)))
    }

    func start(session: Session) async {
        guard isComplete, !isBusy, phase != .done else { return }
        phase = .waiting
        text = ""
        sections = []
        // 해설을 받는 동안 다른 앱으로 잠깐 옮겨 가도 연결이 끊기지 않게 한다.
        let background = UIApplication.shared.beginBackgroundTask()
        defer { UIApplication.shared.endBackgroundTask(background) }
        do {
            let stream = try await session.api().reading(question: question, spread: spread, cards: drawn) { session.apply($0) }
            var lastRender = ContinuousClock.now
            for try await chunk in stream {
                text += chunk
                if phase != .streaming || lastRender.duration(to: .now) > .milliseconds(80) {
                    sections = ReadingSection.parse(text, cardCount: drawn.count)
                    phase = .streaming
                    lastRender = .now
                }
            }
            if AppLanguage.isKorean { text = ReadingSection.normalizeKorean(text, cards: drawn) }
            sections = ReadingSection.parse(text, cardCount: drawn.count)
            phase = text.isEmpty ? .failed(.server) : .done
        } catch {
            sections = ReadingSection.parse(text, cardCount: drawn.count)
            phase = .failed(APIError(error))
        }
    }

    func save(session: Session) async throws {
        try await session.firestore().save(question: question, choices: choices, spread: spread, cards: drawn, reading: text)
        isSaved = true
    }
}
