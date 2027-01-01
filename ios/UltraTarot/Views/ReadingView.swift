import SwiftUI

struct ReadingView: View {
    let flow: ReadingFlow
    let retry: () -> Void
    let buy: () -> Void
    let finish: () -> Void
    @Environment(Session.self) private var session
    @State private var guideCard: TarotCard?
    @State private var width: CGFloat = 350
    @State private var isSaving = false
    @State private var saveError: String?
    @State private var confirmsLeaving = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                SpreadBoard(spread: flow.spread, drawn: flow.drawn, width: width, maxHeight: 280) { guideCard = $0 }
                    .frame(maxWidth: .infinity)
                Text(flow.choices?.joined(separator: " vs ") ?? flow.question).font(.title3.bold())
                if flow.phase == .waiting {
                    HStack(spacing: 10) {
                        ProgressView().tint(Theme.gold)
                        Text(L("카드를 읽는 중입니다", "Reading your cards")).foregroundStyle(Theme.dim)
                    }
                    .frame(maxWidth: .infinity, minHeight: 80)
                }
                ReadingBody(sections: flow.sections, cards: flow.drawn.map(\.card)) { guideCard = $0 }
                if flow.phase == .streaming { ProgressView().tint(Theme.gold).frame(maxWidth: .infinity) }
                if case .failed(let error) = flow.phase { failure(error) }
                if flow.phase == .done { actions }
            }
            .padding(20)
            .onGeometryChange(for: CGFloat.self) { $0.size.width - 40 } action: { width = max(200, $0) }
        }
        .sensoryFeedback(.success, trigger: flow.phase == .done)
        .sheet(item: $guideCard) { CardDetailSheet(card: $0) }
    }

    private func failure(_ error: APIError) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(flow.text.isEmpty ? error.localizedDescription
                 : L("해설이 중간에 끊겼습니다. 다시 받으면 1회가 차감됩니다.", "The reading was cut off. Trying again uses 1 reading."))
            if error == .noCredit {
                Button(L("리딩 충전하기", "Get more readings"), action: buy).buttonStyle(PrimaryButton())
            } else {
                Button(L("다시 시도", "Try again"), action: retry).buttonStyle(PrimaryButton())
            }
        }
    }

    private var actions: some View {
        VStack(spacing: 12) {
            if let saveError { Text(saveError).font(.callout).foregroundStyle(.orange) }
            Button(flow.isSaved ? L("저장됨", "Saved") : L("리딩 저장", "Save reading")) {
                isSaving = true
                saveError = nil
                Task {
                    do { try await flow.save(session: session) } catch { saveError = APIError(error).localizedDescription }
                    isSaving = false
                }
            }
            .buttonStyle(PrimaryButton())
            .disabled(flow.isSaved || isSaving)
            ShareLink(item: ReadingText.share(title: flow.choices?.joined(separator: " vs ") ?? flow.question, text: flow.text)) {
                Text(L("공유하기", "Share"))
            }
            .buttonStyle(SecondaryButton())
            Button(L("새 리딩", "New reading")) { if flow.isSaved { finish() } else { confirmsLeaving = true } }
                .buttonStyle(SecondaryButton())
                .confirmationDialog(L("이 리딩을 저장하지 않고 나갈까요?", "Leave without saving this reading?"),
                                    isPresented: $confirmsLeaving, titleVisibility: .visible) {
                    Button(L("저장하지 않고 나가기", "Leave without saving"), role: .destructive, action: finish)
                }
            Text(L("타로 해설은 참고용이며, 결정은 언제나 당신의 몫입니다.", "Readings are for reflection. Every decision is yours."))
                .font(.footnote).foregroundStyle(Theme.dim).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
    }
}

/// 해설 본문. 카드 구간에는 그 카드 그림을 소제목 옆에 놓는다.
struct ReadingBody: View {
    let sections: [ReadingSection]
    let cards: [TarotCard]
    let open: (TarotCard) -> Void

    var body: some View {
        ForEach(sections) { section in
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 14) {
                    if let index = section.cardIndex, cards.indices.contains(index) {
                        Button { open(cards[index]) } label: { CardFace(card: cards[index]).frame(width: 54) }.buttonStyle(.plain)
                    }
                    if let heading = section.heading {
                        Text(heading).font(.headline).foregroundStyle(Theme.gold).accessibilityAddTraits(.isHeader)
                    }
                }
                if !section.body.isEmpty { Text(section.body).lineSpacing(7).textSelection(.enabled) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

enum ReadingText {
    static func share(title: String, text: String) -> String {
        let body = text.split(separator: "\n", omittingEmptySubsequences: false).map { line in
            line.hasPrefix("<") && line.hasSuffix(">") ? "[\(line.dropFirst().dropLast())]" : String(line)
        }.joined(separator: "\n")
        return "\(title)\n\n\(body)\n\n\(L("울트라타로", "Ultra Tarot")) \(AppConfig.siteURL.absoluteString)"
    }
}
