import SwiftUI

struct TodayView: View {
    let openReading: () -> Void
    @Environment(DailyDraw.self) private var daily
    @State private var deck = CardLibrary.shared.cards.shuffled()
    @State private var picked: DrawnCard?
    @State private var guideCard: TarotCard?

    var body: some View {
        NavigationStack {
            Group {
                if let card = daily.card, picked == nil { result(card) } else { draw }
            }
            .navigationTitle(L("오늘의 타로", "Today's Tarot"))
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    NavigationLink(L("나의 생일수", "Birth cards")) { BirthView() }
                }
            }
            .screen()
            .sheet(item: $guideCard) { CardDetailSheet(card: $0) }
        }
    }

    private var draw: some View {
        GeometryReader { proxy in
            VStack(spacing: 0) {
                Text(L("마음을 가라앉히고, 오늘의 카드를 한 장 고르세요.", "Take a breath and choose one card for today."))
                    .multilineTextAlignment(.center)
                    .foregroundStyle(Theme.dim)
                    .padding(.horizontal, 32)
                    .padding(.top, 8)
                Spacer(minLength: 12)
                SpreadBoard(spread: .daily, drawn: picked.map { [$0] } ?? [], width: proxy.size.width - 40,
                            maxHeight: min(280, proxy.size.height * 0.42), animates: true)
                Spacer(minLength: 12)
                DeckFan(count: deck.count, taken: picked.map { [$0.deckIndex] } ?? [], isEnabled: picked == nil, pick: pick)
                    .padding(.bottom, 12)
            }
            .frame(maxWidth: .infinity)
        }
        .sensoryFeedback(.impact, trigger: picked)
    }

    private func pick(_ index: Int) {
        let card = deck[index]
        picked = DrawnCard(deckIndex: index, card: card, positionLabel: "", positionMeaning: "")
        daily.draw(card)
        Task {
            try? await Task.sleep(for: .seconds(1.5))
            withAnimation { picked = nil }
            deck.shuffle()
        }
    }

    private func result(_ card: TarotCard) -> some View {
        let deck = CardLibrary.shared.daily
        let entry = deck.cards[card.slug]
        return ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                VStack(spacing: 14) {
                    Button { guideCard = card } label: { CardFace(card: card, size: .medium).frame(width: 170) }
                        .buttonStyle(.plain)
                        .accessibilityHint(L("카드 도감을 엽니다", "Opens the card guide"))
                    Text(card.name).font(.subheadline).foregroundStyle(Theme.dim)
                    if let entry {
                        Text(entry.headline).font(.title2.bold()).multilineTextAlignment(.center)
                    }
                }
                .frame(maxWidth: .infinity)
                if let entry {
                    TextBlock(title: deck.meta.labels["message"] ?? "", text: entry.message)
                    TextBlock(title: deck.meta.labels["action"] ?? "", text: entry.action)
                    TextBlock(title: deck.meta.labels["watch"] ?? "", text: entry.watch)
                }
                VStack(spacing: 12) {
                    Text(L("내일 새 카드를 뽑을 수 있습니다.", "You can draw a new card tomorrow."))
                        .font(.footnote).foregroundStyle(Theme.dim)
                    Button(L("고민이 있다면 질문하기", "Ask the cards a question"), action: openReading).buttonStyle(SecondaryButton())
                }
                .frame(maxWidth: .infinity)
            }
            .padding(20)
        }
    }
}
