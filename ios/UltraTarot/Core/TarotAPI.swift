import Foundation

enum APIError: LocalizedError, Equatable {
    case needsLogin, noCredit, tooManyOptions(Int), offline, server, message(String)

    var errorDescription: String? {
        switch self {
        case .needsLogin: L("로그인이 필요합니다.", "Please sign in.")
        case .noCredit: L("남은 리딩 횟수가 없습니다.", "You have no readings left.")
        case .tooManyOptions(let max):
            L("선택지는 \(max)개까지 비교할 수 있어요. \(max)개 이하로 줄여서 다시 질문해 주세요.",
              "You can compare up to \(max) options. Please narrow it down and ask again.")
        case .offline: L("인터넷에 연결할 수 없습니다. 연결을 확인하고 다시 시도해 주세요.",
                         "Can't connect. Check your internet connection and try again.")
        case .server: L("서버에 문제가 생겼습니다. 잠시 후 다시 시도해 주세요.", "Something went wrong. Please try again shortly.")
        case .message(let text): text
        }
    }

    init(_ error: Error) {
        self = (error as? APIError) ?? (error is URLError ? .offline : .server)
    }
}

struct Balance: Equatable {
    var freeUsed: Int
    var credits: Int
    var isAdmin = false
    var freeLeft: Int { max(0, AppConfig.freeLimit - freeUsed) }
    var total: Int { freeLeft + credits }
}

/// ultratarot.com 의 API. 스프레드 선택과 해설 규칙은 모두 서버에 있고 웹과 함께 쓴다.
struct TarotAPI {
    var token: String

    private func request(_ path: String, method: String = "POST", body: [String: Any]? = nil) throws -> URLRequest {
        var request = URLRequest(url: AppConfig.apiURL.appending(path: path), timeoutInterval: 120)
        request.httpMethod = method
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONSerialization.data(withJSONObject: body)
        }
        return request
    }

    private static func check(_ response: URLResponse) throws {
        switch (response as? HTTPURLResponse)?.statusCode ?? 0 {
        case 200..<300: return
        case 401, 403: throw APIError.needsLogin
        case 402: throw APIError.noCredit
        default: throw APIError.server
        }
    }

    func selectSpread(question: String, mode: ReadingMode) async throws -> Spread {
        let (data, response) = try await URLSession.shared.data(for: request(
            "api/select-spread", body: ["question": question, "language": AppLanguage.code, "mode": mode.rawValue]))
        try Self.check(response)
        struct TooMany: Decodable { let max_options: Int; let too_many_options: Bool }
        if let many = try? JSONDecoder().decode(TooMany.self, from: data), many.too_many_options {
            throw APIError.tooManyOptions(many.max_options)
        }
        return try JSONDecoder().decode(Spread.self, from: data)
    }

    /// 해설을 글이 써지는 대로 돌려준다. 서버가 시작할 때 1회를 차감하고 남은 횟수를 헤더로 알려 준다.
    func reading(question: String, spread: Spread, cards: [DrawnCard],
                 onBalance: @MainActor (Balance) -> Void) async throws -> AsyncThrowingStream<String, Error> {
        let (bytes, response) = try await URLSession.shared.bytes(for: request("api/reading", body: [
            "question": question, "spread_name": spread.name, "language": AppLanguage.code,
            "cards": cards.map { item in
                ["name_ko": item.card.nameKo, "name_en": item.card.nameEn, "meaning": item.card.meaning,
                 "symbols": item.card.symbols, "reversed": false, "position_meaning": item.positionMeaning,
                 "position_label": item.positionLabel, "image_file": item.card.imageFile ?? ""] as [String: Any]
            },
        ]))
        try Self.check(response)
        if let http = response as? HTTPURLResponse,
           let used = http.value(forHTTPHeaderField: "X-Free-Used").flatMap(Int.init),
           let credits = http.value(forHTTPHeaderField: "X-Credits").flatMap(Int.init) {
            await onBalance(Balance(freeUsed: used, credits: credits,
                                    isAdmin: http.value(forHTTPHeaderField: "X-Entitlement") == "admin"))
        }
        return AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    for try await line in bytes.lines where line.hasPrefix("data: ") {
                        let chunk = String(line.dropFirst(6))
                        if chunk == "[DONE]" { continuation.finish(); return }
                        continuation.yield(chunk.replacingOccurrences(of: "\\n", with: "\n"))
                    }
                    // [DONE] 없이 끊기면 해설이 중간에 잘린 것이다.
                    continuation.finish(throwing: APIError.offline)
                } catch { continuation.finish(throwing: error) }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    enum Delivery { case granted(credits: Int, balance: Int), ownedByAnother, otherAccount }

    /// App Store 가 서명한 거래를 서버에 보내 크레딧을 받는다. 같은 거래를 다시 보내도 한 번만 지급된다.
    func deliver(signedTransaction: String) async throws -> Delivery {
        let (data, response) = try await URLSession.shared.data(for: request(
            "api/apple/purchase", body: ["signed_transaction": signedTransaction]))
        switch (response as? HTTPURLResponse)?.statusCode {
        case 409: return .ownedByAnother
        case 403: return .otherAccount
        default: try Self.check(response)
        }
        struct Grant: Decodable { let credits, balance: Int }
        let grant = try JSONDecoder().decode(Grant.self, from: data)
        return .granted(credits: grant.credits, balance: grant.balance)
    }

    func deleteAccount() async throws {
        let (_, response) = try await URLSession.shared.data(for: request("api/account", method: "DELETE"))
        try Self.check(response)
    }
}
