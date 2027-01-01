import CoreGraphics

/// 카드 자리 배치(열, 행). 웹의 SPREAD_LAYOUTS, CHOICE_LAYOUT, HORSESHOE_LAYOUT 과 같다.
enum SpreadLayout {
    typealias Cell = (col: Double, row: Double)

    static func cells(count: Int, layout: String?) -> [Cell] {
        if layout == "choice", count == 5 { return [(2, 1.1), (1, 0.55), (0, 0), (3, 0.55), (4, 0)] }
        if layout == "horseshoe", count == 7 {
            return [(0, 2), (0, 1), (1, 0.5), (2, 0), (3, 0.5), (4, 1), (4, 2)]
        }
        switch count {
        case 5: return [(1, 0), (0, 1), (2, 1), (0, 2), (2, 2)]
        case 6: return [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)]
        case 7: return [(1, 0), (0, 1), (2, 1), (0, 2), (2, 2), (1, 2), (1, 3)]
        case 10: return (0..<9).map { (Double($0 % 3), Double($0 / 3)) } + [(1, 3)]
        default:
            let columns = count <= 4 ? max(count, 1) : (count == 8 ? 4 : 3)
            return (0..<max(count, 0)).map { (Double($0 % columns), Double($0 / columns)) }
        }
    }

    struct Metrics {
        static let aspect: CGFloat = 1.727
        let card: CGSize
        let total: CGSize
        let origins: [CGPoint]
    }

    /// 주어진 폭과 높이에 모두 들어가는 가장 큰 카드 크기로 자리를 잡는다.
    static func metrics(_ cells: [Cell], width: CGFloat, maxHeight: CGFloat, maxCard: CGFloat = 104) -> Metrics {
        let columns = (cells.map(\.col).max() ?? 0) + 1
        let rows = (cells.map(\.row).max() ?? 0) + 1
        let gap: CGFloat = columns >= 5 ? 6 : 10
        let byWidth = (width - gap * (columns - 1)) / columns
        let byHeight = (maxHeight - gap * (rows - 1)) / rows / Metrics.aspect
        let cardWidth = max(20, min(maxCard, byWidth, byHeight))
        let card = CGSize(width: cardWidth, height: cardWidth * Metrics.aspect)
        return Metrics(
            card: card,
            total: CGSize(width: columns * card.width + (columns - 1) * gap, height: rows * card.height + (rows - 1) * gap),
            origins: cells.map { CGPoint(x: $0.col * (card.width + gap), y: $0.row * (card.height + gap)) }
        )
    }
}
