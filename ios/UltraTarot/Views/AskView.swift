import SwiftUI

struct AskView: View {
    @Environment(Session.self) private var session
    @State private var mode = ReadingMode.ask
    @State private var question = ""
    @State private var optionA = ""
    @State private var optionB = ""
    @State private var isChoosing = false
    @State private var error: String?
    @State private var path: [ReadingFlow] = []
    @FocusState private var isTyping: Bool

    var body: some View {
        NavigationStack(path: $path) {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    Picker(L("리딩 종류", "Reading type"), selection: $mode) {
                        ForEach(ReadingMode.allCases) { Text($0.title).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .disabled(isChoosing)

                    Text(intro).foregroundStyle(Theme.dim)

                    switch mode {
                    case .ask:
                        field(L("예: 새로운 직장으로 이직해야 할까요?", "e.g. Should I change jobs?"), text: $question, lines: 5...10)
                    case .choice:
                        field(L("선택지 A", "Option A"), text: $optionA, lines: 2...4)
                        field(L("선택지 B", "Option B"), text: $optionB, lines: 2...4)
                    case .six:
                        EmptyView()
                    }

                    if let error { Text(error).font(.callout).foregroundStyle(.orange) }

                    Button { session.whenSignedIn { Task { await begin() } } } label: {
                        if isChoosing {
                            HStack(spacing: 10) {
                                ProgressView().tint(Theme.gold)
                                Text(L("질문에 맞는 배열을 고르는 중", "Finding the right spread"))
                            }
                        } else {
                            Text(L("카드 고르러 가기", "Choose my cards"))
                        }
                    }
                    .buttonStyle(PrimaryButton())
                    .disabled(!isReady || isChoosing)

                    BalanceLine()
                }
                .padding(20)
            }
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle(L("타로 리딩", "Tarot Reading"))
            .navigationDestination(for: ReadingFlow.self) { flow in
                DrawView(flow: flow) { path = []; question = ""; optionA = ""; optionB = "" }
            }
            .onChange(of: mode) { error = nil }
            .screen()
        }
    }

    private var intro: String {
        switch mode {
        case .ask: L("고민을 자유롭게 적어 주세요. 질문에 맞는 카드 배열을 골라 드립니다.",
                     "Write what's on your mind. We'll pick a spread that fits your question.")
        case .choice: L("고민 중인 두 가지를 적으면, 각각을 택했을 때의 흐름을 나란히 봅니다.",
                        "Write the two options you're weighing to see where each may lead.")
        case .six: L("질문 없이 카드 6장으로 앞으로 여섯 달의 흐름을 한 달씩 봅니다.",
                     "No question needed. Six cards show the months ahead, one by one.")
        }
    }

    private func trimmed(_ text: String) -> String { text.trimmingCharacters(in: .whitespacesAndNewlines) }

    private var isReady: Bool {
        switch mode {
        case .ask: !trimmed(question).isEmpty
        case .choice: !trimmed(optionA).isEmpty && !trimmed(optionB).isEmpty
        case .six: true
        }
    }

    private func field(_ placeholder: String, text: Binding<String>, lines: ClosedRange<Int>) -> some View {
        TextField(placeholder, text: text, prompt: Text(placeholder).foregroundStyle(Theme.dim), axis: .vertical)
            .lineLimit(lines)
            .focused($isTyping)
            .padding(14)
            .background(Theme.surface, in: .rect(cornerRadius: 14))
    }

    private func begin() async {
        guard !isChoosing, isReady else { return }
        isTyping = false
        error = nil
        if mode == .six {
            path = [ReadingFlow(mode: .six, question: L("앞으로 6개월의 전반적인 운세", "My general outlook for the next six months"), spread: .sixMonth)]
            return
        }
        let mode = mode
        let choices = mode == .choice ? [trimmed(optionA), trimmed(optionB)] : nil
        let text = choices.map { "\(L("선택지 A", "Option A")): \($0[0]) vs \(L("선택지 B", "Option B")): \($0[1])" } ?? trimmed(question)
        isChoosing = true
        defer { isChoosing = false }
        do {
            let spread = try await session.api().selectSpread(question: text, mode: mode)
            path = [ReadingFlow(mode: mode, question: text, choices: choices, spread: spread)]
        } catch {
            self.error = APIError(error).localizedDescription
        }
    }
}

/// 남은 리딩 횟수 한 줄. 누르면 충전 화면이 열린다.
struct BalanceLine: View {
    @Environment(Session.self) private var session
    @State private var showsShop = false

    var body: some View {
        Group {
            if !session.isSignedIn {
                Text(L("로그인하면 2회까지 무료로 볼 수 있습니다.", "Sign in to get 2 free readings."))
            } else if let balance = session.balance {
                HStack {
                    Text(Self.describe(balance))
                    Spacer()
                    if !balance.isAdmin { Button(L("충전하기", "Get more")) { showsShop = true } }
                }
            }
        }
        .font(.subheadline)
        .foregroundStyle(Theme.dim)
        .sheet(isPresented: $showsShop) { ShopSheet() }
    }

    static func describe(_ balance: Balance) -> String {
        if balance.isAdmin { return L("무제한", "Unlimited") }
        if balance.freeLeft > 0, balance.credits == 0 { return L("무료 \(balance.freeLeft)회 남음", "\(balance.freeLeft) free left") }
        return L("리딩 \(balance.total)회 남음", "\(balance.total) readings left")
    }
}
