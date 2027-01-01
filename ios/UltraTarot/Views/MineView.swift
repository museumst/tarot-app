import AuthenticationServices
import SwiftUI

struct MineView: View {
    @Environment(Session.self) private var session
    @State private var readings: [SavedReading]?
    @State private var error: String?
    @State private var showsShop = false

    var body: some View {
        NavigationStack {
            List {
                if session.isSignedIn { signedIn } else { signedOut }
            }
            .scrollContentBackground(.hidden)
            .navigationTitle(L("내 타로", "My Tarot"))
            .toolbar {
                NavigationLink { SettingsView() } label: { Label(L("설정", "Settings"), systemImage: "gearshape") }
            }
            .navigationDestination(for: SavedReading.self) { SavedReadingView(record: $0) }
            .screen()
            .task(id: session.uid) { readings = nil; await load() }
            .refreshable { await load() }
            .onAppear { if readings != nil { Task { await load() } } }
            .sheet(isPresented: $showsShop) { ShopSheet() }
        }
    }

    private var signedOut: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(L("로그인하면 저장한 리딩을 모아 볼 수 있습니다.", "Sign in to see your saved readings."))
            Button(L("로그인", "Sign in")) { session.showsLogin = true }.buttonStyle(PrimaryButton())
        }
        .padding(.vertical, 8)
        .listRowBackground(Theme.surface)
    }

    @ViewBuilder private var signedIn: some View {
        Section {
            if let balance = session.balance {
                HStack {
                    Text(BalanceLine.describe(balance)).font(.headline)
                    Spacer()
                    if !balance.isAdmin { Button(L("충전하기", "Get more")) { showsShop = true }.buttonStyle(.borderless) }
                }
            }
            NavigationLink(L("이용내역", "History")) { HistoryView() }
        }
        .listRowBackground(Theme.surface)

        Section(L("저장한 리딩", "Saved readings")) {
            if let readings {
                if readings.isEmpty { Text(L("아직 저장한 리딩이 없습니다.", "No saved readings yet.")).foregroundStyle(Theme.dim) }
                ForEach(readings) { record in
                    NavigationLink(value: record) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(record.title).lineLimit(2)
                            if let date = record.date {
                                Text(date, format: .dateTime.year().month().day()).font(.footnote).foregroundStyle(Theme.dim)
                            }
                        }
                    }
                }
                .onDelete(perform: delete)
            } else if let error {
                Text(error).foregroundStyle(Theme.dim)
            } else {
                ProgressView().tint(Theme.gold)
            }
        }
        .listRowBackground(Theme.surface)
    }

    private func load() async {
        guard session.isSignedIn else { return }
        do {
            async let balance: Void = session.refreshBalance()
            readings = try await session.firestore().readings()
            error = nil
            await balance
        } catch is CancellationError {
        } catch let failure as URLError where failure.code == .cancelled {
        } catch { self.error = APIError(error).localizedDescription }
    }

    private func delete(at offsets: IndexSet) {
        let targets = offsets.compactMap { readings?[$0] }
        readings?.remove(atOffsets: offsets)
        Task {
            for record in targets { try? await session.firestore().delete(readingID: record.id) }
            await load()
        }
    }
}

struct SavedReadingView: View {
    let record: SavedReading
    @State private var guideCard: TarotCard?

    var body: some View {
        let cards = record.cards.compactMap { CardLibrary.shared.card(named: $0.nameEn) }
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(record.title).font(.title3.bold())
                    if let date = record.date { Text(date, format: .dateTime.year().month().day()).font(.footnote).foregroundStyle(Theme.dim) }
                }
                ReadingBody(sections: ReadingSection.parse(record.reading, cardCount: cards.count), cards: cards) { guideCard = $0 }
            }
            .padding(20)
        }
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { ShareLink(item: ReadingText.share(title: record.title, text: record.reading)) }
        .screen()
        .sheet(item: $guideCard) { CardDetailSheet(card: $0) }
    }
}

struct HistoryView: View {
    @Environment(Session.self) private var session
    @State private var records: [CreditRecord]?
    @State private var error: String?

