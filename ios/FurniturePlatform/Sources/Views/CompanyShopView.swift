import SwiftUI

/// Firma do'kon sahifasi (marketplace uslubida) — mahsulot sahifasidan firma
/// nomiga bosilganda ochiladi: tavsif, ishonch darajasi, boshqa mahsulotlari
/// va mijoz sharhlari (web'dagi `Shop.jsx` bilan bir xil endpointlar).
struct CompanyShopView: View {
    let companySlug: String

    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var locale: LocaleStore
    @State private var company: Company?
    @State private var products: [Product] = []
    @State private var productsLoaded = false
    @State private var productsFailed = false
    @State private var sortMode = "default"
    @State private var category = ""
    @State private var descOpen = false
    @State private var dialog: ShopDialog?
    @State private var copiedToast = false
    @State private var reviews: [Review] = []
    @State private var errorMessage: String?
    @State private var rating = 5
    @State private var comment = ""
    @State private var submitBusy = false
    @State private var submitMessage: String?
    // UGC moderatsiya (Apple 1.2): shikoyat va bloklash.
    @State private var reportTarget: Review?
    @State private var blockTarget: Review?
    @State private var ugcMessage: String?

    var body: some View {
        ScrollView {
            if let company {
                VStack(alignment: .leading, spacing: 20) {
                    header(company)
                    productsSection
                    reviewsSection
                    if auth.isAuthenticated {
                        if company.canReview == true {
                            reviewForm(company)
                        } else {
                            Text(locale.t("shop_review_locked"))
                                .font(.caption)
                                .foregroundStyle(Color.textSecondary)
                                .padding(.horizontal)
                        }
                    }
                }
                .padding(.bottom, 24)
            } else if let errorMessage {
                Text(errorMessage).foregroundStyle(Color.appError).padding()
            } else {
                ProgressView().padding(.top, 60)
            }
        }
        .navigationTitle(company?.name ?? locale.t("shop_title_fallback"))
        .navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    /// Pastdan ochiladigan izoh oynalari (tasdiq belgisi, manzil, yetkazib berish).
    enum ShopDialog: Identifiable {
        case verified, address, delivery
        var id: Int { hashValue }
    }

    private func deliveryText(_ company: Company) -> String {
        guard let d = company.delivery else { return locale.t("shop_delivery_negotiable") }
        let hasDays = d.minDays > 0 && d.maxDays > 0
        let days = d.minDays == d.maxDays ? "\(d.minDays)" : "\(d.minDays)–\(d.maxDays)"
        if d.free {
            return hasDays ? "\(locale.t("shop_delivery_free")) · \(days)" : locale.t("shop_delivery_free")
        }
        if d.price <= 0 { return locale.t("shop_delivery_negotiable") }
        let price = "\(Int(d.price.rounded())) so'm"
        return hasDays ? "\(price) · \(days)" : price
    }

    private func deliveryHasDetail(_ company: Company) -> Bool {
        guard let d = company.delivery else { return false }
        return d.free || d.price > 0
    }

    private func infoRow(icon: String, label: String, value: String, action: (() -> Void)?) -> some View {
        let content = HStack(spacing: 10) {
            Image(systemName: icon).foregroundStyle(Color.textSecondary).frame(width: 22)
            VStack(alignment: .leading, spacing: 1) {
                Text(label).font(.caption).foregroundStyle(Color.textSecondary)
                Text(value).font(.subheadline).foregroundStyle(Color.textPrimary)
                    .lineLimit(2).multilineTextAlignment(.leading)
            }
            Spacer(minLength: 4)
            if action != nil { Image(systemName: "chevron.right").font(.caption).foregroundStyle(Color.textSecondary) }
        }
        .frame(minHeight: 48)
        .contentShape(Rectangle())
        return Group {
            if let action { Button(action: action) { content }.buttonStyle(.plain) } else { content }
        }
    }

    private func statCell(_ value: String, _ label: String) -> some View {
        VStack(spacing: 2) {
            Text(value).font(.headline).foregroundStyle(Color.brandDeep).multilineTextAlignment(.center)
            Text(label).font(.caption2).foregroundStyle(Color.textSecondary).multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 10).padding(.horizontal, 4)
        .background(Color.appBackgroundAlt)
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
    }

    private func header(_ company: Company) -> some View {
        let isNew = company.isNewSeller ?? ((company.tier?.reviewCount ?? 0) == 0)
        var stats: [(String, String)] = []
        if let n = company.productCount { stats.append(("\(n)", locale.t("shop_stat_products"))) }
        if let y = company.joinedYear { stats.append(("\(y)", locale.t("shop_stat_since"))) }
        let addressShort = company.publicAddress?.short ?? company.address
        let addressFull = company.publicAddress?.full ?? company.address
        return VStack(alignment: .leading, spacing: 0) {
            // Muqova + logotip (logotip muqovaning pastki chetini qisman yopadi).
            ZStack(alignment: .bottomLeading) {
                LinearGradient(colors: [Color(red: 0x0D / 255, green: 0x4B / 255, blue: 0x33 / 255), Color(red: 0x07 / 255, green: 0x3B / 255, blue: 0x29 / 255)],
                               startPoint: .topLeading, endPoint: .bottomTrailing)
                    .frame(height: 84)
                CachedAsyncImage(url: URL(string: company.logoUrl ?? "")) { phase in
                    if let image = phase.image {
                        image.resizable().aspectRatio(contentMode: .fill)
                    } else {
                        ZStack {
                            Color(red: 0xDF / 255, green: 0xF1 / 255, blue: 0xE4 / 255)
                            Text(String(company.name.trimmingCharacters(in: .whitespaces).prefix(2)).uppercased())
                                .font(.title2).bold().foregroundStyle(Color.brandDeep)
                        }
                    }
                }
                .frame(width: 72, height: 72)
                .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(Color.white, lineWidth: 4))
                .padding(.leading, 16)
                .offset(y: 36)
            }
            .padding(.bottom, 36)

            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 4) {
                    Text(company.name).font(.title2).bold()
                    if company.isVerified == true {
                        Button { dialog = .verified } label: {
                            Image(systemName: "checkmark.seal.fill").foregroundStyle(Color.appSuccess)
                                .frame(width: 44, height: 44)
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(locale.t("shop_verified_title"))
                    }
                }
                if isNew {
                    Text(locale.t("shop_new_seller")).font(.footnote).foregroundStyle(Color.textSecondary)
                } else if let rating = company.tier?.rating {
                    Label("\(String(format: "%.1f", rating)) · \(company.tier?.reviewCount ?? 0) \(locale.t("shop_reviews_count"))",
                          systemImage: "star.fill")
                        .font(.footnote).foregroundStyle(Color.textSecondary)
                }
                if let description = company.description, !description.isEmpty {
                    Text(description).font(.subheadline)
                        .lineLimit(descOpen ? nil : 3)
                    if description.count > 140 {
                        Button(descOpen ? locale.t("shop_less") : locale.t("shop_more")) { descOpen.toggle() }
                            .font(.subheadline).bold()
                    }
                }
                if !stats.isEmpty {
                    HStack(spacing: 8) {
                        ForEach(Array(stats.enumerated()), id: \.offset) { _, st in statCell(st.0, st.1) }
                    }
                }
                ServiceAreasGrid(areas: (company.serviceAreas?.isEmpty == false)
                    ? company.serviceAreas!
                    : [company.viloyatDisplay].compactMap { $0 }.filter { !$0.isEmpty })
                if let addressShort, !addressShort.isEmpty {
                    infoRow(icon: "mappin.and.ellipse", label: locale.t("shop_address_label"), value: addressShort) {
                        dialog = .address
                    }
                }
                if let c = company.publicAddress?.coordinates {
                    ShopMapView(lat: c.lat, lng: c.lng)
                }
                infoRow(
                    icon: "shippingbox", label: locale.t("shop_delivery_label"), value: deliveryText(company),
                    action: deliveryHasDetail(company) ? { dialog = .delivery } : nil
                )
                if !company.socialLinks.isEmpty {
                    SocialLinksRow(links: company.socialLinks)
                }
            }
            .padding(.horizontal, 16).padding(.bottom, 16)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.appCard)
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(Color.appBorder, lineWidth: 1))
        .padding(.horizontal, 12)
        .sheet(item: $dialog) { which in
            ShopInfoSheet(
                title: sheetTitle(which),
                text: sheetText(which, company: company, address: addressFull),
                copyText: which == .address ? addressFull : nil,
                onCopied: { copiedToast = true }
            )
            .presentationDetents([.medium])
        }
        .alert(locale.t("shop_address_copied"), isPresented: $copiedToast) { Button("OK") {} }
    }

    private func sheetTitle(_ d: ShopDialog) -> String {
        switch d {
        case .verified: return locale.t("shop_verified_title")
        case .address: return locale.t("shop_address_label")
        case .delivery: return locale.t("shop_delivery_label")
        }
    }

    private func sheetText(_ d: ShopDialog, company: Company, address: String?) -> String {
        switch d {
        case .verified: return locale.t("shop_verified_text")
        case .address: return address ?? ""
        case .delivery: return "\(deliveryText(company))\n\n\(locale.t("shop_delivery_note"))"
        }
    }

    private var categories: [(slug: String, name: String)] {
        var seen = Set<String>()
        var out: [(String, String)] = []
        for p in products {
            guard let slug = p.categorySlug, !slug.isEmpty, seen.insert(slug).inserted else { continue }
            out.append((slug, p.categoryName ?? slug))
        }
        return out
    }

    private var shownProducts: [Product] {
        var list = products.filter { category.isEmpty || $0.categorySlug == category }
        if sortMode != "default" {
            list.sort { a, b in
                guard let x = a.displayPricing?.finalPrice else { return false }
                guard let y = b.displayPricing?.finalPrice else { return true }
                return sortMode == "price_asc" ? x < y : x > y
            }
        }
        return list
    }

    private var productsSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("\(locale.t("shop_products")) (\(shownProducts.count))").font(.headline)
                Spacer()
                Menu {
                    Button(locale.t("shop_sort_default")) { sortMode = "default" }
                    Button(locale.t("shop_sort_cheap")) { sortMode = "price_asc" }
                    Button(locale.t("shop_sort_expensive")) { sortMode = "price_desc" }
                } label: {
                    Image(systemName: "arrow.up.arrow.down").frame(width: 44, height: 44)
                }
            }
            .padding(.horizontal)
            if categories.count > 1 {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach([("", locale.t("shop_all"))] + categories.map { ($0.slug, $0.name) }, id: \.0) { slug, name in
                            Button { category = slug } label: {
                                Text(name).font(.subheadline).bold()
                                    .padding(.horizontal, 14).frame(minHeight: 44)
                                    .background(category == slug ? Color.brandDeep : Color.appCard)
                                    .foregroundStyle(category == slug ? Color.brandPrimary : Color.textPrimary)
                                    .clipShape(Capsule())
                                    .overlay(Capsule().stroke(Color.appBorder, lineWidth: 1))
                            }
                            .buttonStyle(.plain)
                        }
                    }
                    .padding(.horizontal)
                }
            }
            if productsFailed {
                VStack(spacing: 8) {
                    Text(locale.t("shop_load_failed")).font(.caption).foregroundStyle(Color.textSecondary)
                    Button(locale.t("shop_retry")) { Task { await loadProducts() } }
                }
                .frame(maxWidth: .infinity).padding()
            } else if !productsLoaded {
                ProgressView().frame(maxWidth: .infinity).padding()
            } else if products.isEmpty {
                Text(locale.t("shop_empty_store")).font(.caption).foregroundStyle(Color.textSecondary).padding(.horizontal)
            } else if shownProducts.isEmpty {
                VStack(spacing: 8) {
                    Text(locale.t("shop_no_match")).font(.caption).foregroundStyle(Color.textSecondary)
                    Button(locale.t("shop_clear_filter")) { category = "" }
                }
                .frame(maxWidth: .infinity).padding()
            } else {
                LazyVGrid(columns: [GridItem(.flexible(), spacing: 12), GridItem(.flexible())], spacing: 12) {
                    ForEach(shownProducts) { product in
                        NavigationLink(destination: ProductDetailView(productId: product.id)) {
                            ProductCardView(product: product, showCompany: false)
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding(.horizontal)
            }
        }
    }

    private var reviewsSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("\(locale.t("shop_reviews_prefix"))\(reviews.count)\(locale.t("shop_reviews_suffix"))").font(.headline).padding(.horizontal)
            if reviews.isEmpty {
                Text(locale.t("shop_no_reviews")).font(.caption).foregroundStyle(Color.textSecondary).padding(.horizontal)
            } else {
                VStack(spacing: 8) {
                    ForEach(reviews) { r in
                        VStack(alignment: .leading, spacing: 4) {
                            HStack {
                                Text(r.customerName?.isEmpty == false ? r.customerName! : locale.t("shop_anonymous_customer")).font(.subheadline).bold()
                                Spacer()
                                Text(String(repeating: "⭐", count: r.rating)).font(.caption)
                                Menu {
                                    Button(role: .destructive) { startReport(r) } label: {
                                        Label(locale.t("review_report"), systemImage: "flag")
                                    }
                                    Button(role: .destructive) { startBlock(r) } label: {
                                        Label(locale.t("review_block_user"), systemImage: "hand.raised")
                                    }
                                } label: {
                                    Image(systemName: "ellipsis").padding(.leading, 6).foregroundStyle(Color.textSecondary)
                                }
                            }
                            if let comment = r.comment, !comment.isEmpty {
                                Text(comment).font(.caption).foregroundStyle(Color.textSecondary)
                            }
                        }
                        .padding()
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Color(.secondarySystemBackground))
                        .clipShape(RoundedRectangle(cornerRadius: 12))
                    }
                }
                .padding(.horizontal)
            }
        }
        .confirmationDialog(
            locale.t("review_report_title"),
            isPresented: Binding(get: { reportTarget != nil }, set: { if !$0 { reportTarget = nil } }),
            titleVisibility: .visible
        ) {
            ForEach([
                ("spam", "review_reason_spam"), ("abusive", "review_reason_abusive"),
                ("inappropriate", "review_reason_inappropriate"), ("false", "review_reason_false"),
                ("other", "review_reason_other"),
            ], id: \.0) { reason, key in
                Button(locale.t(key)) {
                    if let target = reportTarget { Task { await sendReport(target, reason: reason) } }
                }
            }
            Button(locale.t("common_close"), role: .cancel) {}
        }
        .alert(
            locale.t("review_block_user"),
            isPresented: Binding(get: { blockTarget != nil }, set: { if !$0 { blockTarget = nil } })
        ) {
            Button(locale.t("review_block_user"), role: .destructive) {
                if let target = blockTarget { Task { await block(target) } }
            }
            Button(locale.t("common_close"), role: .cancel) {}
        } message: {
            Text(locale.t("review_block_confirm"))
        }
        .alert(
            "",
            isPresented: Binding(get: { ugcMessage != nil }, set: { if !$0 { ugcMessage = nil } })
        ) {
            Button("OK") {}
        } message: {
            Text(ugcMessage ?? "")
        }
    }

    private func startReport(_ r: Review) {
        guard auth.isAuthenticated else { ugcMessage = locale.t("checkout_login_required"); return }
        reportTarget = r
    }

    private func startBlock(_ r: Review) {
        guard auth.isAuthenticated else { ugcMessage = locale.t("checkout_login_required"); return }
        blockTarget = r
    }

    private func sendReport(_ r: Review, reason: String) async {
        struct Body: Encodable { let reason: String }
        struct Resp: Decodable { let detail: String? }
        do {
            let _: Resp = try await APIClient.shared.post("/reviews/\(r.id)/report/", body: Body(reason: reason), auth: true)
            ugcMessage = locale.t("review_reported")
        } catch {
            ugcMessage = error.userMessage
        }
    }

    private func block(_ r: Review) async {
        guard let author = r.authorId else { return }
        struct Body: Encodable { let user: String }
        struct Resp: Decodable { let detail: String? }
        do {
            let _: Resp = try await APIClient.shared.post("/blocks/", body: Body(user: author), auth: true)
            reviews.removeAll { $0.authorId == author }
            ugcMessage = locale.t("review_blocked")
        } catch {
            ugcMessage = error.userMessage
        }
    }

    private func reviewForm(_ company: Company) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(locale.t("shop_leave_review")).font(.headline)
            Picker(locale.t("shop_leave_review"), selection: $rating) {
                ForEach([5, 4, 3, 2, 1], id: \.self) { n in
                    Text("\(String(repeating: "⭐", count: n)) (\(n))").tag(n)
                }
            }
            .pickerStyle(.menu)
            TextField(locale.t("shop_comment_label"), text: $comment, axis: .vertical)
                .lineLimit(3, reservesSpace: true)
                .textFieldStyle(.roundedBorder)
            if let submitMessage {
                Text(submitMessage).font(.caption).foregroundStyle(Color.textSecondary)
            }
            Button {
                Task { await submitReview(company) }
            } label: {
                if submitBusy { ProgressView() } else { Text(locale.t("shop_leave_review")).bold() }
            }
            .frame(maxWidth: .infinity)
            .padding()
            .background(Color.brandDeep)
            .foregroundStyle(Color.white)
            .clipShape(RoundedRectangle(cornerRadius: 12))
            .disabled(submitBusy)
            Text(locale.t("shop_review_locked"))
                .font(.caption2).foregroundStyle(Color.textSecondary)
        }
        .padding()
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.secondarySystemBackground))
        .clipShape(RoundedRectangle(cornerRadius: 14))
        .padding(.horizontal)
    }

    private func load() async {
        do {
            async let companyResult: Company = APIClient.shared.getCached(
                "/companies/\(companySlug)/", auth: auth.isAuthenticated,
                onRefresh: { fresh in company = fresh }
            )
            async let reviewsResult: Paginated<Review> = APIClient.shared.getCached(
                "/reviews/?company=\(companySlug)", auth: auth.isAuthenticated,
                onRefresh: { page in reviews = page.results }
            )
            let (c, r) = try await (companyResult, reviewsResult)
            company = c
            reviews = r.results
        } catch {
            errorMessage = error.userMessage
        }
        await loadProducts()
    }

    /// Saralash butun natijaga qo'llanishi uchun barcha sahifalar yuklanadi
    /// (do'konda mahsulotlar soni kichik; xavfsizlik uchun 10 sahifa chegarasi).
    private func loadProducts() async {
        productsFailed = false
        do {
            var all: [Product] = []
            var path: String? = "/products/?company=\(companySlug)"
            var guardCount = 0
            while let current = path, guardCount < 10 {
                let page: Paginated<Product> = try await APIClient.shared.get(current, auth: auth.isAuthenticated)
                all.append(contentsOf: page.results)
                if let next = page.next, let range = next.range(of: "/api/v1") {
                    path = String(next[range.upperBound...])
                } else {
                    path = nil
                }
                guardCount += 1
            }
            products = all
            productsLoaded = true
        } catch {
            productsFailed = true
        }
    }

    private func submitReview(_ company: Company) async {
        submitBusy = true
        submitMessage = nil
        struct Body: Encodable { let company: String; let rating: Int; let comment: String }
        do {
            let _: Review = try await APIClient.shared.post(
                "/reviews/", body: Body(company: company.id, rating: rating, comment: comment)
            )
            submitMessage = locale.t("shop_review_thanks")
            comment = ""
            await load()
        } catch {
            submitMessage = error.userMessage
        }
        submitBusy = false
    }
}

