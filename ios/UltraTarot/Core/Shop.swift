import CryptoKit
import Foundation
import Observation
import OSLog
import StoreKit

/// 인앱결제. 크레딧은 서버가 App Store 서명을 확인한 뒤에만 지급하고, 지급이 끝나야 거래를 마무리한다.
@MainActor @Observable
final class Shop {
    private(set) var products: [Product] = []
    private(set) var isLoading = false
    private(set) var purchasing: String?
    var notice: String?

    private let session: Session
    @ObservationIgnored private var updates: Task<Void, Never>?

    init(session: Session) {
        self.session = session
        session.onSignIn = { [weak self] in await self?.deliverUnfinished() }
        updates = Task { [weak self] in
            for await result in Transaction.updates { await self?.deliver(result, quietly: true) }
        }
    }

    static func credits(for productID: String) -> Int { Int(productID.split(separator: ".").last ?? "") ?? 0 }

    /// 구매한 사람을 거래에 표시한다. 서버(apple_iap.py)도 같은 방법으로 계산해 로그인한 계정과 비교한다.
    static func accountToken(uid: String) -> UUID {
        var bytes = Array(Insecure.SHA1.hash(data: Data("com.ultratarot.app:\(uid)".utf8)).prefix(16))
        bytes[6] = bytes[6] & 0x0F | 0x50
        bytes[8] = bytes[8] & 0x3F | 0x80
        return NSUUID(uuidBytes: bytes) as UUID
    }

    func load() async {
        guard products.isEmpty, !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        do { products = try await Product.products(for: AppConfig.products).sorted { $0.price < $1.price } }
        catch { Logger(subsystem: "com.ultratarot.app", category: "shop").error("products: \(error)") }
    }

    /// 크레딧이 실제로 들어왔으면 true.
    func buy(_ product: Product) async -> Bool {
        guard purchasing == nil, let uid = session.uid else { return false }
        purchasing = product.id
        defer { purchasing = nil }
        do {
            switch try await product.purchase(options: [.appAccountToken(Self.accountToken(uid: uid))]) {
            case .success(let result): return await deliver(result, quietly: false)
            case .pending:
                notice = L("결제 승인을 기다리고 있습니다. 승인되면 크레딧이 자동으로 들어옵니다.",
                           "Waiting for approval. Your readings will be added once it's approved.")
            case .userCancelled: break
            @unknown default: break
            }
        } catch {
            notice = L("결제를 완료하지 못했습니다. 잠시 후 다시 시도해 주세요.", "The purchase didn't go through. Please try again.")
        }
        return false
    }

    /// 결제는 됐지만 통신 문제 등으로 크레딧을 받지 못한 거래를 다시 처리한다.
    func deliverUnfinished() async {
        for await result in Transaction.unfinished { await deliver(result, quietly: true) }
    }

    @discardableResult
    private func deliver(_ result: VerificationResult<Transaction>, quietly: Bool) async -> Bool {
        guard case .verified(let transaction) = result, AppConfig.products.contains(transaction.productID) else { return false }
        if transaction.revocationDate != nil {     // 환불된 거래의 크레딧은 서버가 Apple 알림을 받아 회수한다
            await transaction.finish()
            return false
        }
        do {
            switch try await session.api().deliver(signedTransaction: result.jwsRepresentation) {
            case .granted(let credits, let balance):
                await transaction.finish()
                session.apply(credits: balance)
                notice = L("리딩 \(credits)회가 충전되었습니다.", "\(credits) readings added.")
                return true
            case .ownedByAnother:
                await transaction.finish()
            case .otherAccount:
                if !quietly { notice = L("구매한 계정으로 로그인하면 크레딧이 들어옵니다.", "Sign in with the account you purchased with to receive your readings.") }
            }
        } catch {
            if !quietly {
                notice = L("결제는 완료되었지만 크레딧을 아직 받지 못했습니다. 앱을 다시 열면 자동으로 충전됩니다.",
                           "Payment went through, but your readings haven't arrived yet. Reopen the app and they'll be added automatically.")
            }
        }
        return false
    }
}
