import SwiftUI

/// Profil -> AR Studio PRO: nima bepul, nima PRO, tariflar va joriy obuna holati.
/// PRO vositalari AR interfeysida faqat obuna faol bo'lsa chiqadi (bu sahifa esa hammaga ochiq).
struct ARStudioView: View {
    @EnvironmentObject private var locale: LocaleStore
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var studio: ARStudioStore
    @State private var showTiles = false

    private let proFeatures: [(key: String, icon: String)] = [
        ("tile", "square.grid.3x3.fill"),
        ("wallpaper", "rectangle.split.3x1.fill"),
        ("grout", "slider.horizontal.3"),
        ("projects", "tray.full.fill"),
        ("calculator", "function"),
        ("estimate", "doc.text.fill"),
    ]

    private func featureTitle(_ key: String) -> String {
        switch key {
        case "tile": return locale.t("ars_f_tile")
        case "wallpaper": return locale.t("ars_f_wallpaper")
        case "grout": return locale.t("ars_f_grout")
        case "projects": return locale.t("ars_f_projects")
        case "calculator": return locale.t("ars_f_calculator")
        default: return locale.t("ars_f_estimate")
        }
    }

    private func money(_ n: Int, _ currency: String) -> String {
        "\(String(n).formattedSom) \(currency == "UZS" ? "so'm" : currency)"
    }

    var body: some View {
        List {
            Section {
                VStack(alignment: .leading, spacing: 6) {
                    Text(locale.t("ars_title")).font(.title2.bold())
                    Text(locale.t("ars_subtitle")).font(.subheadline).foregroundStyle(Color.textSecondary)
                }
                .padding(.vertical, 4)
            }

            Section {
                HStack(spacing: 10) {
                    Image(systemName: studio.isPro ? "checkmark.seal.fill" : "lock.fill")
                        .foregroundStyle(studio.isPro ? Color.appSuccess : Color.textSecondary)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(studio.isPro ? locale.t("ars_active") : locale.t("ars_inactive")).font(.headline)
                        if studio.isPro, let d = studio.expiryDate {
                            Text(locale.tf("ars_active_until", d.formatted(date: .abbreviated, time: .omitted)))
                                .font(.caption).foregroundStyle(Color.textSecondary)
                            if studio.entitlement?.canceled == true {
                                Text(locale.t("ars_canceled_note")).font(.caption).foregroundStyle(Color.appWarning)
                            }
                        }
                    }
                }
            }

            // PRO vositalari FAQAT obuna faol (va tarifda "tile" bor) bo'lsa chiziladi — aks holda umuman ko'rinmaydi.
            if studio.has("tile") {
                Section {
                    Button { showTiles = true } label: {
                        Label(locale.t("tls_open"), systemImage: "square.grid.3x3.fill")
                    }
                    Label(locale.t("tls_wallpaper_soon"), systemImage: "rectangle.split.3x1.fill")
                        .foregroundStyle(Color.textSecondary)
                }
            }

            Section(locale.t("ars_free_title")) {
                Label(locale.t("ars_free_item"), systemImage: "chair.lounge.fill")
            }

            Section(locale.t("ars_pro_title")) {
                ForEach(proFeatures, id: \.key) { f in
                    Label(featureTitle(f.key), systemImage: f.icon)
                }
            }

            Section {
                if studio.plans.isEmpty {
                    Text(locale.t("ars_no_plans")).foregroundStyle(Color.textSecondary)
                }
                ForEach(studio.plans) { plan in
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(plan.name).font(.subheadline.bold())
                            Text(plan.billingPeriod == "year" ? locale.t("ars_per_year") : locale.t("ars_per_month"))
                                .font(.caption).foregroundStyle(Color.textSecondary)
                        }
                        Spacer()
                        VStack(alignment: .trailing, spacing: 2) {
                            Text(money(plan.effectivePrice, plan.currency)).font(.subheadline.bold())
                            if plan.discountActive {
                                Text(money(plan.price, plan.currency))
                                    .font(.caption).strikethrough().foregroundStyle(Color.textSecondary)
                            }
                        }
                    }
                }
            } header: {
                Text(locale.t("ars_plans"))
            } footer: {
                if !studio.isPro { Text(locale.t("ars_how_to")) }
            }

            if !studio.isPro, let url = URL(string: "https://t.me/Vida_robot") {
                Section {
                    Link(destination: url) {
                        Label(locale.t("ars_contact"), systemImage: "paperplane.fill")
                    }
                }
            }
        }
        .navigationTitle(locale.t("ars_title"))
        .navigationBarTitleDisplayMode(.inline)
        .fullScreenCover(isPresented: $showTiles) {
            if studio.has("tile") { TileStudioView().environmentObject(locale) }
        }
        .task {
            await studio.refresh(isAuthenticated: auth.isAuthenticated)
            await studio.loadPlans()
        }
        .refreshable {
            await studio.refresh(isAuthenticated: auth.isAuthenticated)
            await studio.loadPlans()
        }
    }
}
