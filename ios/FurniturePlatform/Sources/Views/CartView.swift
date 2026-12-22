import SwiftUI

/// Savat — web `Cart.jsx` / Flutter `cart_screen.dart` bilan bir xil oqim:
/// bitta buyurtmada faqat bitta kompaniya bo'lishi shart (backend qoidasi),
/// shuning uchun checkout paytida kompaniya bo'yicha guruhlab, har biriga
/// alohida `/orders/` so'rovi yuboriladi.
struct CartView: View {
    @EnvironmentObject private var cart: CartStore
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var location: LocationStore
    @EnvironmentObject private var locale: LocaleStore

    @State private var busy = false
    @State private var errorMessage: String?
    @State private var didSucceed = false
    // Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
    // foydalanuvchi uchun backend 403 qaytaradi — qarang checkout().
    @State private var showPhoneVerify = false
    // Nasiya: server `available: true` demaguncha o'chiq ("Tez orada"). Muddatlar serverdan.
    @State private var installmentAvailable = false
    @State private var months: [Int] = []
    @State private var selectedMonths = 0

    var body: some View {
        NavigationStack {
            Group {
                if cart.items.isEmpty {
                    empty
                } else {
                    content
                }
            }
            .navigationTitle(locale.t("cart_title"))
            .task { await loadRates() }
        }
    }

    private var companyGroups: [(id: String, name: String, items: [CartItem], selectedSubtotal: Double)] {
        cart.byCompany
            .map { id, items in
                (id: id, name: items.first?.companyName ?? "", items: items,
                 selectedSubtotal: items.filter { $0.selected }.reduce(0) { $0 + $1.subtotal })
            }
            .sorted { $0.name < $1.name }
    }

    private func loadRates() async {
        struct Term: Decodable {}
        struct Provider: Decodable { let available: Bool?; let terms: [String: Term]? }
        struct Rates: Decodable { let providers: [String: Provider]? }
        guard let rates: Rates = try? await APIClient.shared.get("/installments/rates/") else { return }
        let uzum = rates.providers?["uzum"]
        let list = (uzum?.terms?.keys.compactMap { Int($0) } ?? []).sorted()
        installmentAvailable = (uzum?.available == true) && !list.isEmpty
        months = list
        if selectedMonths == 0, let first = list.first { selectedMonths = first }
    }

