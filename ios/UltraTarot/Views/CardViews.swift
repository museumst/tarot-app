import SwiftUI

@MainActor
enum CardImages {
    enum Size: String { case thumbs, medium }
    private static let cache: NSCache<NSString, UIImage> = {
        let cache = NSCache<NSString, UIImage>()
        cache.totalCostLimit = 120 * 1024 * 1024
        return cache
    }()

    static func image(_ name: String, _ size: Size) -> UIImage? {
        load(key: "\(size.rawValue)/\(name)", url: Bundle.main.url(forResource: name, withExtension: "webp", subdirectory: size.rawValue))
    }
    static let back = load(key: "back", url: Bundle.main.url(forResource: "card-back", withExtension: "webp"))

    private static func load(key: String, url: URL?) -> UIImage? {
        if let hit = cache.object(forKey: key as NSString) { return hit }
        guard let url, let image = UIImage(contentsOfFile: url.path(percentEncoded: false)) else { return nil }
        cache.setObject(image, forKey: key as NSString, cost: Int(image.size.width * image.size.height * 4))
        return image
    }
}

struct CardFace: View {
    let card: TarotCard
    var size = CardImages.Size.thumbs
    var body: some View {
        CardPicture(image: CardImages.image(card.imageName, size))
            .accessibilityLabel(card.name)
    }
}

struct CardBack: View {
    var body: some View { CardPicture(image: CardImages.back) }
}

private struct CardPicture: View {
    let image: UIImage?
    var body: some View {
        Color.clear
            .aspectRatio(1 / SpreadLayout.Metrics.aspect, contentMode: .fit)
            .overlay {
                if let image { Image(uiImage: image).resizable().scaledToFill() } else { Theme.surface }
            }
            .clipShape(.rect(cornerRadius: 6))
    }
}

/// 아래에서 올라오며 뒷면에서 앞면으로 뒤집히는 카드.
struct FlippingCard: View {
    let card: TarotCard
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var lifted = false
    @State private var angle = 180.0

    var body: some View {
        ZStack {
            if angle > 90 { CardBack().scaleEffect(x: -1) } else { CardFace(card: card) }
        }
        .modifier(Flip(angle: angle))
        .offset(y: lifted ? 0 : 220)
        .opacity(lifted ? 1 : 0)
        .onAppear {
            guard !reduceMotion else { lifted = true; angle = 0; return }
            withAnimation(.spring(duration: 0.4, bounce: 0.15)) { lifted = true }
            Task {
                try? await Task.sleep(for: .milliseconds(260))
                withAnimation(.easeIn(duration: 0.16)) { angle = 90 }
                try? await Task.sleep(for: .milliseconds(160))
                angle = 89.9
                withAnimation(.easeOut(duration: 0.2)) { angle = 0 }
            }
        }
        .accessibilityElement()
        .accessibilityLabel(card.name)
    }

    private struct Flip: ViewModifier, Animatable {
        var angle: Double
        var animatableData: Double {
            get { angle }
            set { angle = newValue }
        }
        func body(content: Content) -> some View {
            content.rotation3DEffect(.degrees(angle), axis: (0, 1, 0), perspective: 0.5)
        }
    }
}

/// 스프레드 배치대로 놓인 카드 자리.
struct SpreadBoard: View {
    let spread: Spread
    let drawn: [DrawnCard]
    let width: CGFloat
    let maxHeight: CGFloat
    var animates = false
    var onTap: ((TarotCard) -> Void)?

    var body: some View {
        let metrics = SpreadLayout.metrics(SpreadLayout.cells(count: spread.cardCount, layout: spread.layout),
                                           width: width, maxHeight: maxHeight)
        ZStack(alignment: .topLeading) {
            ForEach(Array(metrics.origins.enumerated()), id: \.offset) { index, origin in
                Group {
                    if index < drawn.count {
                        let card = drawn[index].card
                        if let onTap {
                            Button { onTap(card) } label: { CardFace(card: card) }.buttonStyle(.plain)
                        } else if animates {
                            FlippingCard(card: card)
                        } else {
                            CardFace(card: card)
                        }
                    } else {
                        RoundedRectangle(cornerRadius: 6)
                            .strokeBorder(index == drawn.count ? Theme.gold : Theme.line,
                                          style: StrokeStyle(lineWidth: 1, dash: index == drawn.count ? [] : [4, 4]))
                            .overlay {
                                Text("\(index + 1)").font(.callout.monospacedDigit())
                                    .foregroundStyle(index == drawn.count ? Theme.gold : Theme.dim)
                            }
                            .accessibilityHidden(true)
                    }
                }
                .frame(width: metrics.card.width, height: metrics.card.height)
                .offset(x: origin.x, y: origin.y)
                .zIndex(index == drawn.count - 1 ? 1 : 0)
            }
        }
        .frame(width: metrics.total.width, height: metrics.total.height, alignment: .topLeading)
    }
}

/// 78장을 옆으로 밀며 고르는 덱. 가운데로 올수록 카드가 솟아 부채꼴로 보인다.
struct DeckFan: View {
    let count: Int
    let taken: Set<Int>
    let isEnabled: Bool
    let pick: (Int) -> Void
    @State private var position = ScrollPosition(idType: Int.self)

    private let cardWidth: CGFloat = 92
    private let step: CGFloat = 46

    var body: some View {
        ScrollView(.horizontal) {
            LazyHStack(spacing: step - cardWidth) {
                ForEach(0..<count, id: \.self) { index in
                    Button { pick(index) } label: {
                        CardBack().frame(width: cardWidth).shadow(color: .black.opacity(0.5), radius: 4, x: -2)
                    }
                    .buttonStyle(LiftOnPress())
                    .opacity(taken.contains(index) ? 0 : 1)
                    .disabled(!isEnabled || taken.contains(index))
                    .accessibilityLabel(L("뒤집힌 카드 \(index + 1)", "Face-down card \(index + 1)"))
                    .accessibilityHidden(taken.contains(index))
                    .scrollTransition(.interactive, axis: .horizontal) { content, phase in
                        content
                            .rotationEffect(.degrees(phase.value * 10), anchor: .bottom)
                            .offset(y: abs(phase.value) * 22)
                    }
                }
            }
            .scrollTargetLayout()
        }
        .scrollPosition($position, anchor: .center)
        .scrollIndicators(.hidden)
        .contentMargins(.horizontal, 24, for: .scrollContent)
        .scrollClipDisabled()
        .frame(height: cardWidth * SpreadLayout.Metrics.aspect)
        .padding(.vertical, 26)
        .onAppear { position.scrollTo(id: count / 2, anchor: .center) }
    }

    private struct LiftOnPress: ButtonStyle {
        func makeBody(configuration: Configuration) -> some View {
            configuration.label
                .offset(y: configuration.isPressed ? -16 : 0)
                .animation(.spring(duration: 0.2), value: configuration.isPressed)
        }
    }
}
