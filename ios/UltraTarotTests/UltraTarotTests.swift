import StoreKitTest
import XCTest
@testable import UltraTarot

final class ContentTests: XCTestCase {
    func testEveryCardHasImagesAndContent() {
        let library = CardLibrary.shared
        XCTAssertEqual(library.cards.count, 78)
        for card in library.cards {
            XCTAssertNotNil(library.daily.cards[card.slug], card.slug)
            XCTAssertNotNil(library.english[card.slug], card.slug)
            XCTAssertEqual(card.guideSections.count, 6, card.slug)
            for size in ["thumbs", "medium"] {
                XCTAssertNotNil(Bundle.main.url(forResource: card.imageName, withExtension: "webp", subdirectory: size), card.imageName)
            }
        }
        XCTAssertEqual(library.cards.filter { $0.suit == .major }.count, 22)
        for number in 0...21 {
            XCTAssertNotNil(library.major(number))
            XCTAssertNotNil(library.birth[number])
        }
    }

    /// birth-reference.json 은 웹의 static/birth-card.js 가 계산한 정답이다.
    func testBirthNumbersMatchTheWeb() throws {
        struct Row: Decodable { let date: [Int]; let personality: Int; let soul, bridge: Int?; let stages: [Int] }
        let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "birth-reference", withExtension: "json"))
        let rows = try JSONDecoder().decode([Row].self, from: Data(contentsOf: url))
        XCTAssertEqual(rows.count, 510)
        for row in rows {
            let result = BirthNumber(year: row.date[0], month: row.date[1], day: row.date[2])
            XCTAssertEqual(result.personality, row.personality, "\(row.date)")
            XCTAssertEqual(result.soul, row.soul, "\(row.date)")
            XCTAssertEqual(result.bridge, row.bridge, "\(row.date)")
            XCTAssertEqual(result.stages, row.stages, "\(row.date)")
        }
    }

    func testLayoutsFitAndDoNotOverlap() {
        for (count, layout) in [(1, nil), (3, nil), (4, nil), (5, "choice"), (6, nil), (7, "horseshoe"), (10, nil)] as [(Int, String?)] {
            let cells = SpreadLayout.cells(count: count, layout: layout)
            XCTAssertEqual(cells.count, count)
            let metrics = SpreadLayout.metrics(cells, width: 335, maxHeight: 300)
            XCTAssertLessThanOrEqual(metrics.total.width, 335.5)
            XCTAssertLessThanOrEqual(metrics.total.height, 300.5)
            let frames = metrics.origins.map { CGRect(origin: $0, size: metrics.card).insetBy(dx: 0.5, dy: 0.5) }
            for i in frames.indices { for j in frames.indices where i < j { XCTAssertFalse(frames[i].intersects(frames[j]), "\(count) \(i) \(j)") } }
        }
    }

    @MainActor func testDailyCardStaysUntilMidnight() {
        let defaults = UserDefaults(suiteName: UUID().uuidString)!
        let day = Date(timeIntervalSince1970: 1_800_000_000)
        let daily = DailyDraw(defaults: defaults)
        XCTAssertNil(daily.card)
        daily.draw(CardLibrary.shared.cards[5], now: day)
        daily.refresh(now: day)
        XCTAssertEqual(daily.card, CardLibrary.shared.cards[5])
        daily.refresh(now: day.addingTimeInterval(86400))
        XCTAssertNil(daily.card)
    }
}

final class ReadingTests: XCTestCase {
    func testParsesCardSectionsAndClosing() {
        let text = "<1번 카드: 바보 - 과거>\n첫 문단\n\n둘째 문단\n<2번 카드: 달 - 현재>\n본문\n<종합 메시지>\n끝"
        let sections = ReadingSection.parse(text, cardCount: 3)
        XCTAssertEqual(sections.map(\.cardIndex), [0, 1, nil])
        XCTAssertEqual(sections[0].body, "첫 문단\n\n둘째 문단")
        XCTAssertEqual(sections[2].heading, "종합 메시지")
    }

    func testUnfinishedHeadingStaysAsTextAndRepeatedNumberUsesNextCard() {
        XCTAssertEqual(ReadingSection.parse("<1번 카", cardCount: 1).first?.body, "<1번 카")
        XCTAssertEqual(ReadingSection.parse("<Card 1: A>\na\n<Card 1: B>\nb", cardCount: 2).map(\.cardIndex), [0, 1])
    }

