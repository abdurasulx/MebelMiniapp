import SwiftUI

/// Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
/// foydalanuvchi buyurtma berishga urinsa backend 403 qaytaradi (qarang
/// APIError.server statusCode). Shu sheet ochilib, SMS-kod bilan
/// tasdiqlangach `onVerified()` chaqiriladi (chaqiruvchi buyurtmani qayta yuboradi).
///
/// OTP orqali kirish ekrani (AccountView.swift'dagi AuthFormView) bilan
/// bir xil naqsh: davlat tanlagich + kod prefiksli/uzunlik-cheklangan
/// raqam maydoni, N-katakli SMS-kod kiritish (OtpBoxInput), qayta
/// yuborish countdown'i.
struct PhoneVerifySheet: View {
    @EnvironmentObject private var locale: LocaleStore
    let initialPhone: String
    let onVerified: () -> Void

    private static let otpLength = 6

    @Environment(\.dismiss) private var dismiss
    @State private var country = cisCountries[0]
    @State private var showCountryPicker = false
    @State private var phone: String
    @State private var code = ""
    @State private var codeSent = false
    @State private var debugCode: String?
    @State private var busy = false
    @State private var errorMessage: String?
    @State private var flow = OtpFlow()
    @State private var dialog: AuthDialog?
    @State private var focusToken = 0
    private let initialDigits: String

    init(initialPhone: String, onVerified: @escaping () -> Void) {
        self.initialPhone = initialPhone
        self.onVerified = onVerified
        // Backend'dan qaytgan `phone` odatda davlat kodi bilan birga keladi
        // (masalan "+998901234567") — shuni mos davlat/mahalliy raqamga
        // ajratamiz, aks holda oddiy mahalliy raqam sifatida qoldiramiz.
        var country = cisCountries[0]
        var localNumber = initialPhone
        for c in cisCountries where initialPhone.hasPrefix(c.dialCode) {
            country = c
            localNumber = String(initialPhone.dropFirst(c.dialCode.count))
            break
        }
        _country = State(initialValue: country)
        _phone = State(initialValue: localNumber)
        initialDigits = localNumber
    }

