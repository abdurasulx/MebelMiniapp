import SwiftUI

/// Mahsulot sahifasi: "Naqd to'lov / Bo'lib to'lash" tanlagichi. Bo'lib to'lashda muddat tugmalari va
/// provayder kartalari (Uzum Nasiya, Anorbank): jami va oylik to'lov (taxminiy). Server provayderni
/// yoqmaguncha karta xira va "Tez orada" bilan turadi.
struct PaymentTypeCardView: View {
    let total: Double
    let rates: InstallmentRates
    @Binding var installment: Bool
    @Binding var months: Int
    @EnvironmentObject private var locale: LocaleStore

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

    private func som(_ n: Int) -> String { "\(String(n).formattedSom) so'm" }

    private func providerCard(_ name: String, _ p: ProviderRates?) -> some View {
        let usable = (p?.available == true) && (p?.terms[months] != nil)
        let q = p?.quote(price: total, months: months)
        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(name).font(.subheadline).fontWeight(.heavy)
                Spacer()
                if p?.available != true {
                    Text(locale.t("cart_installment_soon")).font(.caption2)
                        .padding(.horizontal, 10).padding(.vertical, 3)
                        .background(Color.appBorder).foregroundStyle(Color.textSecondary).clipShape(Capsule())
                }
            }
            if let q {
                HStack(alignment: .bottom) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(locale.t("inst_total")).font(.caption).foregroundStyle(Color.textSecondary)
                        Text(som(q.total)).font(.subheadline).bold()
                    }
                    Spacer()
                    VStack(alignment: .trailing, spacing: 2) {
                        Text(locale.t("inst_monthly")).font(.caption).foregroundStyle(Color.textSecondary)
                        Text("\(som(q.monthly)) × \(q.months) \(locale.t("cart_months"))").font(.subheadline).bold()
                    }
                }
                if p?.available != true, p?.estimated == true {
                    Text(locale.t("inst_estimate_unconfirmed")).font(.caption2).foregroundStyle(Color.textSecondary)
                }
            } else {
                Text(locale.t("inst_term_unavailable")).font(.caption).foregroundStyle(Color.textSecondary)
            }
        }
        .padding(14)
        .background(Color.appCard)
        .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous)
            .stroke(usable ? Color.brand : Color.appBorder, lineWidth: usable ? 1.6 : 1))
        .opacity(usable ? 1 : 0.6)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                seg(locale.t("cart_pay_cash"), active: !installment) { installment = false }
                seg(locale.t("inst_pay_installment"), active: installment) { installment = true }
            }
            if installment {
                Text(locale.t("inst_term")).font(.subheadline).bold()
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(rates.allMonths, id: \.self) { m in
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
                providerCard("Uzum Nasiya", rates.uzum)
                providerCard("Anorbank", rates.anor)
                Text(locale.t("inst_note")).font(.caption).foregroundStyle(Color.textSecondary)
            }
        }
        .padding(12)
        .background(Color.appCard)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(Color.appBorder, lineWidth: 1))
    }
}
