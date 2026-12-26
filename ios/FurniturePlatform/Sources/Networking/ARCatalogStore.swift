import Foundation
import UIKit

/// AR Studio materiallar katalogi (plitka/oboy). Backend `GET /ar/materials/` (faqat PRO). Tekstura fayli bo'lmasa
/// `style` (protsedurali ko'rinish) ishlatiladi — Android bilan bir xil tavsif.
struct ARCatalogMaterial: Decodable, Identifiable, Equatable {
    struct Style: Decodable, Equatable {
        var pattern: String?
        var base: String?
        var accent: String?
        var seed: Int?
        /// Ilovaga biriktirilgan foto tekstura nomi (ambientCG CC0), masalan "Marble012".
        var texture: String?
        /// "full" — rasm allaqachon namuna bo'lagi (butun rasm = bitta plitka); aks holda kvadrat foto, nisbatga mos bo'lak olinadi.
        var uv: String?
    }
    let id: String
    let kind: String
    let name: String
    let brand: String?
    let source: String?
    let style: Style?
    let widthMm: Double?
    let heightMm: Double?
    let rollLengthMm: Double?
    let patternRepeatMm: Double?
    let matchType: String?
    let groutDefaultMm: Double?
    let finish: String?
    let packQty: Int?
    /// So'm: plitka uchun 1 dona, oboy uchun 1 rulon narxi (0 = narx belgilanmagan).
    let priceUnit: Int?

    var isTile: Bool { kind == "tile" }
    var isWallpaper: Bool { kind == "wallpaper" }
    var baseColor: UIColor { UIColor(hex: style?.base) ?? .lightGray }
    var accentColor: UIColor { UIColor(hex: style?.accent) ?? .gray }
    var sizeLabel: String {
        if isWallpaper { return "\(Int(widthMm ?? 0))×\(Int((rollLengthMm ?? 0) / 10)) cm" }
        return "\(Int(widthMm ?? 0))×\(Int(heightMm ?? 0)) mm"
    }
}

extension UIColor {
    convenience init?(hex: String?) {
        guard var h = hex?.trimmingCharacters(in: .whitespaces), !h.isEmpty else { return nil }
        if h.hasPrefix("#") { h.removeFirst() }
        guard h.count == 6, let v = UInt32(h, radix: 16) else { return nil }
        self.init(red: CGFloat((v >> 16) & 0xFF) / 255, green: CGFloat((v >> 8) & 0xFF) / 255, blue: CGFloat(v & 0xFF) / 255, alpha: 1)
    }
}

@MainActor
final class ARCatalogStore: ObservableObject {
    @Published private(set) var materials: [ARCatalogMaterial] = []
    @Published private(set) var isLoading = false
    @Published private(set) var failed = false

    func tiles() -> [ARCatalogMaterial] { materials.filter(\.isTile) }
    func wallpapers() -> [ARCatalogMaterial] { materials.filter(\.isWallpaper) }

    func load() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        do {
            materials = try await APIClient.shared.get("/ar/materials/", auth: true)
            failed = false
        } catch {
            failed = materials.isEmpty
        }
    }
}
