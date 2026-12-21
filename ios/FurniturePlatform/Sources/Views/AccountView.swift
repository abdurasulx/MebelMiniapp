import AuthenticationServices
import SwiftUI

struct AccountView: View {
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var locale: LocaleStore

    var body: some View {
        NavigationStack {
            Group {
                // `isNewUser` true bo'lsa, tokenlar allaqachon olingan bo'lsa ham
                // `AuthFormView` ko'rsatishda davom etadi — u ism/familiya
                // so'raydigan profil bosqichini ko'rsatishi kerak (aks holda
                // `auth.user` mavjud bo'lishi bilanoq ProfileView'ga o'tib,
                // bu bosqich hech qachon ko'rinmay qoladi).
                if let user = auth.user, !auth.isNewUser {
                    ProfileView(user: user)
                } else {
                    AuthFormView()
                }
            }
            .navigationTitle(locale.t("profile_title"))
            .toolbar {
                if auth.user != nil {
                    ToolbarItem(placement: .navigationBarTrailing) {
                        NotificationBellButton()
                    }
                } else {
                    // Kirmagan foydalanuvchi ham tilni almashtira olishi kerak —
                    // til tanlash avval faqat kirgandan keyingi profilda edi.
                    ToolbarItem(placement: .navigationBarTrailing) {
                        LanguageSettingsButton()
                    }
                }
            }
        }
    }
}

private struct ProfileView: View {
    let user: User
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var locale: LocaleStore
    @State private var orders: [OrderSummary] = []
    @State private var career: [CareerEntry] = []
    @State private var isLoading = false
    @State private var didLoadOnce = false
    @State private var showRolePicker = false
    @State private var showPhoneVerify = false
    // Google/Telegram bog'lash tugmalari alohida-alohida holat kuzatadi —
    // bitta umumiy flag bo'lsa, Google bosilganda Telegram tugmasi ham
    // (aslida bosilmagan bo'lsa-da) spinner ko'rsatib qolishi mumkin edi
    // (xuddi shu xato oldin login tugmalarida bo'lgan — qarang AuthFormView).
    @State private var linkingGoogle = false
    @State private var linkingTelegram = false

