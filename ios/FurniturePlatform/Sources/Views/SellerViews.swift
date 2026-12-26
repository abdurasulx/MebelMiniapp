import SwiftUI

/// Sotuvchi paneli (lavozim `sotuvchi`): bozordagi barcha sotuvdagi mebellar va
/// omborda qolgan miqdori, mijoz nomidan naqd yoki nasiyaga buyurtma kiritish
/// (backend: `/seller/catalog/`, `/seller/orders/`). Buyurtmani mijoz o'z
/// ilovasida tasdiqlaydi, keyin firma qabul qiladi; nasiyada shartnomani ham
/// mijozning o'zi imzolaydi (ombor chiqimini sotuvchi qila olmaydi).

struct SellerCatalogItem: Decodable, Identifiable {
    struct Variant: Decodable, Identifiable {
        let id: String
        let name: String
        let basePrice: String
        let width: String
        let height: String
        let depth: String
        let inStock: Int
        let unitPrice: String?
        /// 1 dona narxi (standart o'lchamda, chegirma bilan) — backend hisoblaydi; bo'lmasa
        /// narx(m³) x en x bo'y x chuqurlik formulasi bilan taxminan.
        var price: Double {
            if let u = unitPrice, let v = Double(u) { return v }
            return (Double(basePrice) ?? 0) * (Double(width) ?? 1) * (Double(height) ?? 1) * (Double(depth) ?? 1)
        }
    }
    let id: String
    let name: String
    let companyId: String
    let companyName: String
    let image: String?
    let variants: [Variant]
    let inStockTotal: Int?

    var stock: Int { inStockTotal ?? variants.reduce(0) { $0 + $1.inStock } }
    var minPrice: Double { variants.map(\.price).filter { $0 > 0 }.min() ?? 0 }
}

struct SellerHomeView: View {
    @EnvironmentObject private var locale: LocaleStore
    @EnvironmentObject private var auth: AuthStore

