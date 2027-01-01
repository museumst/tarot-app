import Foundation

struct SavedReading: Identifiable, Hashable {
    struct Card: Hashable { let nameEn, nameKo, positionMeaning, imageFile: String }
    let id: String
    let question: String
    let choices: [String]
    let spreadName: String
    let cards: [Card]
    let reading: String
    let date: Date?

    var title: String {
        if choices.contains(where: { !$0.isEmpty }) { return choices.joined(separator: " vs ") }
        return question.isEmpty ? spreadName : question
    }
}

struct CreditRecord: Identifiable {
    let id: String
    let purpose: String
    let credits: Int
    let date: Date?
}

/// 웹과 같은 Firestore 문서를 읽고 쓴다. 잔액은 읽기만 하고 바꾸는 것은 서버만 한다.
struct Firestore {
    let uid: String
    let token: String

    private var database: String { "projects/\(AppConfig.firebaseProject)/databases/(default)/documents" }

    private func send(_ path: String, method: String = "GET", query: [URLQueryItem] = [], body: Any? = nil) async throws -> [String: Any]? {
        var url = AppConfig.firestoreURL.appending(path: "\(database)/users/\(uid)\(path)")
        if !query.isEmpty { url.append(queryItems: query) }
        var request = URLRequest(url: url, timeoutInterval: 20)
        request.httpMethod = method
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONSerialization.data(withJSONObject: body)
        }
        let (data, response) = try await URLSession.shared.data(for: request)
        switch (response as? HTTPURLResponse)?.statusCode ?? 0 {
        case 200..<300: return try JSONSerialization.jsonObject(with: data) as? [String: Any]
        case 404: return nil
        case 401, 403: throw APIError.needsLogin
        default: throw APIError.server
        }
    }

    func balance() async throws -> Balance {
        // 아직 리딩을 한 번도 하지 않은 새 사용자는 문서가 없다. 문서는 첫 리딩 때 서버가 만든다.
        let fields = try await send("").map(Self.fields) ?? [:]
        return Balance(freeUsed: fields["free_used"] as? Int ?? 0, credits: fields["credits"] as? Int ?? 0)
    }

    func readings() async throws -> [SavedReading] {
        try await list("/readings", orderBy: "createdAt desc", limit: 100).map { id, data in
            let choices = data["choices"] as? [String: Any]
            return SavedReading(
                id: id,
                question: data["question"] as? String ?? "",
                choices: choices.map { [$0["a"] as? String ?? "", $0["b"] as? String ?? ""] } ?? [],
                spreadName: data["spreadName"] as? String ?? "",
                cards: (data["cards"] as? [[String: Any]] ?? []).map {
                    .init(nameEn: $0["name_en"] as? String ?? "", nameKo: $0["name_ko"] as? String ?? "",
                          positionMeaning: $0["positionMeaning"] as? String ?? "", imageFile: $0["image_file"] as? String ?? "")
                },
                reading: data["reading"] as? String ?? "",
                date: data["createdAt"] as? Date)
        }
    }

    func history() async throws -> [CreditRecord] {
        try await list("/creditHistory", orderBy: "date desc", limit: 60).map { id, data in
            CreditRecord(id: id, purpose: data["purpose"] as? String ?? "", credits: data["credits"] as? Int ?? 0,
                         date: data["date"] as? Date)
        }
    }

    func save(question: String, choices: [String]?, spread: Spread, cards: [DrawnCard], reading: String) async throws {
        var data: [String: Any] = [
            "question": String(question.prefix(2000)), "spreadName": String(spread.name.prefix(200)),
            "cards": cards.map { ["name_ko": $0.card.nameKo, "name_en": $0.card.nameEn,
                                  "positionMeaning": $0.positionMeaning, "image_file": $0.card.imageFile ?? ""] },
            "reading": String(reading.prefix(30000)), "language": AppLanguage.code, "createdAt": Date(),
        ]
        if let choices, choices.count == 2 {
            data["choices"] = ["a": String(choices[0].prefix(200)), "b": String(choices[1].prefix(200))]
        }
        _ = try await send("/readings", method: "POST", body: ["fields": data.mapValues(Self.encode)])
    }

    func delete(readingID: String) async throws {
        _ = try await send("/readings/\(readingID)", method: "DELETE")
    }

    private func list(_ path: String, orderBy: String, limit: Int) async throws -> [(String, [String: Any])] {
        let result = try await send(path, query: [.init(name: "orderBy", value: orderBy), .init(name: "pageSize", value: "\(limit)")])
        return (result?["documents"] as? [[String: Any]] ?? []).map { document in
            ((document["name"] as? String ?? "").components(separatedBy: "/").last ?? "", Self.fields(document))
        }
    }

    // MARK: Firestore REST 값 변환

    static func fields(_ document: [String: Any]) -> [String: Any] {
        (document["fields"] as? [String: [String: Any]] ?? [:]).compactMapValues(decode)
    }

    static func decode(_ value: [String: Any]) -> Any? {
        guard let (type, raw) = value.first else { return nil }
        switch type {
        case "integerValue": return (raw as? String).flatMap(Int.init) ?? raw as? Int
        case "stringValue", "doubleValue", "booleanValue": return raw
        case "timestampValue":
            guard let text = raw as? String else { return nil }
            // Firestore 는 소수점 아래 자릿수가 일정하지 않아서 초 단위까지만 읽는다.
            let seconds = text.replacing(/\.\d+/, with: "")
            return try? Date(seconds, strategy: .iso8601)
        case "mapValue": return fields(raw as? [String: Any] ?? [:])
        case "arrayValue": return ((raw as? [String: Any])?["values"] as? [[String: Any]] ?? []).compactMap(decode)
        default: return nil
        }
    }

    static func encode(_ value: Any) -> [String: Any] {
        switch value {
        case let text as String: ["stringValue": text]
        case let number as Int: ["integerValue": String(number)]
        case let date as Date: ["timestampValue": date.formatted(.iso8601)]
        case let map as [String: Any]: ["mapValue": ["fields": map.mapValues(encode)]]
        case let array as [Any]: ["arrayValue": ["values": array.map(encode)]]
        default: ["nullValue": NSNull()]
        }
    }
}