    private var paymentModeSection: some View {
        Section {
            HStack(spacing: 8) {
                modeButton("cash", locale.t("cart_pay_cash"), enabled: true, hint: nil)
                modeButton("installment", locale.t("cart_pay_installment"), enabled: installmentAvailable,
                           hint: installmentAvailable ? nil : locale.t("cart_installment_soon"))
            }
            .listRowInsets(EdgeInsets(top: 8, leading: 8, bottom: 8, trailing: 8))
            if cart.isInstallment {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(months, id: \.self) { m in
                            Button { selectedMonths = m } label: {
                                Text("\(m) \(locale.t("cart_months"))").font(.subheadline).bold()
                                    .padding(.horizontal, 14).frame(minHeight: 44)
                                    .background(selectedMonths == m ? Color.brand : Color.appBackgroundAlt)
                                    .foregroundStyle(selectedMonths == m ? Color.white : Color.brand)
                                    .clipShape(Capsule())
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
            }
            if companyGroups.count > 1 {
                Label(locale.t("cart_one_firm_note"), systemImage: "info.circle")
                    .font(.footnote).foregroundStyle(Color.textSecondary)
            }
        }
    }

    private func modeButton(_ value: String, _ title: String, enabled: Bool, hint: String?) -> some View {
        let active = cart.mode == value
        return Button {
            cart.mode = value
        } label: {
            VStack(spacing: 2) {
                Text(title).font(.subheadline).bold()
                if let hint { Text(hint).font(.caption2) }
            }
            .frame(maxWidth: .infinity, minHeight: 48)
            .background(active ? Color.brand : Color.appBackgroundAlt)
            .foregroundStyle(active ? Color.white : Color.brand)
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
            .opacity(enabled ? 1 : 0.5)
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
    }

    private var empty: some View {
        VStack(spacing: 8) {
            Image(systemName: "bag").font(.largeTitle).foregroundStyle(Color.textSecondary)
            Text(locale.t("cart_empty_title")).font(.headline)
            Text(locale.t("cart_empty_subtitle")).font(.caption).foregroundStyle(Color.textSecondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var content: some View {
        Form {
            paymentModeSection
            // Firma bo'yicha guruhlangan; buyurtma bitta firmadan, faqat belgilanganlar yuboriladi.
            ForEach(companyGroups, id: \.id) { group in
                let first = group.items.first
                let locked = first.map { !cart.canSelect($0) } ?? false
                let allSelected = group.items.allSatisfy { $0.selected }
                Section {
                    ForEach(group.items) { item in cartRow(item, locked: locked) }
                    HStack {
                        Text(locale.t("cart_total")).font(.footnote)
                        Spacer()
                        Text("\(String(format: "%.0f", group.selectedSubtotal).formattedSom) so'm")
                            .font(.footnote).bold()
                    }
                } header: {
                    HStack(spacing: 8) {
                        Button {
                            cart.setCompanySelected(group.id, !allSelected)
                        } label: {
                            Image(systemName: allSelected ? "checkmark.square.fill" : (group.items.contains { $0.selected } ? "minus.square.fill" : "square"))
                                .font(.title3).foregroundStyle(locked ? Color.textDisabled : Color.brand)
                                .frame(width: 44, height: 44)
                        }
                        .buttonStyle(.plain)
                        .disabled(locked)
                        .accessibilityLabel(locale.t("cart_select_firm"))
                        Text(group.name).font(.subheadline).bold()
                            .foregroundStyle(locked ? Color.textDisabled : Color.textPrimary)
                        Spacer()
                        if locked {
                            Text(locale.t("cart_other_firm_locked")).font(.caption2).foregroundStyle(Color.textSecondary)
                        }
                    }
                }
                .opacity(locked ? 0.5 : 1)
            }
            Section {
                HStack {
                    Text("\(locale.t("cart_total")) (\(cart.selectedCount))")
                    Spacer()
                    Text("\(String(format: "%.0f", cart.selectedTotal).formattedSom) so'm").bold()
                }
                if cart.selectedItems.isEmpty {
                    Text(locale.t("cart_pick_something")).font(.footnote).foregroundStyle(Color.textSecondary)
                }
            }
            Section {
                Button(action: checkout) {
                    if busy { ProgressView() } else { Text(locale.t("cart_submit")).bold() }
                }
                .disabled(busy || cart.selectedItems.isEmpty)
                .frame(maxWidth: .infinity)
                .listRowBackground(Color.brand)
                .foregroundStyle(Color.white)
            }
        }
        .errorAlert(message: $errorMessage)
        .alert(locale.t("cart_order_success_title"), isPresented: $didSucceed) {
            Button("OK") {}
        } message: {
            Text(locale.t("cart_order_success_message"))
        }
        .sheet(isPresented: $showPhoneVerify) {
            PhoneVerifySheet(initialPhone: auth.user?.phone ?? "", onVerified: checkout)
        }
    }

    private func cartRow(_ item: CartItem, locked: Bool) -> some View {
        HStack(spacing: 10) {
            Button { cart.toggleSelected(item) } label: {
                Image(systemName: item.selected ? "checkmark.square.fill" : "square")
                    .font(.title3).foregroundStyle(locked ? Color.textDisabled : Color.brand)
                    .frame(width: 36, height: 44)
            }
            .buttonStyle(.plain)
            .disabled(locked)
            .accessibilityLabel(item.productName)

            CachedAsyncImage(url: URL(string: item.imageUrl ?? "")) { phase in
                if let image = phase.image {
                    image.resizable().aspectRatio(contentMode: .fill)
                } else {
                    Color.brandPrimary.opacity(0.3)
                }
            }
            .frame(width: 48, height: 48)
            .clipShape(RoundedRectangle(cornerRadius: 8))

            VStack(alignment: .leading, spacing: 2) {
                Text(item.productName).font(.subheadline).bold().lineLimit(1)
                Text(item.variantName)
                    .font(.caption2).foregroundStyle(Color.textSecondary).lineLimit(1)
                Text("\(String(format: "%.0f", item.subtotal).formattedSom) so'm")
                    .font(.caption).bold()
            }

            Spacer()

            Stepper("\(item.qty)", value: Binding(
                get: { item.qty },
                set: { cart.setQty(item, qty: $0) }
            ), in: 1...50)
            .labelsHidden()
            .fixedSize()

            Button {
                cart.remove(item)
            } label: {
                Image(systemName: "trash").foregroundStyle(Color.appError)
            }
        }
    }

    private func checkout() {
        guard auth.isAuthenticated else {
            errorMessage = locale.t("checkout_login_required")
            return
        }
        // Telefon/manzil endi so'ralmaydi — tasdiqlangan profildan (backend
        // `request.user.phone`) va shu yerdagi GPS'dan (`LocationStore`)
        // avtomatik olinadi. Agar hali aniqlanmagan bo'lsa, so'rab ko'ramiz
        // (ruxsat allaqachon berilgan bo'lsa darhol qaytadi) — lekin
        // topilmasa ham buyurtmani to'xtatmaymiz (koordinatasiz yuboriladi).
        if location.lat == nil { location.detectFromGps() }
        busy = true
        errorMessage = nil
        struct Item: Encodable {
            let variant: String; let width: Double; let height: Double
            let depth: Double; let quantity: Int
        }
        struct Body: Encodable {
            let latitude: Double?; let longitude: Double?; let items: [Item]
            let paymentMethod: String?; let installmentProvider: String?; let installmentMonths: Int?
        }
        struct AnyOrder: Decodable { let id: String }

        let picked = cart.selectedItems
        guard !picked.isEmpty else { busy = false; errorMessage = locale.t("cart_pick_something"); return }
        let installment = cart.isInstallment

        Task {
            do {
                // Buyurtma BITTA firmadan: belgilanganlar yuboriladi, qolganlari savatda qoladi.
                let body = Body(
                    latitude: location.lat, longitude: location.lng,
                    items: picked.map {
                        Item(variant: $0.variantId, width: $0.width, height: $0.height, depth: $0.depth, quantity: $0.qty)
                    },
                    paymentMethod: installment ? "installment" : nil,
                    installmentProvider: installment ? "uzum" : nil,
                    installmentMonths: installment ? selectedMonths : nil
                )
                let _: AnyOrder = try await APIClient.shared.post("/orders/", body: body, auth: true)
                cart.removeOrdered(picked)
                didSucceed = true
            } catch let error as APIError {
                if case .server(let msg, let statusCode) = error, statusCode == 403, msg.contains("tasdiqlang") {
                    showPhoneVerify = true
                } else {
                    errorMessage = error.userMessage
                }
            } catch {
                errorMessage = error.userMessage
            }
            busy = false
        }
    }
}
