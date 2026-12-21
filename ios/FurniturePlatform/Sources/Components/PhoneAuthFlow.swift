import SwiftUI

/// SMS yuborilgan urinish holati. Vaqt **muddat (deadline)** sifatida saqlanadi:
/// dialog ochilishi, qayta chizilish yoki boshqa ilovaga o'tish hisobni
/// qaytadan boshlamaydi. Flutter'dagi `widgets/otp_flow.dart` bilan bir xil.
struct OtpFlow {
    /// Backend `_consume_otp`: kod 5 daqiqa amal qiladi.
    static let codeLifetime: TimeInterval = 5 * 60

    private(set) var sentCountry: CountryInfo?
    private(set) var sentDigits: String?
    private var resendAt: Date?
    private var expiresAt: Date?
    /// Har yangi yuborish yoki chiqishda oshadi: eski urinishning kechikkan javobi e'tiborsiz.
    private(set) var attempt = 0

    var hasSent: Bool { sentDigits != nil }
    var sentPhone: String? {
        guard let sentCountry, let sentDigits else { return nil }
        return sentCountry.dialCode + sentDigits
    }

    @discardableResult
    mutating func bump() -> Int {
        attempt += 1
        return attempt
    }

    mutating func markSent(_ country: CountryInfo, _ digits: String, resendAfter: Int) {
        sentCountry = country
        sentDigits = digits
        resendAt = Date().addingTimeInterval(TimeInterval(resendAfter))
        expiresAt = Date().addingTimeInterval(Self.codeLifetime)
    }

    func resendSecondsLeft(at now: Date) -> Int {
        guard let resendAt else { return 0 }
        return max(0, Int(resendAt.timeIntervalSince(now).rounded(.up)))
    }

    func codeExpired(at now: Date) -> Bool {
        guard let expiresAt else { return false }
        return now >= expiresAt
    }

    mutating func reset() {
        sentCountry = nil
        sentDigits = nil
        resendAt = nil
        expiresAt = nil
        attempt += 1
    }
}

/// "+998901234567" raqamini o'qilishi qulay shaklga keltiradi.
func formatPhone(_ country: CountryInfo, _ digits: String) -> String {
    let groups: [Int] = digits.count == 9 ? [2, 3, 2, 2] : digits.count == 10 ? [3, 3, 2, 2] : [digits.count]
    var parts: [String] = []
    var rest = Substring(digits)
    for group in groups where !rest.isEmpty {
        parts.append(String(rest.prefix(group)))
        rest = rest.dropFirst(group)
    }
    return "\(country.dialCode) \(parts.joined(separator: " "))"
}

/// Kirish/tasdiqlash oqimidagi tanlov oynalari.
enum AuthDialog: Identifiable {
    case codeExit(phone: String)
    case phoneExit(verification: Bool)
    case confirmPhone(phone: String)
    case discardNewNumber

    var id: String {
        switch self {
        case .codeExit: return "codeExit"
        case .phoneExit: return "phoneExit"
        case .confirmPhone: return "confirmPhone"
        case .discardNewNumber: return "discard"
        }
    }
}

enum AuthDialogAction { case edit, exit, send, revert, keep }

/// Bitta `alert` — bir vaqtda faqat bitta oyna. "Davom etish" `.cancel` rolida.
struct AuthDialogModifier: ViewModifier {
    @EnvironmentObject private var locale: LocaleStore
    @Binding var dialog: AuthDialog?
    let onAction: (AuthDialogAction) -> Void

    private var title: String {
        switch dialog {
        case .codeExit: return locale.t("auth_exit_verify_title")
        case .phoneExit(let verification): return locale.t(verification ? "auth_exit_verify_title" : "auth_exit_login_title")
        case .confirmPhone: return locale.t("auth_confirm_phone_title")
        case .discardNewNumber: return locale.t("auth_discard_title")
        case nil: return ""
        }
    }

    func body(content: Content) -> some View {
        content.alert(
            title,
            isPresented: Binding(get: { dialog != nil }, set: { if !$0 { dialog = nil } }),
            presenting: dialog
        ) { current in
            switch current {
            case .codeExit:
                Button(locale.t("auth_keep_typing"), role: .cancel) { onAction(.keep) }
                Button(locale.t("auth_edit_number")) { onAction(.edit) }
                Button(locale.t("auth_exit_verify"), role: .destructive) { onAction(.exit) }
            case .phoneExit(let verification):
                Button(locale.t("auth_continue"), role: .cancel) { onAction(.keep) }
                Button(locale.t(verification ? "auth_exit_verify" : "auth_exit_login"), role: .destructive) { onAction(.exit) }
            case .confirmPhone:
                Button(locale.t("auth_yes_send")) { onAction(.send) }
                Button(locale.t("auth_edit_number"), role: .cancel) { onAction(.keep) }
            case .discardNewNumber:
                Button(locale.t("auth_keep_editing"), role: .cancel) { onAction(.keep) }
                Button(locale.t("auth_revert_number")) { onAction(.revert) }
            }
        } message: { current in
            switch current {
            case .codeExit(let phone): Text(locale.tf("auth_exit_code_body", phone))
            case .phoneExit: Text(locale.t("auth_exit_phone_body"))
            case .confirmPhone(let phone): Text("\(phone)\n\(locale.t("auth_confirm_phone_body"))")
            case .discardNewNumber: EmptyView()
            }
        }
    }
}

/// Chap chetdan surish sahifani yopmaydi — o'rniga `action` (tanlov oynasi) chaqiriladi.
struct EdgeSwipeBack: ViewModifier {
    let enabled: Bool
    let action: () -> Void

    func body(content: Content) -> some View {
        content.simultaneousGesture(
            DragGesture(minimumDistance: 20).onEnded { value in
                if enabled, value.startLocation.x < 28, value.translation.width > 60 { action() }
            }
        )
    }
}