    var body: some View {
        List {
            Section {
                HStack {
                    // Tasdiqlash holati endi alohida bo'lim/banner sifatida
                    // emas, shu avatarning atrofidagi rang orqali (yashil —
                    // tasdiqlangan, to'q sariq — tasdiqlanmagan) ko'rsatiladi
                    // — profilni ochgan HAR BIR foydalanuvchini darhol
                    // "tasdiqlang" deb bezovta qilmaslik uchun. Haqiqiy
                    // tasdiqlash so'rovi endi FAQAT buyurtma berishga
                    // urinilganda chiqadi (qarang CartView.checkout — 403
                    // "tasdiqlang" xatosini ushlab PhoneVerifySheet ochadi) —
                    // shu bilan hech qachon xarid qilmoqchi bo'lmagan
                    // "bekorchi" foydalanuvchilarni ham tasdiqlashga
                    // majburlashdan qutulamiz.
                    Button {
                        if !(user.phoneVerified ?? true) { showPhoneVerify = true }
                    } label: {
                        Circle()
                            .fill(Color.brandPrimary)
                            .frame(width: 48, height: 48)
                            .overlay(Text(String(user.firstName?.first ?? "?")).bold().foregroundColor(.brandDeep))
                            .overlay(
                                Circle().strokeBorder((user.phoneVerified ?? true) ? .green : .orange, lineWidth: 2.5)
                            )
                    }
                    .buttonStyle(.plain)
                    VStack(alignment: .leading) {
                        Text(user.firstName?.isEmpty == false ? user.firstName! : locale.t("nav_profile")).bold()
                        if let workerId = user.workerId {
                            HStack(spacing: 4) {
                                Text("ID: \(workerId)").font(.caption).foregroundStyle(Color.textSecondary)
                                Button {
                                    UIPasteboard.general.string = workerId
                                } label: {
                                    Image(systemName: "doc.on.doc").font(.caption2)
                                }
                            }
                        }
                    }
                }
            }
            .sheet(isPresented: $showPhoneVerify) {
                PhoneVerifySheet(initialPhone: user.phone ?? "") {
                    Task { await auth.refreshUser() }
                }
            }

            Section(locale.t("Bog'langan hisoblar")) {
                HStack {
                    Image("google_logo").resizable().scaledToFit().frame(width: 20, height: 20)
                    Text("Google")
                    Spacer()
                    if user.hasGoogle ?? false {
                        Label(locale.t("profile_linked"), systemImage: "checkmark.circle.fill")
                            .labelStyle(.titleAndIcon)
                            .font(.caption).foregroundStyle(Color.appSuccess)
                    } else if linkingGoogle {
                        ProgressView()
                    } else {
                        Button(locale.t("Bog'lash")) {
                            linkingGoogle = true
                            Task {
                                await auth.linkGoogle()
                                linkingGoogle = false
                            }
                        }
                        .font(.caption)
                    }
                }
                HStack {
                    Image(systemName: "apple.logo").frame(width: 20, height: 20)
                    Text("Apple")
                    Spacer()
                    if user.hasApple ?? false {
                        Label(locale.t("profile_linked"), systemImage: "checkmark.circle.fill")
                            .labelStyle(.titleAndIcon)
                            .font(.caption).foregroundStyle(Color.appSuccess)
                    } else {
                        LocalizedAppleButton(
                            title: locale.t("apple_continue"), scopes: [.email], height: 30, compact: true
                        ) { result in
                            handleAppleLink(result)
                        }
                    }
                }
                HStack {
                    Image("telegram_logo").resizable().scaledToFit().frame(width: 20, height: 20)
                    Text("Telegram")
                    Spacer()
                    if user.hasTelegram ?? false {
                        Label(locale.t("profile_linked"), systemImage: "checkmark.circle.fill")
                            .labelStyle(.titleAndIcon)
                            .font(.caption).foregroundStyle(Color.appSuccess)
                    } else if linkingTelegram {
                        ProgressView()
                    } else {
                        Button(locale.t("Bog'lash")) {
                            linkingTelegram = true
                            Task {
                                await auth.linkTelegram()
                                linkingTelegram = false
                            }
                        }
                        .font(.caption)
                    }
                }
            }

            Section {
                LanguageSettingsButton(showsLanguageName: true)
                    .foregroundStyle(.primary)
            } footer: {
                Text(locale.t("language_settings_hint"))
            }

            // Faqat hozir kasbi bor xodimda ko'rinadi. Ikkinchi tugma matni —
            // bitta kasbi bo'lsa aniq "{Kasb} bilan kirish" (masalan "Usta
            // bilan kirish"), bosilganda to'g'ridan-to'g'ri o'sha rolga
            // o'tadi. Bir nechta kasbi bo'lsa "Xodim sifatida kirish" —
            // bosilganda qaysi rolda ishlashini so'raydi (RolePickerSheet).
            if auth.appMode == .worker {
                Section {
                    NavigationLink(destination: PayslipsView()) {
                        Label(locale.t("worker_payslip_tab"), systemImage: "banknote.fill")
                    }
                }
            }

            if let positions = user.positions, !positions.isEmpty {
                Section(locale.t("Ko'rinish rejimi")) {
                    Picker(locale.t("Rejim"), selection: Binding<AppMode>(
                        get: { auth.appMode },
                        set: { newValue in
                            if newValue == .customer {
                                auth.appMode = .customer
                            } else if positions.count == 1 {
                                auth.enterWorkerMode(positions[0])
                            } else {
                                showRolePicker = true
                            }
                        }
                    )) {
                        Text(locale.t("Xaridor")).tag(AppMode.customer)
                        Text(positions.count == 1 ? "\(locale.position(positions[0]).label)\(locale.t("profile_worker_mode_with_label"))" : locale.t("profile_worker_mode_generic"))
                            .tag(AppMode.worker)
                    }
                    .pickerStyle(.segmented)
                    if auth.appMode == .worker, let active = auth.activePosition {
                        Text(locale.tf("Hozir: %@", locale.position(active).label))
                            .font(.caption).foregroundStyle(Color.textSecondary)
                    }
                }
                .sheet(isPresented: $showRolePicker) {
                    RolePickerSheet(positions: positions) { chosen in
                        auth.enterWorkerMode(chosen)
                        showRolePicker = false
                    }
                }
            }

            if !career.isEmpty {
                Section(locale.t("Ish tarixi (karyera)")) {
                    ForEach(career) { entry in
                        VStack(alignment: .leading, spacing: 2) {
                            HStack {
                                Text(entry.companyName).bold()
                                if entry.isActive {
                                    Text(locale.t("hozir")).font(.caption2).foregroundStyle(Color.appSuccess)
                                }
                            }
                            Text(entry.positions.map { locale.position($0).label }.joined(separator: ", "))
                                .font(.caption).foregroundStyle(Color.textSecondary)
                        }
                    }
                }
            }

            Section(locale.t("So'nggi buyurtmalar")) {
                if isLoading {
                    ProgressView()
                } else if orders.isEmpty {
                    Text(locale.t("Hali buyurtma yo'q")).foregroundStyle(Color.textSecondary)
                } else {
                    // Ro'yxat cheklanadi: ega uchun kompaniyaning barcha buyurtmalari
                    // ko'p bo'lishi mumkin — bu yerda faqat so'nggilari ko'rsatiladi.
                    ForEach(orders.prefix(5)) { order in
                        NavigationLink(destination: CustomerOrderDetailView(order: order)) {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(order.companyName).bold()
                                Text("\(order.totalPrice.formattedSom) so'm")
                                    .font(.subheadline)
                                Text(locale.display("os", order.status, fallback: order.statusDisplay))
                                    .font(.caption)
                                    .padding(.horizontal, 8).padding(.vertical, 2)
                                    .background(Color.brandPrimary.opacity(0.3))
                                    .clipShape(Capsule())
                            }
                        }
                    }
                    if orders.count > 5 {
                        Text(locale.tf("va yana %d ta buyurtma", orders.count - 5))
                            .font(.caption)
                            .foregroundStyle(Color.textSecondary)
                    }
                }
            }

            Section {
                Button(locale.t("common_logout"), role: .destructive) { auth.logout() }
            }

            Section {
                HStack {
                    Spacer()
                    Link(locale.t("privacy_policy"), destination: URL(string: "https://vidamarket.uz/privacy?lang=\(locale.code)")!)
                        .font(.footnote)
                        .foregroundStyle(Color.textSecondary)
                    Spacer()
                }
                .listRowBackground(Color.clear)
            }

            DeleteAccountSection()

        }
        .errorAlert(message: $auth.errorMessage, title: locale.t("error_title"))
        .task {
            // `TabView`da bu ekran har safar tab qayta faol bo'lganda emas,
            // faqat BIR MARTA (birinchi ochilganda) yuklanishi kerak — aks
            // holda Savat/boshqa tabga o'tib qaytganda hech narsa
            // o'zgarmagan bo'lsa ham qayta "Loading..." ko'rsatilib, so'rov
            // qayta yuborilardi (`.task` TabView'da tab qayta ko'ringanda
            // qayta ishga tushishi mumkin — SwiftUI'ning ma'lum xatti-
            // harakati). Zayavkaga javob berilganda esa `loadAll()`
            // to'g'ridan-to'g'ri (shu guard'ni chetlab) chaqiriladi.
            guard !didLoadOnce else { return }
            didLoadOnce = true
            await loadAll()
        }
    }

    private func loadAll() async {
        isLoading = true
        defer { isLoading = false }
        async let ordersPage: Paginated<OrderSummary>? = try? APIClient.shared.get("/orders/", auth: true)
        async let careerPage: Paginated<CareerEntry>? = try? APIClient.shared.get("/users/me/career/", auth: true)
        orders = await ordersPage?.results ?? []
        career = await careerPage?.results ?? []
    }

    private func handleAppleLink(_ result: Result<ASAuthorization, Error>) {
        guard case .success(let authorization) = result,
              let credential = authorization.credential as? ASAuthorizationAppleIDCredential,
              let tokenData = credential.identityToken,
              let token = String(data: tokenData, encoding: .utf8)
        else { return } // bekor qilindi — jim
        let code = credential.authorizationCode.flatMap { String(data: $0, encoding: .utf8) }
        Task { await auth.linkApple(identityToken: token, authorizationCode: code) }
    }
}

