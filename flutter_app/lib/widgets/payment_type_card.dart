import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../installment_rates.dart';
import '../locale_store.dart';
import '../models.dart';
import '../theme.dart';

/// Mahsulot sahifasi: "Naqd to'lov / Bo'lib to'lash" tanlagichi. Bo'lib to'lashda muddat tugmalari
/// va provayder kartalari (Uzum Nasiya, Anorbank) — jami va oylik to'lov (taxminiy).
/// Server provayderni yoqmaguncha ("available: false") karta xira va "Tez orada" bilan turadi.
class PaymentTypeCard extends StatelessWidget {
  final double total;
  final InstallmentRates rates;
  final bool installment;
  final int months;
  final ValueChanged<bool> onMode;
  final ValueChanged<int> onMonths;
  const PaymentTypeCard({
    super.key,
    required this.total,
    required this.rates,
    required this.installment,
    required this.months,
    required this.onMode,
    required this.onMonths,
  });

  Widget _seg(String label, bool active, VoidCallback onTap) => Expanded(
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onTap,
          child: Container(
            constraints: const BoxConstraints(minHeight: 48),
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: active ? AppColors.brand : AppColors.backgroundAlt,
              borderRadius: BorderRadius.circular(14),
            ),
            child: Text(label,
                style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 14.5,
                    color: active ? Colors.white : AppColors.brand)),
          ),
        ),
      );

  String _som(int n) => "${formatSom('$n')} so'm";

  Widget _providerCard(LocaleStore loc, String name, ProviderRates? p) {
    final usable = p != null && p.available && p.terms.containsKey(months);
    final q = p?.quote(total, months);
    return Opacity(
      opacity: usable ? 1 : 0.6,
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppColors.card,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: usable ? AppColors.brand : AppColors.border, width: usable ? 1.6 : 1),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Expanded(
                  child: Text(name,
                      style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15))),
              if (p == null || !p.available)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                  decoration: BoxDecoration(
                      color: AppColors.border, borderRadius: BorderRadius.circular(20)),
                  child: Text(loc.t('cart_installment_soon'),
                      style: const TextStyle(fontSize: 11, color: AppColors.textSecondary)),
                ),
            ]),
            const SizedBox(height: 8),
            if (q == null)
              Text(loc.t('inst_term_unavailable'), style: AppText.caption)
            else
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(loc.t('inst_total'), style: AppText.caption),
                    Text(_som(q.total),
                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                  ]),
                  Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                    Text(loc.t('inst_monthly'), style: AppText.caption),
                    Text('${_som(q.monthly)} × ${q.months} ${loc.t('cart_months')}',
                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                  ]),
                ],
              ),
            if (q != null && p != null && !p.available && p.estimated)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(loc.t('inst_estimate_unconfirmed'), style: AppText.caption),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final allMonths = rates.allMonths;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.card,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          _seg(loc.t('cart_pay_cash'), !installment, () => onMode(false)),
          const SizedBox(width: 8),
          _seg(loc.t('inst_pay_installment'), installment, () => onMode(true)),
        ]),
        if (installment) ...[
          const SizedBox(height: 12),
          Text(loc.t('inst_term'), style: AppText.label),
          const SizedBox(height: 6),
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (final m in allMonths)
              ChoiceChip(
                label: Text('$m ${loc.t('cart_months')}'),
                selected: months == m,
                onSelected: (_) => onMonths(m),
              ),
          ]),
          const SizedBox(height: 12),
          _providerCard(loc, 'Uzum Nasiya', rates.uzum),
          const SizedBox(height: 10),
          _providerCard(loc, 'Anorbank', rates.anor),
          const SizedBox(height: 10),
          Text(loc.t('inst_note'), style: AppText.caption),
        ],
      ]),
    );
  }
}