    func testKoreanNormalization() {
        let library = CardLibrary.shared
        let drawn = [DrawnCard(deckIndex: 0, card: library.card(slug: "five-of-cups")!, positionLabel: "과거", positionMeaning: "과거")]
        XCTAssertEqual(ReadingSection.normalizeKorean("<카드 1: 오개의 컵 - 지나간 슬픔>\n이 칠개의 검은", cards: drawn),
                       "<1번 카드: 다섯 개의 컵 - 과거>\n이 일곱 개의 검은")
    }

    func testServerSpreadFormatsDecode() throws {
        let json = #"{"id": 8, "name": "기초", "card_count": 3, "positions": [{"number": 1, "meanings": ["작동하는 것", "x"]}, {"position": 2, "label": "나의 마음", "meaning": "마음?"}], "reason": "r", "source_file": ["a"]}"#
        let spread = try JSONDecoder().decode(Spread.self, from: Data(json.utf8))
        XCTAssertEqual(spread.positionLabel(0), "작동하는 것")
        XCTAssertEqual(spread.positionLabel(1), "나의 마음")
        XCTAssertEqual(spread.positionMeaning(1), "마음?")
        XCTAssertEqual(spread.title, "기초")
    }

    func testFirestoreValuesRoundTrip() {
        let source: [String: Any] = ["n": 3, "s": "글", "d": Date(timeIntervalSince1970: 1_800_000_000), "a": [["k": "v"]]]
        let encoded = Firestore.encode(source)
        let decoded = Firestore.decode(encoded) as! [String: Any]
        XCTAssertEqual(decoded as NSDictionary, source as NSDictionary)
        XCTAssertNotNil(Firestore.decode(["timestampValue": "2026-12-31T01:02:03.123456Z"]) as? Date)
    }
}

/// 결제를 서버 응답까지 이어서 확인한다. App Store 와 서버는 모두 가짜다.
@MainActor
final class PurchaseTests: XCTestCase {
    func testAccountTokenMatchesTheServer() {
        // tests/test_apple_iap.py 와 같은 값
        XCTAssertEqual(Shop.accountToken(uid: "test-user").uuidString.lowercased(), "b28f55a5-c74c-5ede-854d-91a7f94582bb")
    }

    func testPurchaseIsDeliveredThenFinished() async throws {
        let store = try SKTestSession(configurationFileNamed: "Products")
        store.resetToDefaultState()
        store.clearTransactions()
        store.disableDialogs = true
        URLProtocol.registerClass(FakeServer.self)
        defer { URLProtocol.unregisterClass(FakeServer.self) }

        let session = Session(tokens: AuthTokens(uid: "test-user", email: nil, provider: "google.com", idToken: "t", refreshToken: "r", expiresAt: .distantFuture))
        let shop = Shop(session: session)
        await shop.load()
        // iOS 26.4 이후 시뮬레이터는 storekitd 가 테스트용 상점 설정을 거부한다(Apple 버그, developer.apple.com/forums/thread/826971).
        // 그때는 Xcode 에서 앱을 실행(⌘R)해 구매를 직접 확인한다.
        try XCTSkipIf(shop.products.isEmpty, "이 시뮬레이터에서는 StoreKit 테스트 상점을 쓸 수 없음")
        XCTAssertEqual(shop.products.map { Shop.credits(for: $0.id) }, [9, 17, 36])

        // 서버가 실패하면 거래를 끝내지 않고 남겨 둔다.
        FakeServer.status = 500
        let failed = await shop.buy(shop.products[0])
        XCTAssertFalse(failed)
        let pending = await Self.unfinished()
        XCTAssertEqual(pending, 1)

        // 서버가 살아나면 남은 거래의 크레딧이 들어오고 거래가 끝난다.
        FakeServer.status = 200
        await shop.deliverUnfinished()
        XCTAssertEqual(session.balance?.credits, 9)
        let left = await Self.unfinished()
        XCTAssertEqual(left, 0)
    }

    private static func unfinished() async -> Int {
        var count = 0
        for await _ in StoreKit.Transaction.unfinished { count += 1 }
        return count
    }
}

final class FakeServer: URLProtocol {
    nonisolated(unsafe) static var status = 200
    override class func canInit(with request: URLRequest) -> Bool { request.url?.path == "/api/apple/purchase" }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func startLoading() {
        client?.urlProtocol(self, didReceive: HTTPURLResponse(url: request.url!, statusCode: Self.status, httpVersion: nil, headerFields: nil)!,
                            cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(#"{"ok":true,"credits":9,"balance":9,"already":false}"#.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
    override func stopLoading() {}
}