/// Faqat telefon+SMS-OTP orqali kirish (email/parol olib tashlandi — bitta,
/// oddiy oqim). Bosqichlar: davlat+raqam → 6-xonali kod (qayta yuborish
/// countdown bilan) → (agar birinchi marta kirsa) ism/familiya so'raladi.
/// Flutter'dagi `lib/screens/auth_screen.dart` bilan bir xil oqim.
private struct AuthFormView: View {
    @EnvironmentObject private var auth: AuthStore
    @EnvironmentObject private var locale: LocaleStore

    private static let otpLength = 6 // backend OTPRequestView: 6 xonali kod

    @State private var country = cisCountries[0]
    @State private var showCountryPicker = false
    @State private var phone = ""
    @State private var otpCode = ""
    @State private var firstName = ""
    @State private var lastName = ""
    @State private var debugCode: String?
    @State private var step: Step = .phone
    // Har bir tugma faqat O'ZI bosilganda spinner ko'rsatishi uchun —
    // bitta umumiy `busy` bo'lsa, masalan Google bosilganda Telegram
    // tugmasi ham (aslida bosilmagan bo'lsa-da) "yuklanmoqda" bo'lib
    // ko'rinardi (barcha tugmalar bitta flagga qarab spinner chizardi).
    private enum BusyAction { case otp, verify, google, telegram, profile }
    @State private var busyAction: BusyAction?
    private var busy: Bool { busyAction != nil }
    @State private var flow = OtpFlow()
    @State private var dialog: AuthDialog?
    @State private var sendFailed = false
    @State private var focusToken = 0

