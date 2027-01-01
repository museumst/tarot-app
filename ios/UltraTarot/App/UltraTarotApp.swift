import SwiftUI

@main
struct UltraTarotApp: App {
    @State private var session: Session
    @State private var shop: Shop
    @State private var daily = DailyDraw()
    @Environment(\.scenePhase) private var scenePhase

    init() {
        let session = Session()
        _session = State(initialValue: session)
        _shop = State(initialValue: Shop(session: session))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(session)
                .environment(shop)
                .environment(daily)
                .preferredColorScheme(.dark)
                .tint(Theme.gold)
        }
        .onChange(of: scenePhase) { _, phase in
            guard phase == .active else { return }
            daily.refresh()
            Task {
                await session.refreshBalance()
                await shop.deliverUnfinished()
            }
        }
    }
}

struct RootView: View {
    enum Page: String { case today, reading, cards, mine }
    @Environment(Session.self) private var session
    @State private var page = Page.today

    var body: some View {
        @Bindable var session = session
        TabView(selection: $page) {
            Tab(L("오늘", "Today"), systemImage: "sun.max", value: Page.today) { TodayView { page = .reading } }
            Tab(L("리딩", "Reading"), systemImage: "sparkles", value: Page.reading) { AskView() }
            Tab(L("도감", "Cards"), systemImage: "rectangle.portrait.on.rectangle.portrait", value: Page.cards) { GuideView() }
            Tab(L("내 타로", "My Tarot"), systemImage: "person", value: Page.mine) { MineView() }
        }
        .sheet(isPresented: $session.showsLogin, onDismiss: session.cancelLogin) { LoginSheet() }
        #if DEBUG
        .onAppear { ProcessInfo.processInfo.environment["UT_PAGE"].flatMap(Page.init).map { page = $0 } }
        #endif
    }
}
