import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/locale_store.dart';
import 'package:furniture_platform_mobile/models.dart';
import 'package:furniture_platform_mobile/widgets/dimension_badge.dart';
import 'package:provider/provider.dart';

Widget _wrap(Widget child) => ChangeNotifierProvider(
      create: (_) => LocaleStore(),
      child: MaterialApp(home: Scaffold(body: Center(child: child))),
    );

void main() {
  test('Variant and Product parse server badge fields', () {
    final v = Variant.fromJson({
      'id': 'v', 'name': 'A', 'base_price': '1000',
      'dimension_badge': 'pro', 'accuracy_percent': null, 'model_is_ai': true,
    });
    expect(v.dimensionBadge, 'pro');
    expect(v.accuracyPercent, isNull);
    expect(v.modelIsAi, true);
    final old = Variant.fromJson({'id': 'v', 'name': 'A', 'base_price': '1'});
    expect(old.dimensionBadge, isNull);
  });

  testWidgets('no badge renders nothing', (t) async {
    await t.pumpWidget(_wrap(const DimensionBadge(badge: null)));
    expect(find.text('PRO'), findsNothing);
    expect(find.text('AI Generated'), findsNothing);
  });

  testWidgets('AI badge opens explanation; no percent before tests', (t) async {
    await t.pumpWidget(_wrap(const DimensionBadge(badge: 'ai_generated')));
    expect(find.text('AI Generated'), findsOneWidget);
    await t.tap(find.text('AI Generated'));
    await t.pumpAndSettle();
    expect(find.textContaining('taxminiy'), findsWidgets);
    expect(find.textContaining('95%'), findsNothing);
  });

  testWidgets('AI badge shows percent only when server sends it', (t) async {
    await t.pumpWidget(
        _wrap(const DimensionBadge(badge: 'ai_generated', accuracy: 95)));
    await t.tap(find.text('AI Generated'));
    await t.pumpAndSettle();
    expect(find.textContaining('95%'), findsOneWidget);
    expect(find.textContaining('5%'), findsWidgets);
  });

  testWidgets('PRO badge opens seller-confirmed text', (t) async {
    await t.pumpWidget(_wrap(const DimensionBadge(badge: 'pro')));
    await t.tap(find.text('PRO'));
    await t.pumpAndSettle();
    expect(find.text('O‘lchamlarni sotuvchi tasdiqlagan'), findsOneWidget);
  });
}
