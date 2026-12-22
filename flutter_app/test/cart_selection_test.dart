import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/cart_store.dart';
import 'package:shared_preferences/shared_preferences.dart';

CartItem _item(String firm, String id, {int qty = 1, double price = 1000}) => CartItem(
      productId: id,
      productName: 'P$id',
      companyId: firm,
      companyName: 'Firma $firm',
      variantId: 'v$id',
      variantName: 'V',
      width: 1,
      height: 1,
      depth: 1,
      unitM3Price: price,
      qty: qty,
    );

CartStore _store() {
  SharedPreferences.setMockInitialValues({});
  final s = CartStore();
  s.seed([_item('A', '1'), _item('A', '2', qty: 2), _item('B', '3'), _item('C', '4')]);
  return s;
}

void main() {
  test('only one firm is selected at a time, even in cash mode (initial normalization)', () {
    final s = _store();
    expect(s.lockedCompanyId, 'A');
    expect(s.selectedItems.every((i) => i.companyId == 'A'), true);
    expect(s.selectedCount, 3); // A1 + A2(qty 2)
  });

  test('only selected items count toward the total', () {
    final s = _store();
    s.toggleItem(1); // A2 (qty 2) belgisi olinadi
    expect(s.selectedCount, 1);
    expect(s.selectedTotal, 1000);
    expect(s.total, 5000); // savatdagi umumiy summa o'zgarmaydi
  });

  test('items of other firms are locked until the selected firm is cleared', () {
    final s = _store();
    final b = s.items.firstWhere((i) => i.companyId == 'B');
    expect(s.canSelect(b), false);
    s.toggleItem(s.items.indexOf(b)); // bloklangan
    expect(b.selected, false);
    s.setCompanySelected('B', true);
    expect(b.selected, false);
    s.setCompanySelected('A', false); // birinchi firmadan belgi olinadi
    expect(s.lockedCompanyId, isNull);
    s.setCompanySelected('B', true);
    expect(s.lockedCompanyId, 'B');
    expect(s.canSelect(s.items.firstWhere((i) => i.companyId == 'A')), false);
  });

  test('switching to installment keeps the single selected firm', () {
    final s = _store();
    s.setMode('installment');
    expect(s.lockedCompanyId, 'A');
    expect(s.selectedItems.every((i) => i.companyId == 'A'), true);
    s.setMode('cash');
    expect(s.lockedCompanyId, 'A');
  });

  test('removeItems drops only the ordered firm; other firms stay for the next order', () {
    final s = _store();
    final ordered = s.selectedItems;
    s.removeItems(ordered);
    expect(s.items.map((i) => i.companyId).toSet(), {'B', 'C'});
    // navbatdagi firma avtomatik belgilanadi (buyurtmalar bittadan, ketma-ket)
    expect(s.selectedItems.map((i) => i.productId), ['3']);
  });
}