    enum Step { case phone, code, profile }

    /// Kod oynasidan raqamni tahrirlashga qaytilgan holat.
    private var editing: Bool { step == .phone && flow.hasSent }
    private var fullPhone: String { country.dialCode + phone }

    private var phoneValid: Bool { country.isValid(phone) }

    /// "Kod yuborildi" matni. Test kodi (debug_code) ekranda HECH QACHON ko'rsatilmaydi —
    /// faqat DEBUG build'da UI-testlar uchun ko'rinmas `accessibilityValue` sifatida beriladi.
    private var smsSentText: String { locale.t("auth_sms_sent") }
    private var debugAccessibilityCode: String {
        #if DEBUG
        return debugCode ?? ""
        #else
        return ""
        #endif
    }

    var body: some View {
        Form {
            switch step {
            case .phone: phoneSection
            case .code: codeSection
            case .profile: profileSection
            }

            Section {
                HStack {
                    Spacer()
                    Link(locale.t("privacy_policy"), destination: URL(string: "https://vidamarket.uz/privacy?lang=\(locale.code)")!)
                        .font(.footnote)
                        .foregroundStyle(Color.textSecondary)
                    Spacer()
                }
                .listRowBackground(Color.clear)
            }
        }
        .errorAlert(message: $auth.errorMessage)
        .confirmationDialog(locale.t("auth_select_country"), isPresented: $showCountryPicker) {
            ForEach(cisCountries) { c in
                Button("\(c.flag) \(c.name) (\(c.dialCode))") {
                    country = c
                    if phone.count > c.phoneLength { phone = String(phone.prefix(c.phoneLength)) }
                }
            }
        }
        // Kod/ism bosqichida pastki menyu yashiriladi — foydalanuvchi boshqa tabga
        // o'tib ketmasin (qaytish: yuqoridagi strelka yoki "Tahrirlash").
        .toolbar(step == .phone && !editing ? .automatic : .hidden, for: .tabBar)
        .toolbar {
            if step == .code || editing {
                ToolbarItem(placement: .topBarLeading) {
                    Button(action: handleBack) { Image(systemName: "chevron.left") }
                        .accessibilityIdentifier("authBackButton")
                }
            }
        }
        .modifier(AuthDialogModifier(dialog: $dialog, onAction: handleDialog))
        .modifier(EdgeSwipeBack(enabled: step == .code || editing, action: handleBack))
        .animation(.easeOut(duration: 0.2), value: step)
    }

