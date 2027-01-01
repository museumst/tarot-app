import AuthenticationServices
import CryptoKit
import Foundation
import Security
import SwiftUI

struct AuthTokens: Codable, Equatable {
    var uid: String
    var email: String?
    var provider: String
    var idToken: String
    var refreshToken: String
    var expiresAt: Date
}

/// Firebase Authentication REST API. 웹과 같은 Firebase 프로젝트라서 같은 Google 계정이면 크레딧도 같다.
enum FirebaseAuth {
    static func signIn(idToken: String, provider: String, nonce: String? = nil) async throws -> AuthTokens {
        var fields = ["id_token": idToken, "providerId": provider]
        if let nonce { fields["nonce"] = nonce }
        let result = try await post("https://identitytoolkit.googleapis.com/v1/accounts:signInWithIdp", json: [
            "postBody": form(fields), "requestUri": "http://localhost", "returnSecureToken": true, "returnIdpCredential": true,
        ])
        if result["needConfirmation"] as? Bool == true {
            throw APIError.message(L("이 이메일은 이미 다른 방식으로 가입되어 있습니다. 처음 가입한 방식으로 로그인해 주세요.",
                                     "This email is already registered with another sign-in method. Please use that one."))
        }
        guard let uid = result["localId"] as? String, let token = result["idToken"] as? String,
              let refresh = result["refreshToken"] as? String else { throw APIError.server }
        return AuthTokens(uid: uid, email: result["email"] as? String, provider: provider, idToken: token, refreshToken: refresh,
                          expiresAt: expiry(result["expiresIn"]))
    }

    static func refresh(_ tokens: AuthTokens) async throws -> AuthTokens {
        let result = try await post("https://securetoken.googleapis.com/v1/token",
                                    formFields: ["grant_type": "refresh_token", "refresh_token": tokens.refreshToken])
        guard let token = result["id_token"] as? String, let refresh = result["refresh_token"] as? String else { throw APIError.server }
        var updated = tokens
        updated.idToken = token
        updated.refreshToken = refresh
        updated.expiresAt = expiry(result["expires_in"])
        return updated
    }

    /// 계정을 지울 때 Apple 쪽 연결도 끊는다(App Store 심사 지침의 요구 사항).
    static func revokeApple(authorizationCode: String, idToken: String) async throws {
        _ = try await post("https://identitytoolkit.googleapis.com/v2/accounts:revokeToken", json: [
            "providerId": "apple.com", "tokenType": "CODE", "token": authorizationCode, "idToken": idToken,
        ])
    }

    private static func expiry(_ seconds: Any?) -> Date {
        Date.now.addingTimeInterval((seconds as? String).flatMap(Double.init) ?? 3600)
    }

    private static func post(_ address: String, json: [String: Any]? = nil, formFields: [String: String]? = nil) async throws -> [String: Any] {
        var request = URLRequest(url: URL(string: address)!.appending(queryItems: [.init(name: "key", value: AppConfig.firebaseKey)]),
                                 timeoutInterval: 20)
        request.httpMethod = "POST"
        if let json {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONSerialization.data(withJSONObject: json)
        } else if let formFields {
            request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
            request.httpBody = Data(form(formFields).utf8)
        }
        let (data, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard status == 200 else { throw status == 400 ? APIError.needsLogin : APIError.server }
        return try JSONSerialization.jsonObject(with: data) as? [String: Any] ?? [:]
    }

    static func form(_ fields: [String: String]) -> String {
        let allowed = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        return fields.map { "\($0)=\($1.addingPercentEncoding(withAllowedCharacters: allowed) ?? "")" }.sorted().joined(separator: "&")
    }
}

/// Google 로그인. 시스템 로그인 창(ASWebAuthenticationSession)과 PKCE 를 쓰므로 Google SDK 가 필요 없다.
@MainActor
enum GoogleSignIn {
    static var isAvailable: Bool { !AppConfig.googleClientID.isEmpty }

    static func idToken(using session: WebAuthenticationSession) async throws -> String {
        let clientID = AppConfig.googleClientID
        let scheme = clientID.split(separator: ".").reversed().joined(separator: ".")
        let redirect = "\(scheme):/oauth2redirect"
        let verifier = Secret.random()
        let state = Secret.random()
        let challenge = Data(SHA256.hash(data: Data(verifier.utf8))).base64URL
        let url = URL(string: "https://accounts.google.com/o/oauth2/v2/auth?" + FirebaseAuth.form([
            "client_id": clientID, "redirect_uri": redirect, "response_type": "code", "scope": "openid email profile",
            "code_challenge": challenge, "code_challenge_method": "S256", "state": state, "prompt": "select_account",
        ]))!
        let callback = try await session.authenticate(using: url, callback: .customScheme(scheme), additionalHeaderFields: [:])
        let items = URLComponents(url: callback, resolvingAgainstBaseURL: false)?.queryItems ?? []
        guard items.first(where: { $0.name == "state" })?.value == state,
              let code = items.first(where: { $0.name == "code" })?.value else { throw APIError.server }

        var request = URLRequest(url: URL(string: "https://oauth2.googleapis.com/token")!, timeoutInterval: 20)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        request.httpBody = Data(FirebaseAuth.form([
            "client_id": clientID, "code": code, "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect,
        ]).utf8)
        let (data, _) = try await URLSession.shared.data(for: request)
        struct Token: Decodable { let id_token: String }
        return try JSONDecoder().decode(Token.self, from: data).id_token
    }
}

enum Secret {
    static func random() -> String {
        var bytes = [UInt8](repeating: 0, count: 32)
        precondition(SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess)
        return Data(bytes).base64URL
    }
    static func sha256Hex(_ text: String) -> String {
        SHA256.hash(data: Data(text.utf8)).map { String(format: "%02x", $0) }.joined()
    }
}

extension Data {
    var base64URL: String {
        base64EncodedString().replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }
}

enum Keychain {
    private static let query: [CFString: Any] = [
        kSecClass: kSecClassGenericPassword, kSecAttrService: "com.ultratarot.app.session", kSecAttrAccount: "firebase",
    ]
    static func load() -> AuthTokens? {
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query.merging([kSecReturnData: true]) { $1 } as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data else { return nil }
        return try? JSONDecoder().decode(AuthTokens.self, from: data)
    }
    static func save(_ tokens: AuthTokens?) {
        SecItemDelete(query as CFDictionary)
        guard let tokens, let data = try? JSONEncoder().encode(tokens) else { return }
        SecItemAdd(query.merging([kSecValueData: data, kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]) { $1 }
                   as CFDictionary, nil)
    }
}
