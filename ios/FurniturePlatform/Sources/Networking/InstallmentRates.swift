import Foundation

/// Nasiya stavkalari (`GET /installments/rates/`) va narx hisobi — web `installments.js` / Flutter bilan bir xil:
/// base = narx × factor; jami = base × (1 + markup%); oylik = jami / oy. Taxminiy: aniq summa shartnomada.
struct InstallmentTerm {
    let factor: Double
    let markup: Double
}

struct InstallmentQuote {
    let total: Int
    let monthly: Int
    let months: Int
}

struct ProviderRates {
    let code: String
    let available: Bool
    let estimated: Bool
    let terms: [Int: InstallmentTerm]

    var months: [Int] { terms.keys.sorted() }

    func quote(price: Double, months: Int) -> InstallmentQuote? {
        guard let t = terms[months], price > 0 else { return nil }
        let total = Int((price * t.factor * (1 + t.markup / 100)).rounded())
        return InstallmentQuote(total: total, monthly: Int((Double(total) / Double(months)).rounded()), months: months)
    }
}

struct InstallmentRates {
    var providers: [String: ProviderRates] = [:]
    static let empty = InstallmentRates()

    var uzum: ProviderRates? { providers["uzum"] }
    var anor: ProviderRates? { providers["anor"] }
    var uzumAvailable: Bool { (uzum?.available == true) && !(uzum?.terms.isEmpty ?? true) }
    var allMonths: [Int] { Set(providers.values.flatMap { $0.terms.keys }).sorted() }

    private struct TermDTO: Decodable { let factor: Double; let markup: Double }
    private struct ProviderDTO: Decodable { let available: Bool?; let estimated: Bool?; let terms: [String: TermDTO]? }
    private struct RatesDTO: Decodable { let providers: [String: ProviderDTO]? }

    static func load() async -> InstallmentRates? {
        guard let dto: RatesDTO = try? await APIClient.shared.get("/installments/rates/") else { return nil }
        var out = InstallmentRates()
        for (code, p) in dto.providers ?? [:] {
            var terms: [Int: InstallmentTerm] = [:]
            for (k, t) in p.terms ?? [:] {
                if let m = Int(k) { terms[m] = InstallmentTerm(factor: t.factor, markup: t.markup) }
            }
            out.providers[code] = ProviderRates(code: code, available: p.available == true, estimated: p.estimated == true, terms: terms)
        }
        return out
    }
}