    @ViewBuilder
    private var phoneSection: some View {
        Section {
            Button {
                showCountryPicker = true
            } label: {
                HStack {
                    Text("\(country.flag) \(country.name) (\(country.dialCode))")
                    Spacer()
                    Image(systemName: "chevron.down").font(.caption)
                }
            }
            .foregroundStyle(.primary)

            HStack {
                Text(country.dialCode).foregroundStyle(Color.textSecondary)
                TextField(locale.t("auth_phone_hint"), text: $phone)
                    .keyboardType(.numberPad)
                    .accessibilityIdentifier("authPhoneField")
                    .onChange(of: phone) { _, newValue in
                        let digits = newValue.filter(\.isNumber)
                        phone = String(digits.prefix(country.phoneLength))
                    }
            }
            // To'liq kiritilmagan raqam uchun qizil "xato" o'rniga tinch hisoblagich.
            if !phone.isEmpty && !phoneValid {
                Text("\(phone.count)/\(country.phoneLength)")
                    .font(.caption).foregroundStyle(Color.textSecondary)
            }
            if !country.smsSupported {
                Label(locale.t("otp_country_note"), systemImage: "info.circle")
                    .font(.footnote).foregroundStyle(Color.textSecondary)
                    .accessibilityIdentifier("authCountryUnsupportedNote")
            }
        }
        if sendFailed {
            Section { Text(locale.t("auth_code_send_failed")).foregroundStyle(Color.appError) }
        }
        Section {
            Button(action: onContinue) {
                if busyAction == .otp { ProgressView() } else { Text(locale.t("auth_continue")).bold() }
            }
            .accessibilityIdentifier("authSendCodeButton")
            .disabled(!phoneValid || !country.smsSupported || busy)
            .frame(maxWidth: .infinity)
            .listRowBackground(Color.brand)
            .foregroundStyle(Color.onBrand)
        }
        Section {
            Button(action: loginWithGoogle) {
                if busyAction == .google {
                    ProgressView()
                } else {
                    HStack {
                        Image("google_logo").resizable().scaledToFit().frame(width: 20, height: 20)
                        Text(locale.t("auth_google"))
                    }
                }
            }
            .disabled(busy)
            .frame(maxWidth: .infinity)

            // Apple talabi (4.8): Google bilan kirish bor ekan, Sign in with Apple ham bo'lishi shart.
            LocalizedAppleButton(title: locale.t("apple_signin")) { result in
                handleApple(result)
            }
            .disabled(busy)
            .accessibilityIdentifier("authAppleButton")

            Button(action: loginWithTelegram) {
                if busyAction == .telegram {
                    ProgressView()
                } else {
                    HStack {
                        Image("telegram_logo").resizable().scaledToFit().frame(width: 20, height: 20)
                        Text(locale.t("auth_telegram"))
                    }
                }
            }
            .disabled(busy)
            .frame(maxWidth: .infinity)
        }
    }