    @State private var items: [SellerCatalogItem] = []
    @State private var query = ""
    @State private var inStockOnly = false
    @State private var isLoading = false
    @State private var errorMessage: String?
    @State private var saleProduct: SellerCatalogItem?
    @State private var saleVariantId: String?
    @State private var saleQuantity = 1
    @State private var sentBanner = false
    // AR: bitta yoki bir nechta mahsulotni xonada ko'rsatish
    @State private var selecting = false
    @State private var selectedIds: Set<String> = []
    @State private var arModels: [ARModelItem] = []
    @State private var showAR = false
    @State private var arBusy = false

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Toggle(locale.t("sel_in_stock_only"), isOn: $inStockOnly)
                        .tint(Color.brand)
                }
                Section {
                    if isLoading && items.isEmpty {
                        ProgressView().frame(maxWidth: .infinity)
                    } else if items.isEmpty {
                        Text(locale.t("sel_empty")).foregroundStyle(Color.textSecondary)
                    }
                    ForEach(items) { item in
                        if selecting {
                            row(item)
                        } else {
                            // Marketplace'dagi kabi to'liq mahsulot sahifasi (mijozga ko'rsatish uchun).
                            NavigationLink {
                                ProductDetailView(productId: item.id) { variantId, qty in
                                    saleVariantId = variantId
                                    saleQuantity = qty
                                    saleProduct = item
                                }
                            } label: {
                                row(item)
                            }
                        }
                    }
                }
            }
            .navigationTitle(locale.t("sel_panel_tab"))
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button(selecting ? locale.t("sel_cancel") : locale.t("sel_select")) {
                        selecting.toggle()
                        selectedIds.removeAll()
                    }
                }
            }
            .safeAreaInset(edge: .bottom) {
                if selecting && !selectedIds.isEmpty {
                    Button { Task { await openAR(ids: Array(selectedIds)) } } label: {
                        HStack {
                            if arBusy { ProgressView().tint(.white) }
                            Image(systemName: "arkit")
                            Text(locale.tf("sel_show_ar_n", selectedIds.count)).bold()
                        }
                        .frame(maxWidth: .infinity).padding()
                        .background(Color.brand).foregroundStyle(.white)
                        .clipShape(RoundedRectangle(cornerRadius: 14))
                    }
                    .disabled(arBusy)
                    .padding(.horizontal).padding(.bottom, 8)
                    .background(.bar)
                }
            }
            .fullScreenCover(isPresented: $showAR) {
                MultiARPlacementView(models: arModels)
                    .environmentObject(locale)
            }
            .searchable(text: $query, prompt: locale.t("sel_search"))
            .onSubmit(of: .search) { Task { await load() } }
            .onChange(of: inStockOnly) { _, _ in Task { await load() } }
            .onChange(of: query) { _, new in if new.isEmpty { Task { await load() } } }
            .task { await load() }
            .refreshable { await load() }
            .errorAlert(message: $errorMessage, title: locale.t("error_title"))
            .sheet(item: $saleProduct) { product in
                SellerSaleSheet(product: product, initialVariantId: saleVariantId, initialQuantity: saleQuantity) {
                    saleProduct = nil
                    saleVariantId = nil
                    saleQuantity = 1
                    sentBanner = true
                }
                .environmentObject(locale)
            }
            .alert(locale.t("sel_sent"), isPresented: $sentBanner) {
                Button("OK", role: .cancel) {}
            }
        }
    }

    private func row(_ item: SellerCatalogItem) -> some View {
        HStack(spacing: 12) {
            if selecting {
                Image(systemName: selectedIds.contains(item.id) ? "checkmark.circle.fill" : "circle")
                    .font(.title3)
                    .foregroundStyle(selectedIds.contains(item.id) ? Color.brand : Color.textDisabled)
            }
            SellerThumbnail(productId: item.id, initialURL: item.image)
                .frame(width: 64, height: 64)
                .clipShape(RoundedRectangle(cornerRadius: 12))

            VStack(alignment: .leading, spacing: 3) {
                Text(item.name).font(.subheadline.bold()).foregroundStyle(Color.textPrimary).lineLimit(2)
                Text(item.companyName).font(.caption).foregroundStyle(Color.textSecondary)
                Text(item.stock > 0 ? locale.tf("sel_in_stock", item.stock) : locale.t("sel_made_to_order"))
                    .font(.caption2.weight(.semibold))
                    .foregroundStyle(item.stock > 0 ? Color.appSuccess : Color.textSecondary)
                if item.minPrice > 0 {
                    Text(locale.tf("sel_price_from", String(format: "%.0f", item.minPrice).formattedSom))
                        .font(.footnote.weight(.semibold)).foregroundStyle(Color.textPrimary)
                }
            }
            .contentShape(Rectangle())
            Spacer(minLength: 0)
            if !selecting {
                VStack(spacing: 8) {
                    Button { saleVariantId = nil; saleQuantity = 1; saleProduct = item } label: {
                        Text(locale.t("sel_sell"))
                            .font(.footnote.bold())
                            .padding(.horizontal, 14).padding(.vertical, 7)
                            .background(Color.brand).foregroundStyle(.white)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.borderless)
                    Button { Task { await openAR(ids: [item.id]) } } label: {
                        Label("AR", systemImage: "arkit")
                            .font(.footnote.bold())
                            .padding(.horizontal, 14).padding(.vertical, 7)
                            .background(Color.appBackgroundAlt).foregroundStyle(Color.brand)
                            .clipShape(Capsule())
                    }
                    .buttonStyle(.borderless)
                }
            }
        }
        .contentShape(Rectangle())
        .onTapGesture {
            if selecting {
                if selectedIds.contains(item.id) { selectedIds.remove(item.id) } else { selectedIds.insert(item.id) }
            }
        }
    }

    /// Tanlangan mahsulotlarning to'liq ma'lumotini olib, tayyor USDZ modeli borlarini AR'ga beradi.
    private func openAR(ids: [String]) async {
        arBusy = true
        defer { arBusy = false }
        var models: [ARModelItem] = []
        for id in ids {
            guard let product: Product = try? await APIClient.shared.get("/products/\(id)/", auth: true) else { continue }
            let variant = product.variants.first { $0.model3d?.status == "ready" && $0.model3d?.usdzUrl != nil } ?? product.variants.first
            let model = (variant?.model3d?.status == "ready" ? variant?.model3d : nil)
                ?? product.model3d
                ?? product.variants.compactMap { $0.model3d }.first { $0.usdzUrl != nil }
            guard let urlString = model?.usdzUrl, let url = URL(string: urlString) else { continue }
            models.append(ARModelItem(
                id: product.id, title: product.nameUz, usdzURL: url,
                colorHex: variant?.colorHex,
                textureURL: variant?.textureUrl.flatMap(URL.init(string:))
            ))
        }
        if models.isEmpty {
            errorMessage = locale.t("sel_ar_unavailable")
            return
        }
        arModels = models
        showAR = true
    }

    private func load() async {
        isLoading = true
        defer { isLoading = false }
        var path = "/seller/catalog/?"
        let q = query.trimmingCharacters(in: .whitespaces)
        if !q.isEmpty, let enc = q.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) {
            path += "search=\(enc)&"
        }
        if inStockOnly { path += "in_stock=1" }
        do {
            items = try await APIClient.shared.get(path, auth: true)
        } catch {
            errorMessage = error.userMessage
        }
    }
}