private struct ShopInfoSheet: View {
    let title: String
    let text: String
    var copyText: String?
    var onCopied: () -> Void = {}
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text(title).font(.title3).bold()
                Text(text).font(.body).textSelection(.enabled)
                HStack(spacing: 10) {
                    if let copyText {
                        Button {
                            UIPasteboard.general.string = copyText
                            dismiss()
                            onCopied()
                        } label: {
                            Label(locale.t("shop_copy"), systemImage: "doc.on.doc")
                        }
                        .buttonStyle(.bordered)
                    }
                    Button(locale.t("shop_understood")) { dismiss() }
                        .buttonStyle(.borderedProminent)
                }
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

private struct TierBadge: View {
    let tier: CompanyTier

    var body: some View {
        HStack(spacing: 6) {
            Text(tier.label)
                .font(.caption2).bold()
                .padding(.horizontal, 8).padding(.vertical, 3)
                .background(Color(hex: tier.color)?.opacity(0.2) ?? Color.gray.opacity(0.2))
                .foregroundStyle(Color(hex: tier.color) ?? .gray)
                .clipShape(Capsule())
            if let rating = tier.rating {
                Text("⭐ \(String(format: "%.1f", rating)) (\(tier.reviewCount))")
                    .font(.caption2).foregroundStyle(Color.textSecondary)
            }
        }
    }
}

private extension Color {
    init?(hex: String) {
        guard let uiColor = UIColor(hex: hex) else { return nil }
        self.init(uiColor: uiColor)
    }
}
