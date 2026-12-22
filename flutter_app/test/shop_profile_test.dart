import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/models.dart';

void main() {
  test('Company parses public shop fields', () {
    final c = Company.fromJson({
      'id': '1',
      'name': 'Test',
      'slug': 't',
      'product_count': 6,
      'joined_year': 2026,
      'is_new_seller': true,
      'viloyat_display': 'Andijon viloyati',
      'public_address': {'short': 'Oltinko‘l', 'full': 'To‘liq manzil', 'coordinates': null},
    });
    expect(c.productCount, 6);
    expect(c.joinedYear, 2026);
    expect(c.isNewSeller, true);
    expect(c.addressShort, 'Oltinko‘l');
    expect(c.addressFull, 'To‘liq manzil');
  });

  test('Company tolerates old API without new fields', () {
    final c = Company.fromJson({'id': '1', 'name': 'T', 'slug': 't'});
    expect(c.productCount, isNull);
    expect(c.isNewSeller, isNull);
    expect(c.addressShort, isNull);
  });

  test('Paginated.nextPath strips host and api prefix', () {
    final p = Paginated<int>.fromJson({
      'count': 30,
      'next': 'https://vidamarket.uz/api/v1/products/?company=t&page=2',
      'results': <dynamic>[],
    }, (j) => 0);
    expect(p.nextPath, '/products/?company=t&page=2');
    final last = Paginated<int>.fromJson({'count': 1, 'next': null, 'results': <dynamic>[]}, (j) => 0);
    expect(last.nextPath, isNull);
  });
}
