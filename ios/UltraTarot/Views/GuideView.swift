import SwiftUI

struct GuideView: View {
    @State private var query = ""

    private var matches: [TarotCard] {
        let text = query.trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty else { return CardLibrary.shared.cards }
        return CardLibrary.shared.cards.filter {
            $0.name.localizedCaseInsensitiveContains(text) || $0.nameEn.localizedCaseInsensitiveContains(text)
        }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                let matches = matches
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 100), spacing: 14, alignment: .top)], alignment: .leading, spacing: 20) {
                    ForEach(TarotCard.Suit.allCases) { suit in
                        let cards = matches.filter { $0.suit == suit }
                        if !cards.isEmpty {
                            Section {
                                ForEach(cards) { card in
                                    NavigationLink(value: card) {
                                        VStack(spacing: 8) {
                                            CardFace(card: card).accessibilityHidden(true)
                                            Text(card.name).font(.footnote).multilineTextAlignment(.center)
                                        }
                                    }
                                    .buttonStyle(.plain)
                                }
                            } header: {
                                Text(suit.title).font(.title3.bold()).foregroundStyle(Theme.gold).padding(.top, 8)
                                    .accessibilityAddTraits(.isHeader)
                            }
                        }
                    }
                }
                .padding(20)
            }
            .overlay { if matches.isEmpty { ContentUnavailableView.search(text: query) } }
            .searchable(text: $query, prompt: L("카드 이름 검색", "Search cards"))
            .navigationTitle(L("타로카드 도감", "Card Guide"))
            .navigationDestination(for: TarotCard.self) { CardDetailView(card: $0) }
            .screen()
        }
    }
}

struct CardDetailView: View {
    let card: TarotCard
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                VStack(spacing: 14) {
                    CardFace(card: card, size: .medium).frame(width: 210)
                    Text(card.name).font(.title.bold())
                    if AppLanguage.isKorean { Text(card.nameEn.capitalized).font(.subheadline).foregroundStyle(Theme.dim) }
                }
                .frame(maxWidth: .infinity)
                Text(card.guideMeaning).lineSpacing(6)
                if !card.symbolSections.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Text(L("그림 속 상징", "Symbols in the card")).font(.headline).foregroundStyle(Theme.gold)
                        ForEach(card.symbolSections) { row in
                            VStack(alignment: .leading, spacing: 2) {
                                Text(row.title).font(.footnote).foregroundStyle(Theme.dim)
                                Text(row.body)
                            }
                        }
                    }
                }
                ForEach(card.guideSections) { TextBlock(title: $0.title, text: $0.body) }
            }
            .padding(20)
        }
        .navigationBarTitleDisplayMode(.inline)
        .screen()
    }
}

struct CardDetailSheet: View {
    let card: TarotCard
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        NavigationStack {
            CardDetailView(card: card)
                .toolbar { ToolbarItem(placement: .confirmationAction) { Button(L("닫기", "Close")) { dismiss() } } }
        }
        .presentationBackground(Theme.background)
    }
}
