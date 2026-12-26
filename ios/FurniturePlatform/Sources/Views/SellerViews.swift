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
    @State private var payment = Payment.cash
    @State private var months = 6
    @State private var rates = InstallmentRates.empty
    @State private var busy = false
    @State private var errorMessage: String?

    enum Payment { case cash, installment }

    init(product: SellerCatalogItem, initialVariantId: String? = nil, initialQuantity: Int = 1, onSent: @escaping () -> Void) {
        self.product = product
        self.onSent = onSent
        let start = product.variants.first { $0.id == initialVariantId }?.id ?? product.variants.first?.id ?? ""
        _variantId = State(initialValue: start)
        _quantity = State(initialValue: max(1, min(99, initialQuantity)))
    }

    private var variant: SellerCatalogItem.Variant? { product.variants.first { $0.id == variantId } }
    private var unitPrice: Double { variant?.price ?? 0 }
    private var cashTotal: Double { unitPrice * Double(quantity) }
    private var uzum: ProviderRates? { rates.uzum }
    private var installmentOK: Bool { rates.uzumAvailable && (uzum?.terms[months] != nil) }
    private var quote: InstallmentQuote? { uzum?.quote(price: cashTotal, months: months) }
    private var canSubmit: Bool {
        !busy && variant != nil && phone.filter(\.isNumber).count >= 9
            && (payment == .cash || installmentOK)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text(product.name).font(.headline)
                    Text(product.companyName).font(.caption).foregroundStyle(Color.textSecondary)
                }
                Section(locale.t("sel_variant")) {
                    Picker(locale.t("sel_variant"), selection: $variantId) {
                        ForEach(product.variants) { v in
                            Text("\(v.name) · \(String(format: "%.0f", v.price).formattedSom) so'm · \(locale.tf("sel_in_stock", v.inStock))")
                                .tag(v.id)
                        }
                    }
                    .pickerStyle(.menu)
                    Stepper("\(locale.t("sel_quantity")): \(quantity)", value: $quantity, in: 1...99)
                }
                Section(locale.t("sel_customer_phone")) {
                    TextField("+998 90 123 45 67", text: $phone)
                        .keyboardType(.phonePad)
                        .textContentType(.telephoneNumber)
                    Toggle(locale.t("sel_pickup"), isOn: $pickup).tint(Color.brand)
                }
                Section(locale.t("sel_payment")) {
                    Picker(locale.t("sel_payment"), selection: $payment) {
                        Text(locale.t("sel_cash")).tag(Payment.cash)
                        Text(locale.t("sel_installment")).tag(Payment.installment)
                    }
                    .pickerStyle(.segmented)

                    HStack {
                        Text(locale.t("sel_total")).foregroundStyle(Color.textSecondary)
                        Spacer()
                        Text("\(String(format: "%.0f", cashTotal).formattedSom) so'm").bold()
                    }
                    if payment == .installment {
                        if installmentOK {
                            Picker(locale.t("sel_months"), selection: $months) {
                                ForEach(uzum?.months ?? [], id: \.self) { Text("\($0)").tag($0) }
                            }
                            .pickerStyle(.segmented)
                            if let q = quote {
                                HStack {
                                    Text(locale.t("sel_est_total")).foregroundStyle(Color.textSecondary)
                                    Spacer()
                                    Text("\(String(q.total).formattedSom) so'm").bold()
                                }
                                HStack {
                                    Text(locale.t("sel_est_monthly")).foregroundStyle(Color.textSecondary)
                                    Spacer()
                                    Text("\(String(q.monthly).formattedSom) so'm").bold()
                                }
                            }
                        } else {
                            Text(locale.t("sel_installment_unavailable")).foregroundStyle(Color.textSecondary)
                        }
                    }
                }
                Section {
                    Text(locale.t("sel_confirm_note")).font(.footnote).foregroundStyle(Color.textSecondary)
                }
                Section {
                    Button(action: submit) {
                        if busy { ProgressView().frame(maxWidth: .infinity) }
                        else { Text(locale.t("sel_submit")).bold().frame(maxWidth: .infinity) }
                    }
                    .disabled(!canSubmit)
                    .listRowBackground(canSubmit ? Color.brand : Color.disabledBackground)
                    .foregroundStyle(canSubmit ? Color.white : Color.textDisabled)
                }
            }
            .navigationTitle(locale.t("sel_sell"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(locale.t("sel_cancel")) { dismiss() }
                }
            }
            .errorAlert(message: $errorMessage, title: locale.t("error_title"))
            .task {
                if let r = await InstallmentRates.load() {
                    rates = r
                    if let first = r.uzum?.months.first, r.uzum?.terms[months] == nil { months = first }
                }
            }
        }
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
            paymentMethod: payment == .cash ? "cash" : "installment",
            installmentProvider: payment == .installment ? "uzum" : nil,
            installmentMonths: payment == .installment ? months : nil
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