    var body: some View {
        List {
            if let records {
                if records.isEmpty { Text(L("이용내역이 없습니다.", "Nothing here yet.")).foregroundStyle(Theme.dim).listRowBackground(Theme.surface) }
                ForEach(records) { record in
                    HStack {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(record.credits > 0 ? L(record.purpose, "Readings added") : L(record.purpose, "Reading"))
                            if let date = record.date { Text(date, format: .dateTime.year().month().day()).font(.footnote).foregroundStyle(Theme.dim) }
                        }
                        Spacer()
                        Text(record.credits, format: .number.sign(strategy: .always())).monospacedDigit()
                            .foregroundStyle(record.credits > 0 ? Theme.gold : Theme.text)
                    }
                    .listRowBackground(Theme.surface)
                }
            } else if let error { Text(error).foregroundStyle(Theme.dim).listRowBackground(Theme.surface) }
            else { ProgressView().tint(Theme.gold).listRowBackground(Theme.surface) }
        }
        .scrollContentBackground(.hidden)
        .navigationTitle(L("이용내역", "History"))
        .navigationBarTitleDisplayMode(.inline)
        .screen()
        .task {
            do { records = try await session.firestore().history() } catch { self.error = APIError(error).localizedDescription }
        }
    }
}

struct SettingsView: View {
    @Environment(Session.self) private var session
    @Environment(\.authorizationController) private var authorization
    @State private var confirmsDeletion = false
    @State private var isDeleting = false
    @State private var error: String?

    var body: some View {
        List {
            Section {
                Link(L("이용약관·개인정보처리방침", "Terms & Privacy"), destination: AppConfig.siteURL.appending(path: "legal.html"))
                Link(L("울트라타로 웹사이트", "Ultra Tarot website"), destination: AppConfig.siteURL)
            }
            .listRowBackground(Theme.surface)
            if session.isSignedIn {
                Section {
                    if let email = session.tokens?.email { Text(email).foregroundStyle(Theme.dim) }
                    Button(L("로그아웃", "Sign out")) { session.signOut() }
                }
                .listRowBackground(Theme.surface)
                Section {
                    Button(L("계정 삭제", "Delete account"), role: .destructive) { confirmsDeletion = true }.disabled(isDeleting)
                    if let error { Text(error).font(.callout).foregroundStyle(.orange) }
                }
                .listRowBackground(Theme.surface)
            }
        }
        .scrollContentBackground(.hidden)
        .navigationTitle(L("설정", "Settings"))
        .navigationBarTitleDisplayMode(.inline)
        .screen()
        .alert(L("계정을 삭제할까요?", "Delete your account?"), isPresented: $confirmsDeletion) {
            Button(L("삭제", "Delete"), role: .destructive) { Task { await delete() } }
            Button(L("취소", "Cancel"), role: .cancel) {}
        } message: {
            Text(L("저장한 리딩과 남은 크레딧\(remaining)이 모두 사라지며 되돌릴 수 없습니다. 웹에서도 같은 계정을 쓸 수 없게 됩니다.",
                   "Your saved readings and remaining credits\(remaining) will be gone for good, on the web too. This can't be undone."))
        }
    }

    private var remaining: String {
        guard let credits = session.balance?.credits, credits > 0 else { return "" }
        return L(" \(credits)회", " (\(credits))")
    }

    private func delete() async {
        isDeleting = true
        error = nil
        defer { isDeleting = false }
        do {
            if session.tokens?.provider == "apple.com" {
                // Apple 연결을 끊으려면 방금 받은 인증 코드가 필요해서 한 번 더 확인을 받는다.
                let request = ASAuthorizationAppleIDProvider().createRequest()
                if case .appleID(let credential) = try await authorization.performRequest(request),
                   let code = credential.authorizationCode.flatMap({ String(data: $0, encoding: .utf8) }) {
                    try? await FirebaseAuth.revokeApple(authorizationCode: code, idToken: session.token())
                }
            }
            try await session.api().deleteAccount()
            session.signOut()
        } catch let failure as ASAuthorizationError where failure.code == .canceled {
        } catch { self.error = APIError(error).localizedDescription }
    }
}
