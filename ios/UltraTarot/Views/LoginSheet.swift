import AuthenticationServices
import SwiftUI

struct LoginSheet: View {
    @Environment(Session.self) private var session
    @Environment(\.webAuthenticationSession) private var webSession
    @State private var nonce = ""
    @State private var isWorking = false
    @State private var error: String?

    var body: some View {
        VStack(spacing: 16) {
            Text(L("로그인하고 시작하기", "Sign in to begin")).font(.title2.bold()).padding(.top, 32)
            Text(L("리딩을 2회까지 무료로 볼 수 있고, 저장한 리딩은 웹에서도 이어서 볼 수 있습니다.",
                   "Get 2 free readings, and find your saved readings on the web too."))
                .foregroundStyle(Theme.dim).multilineTextAlignment(.center)
            Spacer(minLength: 0)
            if let error { Text(error).font(.callout).foregroundStyle(.orange).multilineTextAlignment(.center) }
            if isWorking { ProgressView().tint(Theme.gold) }
            SignInWithAppleButton(.continue) { request in
                nonce = Secret.random()
                request.requestedScopes = [.email]
                request.nonce = Secret.sha256Hex(nonce)
            } onCompletion: { result in
                switch result {
                case .success(let authorization):
                    guard let credential = authorization.credential as? ASAuthorizationAppleIDCredential,
                          let token = credential.identityToken.flatMap({ String(data: $0, encoding: .utf8) }) else { return }
                    run { try await session.signIn(idToken: token, provider: "apple.com", nonce: nonce) }
                case .failure(let failure):
                    if (failure as? ASAuthorizationError)?.code != .canceled { error = APIError.server.localizedDescription }
                }
            }
            .signInWithAppleButtonStyle(.white)
            .frame(height: 52)
            .clipShape(.rect(cornerRadius: 14))
            if GoogleSignIn.isAvailable {
                Button(L("Google로 계속하기", "Continue with Google")) {
                    run { try await session.signIn(idToken: GoogleSignIn.idToken(using: webSession), provider: "google.com") }
                }
                .buttonStyle(SecondaryButton())
                Text(L("웹에서 Google로 가입했다면 Google을 선택하세요. 충전한 크레딧이 그대로 있습니다.",
                       "Already use Ultra Tarot on the web? Choose Google to keep your readings."))
                    .font(.footnote).foregroundStyle(Theme.dim).multilineTextAlignment(.center)
            }
            HStack(spacing: 16) {
                Link(L("이용약관·개인정보처리방침", "Terms & Privacy"), destination: AppConfig.siteURL.appending(path: "legal.html"))
            }
            .font(.footnote)
        }
        .padding(20)
        .disabled(isWorking)
        .foregroundStyle(Theme.text)
        .presentationDetents([.medium, .large])
        .presentationBackground(Theme.surface)
    }

    private func run(_ action: @escaping () async throws -> Void) {
        isWorking = true
        error = nil
        Task {
            do { try await action() } catch {
                if (error as? ASWebAuthenticationSessionError)?.code != .canceledLogin {
                    let failure = APIError(error)
                    self.error = failure == .needsLogin
                        ? L("로그인하지 못했습니다. 잠시 후 다시 시도해 주세요.", "Couldn't sign you in. Please try again.") : failure.localizedDescription
                }
            }
            isWorking = false
        }
    }
}
