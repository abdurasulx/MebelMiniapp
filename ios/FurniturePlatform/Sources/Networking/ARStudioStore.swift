import Foundation

/// VIDA AR Studio PRO huquqi (entitlement) — backend `GET /ar/entitlements/` yagona manba.
/// UI'dagi har bir PRO vositasi `has(_:)` orqali tekshiriladi: huquq bo'lmasa vosita
/// interfeysda UMUMAN chizilmaydi. (Backend PRO API'larni baribir alohida tekshiradi.)
@MainActor
final class ARStudioStore: ObservableObject {
    struct Entitlement: Decodable {
        let active: Bool
        let plan: String?
        let expiresAt: String?
        let features: [String]
        let canceled: Bool?
        let source: String?
    }

    struct Plan: Decodable, Identifiable {
        let id: String
        let code: String
        let name: String
        let billingPeriod: String
        let price: Int
        let effectivePrice: Int
        let currency: String
        let discountPercent: Int
        let discountActive: Bool
        let features: [String]
    }

    @Published private(set) var entitlement: Entitlement?
    @Published private(set) var plans: [Plan] = []
    @Published private(set) var isLoading = false

    var isPro: Bool { entitlement?.active == true }
    func has(_ feature: String) -> Bool { isPro && (entitlement?.features.contains(feature) ?? false) }

    var expiryDate: Date? {
        guard let s = entitlement?.expiresAt else { return nil }
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: s) { return d }
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: s)
    }

    /// Kirish/chiqishda va obuna sahifasi ochilganda chaqiriladi. Chiqqan foydalanuvchi uchun huquq tozalanadi.
    func refresh(isAuthenticated: Bool) async {
        guard isAuthenticated else {
            entitlement = nil
            return
        }
        isLoading = true
        defer { isLoading = false }
        if let e: Entitlement = try? await APIClient.shared.get("/ar/entitlements/", auth: true) {
            entitlement = e
        }
    }

    func loadPlans() async {
        if let p: [Plan] = try? await APIClient.shared.get("/ar/plans/") { plans = p }
    }
}
