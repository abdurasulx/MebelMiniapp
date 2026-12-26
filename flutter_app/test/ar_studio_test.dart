import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/ar_studio_store.dart';
import 'package:furniture_platform_mobile/l10n/app_locale.dart';
import 'package:furniture_platform_mobile/l10n/strings.dart';

/// AR Studio PRO: huquq mantig'i (PRO bo'lmasa HECH QANDAY PRO vosita ko'rinmaydi) va matnlar 9 tilda.
void main() {
  test('PRO bo\'lmasa hech bir funksiya ochiq emas', () {
    final s = ARStudioStore();
    expect(s.isPro, isFalse);
    expect(s.has('tile'), isFalse);
    s.entitlement = {'active': false, 'features': ['tile']}; // server features'ni bo'sh yuborsa ham
    expect(s.has('tile'), isFalse);
  });

  test('PRO faol bo\'lsa faqat tarifdagi funksiyalar ochiladi', () {
    final s = ARStudioStore();
    s.entitlement = {
      'active': true,
      'features': ['tile', 'wallpaper'],
      'expires_at': '2030-01-01T00:00:00+00:00',
      'canceled': true,
    };
    expect(s.isPro, isTrue);
    expect(s.has('tile'), isTrue);
    expect(s.has('estimate'), isFalse);
    expect(s.canceled, isTrue);
    expect(s.expiry!.year, anyOf(2029, 2030));
  });

  const keys = [
    'ars_title', 'ars_subtitle', 'ars_free_title', 'ars_free_item', 'ars_pro_title', 'ars_f_tile',
    'ars_f_wallpaper', 'ars_f_grout', 'ars_f_projects', 'ars_f_calculator', 'ars_f_estimate',
    'ars_active', 'ars_active_until', 'ars_inactive', 'ars_canceled_note', 'ars_plans',
    'ars_per_month', 'ars_per_year', 'ars_how_to', 'ars_contact', 'ars_no_plans',
  ];
  for (final l in supportedLocales) {
    test('${l.code}: AR Studio matnlari to\'liq', () {
      for (final k in keys) {
        expect(tr(l.code, k), isNot(k), reason: '${l.code} da "$k" yo\'q');
      }
      expect(tr(l.code, 'ars_active_until'), contains('%s'));
    });
  }
}