    @ViewBuilder
    private var codeSection: some View {
        Section {
            Text(smsSentText)
                .font(.caption).foregroundStyle(Color.textSecondary)
                .accessibilityIdentifier("authDebugCodeLabel")
                .accessibilityValue(debugAccessibilityCode)
            if let sentCountry = flow.sentCountry, let digits = flow.sentDigits {
                HStack {
                    Text(formatPhone(sentCountry, digits)).font(.headline)
                    Spacer()
                    Button(locale.t("auth_edit_link"), action: startEditing)
                        .buttonStyle(.borderless)
                        .disabled(busy)
                        .accessibilityIdentifier("authEditNumberButton")
                }
            }
            OtpBoxInput(code: $otpCode, length: Self.otpLength, onCompleted: { code in
                if !busy { verifyOTP(code) }
            }, focusToken: focusToken)
            .frame(maxWidth: .infinity)
            .listRowInsets(EdgeInsets())
            .padding(.vertical, 6)
            if busyAction == .verify {
                ProgressView().frame(maxWidth: .infinity)
            }
        }
        Section {
            TimelineView(.periodic(from: .now, by: 1)) { context in
                let left = flow.resendSecondsLeft(at: context.date)
                VStack(alignment: .leading, spacing: 8) {
                    if flow.codeExpired(at: context.date) {
                        Text(locale.t("auth_code_expired")).foregroundStyle(Color.appError)
                    }
                    Button {
                        if let c = flow.sentCountry, let d = flow.sentDigits { sendCode(c, d) }
                    } label: {
                        Text(left > 0 ? locale.tf("otp_resend_in", left) : locale.t("auth_resend"))
                    }
                    .buttonStyle(.borderless)
                    .disabled(left > 0 || busy)
                }
            }
        }
    }

    @ViewBuilder
    private var profileSection: some View {
        Section(locale.t("auth_profile_title")) {
            TextField(locale.t("auth_first_name"), text: $firstName)
            TextField(locale.t("auth_last_name"), text: $lastName)
        }
        Section {
            Button(action: saveProfile) {
                if busyAction == .profile { ProgressView() } else { Text(locale.t("auth_save")).bold() }
            }
            .disabled(firstName.trimmingCharacters(in: .whitespaces).isEmpty || busy)
            .frame(maxWidth: .infinity)
            .listRowBackground(Color.brandDeep)
            .foregroundStyle(Color.brandPrimary)
        }
    }

    // MARK: - Telefon oqimi

    /// "Davom etish": raqam o'zgarmagan bo'lsa yangi SMS yuborilmaydi; aks holda
    /// yuborishdan oldin raqam tasdiqlatiladi.
    private func onContinue() {
        guard !busy, dialog == nil else { return }
        if flow.hasSent && fullPhone == flow.sentPhone {
            step = .code
            return
        }
        dialog = .confirmPhone(phone: formatPhone(country, phone))
    }

    private func sendCode(_ sendCountry: CountryInfo, _ digits: String) {
        guard !busy else { return }
        let attempt = flow.bump()
        busyAction = .otp
        sendFailed = false
        Task {
            let result = await auth.requestOTP(phone: sendCountry.dialCode + digits)
            // Chiqilgan yoki almashtirilgan urinishning kechikkan javobi — e'tiborsiz.
            guard attempt == flow.attempt else { return }
            busyAction = nil
            guard let result else {
                sendFailed = true
                return
            }
            flow.markSent(sendCountry, digits, resendAfter: result.resendAfter)
            debugCode = result.debugCode
            otpCode = ""
            step = .code
        }
    }

    private func startEditing() {
        guard let c = flow.sentCountry, let d = flow.sentDigits else { return }
        country = c
        phone = d
        sendFailed = false
        step = .phone
    }

    private func returnToCode() {
        guard let c = flow.sentCountry, let d = flow.sentDigits else { return }
        country = c
        phone = d
        step = .code
    }

    private func exitFlow() {
        flow.reset()
        phone = ""
        otpCode = ""
        busyAction = nil
        sendFailed = false
        step = .phone
    }

