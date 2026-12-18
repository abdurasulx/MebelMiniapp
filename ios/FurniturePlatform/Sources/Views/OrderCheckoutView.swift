import SwiftUI

struct OrderCheckoutView: View {

    @EnvironmentObject private var locale: LocaleStore
    // Backend firma xizmat hududini (radius/viloyat) buyurtma yaratishda ham
    // tekshiradi — shuning uchun savatdagi kabi GPS koordinatasi yuboriladi.
    @EnvironmentObject private var location: LocationStore
    let productName: String
    let variantId: String
    let width: Double
    let height: Double
    let depth: Double
    let quantity: Int
    let total: Double

    @Environment(\.dismiss) private var dismiss
    @State private var phone = ""
    @State private var address = ""
    @State private var note = ""
    @State private var busy = false
    @State private var errorMessage: String?
    @State private var didSucceed = false
    // Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
    // foydalanuvchi uchun backend 403 qaytaradi — qarang submit().
    @State private var showPhoneVerify = false

    var body: some View {
        NavigationStack {
            Form {
                Section(locale.t("Mahsulot")) {
                    Text(productName)
                    Text("\(String(format: "%.0f", total).formattedSom) so'm").bold()
                }
                Section(locale.t("Yetkazish ma'lumotlari")) {
                    TextField(locale.t("Telefon (+998…)"), text: $phone).keyboardType(.phonePad)
                    TextField(locale.t("Manzil"), text: $address)
                    TextField(locale.t("Izoh (ixtiyoriy)"), text: $note)
                }
                if let errorMessage {
                    Section { Text(errorMessage).foregroundStyle(Color.appError) }
                }
                Section {
                    Button(action: submit) {
                        if busy { ProgressView() } else { Text(locale.t("Buyurtmani tasdiqlash")).bold() }
                    }
                    .disabled(phone.isEmpty || address.isEmpty || busy)
                    .frame(maxWidth: .infinity)
                    .listRowBackground(Color.brandDeep)
                    .foregroundStyle(Color.brandPrimary)
                }
            }
            .navigationTitle(locale.t("Buyurtma berish"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(locale.t("Bekor")) { dismiss() }
                }
            }
            .alert(locale.t("Buyurtma qabul qilindi"), isPresented: $didSucceed) {
                Button("OK") { dismiss() }
            } message: {
                Text(locale.t("Kompaniya siz bilan tez orada bog'lanadi."))
            }
            .sheet(isPresented: $showPhoneVerify) {
                PhoneVerifySheet(initialPhone: phone, onVerified: submit)
            }
        }
    }

    private func submit() {
        if location.lat == nil { location.detectFromGps() }
        busy = true
        errorMessage = nil
        struct Item: Encodable {
            let variant: String; let width: Double; let height: Double
            let depth: Double; let quantity: Int
        }
        struct Body: Encodable {
            let phone: String; let address: String; let note: String
            let latitude: Double?; let longitude: Double?; let items: [Item]
        }
        let body = Body(
            phone: phone, address: address, note: note,
            latitude: location.lat, longitude: location.lng,
            items: [Item(variant: variantId, width: width, height: height, depth: depth, quantity: quantity)]
        )
        Task {
            do {
                struct AnyOrder: Decodable { let id: String }
                let _: AnyOrder = try await APIClient.shared.post("/orders/", body: body, auth: true)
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
