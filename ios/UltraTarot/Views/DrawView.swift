import SwiftUI

struct DrawView: View {
    let flow: ReadingFlow
    let finish: () -> Void
    @Environment(Session.self) private var session
    @State private var showsShop = false

    var body: some View {
        Group {
            if flow.phase == .drawing { deck } else {
                ReadingView(flow: flow, retry: start, buy: { showsShop = true }, finish: finish)
            }
        }
        .navigationBarTitleDisplayMode(.inline)
        .navigationBarBackButtonHidden(flow.isBusy || flow.phase == .done)
        .toolbar(.hidden, for: .tabBar)
        .screen()
        .sheet(isPresented: $showsShop) {
            ShopSheet { showsShop = false; start() }
        }
    }

    private func start() {
        if let balance = session.balance, !balance.isAdmin, balance.total == 0 { showsShop = true; return }
        Task {
            await flow.start(session: session)
            if flow.phase == .failed(.noCredit) { showsShop = true }
            if flow.phase == .failed(.needsLogin) { session.whenSignedIn(start) }
        }
    }

    private var deck: some View {
        GeometryReader { proxy in
            VStack(spacing: 0) {
                VStack(spacing: 6) {
                    Text(flow.spread.title).font(.headline).multilineTextAlignment(.center)
                    if flow.drawn.isEmpty, let reason = flow.spread.reason, !reason.isEmpty {
                        Text(reason).font(.subheadline).foregroundStyle(Theme.dim).multilineTextAlignment(.center).lineLimit(3)
                    } else if !flow.isComplete, AppLanguage.isKorean {
                        Text("\(flow.drawn.count + 1)번: \(flow.spread.positionLabel(flow.drawn.count))")
                            .font(.subheadline).foregroundStyle(Theme.gold)
                    }
                }
                .frame(minHeight: 72, alignment: .top)
                .padding(.horizontal, 20)
                Spacer(minLength: 8)
                SpreadBoard(spread: flow.spread, drawn: flow.drawn, width: proxy.size.width - 40,
                            maxHeight: max(160, proxy.size.height - 72 - 212 - 60), animates: true)
                Spacer(minLength: 8)
                ZStack {
                    if flow.isComplete {
                        Button(L("리딩 시작", "Start reading"), action: start)
                            .buttonStyle(PrimaryButton())
                            .padding(.horizontal, 20)
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                    } else {
                        VStack(spacing: 0) {
                            DeckFan(count: flow.deck.count, taken: Set(flow.drawn.map(\.deckIndex)), isEnabled: true, pick: flow.draw)
                            Text(L("\(flow.spread.cardCount)장 중 \(flow.drawn.count)장", "\(flow.drawn.count) of \(flow.spread.cardCount)"))
                                .font(.subheadline.monospacedDigit()).foregroundStyle(Theme.dim)
                        }
                        .transition(.opacity)
                    }
                }
                .frame(height: 236)
                .animation(.easeInOut(duration: 0.35).delay(flow.isComplete ? 0.5 : 0), value: flow.isComplete)
            }
            .frame(maxWidth: .infinity)
        }
        .sensoryFeedback(.impact, trigger: flow.drawn.count)
    }
}