    /// Yuqoridagi strelka va chetdan surish shu joyga keladi.
    private func handleBack() {
        guard dialog == nil else { return }
        if step == .code, let c = flow.sentCountry, let d = flow.sentDigits {
            dialog = .codeExit(phone: formatPhone(c, d))
        } else if editing {
            if fullPhone == flow.sentPhone {
                returnToCode()
            } else {
                dialog = .discardNewNumber
            }
        }
    }

    private func handleDialog(_ action: AuthDialogAction) {
        dialog = nil
        switch action {
        case .edit: startEditing()
        case .exit: exitFlow()
        case .send: sendCode(country, phone)
        case .revert: returnToCode()
        case .keep: if step == .code { focusToken += 1 }
        }
    }

    private func loginWithGoogle() {
        busyAction = .google
        Task {
            await auth.loginWithGoogle()
            busyAction = nil
            if auth.isAuthenticated && auth.isNewUser {
                // Google berilgan ism/familiya bo'lsa oldindan to'ldiramiz —
                // foydalanuvchi qayta yozib o'tirmasin.
                firstName = auth.user?.firstName ?? ""
                lastName = auth.user?.lastName ?? ""
                step = .profile
            }
        }
    }

    private func handleApple(_ result: Result<ASAuthorization, Error>) {
        guard case .success(let authorization) = result,
              let credential = authorization.credential as? ASAuthorizationAppleIDCredential,
              let tokenData = credential.identityToken,
              let token = String(data: tokenData, encoding: .utf8)
        else { return } // bekor qilindi yoki xato — jim
        busyAction = .google
        Task {
            let authCode = credential.authorizationCode.flatMap { String(data: $0, encoding: .utf8) }
            await auth.loginWithApple(
                identityToken: token,
                authorizationCode: authCode,
                firstName: credential.fullName?.givenName ?? "",
                lastName: credential.fullName?.familyName ?? ""
            )
            busyAction = nil
            if auth.isAuthenticated && auth.isNewUser {
                firstName = auth.user?.firstName ?? ""
                lastName = auth.user?.lastName ?? ""
                step = .profile
            }
        }
    }

    private func loginWithTelegram() {
        busyAction = .telegram
        Task {
            await auth.loginWithTelegram()
            busyAction = nil
            if auth.isAuthenticated && auth.isNewUser {
                firstName = auth.user?.firstName ?? ""
                lastName = auth.user?.lastName ?? ""
                step = .profile
            }
        }
    }

    private func verifyOTP(_ code: String) {
        guard let sentPhone = flow.sentPhone, !busy else { return }
        let attempt = flow.attempt
        busyAction = .verify
        Task {
            let ok = await auth.verifyOTP(phone: sentPhone, code: code)
            busyAction = nil
            guard ok, attempt == flow.attempt else { return }
            dialog = nil
            if auth.isNewUser {
                step = .profile
            }
        }
    }

    private func saveProfile() {
        busyAction = .profile
        Task {
            await auth.completeProfile(
                firstName: firstName.trimmingCharacters(in: .whitespaces),
                lastName: lastName.trimmingCharacters(in: .whitespaces)
            )
            busyAction = nil
        }
    }
}

struct OrderSummary: Codable, Identifiable {
    let id: String
    let companyName: String
    let status: String?
    let statusDisplay: String
    let totalPrice: String
    let progressPercent: Int?
    let workflowSteps: [WorkflowStepInstance]?
}

/// Mijoz tomonidagi buyurtma tafsiloti — ishlab chiqarish bosqichlarini
/// (workflowSteps) FAQAT O'QISH uchun ko'rsatadi (rasm/izoh bilan birga),
/// web'dagi read-only WorkflowPanel bilan bir xil g'oyada. Bosqichni
/// boshlash/yakunlash faqat ustaning o'z ekranida (WorkerOrdersView).
struct CustomerOrderDetailView: View {
    @EnvironmentObject private var locale: LocaleStore
    let order: OrderSummary

    private func statusColor(_ status: String) -> Color {
        switch status {
        case "completed": return .green
        case "in_progress": return .orange
        default: return .secondary
        }
    }

