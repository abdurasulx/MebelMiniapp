import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/installment_rates.dart';

void main() {
  const f10 = 1.04 / 0.9;
  final uzum = ProviderRates('uzum', true, true, {
    3: InstallmentTerm(f10, 0),
    6: InstallmentTerm(f10, 26),
    12: InstallmentTerm(f10, 44),
  });

  test('quote follows price × factor × (1 + markup) and monthly = total / months', () {
    final q = uzum.quote(123443, 3)!;
    expect(q.total, (123443 * f10).round());
    expect(q.monthly, (q.total / 3).round());
    final q6 = uzum.quote(123443, 6)!;
    expect(q6.total, (123443 * f10 * 1.26).round());
    expect(q6.months, 6);
  });

  test('unknown term or non-positive price gives null', () {
    expect(uzum.quote(100000, 24), isNull);
    expect(uzum.quote(0, 3), isNull);
  });

  test('allMonths merges providers; uzumAvailable needs available and terms', () {
    final r = InstallmentRates({
      'uzum': uzum,
      'anor': ProviderRates('anor', false, true, {3: const InstallmentTerm(1.04, 12), 24: const InstallmentTerm(1.04, 60)}),
    });
    expect(r.allMonths, [3, 6, 12, 24]);
    expect(r.uzumAvailable, true);
    expect(InstallmentRates({'uzum': ProviderRates('uzum', false, true, {3: const InstallmentTerm(1, 0)})}).uzumAvailable, false);
    expect(InstallmentRates.empty.uzumAvailable, false);
  });
}
