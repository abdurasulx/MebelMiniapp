import SwiftUI

/// PRO / AI Generated o'lcham belgisi. Belgini SERVER hisoblaydi ("pro" / "ai_generated" / nil);
/// bosilganda izoh oynasi ochiladi (kartani/mahsulotni ochmaydi). Foizni klient o'zi qo'shmaydi.
struct DimensionBadgeView: View {
    let badge: String?
    var accuracy: Double?
    var modelIsAi: Bool = false
    var compact: Bool = true

    @EnvironmentObject private var locale: LocaleStore
    @State private var showInfo = false

    private var isPro: Bool { badge == "pro" }
    private var fg: Color { isPro ? Color(red: 0x20 / 255, green: 0x67 / 255, blue: 0x43 / 255) : Color(red: 0x64 / 255, green: 0x40 / 255, blue: 0x98 / 255) }
    private var bg: Color { isPro ? Color(red: 0xDF / 255, green: 0xF1 / 255, blue: 0xE4 / 255) : Color(red: 0xED / 255, green: 0xE7 / 255, blue: 0xFC / 255) }

    var body: some View {
        if badge == "pro" || badge == "ai_generated" {
            Button {
                showInfo = true
            } label: {
                HStack(spacing: 3) {
                    Image(systemName: isPro ? "checkmark" : "sparkles").font(.system(size: 10, weight: .bold))
                    Text(isPro ? "PRO" : "AI Generated").font(.system(size: 11, weight: .heavy))
                }
                .foregroundStyle(fg)
                .padding(.horizontal, compact ? 8 : 12)
                .frame(minHeight: compact ? 24 : 44)
                .background(bg)
                .clipShape(Capsule())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(locale.t(isPro ? "dim_pro_title" : "dim_ai_title"))
            .sheet(isPresented: $showInfo) {
                DimensionInfoSheet(isPro: isPro, accuracy: accuracy, modelIsAi: modelIsAi)
                    .presentationDetents([.medium, .large])
            }
        }
    }
}

struct DimensionInfoSheet: View {
    let isPro: Bool
    let accuracy: Double?
    let modelIsAi: Bool
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss

    private var paragraphs: [String] {
        if isPro {
            var items = [locale.t("dim_pro_text")]
            if modelIsAi { items.append(locale.t("dim_pro_ai_note")) }
            items.append(locale.t("dim_pro_ar_note"))
            return items
        }
        if let accuracy {
            let p = Int(accuracy.rounded())
            return [locale.t("dim_ai_text_verified")
                .replacingOccurrences(of: "{p}", with: "\(p)")
                .replacingOccurrences(of: "{d}", with: "\(100 - p)")]
        }
        return [locale.t("dim_ai_text")]
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                Text(locale.t(isPro ? "dim_pro_title" : "dim_ai_title")).font(.title3).bold()
                ForEach(paragraphs, id: \.self) { Text($0).font(.body) }
                Button(locale.t("shop_understood")) { dismiss() }
                    .buttonStyle(.borderedProminent)
                    .padding(.top, 8)
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}
