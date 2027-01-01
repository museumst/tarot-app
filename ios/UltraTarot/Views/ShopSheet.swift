import StoreKit
import SwiftUI

struct ShopSheet: View {
    var onPurchased: () -> Void = {}
    @Environment(Session.self) private var session
    @Environment(Shop.self) private var shop
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        @Bindable var shop = shop
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if let balance = session.balance { Text(BalanceLine.describe(balance)).foregroundStyle(Theme.dim) }
                    ForEach(shop.products) { product in
                        Button {
                            session.whenSignedIn { Task { if await shop.buy(product) { onPurchased() } } }
                        } label: {
                            HStack {
                                Text(L("리딩 \(Shop.credits(for: product.id))회", "\(Shop.credits(for: product.id)) readings")).font(.headline)
                                Spacer()
                                if shop.purchasing == product.id { ProgressView().tint(Theme.gold) } else {
                                    Text(product.displayPrice).font(.headline.monospacedDigit()).foregroundStyle(Theme.gold)
                                }
                            }
                            .padding(.horizontal, 18)
                            .frame(minHeight: 64)
                            .background(Theme.surface, in: .rect(cornerRadius: 14))
                        }
                        .buttonStyle(.plain)
                        .disabled(shop.purchasing != nil)
                    }
                    if shop.isLoading { ProgressView().tint(Theme.gold).frame(maxWidth: .infinity, minHeight: 120) }
                    else if shop.products.isEmpty {
                        VStack(spacing: 12) {
                            Text(L("상품을 불러오지 못했습니다.", "Couldn't load the products."))
                            Button(L("다시 시도", "Try again")) { Task { await shop.load() } }.buttonStyle(SecondaryButton())
                        }
                        .frame(maxWidth: .infinity)
                    }
                    Text(L("질문하기·양자택일·6개월 운세에 1회씩 쓰입니다. 오늘의 타로, 생일수, 도감은 무료입니다. 웹에서도 같은 계정으로 쓸 수 있으며, 환불은 Apple의 '문제 신고'에서 신청합니다.",
                           "Each question, either-or or 6-month reading uses 1. Today's Tarot, birth cards and the card guide are free. Readings also work on the web with the same account. Refunds are handled by Apple via Report a Problem."))
                        .font(.footnote).foregroundStyle(Theme.dim)
                    Link(L("이용약관·환불정책", "Terms & Refunds"), destination: AppConfig.siteURL.appending(path: "legal.html")).font(.footnote)
                }
                .padding(20)
            }
            .navigationTitle(L("리딩 충전", "Get readings"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button(L("닫기", "Close")) { dismiss() } } }
            .foregroundStyle(Theme.text)
        }
        .presentationDetents([.medium, .large])
        .presentationBackground(Theme.background)
        .task { await shop.load() }
        .alert(shop.notice ?? "", isPresented: Binding(get: { shop.notice != nil }, set: { if !$0 { shop.notice = nil } })) {
            Button(L("확인", "OK")) {}
        }
    }
}