    var body: some View {
        List {
            Section {
                Text("\(order.totalPrice.formattedSom) so'm").font(.title3).bold()
                Text(locale.display("os", order.status, fallback: order.statusDisplay))
                    .font(.caption)
                    .padding(.horizontal, 8).padding(.vertical, 2)
                    .background(Color.brandPrimary.opacity(0.3))
                    .clipShape(Capsule())
                if let percent = order.progressPercent {
                    ProgressView(value: Double(percent), total: 100)
                    Text(locale.tf("Ishlab chiqarish: %d%%", Int(percent))).font(.caption).foregroundStyle(Color.textSecondary)
                }
            }

            if let steps = order.workflowSteps, !steps.isEmpty {
                Section(locale.t("Ishlab chiqarish jarayoni")) {
                    ForEach(steps) { step in
                        VStack(alignment: .leading, spacing: 6) {
                            HStack {
                                Circle().fill(statusColor(step.status)).frame(width: 8, height: 8)
                                Text(step.name).bold()
                                Spacer()
                                Text(locale.display("ss", step.status, fallback: step.statusDisplay))
                                    .font(.caption2)
                                    .foregroundStyle(statusColor(step.status))
                            }
                            if let employeeName = step.employeeName, !employeeName.isEmpty {
                                Text(locale.tf("Ijrochi: %@", employeeName))
                                    .font(.caption).foregroundStyle(Color.textSecondary)
                            }
                            if let updates = step.updates, !updates.isEmpty {
                                Text("\(updates.count) ta yangilanish")
                                    .font(.caption2).foregroundStyle(Color.textSecondary)
                                // Web'dagi WorkflowPanel bilan bir xil — faqat
                                // oxirgisi emas, bosqichning BARCHA yangilanishlari
                                // ko'rsatiladi, chunki mijoz to'liq jarayonni
                                // kuzatishi kerak.
                                ForEach(updates) { update in
                                    ProgressUpdateRow(update: update)
                                }
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
        .navigationTitle(order.companyName)
        .navigationBarTitleDisplayMode(.inline)
    }
}

private struct ProgressUpdateRow: View {
    let update: WorkflowProgressUpdate

    private var formattedTime: String {
        guard let createdAt = update.createdAt else { return "" }
        let isoFormatter = ISO8601DateFormatter()
        isoFormatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let date = isoFormatter.date(from: createdAt) ?? {
            isoFormatter.formatOptions = [.withInternetDateTime]
            return isoFormatter.date(from: createdAt)
        }()
        guard let date else { return "" }
        let formatter = DateFormatter()
        formatter.dateFormat = "dd.MM HH:mm"
        return formatter.string(from: date)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            if let imageUrl = update.imageUrl, let url = URL(string: imageUrl) {
                CachedAsyncImage(url: url) { phase in
                    if let image = phase.image {
                        image.resizable().aspectRatio(contentMode: .fill)
                    } else {
                        Color.brandPrimary.opacity(0.15)
                    }
                }
                .frame(height: 140)
                .clipped()
                .clipShape(RoundedRectangle(cornerRadius: 10))
            }
            HStack(spacing: 4) {
                if update.isCompletion == true {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.caption2)
                        .foregroundStyle(Color.appSuccess)
                }
                if let employeeName = update.employeeName, !employeeName.isEmpty {
                    Text(employeeName).font(.caption2).bold()
                }
                Text(formattedTime).font(.caption2).foregroundStyle(Color.textSecondary)
            }
            if let comment = update.comment, !comment.isEmpty {
                Text(comment).font(.caption)
            }
        }
        .padding(.bottom, 4)
    }
}

extension String {
    /// "1500000.00" -> "1 500 000"
    var formattedSom: String {
        guard let value = Double(self) else { return self }
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.groupingSeparator = " "
        formatter.maximumFractionDigits = 0
        return formatter.string(from: NSNumber(value: value)) ?? self
    }
}