// MARK: - Sotuv (buyurtma kiritish) varag'i

struct SellerSaleSheet: View {
    @EnvironmentObject private var locale: LocaleStore
    @Environment(\.dismiss) private var dismiss

    let product: SellerCatalogItem
    let onSent: () -> Void

    @State private var variantId: String
    @State private var quantity: Int
    @State private var phone = ""
    @State private var pickup = false
    @State private var installment = false
    @State private var provider = "uzum"
    @State private var months = 6
    @State private var downText = ""
    @State private var rates = InstallmentRates.empty
    @State private var busy = false
    @State private var errorMessage: String?

    init(product: SellerCatalogItem, initialVariantId: String? = nil, initialQuantity: Int = 1, onSent: @escaping () -> Void) {
        self.product = product
        self.onSent = onSent
        let start = product.variants.first { $0.id == initialVariantId }?.id ?? product.variants.first?.id ?? ""
        _variantId = State(initialValue: start)
        _quantity = State(initialValue: max(1, min(99, initialQuantity)))
    }

    // MARK: hisob-kitob
    private var variant: SellerCatalogItem.Variant? { product.variants.first { $0.id == variantId } }
    private var total: Double { (variant?.price ?? 0) * Double(quantity) }
    private var down: Double { min(max(Double(downText.filter(\.isNumber)) ?? 0, 0), total) }
    private var financed: Double { max(total - down, 0) }
    private var rate: ProviderRates? { rates.providers[provider] }
    private var providerUsable: Bool { rate?.available == true && rate?.terms[months] != nil }
    private var quote: InstallmentQuote? { rate?.quote(price: financed, months: months) }
    private var monthsList: [Int] { rate?.months.isEmpty == false ? rate!.months : rates.allMonths }
    private var canSubmit: Bool {
        !busy && variant != nil && phone.filter(\.isNumber).count >= 9
            && (!installment || (providerUsable && financed > 0 && quote != nil))
    }
    private func som(_ n: Double) -> String { "\(String(format: "%.0f", n).formattedSom) so'm" }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    productCard
                    customerCard
                    paymentCard
                    if installment { installmentCards }
                    Text(locale.t("sel_confirm_note"))
                        .font(.footnote).foregroundStyle(Color.textSecondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 4)
                }
                .padding(16)
            }
            .background(Color.appBackground)
            .navigationTitle(locale.t("sel_sell"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(locale.t("sel_cancel")) { dismiss() }
                }
            }
            .safeAreaInset(edge: .bottom) { submitBar }
            .errorAlert(message: $errorMessage, title: locale.t("error_title"))
            .task {
                if let r = await InstallmentRates.load() {
                    rates = r
                    if rate?.terms[months] == nil, let first = monthsList.first { months = first }
                }
            }
            .onChange(of: provider) { _, _ in
                if rate?.terms[months] == nil, let first = monthsList.first { months = first }
            }
        }
    }

    // MARK: kartalar
    private func card<Content: View>(@ViewBuilder _ content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12, content: content)
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.appCard)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(Color.appBorder, lineWidth: 1))
    }

    private var productCard: some View {
        card {
            HStack(spacing: 12) {
                SellerThumbnail(productId: product.id, initialURL: product.image)
                    .frame(width: 60, height: 60)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 3) {
                    Text(product.name).font(.headline).foregroundStyle(Color.textPrimary)
                    Text(product.companyName).font(.caption).foregroundStyle(Color.textSecondary)
                }
            }
            Divider()
            HStack {
                Text(locale.t("sel_variant")).foregroundStyle(Color.textSecondary)
                Spacer()
                Picker(locale.t("sel_variant"), selection: $variantId) {
                    ForEach(product.variants) { v in
                        Text("\(v.name) · \(som(v.price)) · \(locale.tf("sel_in_stock", v.inStock))").tag(v.id)
                    }
                }
                .pickerStyle(.menu).tint(Color.brand)
            }
            Stepper("\(locale.t("sel_quantity")): \(quantity)", value: $quantity, in: 1...99)
        }
    }

    private var customerCard: some View {
        card {
            Text(locale.t("sel_customer_phone")).font(.subheadline.bold())
            HStack(spacing: 10) {
                Image(systemName: "phone.fill").foregroundStyle(Color.brand)
                TextField("+998 90 123 45 67", text: $phone)
                    .keyboardType(.phonePad).textContentType(.telephoneNumber)
            }
            .padding(12)
            .background(Color.appBackgroundAlt)
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            Toggle(locale.t("sel_pickup"), isOn: $pickup).tint(Color.brand)
        }
    }

    private func seg(_ title: String, active: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(title).font(.subheadline).bold()
                .frame(maxWidth: .infinity, minHeight: 48)
                .background(active ? Color.brand : Color.appBackgroundAlt)
                .foregroundStyle(active ? Color.white : Color.brand)
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        }
        .buttonStyle(.plain)
    }

    private var paymentCard: some View {
        card {
            Text(locale.t("sel_payment")).font(.subheadline.bold())
            HStack(spacing: 8) {
                seg(locale.t("sel_cash"), active: !installment) { installment = false }
                seg(locale.t("sel_installment"), active: installment) { installment = true }
            }
            HStack {
                Text(locale.t("sel_price")).foregroundStyle(Color.textSecondary)
                Spacer()
                Text(som(total)).font(.title3.bold()).foregroundStyle(Color.textPrimary)
            }
        }
    }

    // MARK: nasiya
    private var installmentCards: some View {
        VStack(spacing: 14) {
            card {
                Text(locale.t("sel_provider")).font(.subheadline.bold())
                providerCard("uzum", "Uzum Nasiya")
                providerCard("anor", "Anorbank")
                Text(locale.t("sel_months")).font(.subheadline.bold()).padding(.top, 4)
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(monthsList, id: \.self) { m in
                            Button { months = m } label: {
                                Text("\(m) \(locale.t("cart_months"))").font(.subheadline).bold()
                                    .padding(.horizontal, 14).frame(minHeight: 44)
                                    .background(months == m ? Color.brand : Color.appBackgroundAlt)
                                    .foregroundStyle(months == m ? Color.white : Color.brand)
                                    .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
            }
            card {
                Text(locale.t("sel_down_payment")).font(.subheadline.bold())
                Text(locale.t("sel_down_hint")).font(.caption).foregroundStyle(Color.textSecondary)
                HStack {
                    TextField("0", text: $downText).keyboardType(.numberPad)
                        .onChange(of: downText) { _, v in
                            let digits = v.filter(\.isNumber)
                            let formatted = digits.isEmpty ? "" : digits.formattedSom
                            if formatted != v { downText = formatted }
                        }
                    Text("so'm").foregroundStyle(Color.textSecondary)
                }
                .padding(12)
                .background(Color.appBackgroundAlt)
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                HStack(spacing: 8) {
                    ForEach([0, 10, 20, 30, 50], id: \.self) { pct in
                        Button {
                            downText = pct == 0 ? "" : String(format: "%.0f", total * Double(pct) / 100).formattedSom
                        } label: {
                            Text(pct == 0 ? "0" : "\(pct)%").font(.footnote.bold())
                                .frame(maxWidth: .infinity, minHeight: 36)
                                .background(Color.appBackgroundAlt)
                                .foregroundStyle(Color.brand)
                                .clipShape(Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            summaryCard
        }
    }

    private func providerCard(_ code: String, _ name: String) -> some View {
        let p = rates.providers[code]
        let selected = provider == code
        let usable = p?.available == true
        return Button { if usable { provider = code } } label: {
            HStack(spacing: 12) {
                Image(systemName: selected && usable ? "largecircle.fill.circle" : "circle")
                    .foregroundStyle(usable ? Color.brand : Color.textDisabled)
                Text(name).font(.subheadline).fontWeight(.heavy).foregroundStyle(Color.textPrimary)
                Spacer()
                if !usable {
                    Text(locale.t("sel_soon")).font(.caption2)
                        .padding(.horizontal, 10).padding(.vertical, 3)
                        .background(Color.appBorder).foregroundStyle(Color.textSecondary).clipShape(Capsule())
                } else if let q = p?.quote(price: financed, months: months) {
                    Text("\(som(Double(q.monthly))) × \(months)").font(.footnote.bold()).foregroundStyle(Color.textPrimary)
                }
            }
            .padding(14)
            .background(Color.appCard)
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous)
                .stroke(selected && usable ? Color.brand : Color.appBorder, lineWidth: selected && usable ? 1.6 : 1))
            .opacity(usable ? 1 : 0.6)
        }
        .buttonStyle(.plain)
        .disabled(!usable)
    }

    private var summaryCard: some View {
        card {
            Text(locale.t("sel_for_customer")).font(.subheadline.bold())
            if providerUsable, let q = quote {
                row(locale.t("sel_price"), som(total))
                row(locale.t("sel_down_payment"), som(down))
                row(locale.t("sel_financed"), som(financed))
                Divider()
                HStack(alignment: .firstTextBaseline) {
                    Text(locale.t("sel_monthly_pay")).font(.subheadline.bold())
                    Spacer()
                    Text("\(som(Double(q.monthly))) × \(months)")
                        .font(.title3.bold()).foregroundStyle(Color.brand)
                }
                row(locale.t("sel_customer_total"), som(down + Double(q.total)))
                Text(locale.t("sel_estimate_note")).font(.caption2).foregroundStyle(Color.textSecondary)
            } else {
                Text(locale.t("sel_installment_unavailable")).foregroundStyle(Color.textSecondary)
            }
        }
    }

    private func row(_ title: String, _ value: String) -> some View {
        HStack {
            Text(title).foregroundStyle(Color.textSecondary)
            Spacer()
            Text(value).fontWeight(.semibold).foregroundStyle(Color.textPrimary)
        }
        .font(.subheadline)
    }

    private var submitBar: some View {
        Button(action: submit) {
            Group {
                if busy { ProgressView().tint(.white) } else { Text(locale.t("sel_submit")).bold() }
            }
            .frame(maxWidth: .infinity).padding()
            .background(canSubmit ? Color.brand : Color.disabledBackground)
            .foregroundStyle(canSubmit ? Color.white : Color.textDisabled)
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        }
        .disabled(!canSubmit)
        .padding(.horizontal, 16).padding(.vertical, 8)
        .background(.bar)
    }

    private func submit() {
        guard let v = variant else { return }
        busy = true
        struct Item: Encodable {
            let variant: String; let width: String; let height: String; let depth: String; let quantity: Int
        }
        struct Body: Encodable {
            let customerPhone: String
            let pickup: Bool
            let items: [Item]
            let paymentMethod: String
            let installmentProvider: String?
            let installmentMonths: Int?
        }
        struct Created: Decodable { let id: String }
        let body = Body(
            customerPhone: phone.trimmingCharacters(in: .whitespaces),
            pickup: pickup,
            items: [Item(variant: v.id, width: v.width, height: v.height, depth: v.depth, quantity: quantity)],
            paymentMethod: installment ? "installment" : "cash",
            installmentProvider: installment ? provider : nil,
            installmentMonths: installment ? months : nil
        )
        Task {
            do {
                let _: Created = try await APIClient.shared.post("/seller/orders/", body: body, auth: true)
                busy = false
                onSent()
            } catch {
                busy = false
                errorMessage = error.userMessage
            }
        }
    }
}

// MARK: - Sotuvlarim

struct SellerOrder: Decodable, Identifiable {
    struct Item: Decodable, Identifiable {
        let id: String
        let productName: String
        let variantName: String?
        let quantity: Int
    }
    let id: String
    let companyName: String
    let status: String
    let statusDisplay: String
    let totalPrice: String
    let customerConfirmed: Bool?
    let createdAt: String?
    let saleType: String?
    let items: [Item]
}

struct SellerOrdersView: View {
    @EnvironmentObject private var locale: LocaleStore
    @State private var orders: [SellerOrder] = []
    @State private var isLoading = false
    @State private var errorMessage: String?

    var body: some View {
        NavigationStack {
            List {
                if orders.isEmpty && !isLoading {
                    Text(locale.t("sel_no_orders")).foregroundStyle(Color.textSecondary)
                }
                ForEach(orders) { order in
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text("#\(order.id.prefix(8))").font(.subheadline.bold())
                            Spacer()
                            Text(locale.display("os", order.status, fallback: order.statusDisplay))
                                .font(.caption.weight(.semibold))
                                .padding(.horizontal, 8).padding(.vertical, 3)
                                .background(Color.appBackgroundAlt)
                                .clipShape(Capsule())
                        }
                        Text(order.companyName).font(.caption).foregroundStyle(Color.textSecondary)
                        ForEach(order.items) { it in
                            Text("\(it.productName)\(it.variantName.map { " (\($0))" } ?? "") ×\(it.quantity)")
                                .font(.footnote)
                        }
                        if order.customerConfirmed == false && order.status == "new" {
                            Label(locale.t("sel_awaiting_customer"), systemImage: "clock")
                                .font(.caption).foregroundStyle(Color.appWarning)
                        }
                        if order.saleType == "vida_resale" {
                            Label(locale.t("sel_installment"), systemImage: "calendar.badge.clock")
                                .font(.caption).foregroundStyle(Color.textSecondary)
                        }
                        Text("\((Double(order.totalPrice).map { String(format: "%.0f", $0) } ?? order.totalPrice).formattedSom) so'm")
                            .font(.headline)
                    }
                    .padding(.vertical, 4)
                }
            }
            .navigationTitle(locale.t("sel_sales_tab"))
            .task { await load() }
            .refreshable { await load() }
            .errorAlert(message: $errorMessage, title: locale.t("error_title"))
        }
    }

    private func load() async {
        isLoading = true
        defer { isLoading = false }
        do {
            orders = try await APIClient.shared.get("/seller/orders/", auth: true)
        } catch {
            errorMessage = error.userMessage
        }
    }
}


// MARK: - Mahsulot rasmi (zaxira bilan)

/// Katalog javobidagi rasm bo'sh yoki yuklanmasa (server hali yangilanmagan, galereya
/// bo'sh, URL bloklangan), mahsulotning to'liq sahifasi (`/products/<id>/`) dagi asosiy
/// rasmi ishlatiladi — marketplace'dagi bilan bir xil manba.
private actor SellerImageResolver {
    static let shared = SellerImageResolver()
    private var cache: [String: String] = [:]

    func url(for productId: String) async -> String? {
        if let hit = cache[productId] { return hit }
        guard let product: Product = try? await APIClient.shared.get("/products/\(productId)/", auth: true) else { return nil }
        let found = product.imageUrl ?? product.images.compactMap(\.imageUrl).first
        if let found { cache[productId] = found }
        return found
    }
}

struct SellerThumbnail: View {
    let productId: String
    let initialURL: String?
    @State private var fallbackURL: String?
    @State private var primaryFailed = false

    private var effectiveURL: String? {
        if let fallbackURL { return fallbackURL }
        return primaryFailed ? nil : initialURL
    }

    var body: some View {
        CachedAsyncImage(url: effectiveURL.flatMap(URL.init(string:))) { phase in
            if let image = phase.image {
                image.resizable().scaledToFill()
            } else {
                ZStack {
                    Color.appBackgroundAlt
                    Image(systemName: "chair.lounge").foregroundStyle(Color.textDisabled)
                }
                .task(id: phase.error != nil) {
                    // Birlamchi URL yo'q yoki yuklanmadi -> zaxira manba.
                    if initialURL == nil || phase.error != nil {
                        if phase.error != nil { primaryFailed = true }
                        if fallbackURL == nil { fallbackURL = await SellerImageResolver.shared.url(for: productId) }
                    }
                }
            }
        }
    }
}
