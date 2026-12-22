import 'api_client.dart';

/// Nasiya stavkalari (`GET /installments/rates/`) va narx hisobi — web `installments.js` bilan bir xil:
/// base = narx × factor; jami = base × (1 + markup%); oylik = jami / oy. Taxminiy: aniq summa shartnomada.
class InstallmentTerm {
  final double factor;
  final double markup;
  const InstallmentTerm(this.factor, this.markup);
}

class InstallmentQuote {
  final int total;
  final int monthly;
  final int months;
  const InstallmentQuote(this.total, this.monthly, this.months);
}

class ProviderRates {
  final String code;
  final bool available;
  final bool estimated;
  final Map<int, InstallmentTerm> terms;
  const ProviderRates(this.code, this.available, this.estimated, this.terms);

  List<int> get months => terms.keys.toList()..sort();

  InstallmentQuote? quote(double price, int months) {
    final t = terms[months];
    if (t == null || price <= 0) return null;
    final total = (price * t.factor * (1 + t.markup / 100)).round();
    return InstallmentQuote(total, (total / months).round(), months);
  }
}

class InstallmentRates {
  final Map<String, ProviderRates> providers;
  const InstallmentRates(this.providers);

  static const empty = InstallmentRates({});

  ProviderRates? get uzum => providers['uzum'];
  ProviderRates? get anor => providers['anor'];
  bool get uzumAvailable => uzum?.available == true && (uzum?.terms.isNotEmpty ?? false);

  /// Hamma provayderlar muddatlarining birlashmasi (tartiblangan).
  List<int> get allMonths {
    final set = <int>{for (final p in providers.values) ...p.terms.keys};
    return set.toList()..sort();
  }

  static Future<InstallmentRates> load() async {
    final j = await ApiClient.instance.get('/installments/rates/', (j) => j) as Map;
    final out = <String, ProviderRates>{};
    final provs = (j['providers'] as Map?) ?? {};
    provs.forEach((code, v) {
      final m = v as Map;
      final terms = <int, InstallmentTerm>{};
      ((m['terms'] as Map?) ?? {}).forEach((k, t) {
        final months = int.tryParse('$k');
        if (months == null) return;
        terms[months] = InstallmentTerm(
          (t['factor'] as num).toDouble(),
          (t['markup'] as num).toDouble(),
        );
      });
      out['$code'] = ProviderRates('$code', m['available'] == true, m['estimated'] == true, terms);
    });
    return InstallmentRates(out);
  }
}