    private var phoneValid: Bool { country.isValid(phone) }
    private var debugAccessibilityCode: String {
        #if DEBUG
        return debugCode ?? ""
        #else
        return ""
        #endif
    }
    private var fullPhone: String { "\(country.dialCode)\(phone)" }
    private var editing: Bool { !codeSent && flow.hasSent }
    private var guarded: Bool { codeSent || editing || (!phone.isEmpty && phone != initialDigits) }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text(locale.t("Buyurtma berishdan oldin telefon raqamingizni SMS-kod bilan tasdiqlashingiz kerak."))
                        .font(.subheadline).foregroundStyle(Color.textSecondary)
                }
                if !codeSent {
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
                                .onChange(of: phone) { _, newValue in
                                    let digits = newValue.filter(\.isNumber)
                                    phone = String(digits.prefix(country.phoneLength))
                                }
                        }
                        if !phone.isEmpty && !phoneValid {
                            Text("\(phone.count)/\(country.phoneLength)")
                                .font(.caption).foregroundStyle(Color.textSecondary)
                        }
                        if !country.smsSupported {
                            Label(locale.t("otp_country_note"), systemImage: "info.circle")
                                .font(.footnote).foregroundStyle(Color.textSecondary)
                        }
                    }
                } else {
                    Section {
                        Text(locale.t("auth_sms_sent"))
                            .font(.caption).foregroundStyle(Color.textSecondary)
                            .accessibilityIdentifier("authDebugCodeLabel")
                            .accessibilityValue(debugAccessibilityCode)
                        if let c = flow.sentCountry, let d = flow.sentDigits {
                            HStack {
                                Text(formatPhone(c, d)).font(.headline)
                                Spacer()
                                Button(locale.t("auth_edit_link"), action: startEditing)
                                    .buttonStyle(.borderless)
                                    .disabled(busy)
                            }
                        }
                        OtpBoxInput(code: $code, length: Self.otpLength, onCompleted: { code in
                            if !busy { confirmCode(code) }
                        }, focusToken: focusToken)
                        .frame(maxWidth: .infinity)
                        .listRowInsets(EdgeInsets())
                        .padding(.vertical, 6)
                        if busy {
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
                                    if let c = flow.sentCountry, let d = flow.sentDigits { requestCode(c, d) }
                                } label: {
                                    Text(left > 0 ? locale.tf("otp_resend_in", left) : locale.t("auth_resend"))
                                }
                                .buttonStyle(.borderless)
                                .disabled(left > 0 || busy)
                            }
                        }
                    }
                }
                if let errorMessage {
                    Section { Text(errorMessage).foregroundStyle(Color.textSecondary) }
                }
                if !codeSent {
                    Section {
                        Button(action: onContinue) {
                            if busy {
                                ProgressView()
                            } else {
                                Text(locale.t("auth_continue")).bold()
                            }
                        }
                        .disabled(busy || !phoneValid || !country.smsSupported)
                        .frame(maxWidth: .infinity)
                        .listRowBackground(Color.brandDeep)
                        .foregroundStyle(Color.brandPrimary)
                    }
                }
            }
            .confirmationDialog(locale.t("auth_select_country"), isPresented: $showCountryPicker) {
                ForEach(cisCountries) { c in
                    Button("\(c.flag) \(c.name) (\(c.dialCode))") {
                        country = c
                        if phone.count > c.phoneLength { phone = String(phone.prefix(c.phoneLength)) }
                    }
                }
            }
            .navigationTitle(locale.t("Telefonni tasdiqlash"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(locale.t("Bekor"), action: handleBack)
                }
            }
            .modifier(AuthDialogModifier(dialog: $dialog, onAction: handleDialog))
        }
        // Surib yopish bevosita ishlamaydi: himoya paytida chetdan surish tanlov oynasini ochadi.
        .interactiveDismissDisabled(guarded)
        .modifier(EdgeSwipeBack(enabled: guarded, action: handleBack))
    }

    private func onContinue() {
        guard !busy, dialog == nil else { return }
        if flow.hasSent && fullPhone == flow.sentPhone {
            returnToCode()
            return
        }
        dialog = .confirmPhone(phone: formatPhone(country, phone))
    }

    private func requestCode(_ sendCountry: CountryInfo, _ digits: String) {
        guard !busy else { return }
        let attempt = flow.bump()
        busy = true
        errorMessage = nil
        struct Body: Encodable { let phone: String }
        struct Resp: Decodable { let debugCode: String?; let resendAfter: Int? }
        Task {
            do {
                let resp: Resp = try await APIClient.shared.post(
                    "/users/me/phone/request-otp/", body: Body(phone: sendCountry.dialCode + digits), auth: true
                )
                guard attempt == flow.attempt else { return }
                flow.markSent(sendCountry, digits, resendAfter: resp.resendAfter ?? 60)
                debugCode = resp.debugCode
                code = ""
                codeSent = true
            } catch {
                if attempt == flow.attempt { errorMessage = error.userMessage }
            }
            busy = false
        }
    }

    private func confirmCode(_ entered: String) {
        guard let sentPhone = flow.sentPhone, !busy else { return }
        let attempt = flow.attempt
        busy = true
        errorMessage = nil
        struct Body: Encodable { let phone: String; let code: String }
        Task {
            do {
                let _: User = try await APIClient.shared.post(
                    "/users/me/phone/verify-otp/", body: Body(phone: sentPhone, code: entered), auth: true
                )
                guard attempt == flow.attempt else { return }
                dialog = nil
                dismiss()
                onVerified()
            } catch {
                if attempt == flow.attempt { errorMessage = error.userMessage }
            }
            busy = false
        }
    }

    private func startEditing() {
        guard let c = flow.sentCountry, let d = flow.sentDigits else { return }
        country = c
        phone = d
        errorMessage = nil
        codeSent = false
    }

    private func returnToCode() {
        guard let c = flow.sentCountry, let d = flow.sentDigits else { return }
        country = c
        phone = d
        errorMessage = nil
        codeSent = true
    }

    private func handleBack() {
        guard dialog == nil else { return }
        if codeSent, let c = flow.sentCountry, let d = flow.sentDigits {
            dialog = .codeExit(phone: formatPhone(c, d))
        } else if editing {
            if fullPhone == flow.sentPhone {
                returnToCode()
            } else {
                dialog = .discardNewNumber
            }
        } else if guarded {
            dialog = .phoneExit(verification: true)
        } else {
            dismiss()
        }
    }

    private func handleDialog(_ action: AuthDialogAction) {
        dialog = nil
        switch action {
        case .edit: startEditing()
        case .exit:
            flow.reset()
            dismiss()
        case .send: requestCode(country, phone)
        case .revert: returnToCode()
        case .keep: if codeSent { focusToken += 1 }
        }
    }
}
