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
  test('only selected items count toward the total', () {
    final s = _store();
    expect(s.selectedCount, 5);
    s.toggleItem(1); // A2 (qty 2) belgisi olinadi
    expect(s.selectedCount, 3);
    expect(s.selectedTotal, 3000);
    expect(s.total, 5000); // savatdagi umumiy summa o'zgarmaydi
    expect(s.selectedItems.map((i) => i.productId), ['1', '3', '4']);
  });

  test('company checkbox selects/clears the whole firm', () {
    final s = _store();
    s.setCompanySelected('A', false);
    expect(s.selectedItems.every((i) => i.companyId != 'A'), true);
    s.setCompanySelected('A', true);
    expect(s.selectedItems.where((i) => i.companyId == 'A').length, 2);
  });

  test('installment keeps only the first selected firm; others are locked', () {
    final s = _store();
    s.setMode('installment');
    expect(s.lockedCompanyId, 'A');
    expect(s.selectedItems.every((i) => i.companyId == 'A'), true);
    final b = s.items.firstWhere((i) => i.companyId == 'B');
    expect(s.canSelect(b), false);
    s.toggleItem(s.items.indexOf(b)); // bloklangan: e'tiborga olinmaydi
    expect(b.selected, false);
    s.setCompanySelected('B', true);
    expect(b.selected, false);
  });

  test('after deselecting the locked firm another firm can be chosen; cash mode unlocks all', () {
    final s = _store();
    s.setMode('installment');
    s.setCompanySelected('A', false);
    expect(s.lockedCompanyId, isNull);
    s.setCompanySelected('B', true);
    expect(s.lockedCompanyId, 'B');
    s.setMode('cash');
    s.setCompanySelected('A', true);
    expect(s.selectedItems.map((i) => i.companyId).toSet(), {'A', 'B'});
  });

  test('removeItems drops only the ordered items; unselected stay in the cart', () {
    final s = _store();
    s.toggleItem(3); // C4 belgisi olinadi
    final ordered = s.selectedItems;
    s.removeItems(ordered);
    expect(s.items.map((i) => i.productId), ['4']);
  });
}
