import Foundation

/// 나의 생일수 계산. 웹의 static/birth-card.js 와 같은 규칙이다.
struct BirthNumber: Equatable {
    let personality: Int
    let soul: Int?
    let bridge: Int?
    let stages: [Int]

    init(sum start: Int) {
        var sum = start
        var stages = [sum]
        while sum > 22 { sum = Self.digits(sum); stages.append(sum) }
        var soul: Int?
        var bridge: Int?
        if sum >= 10 {
            var value = Self.digits(sum)
            stages.append(value)
            if value >= 10 {
                bridge = value
                value = Self.digits(value)
                stages.append(value)
            }
            soul = value
        }
        personality = sum == 22 ? 0 : sum
        self.soul = soul
        self.bridge = bridge
        self.stages = stages
    }

    init(year: Int, month: Int, day: Int) {
        self.init(sum: Self.digits(year) + Self.digits(month) + Self.digits(day))
    }

    private static func digits(_ value: Int) -> Int {
        String(value).compactMap(\.wholeNumberValue).reduce(0, +)
    }
}
