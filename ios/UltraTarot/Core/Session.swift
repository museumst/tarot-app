import Foundation
import Observation

/// 로그인 상태와 남은 리딩 횟수.
@MainActor @Observable
final class Session {
    private(set) var tokens: AuthTokens?
    private(set) var balance: Balance?
    var showsLogin = false
    @ObservationIgnored private var afterLogin: (() -> Void)?
    @ObservationIgnored private var refreshing: Task<AuthTokens, Error>?
    @ObservationIgnored var onSignIn: (() async -> Void)?

    var isSignedIn: Bool { tokens != nil }
    var uid: String? { tokens?.uid }

    /// 테스트용: 이미 로그인한 상태로 만든다.
    init(tokens: AuthTokens) { self.tokens = tokens }

    init() {
        #if DEBUG
        if AppConfig.devServer != nil {
            tokens = AuthTokens(uid: "dev-user", email: "dev@example.com", provider: "google.com", idToken: "dev", refreshToken: "dev",
                                expiresAt: .distantFuture)
            return
        }
        #endif
        // 앱을 지웠다가 다시 깔면 키체인에 예전 로그인이 남아 있으므로 첫 실행 때 비운다.
        if !UserDefaults.standard.bool(forKey: "hasLaunched") {
            Keychain.save(nil)
            UserDefaults.standard.set(true, forKey: "hasLaunched")
        }
        tokens = Keychain.load()
    }

    /// 로그인되어 있으면 바로, 아니면 로그인한 뒤에 이어서 실행한다.
    func whenSignedIn(_ action: @escaping () -> Void) {
        if isSignedIn { action() } else {
            afterLogin = action
            showsLogin = true
        }
    }

    func cancelLogin() { afterLogin = nil }

    func signIn(idToken: String, provider: String, nonce: String? = nil) async throws {
        let new = try await FirebaseAuth.signIn(idToken: idToken, provider: provider, nonce: nonce)
        tokens = new
        Keychain.save(new)
        balance = nil
        let next = afterLogin
        afterLogin = nil
        showsLogin = false
        await refreshBalance()
        await onSignIn?()
        next?()
    }

    func signOut() {
        refreshing?.cancel()
        refreshing = nil
        tokens = nil
        balance = nil
        Keychain.save(nil)
    }

    /// 만료가 가까우면 새로 받은 토큰을 돌려준다. 동시에 여러 번 불러도 갱신은 한 번만 한다.
    func token() async throws -> String {
        guard let current = tokens else { throw APIError.needsLogin }
        if current.expiresAt.timeIntervalSinceNow > 120 { return current.idToken }
        let task = refreshing ?? Task { try await FirebaseAuth.refresh(current) }
        refreshing = task
        defer { refreshing = nil }
        do {
            let updated = try await task.value
            guard tokens?.uid == updated.uid else { throw APIError.needsLogin }
            tokens = updated
            Keychain.save(updated)
            return updated.idToken
        } catch APIError.needsLogin {
            if tokens?.uid == current.uid { signOut() }
            throw APIError.needsLogin
        }
    }

    func api() async throws -> TarotAPI { TarotAPI(token: try await token()) }

    func firestore() async throws -> Firestore {
        let token = try await token()
        guard let uid else { throw APIError.needsLogin }
        return Firestore(uid: uid, token: token)
    }

    func refreshBalance() async {
        guard let store = try? await firestore(), let value = try? await store.balance(), store.uid == uid else { return }
        // 관리자 여부는 리딩 응답에서만 알 수 있으므로 이미 아는 값을 지우지 않는다.
        balance = Balance(freeUsed: value.freeUsed, credits: value.credits, isAdmin: balance?.isAdmin ?? false)
    }

    func apply(_ new: Balance) { balance = new }
    func apply(credits: Int) {
        balance = Balance(freeUsed: balance?.freeUsed ?? 0, credits: credits, isAdmin: balance?.isAdmin ?? false)
    }
}
