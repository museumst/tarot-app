import SwiftUI

struct BirthView: View {
    // 생일은 기기에만 저장한다.
    @AppStorage("birthDate") private var stored = ""
    @State private var date = Calendar(identifier: .gregorian).date(from: DateComponents(year: 2000, month: 1, day: 1))!
    @State private var result: BirthNumber?
    @State private var guideCard: TarotCard?
    private let calendar = Calendar(identifier: .gregorian)

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                if let result { cards(result) } else { form }
            }
            .padding(20)
        }
        .navigationTitle(L("나의 생일수", "My Birth Cards"))
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if result != nil {
                Button(L("다시 입력", "Change")) { result = nil }
            }
        }
        .screen()
        .sheet(item: $guideCard) { CardDetailSheet(card: $0) }
        .onAppear {
            let parts = stored.split(separator: "-").compactMap { Int($0) }
            guard parts.count == 3, let saved = calendar.date(from: DateComponents(year: parts[0], month: parts[1], day: parts[2])) else { return }
            date = saved
            result = BirthNumber(year: parts[0], month: parts[1], day: parts[2])
        }
    }

    private var form: some View {
        VStack(alignment: .leading, spacing: 20) {
            Text(L("생년월일로 성격 카드와 영혼 카드를 찾아보세요.", "Find your personality and soul cards from your birth date."))
            DatePicker(L("생년월일", "Date of birth"), selection: $date, in: ...Date.now, displayedComponents: .date)
                .datePickerStyle(.wheel)
                .labelsHidden()
                .environment(\.calendar, calendar)
                .frame(maxWidth: .infinity)
            Button(L("내 카드 보기", "Find my cards")) {
                let day = calendar.dateComponents([.year, .month, .day], from: date)
                stored = "\(day.year!)-\(day.month!)-\(day.day!)"
                result = BirthNumber(year: day.year!, month: day.month!, day: day.day!)
            }
            .buttonStyle(PrimaryButton())
            Text(L("생년월일은 이 iPhone에만 저장됩니다.", "Your birth date stays on this iPhone.")).font(.footnote).foregroundStyle(Theme.dim)
        }
    }

    @ViewBuilder private func cards(_ result: BirthNumber) -> some View {
        Text(L("숫자 흐름", "Number path") + "  " + result.stages.map(String.init).joined(separator: " → "))
            .font(.subheadline.monospacedDigit()).foregroundStyle(Theme.dim)
        card(result.personality, role: result.soul == nil ? L("성격·영혼 카드", "Personality & soul card") : L("성격 카드", "Personality card"),
             personality: true, soul: result.soul == nil)
        if let bridge = result.bridge { card(bridge, role: L("중간 카드", "Intermediate card"), personality: false, soul: true) }
        if let soul = result.soul { card(soul, role: L("영혼 카드", "Soul card"), personality: false, soul: true) }
        Text(CardLibrary.shared.birthDisclaimer).font(.footnote).foregroundStyle(Theme.dim)
    }

    @ViewBuilder private func card(_ number: Int, role: String, personality: Bool, soul: Bool) -> some View {
        if let card = CardLibrary.shared.major(number), let info = CardLibrary.shared.birth[number] {
            VStack(alignment: .leading, spacing: 20) {
                HStack(alignment: .top, spacing: 16) {
                    Button { guideCard = card } label: { CardFace(card: card).frame(width: 104) }.buttonStyle(.plain)
                    VStack(alignment: .leading, spacing: 8) {
                        Text(role).font(.subheadline).foregroundStyle(Theme.gold)
                        Text("\(number). \(card.name)").font(.title2.bold())
                        if personality {
                            Text(info.tagline)
                            Text(info.keywords.joined(separator: " · ")).font(.footnote).foregroundStyle(Theme.dim)
                        }
                    }
                }
                if personality {
                    TextBlock(title: L("성격과 성향", "Personality"), text: info.personality)
                    TextBlock(title: L("강점", "Strengths"), text: bullets(info.strengths))
                    TextBlock(title: L("약점과 그림자", "Shadow side"), text: bullets(info.shadow))
                    TextBlock(title: L("인생 과제", "Life lesson"), text: info.lifeLesson)
                    TextBlock(title: L("관계 스타일", "Relationships"), text: info.relationships)
                    if let career = info.career {
                        TextBlock(title: L("직업 성향", "Career"),
                                  text: [career.style, career.fields?.joined(separator: " · "), career.caution].compactMap { $0 }.joined(separator: "\n\n"))
                    }
                }
                if soul, let note = info.soulNote { TextBlock(title: L("영혼 카드로서", "As your soul card"), text: note) }
            }
        }
    }

    private func bullets(_ items: [String]) -> String { items.map { "• \($0)" }.joined(separator: "\n") }
}
