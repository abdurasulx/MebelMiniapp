import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/locale_store.dart';
import 'package:furniture_platform_mobile/models.dart';
import 'package:furniture_platform_mobile/widgets/shop_parts.dart';
import 'package:provider/provider.dart';

Widget _wrap(Widget child) => ChangeNotifierProvider(
      create: (_) => LocaleStore(),
      child: MaterialApp(home: Scaffold(body: SingleChildScrollView(child: child))),
    );

const _twelve = ['A1', 'B2', 'C3', 'D4', 'E5', 'F6', 'G7', 'H8', 'I9', 'J10', 'K11', 'L12'];

void main() {
  test('Company parses service areas and rounded map point; old API tolerated', () {
    final c = Company.fromJson({
      'id': '1', 'name': 'T', 'slug': 't',
      'service_areas': ['Andijon', "Farg'ona"],
      'public_address': {'short': 'x', 'full': 'y', 'coordinates': {'lat': 40.783, 'lng': 72.349}},
    });
    expect(c.serviceAreas, ['Andijon', "Farg'ona"]);
    expect(c.mapLat, 40.783);
    expect(c.mapLng, 72.349);
    final old = Company.fromJson({'id': '1', 'name': 'T', 'slug': 't'});
    expect(old.serviceAreas, isEmpty);
    expect(old.mapLat, isNull);
  });

  testWidgets('3 or fewer areas are all shown without +N', (t) async {
    await t.pumpWidget(_wrap(const ServiceAreasGrid(areas: ['A1', 'B2', 'C3'])));
    expect(find.text('A1'), findsOneWidget);
    expect(find.text('C3'), findsOneWidget);
    expect(find.textContaining('+'), findsNothing);
  });

  testWidgets('many areas: 2 shown + "+10", tap expands to all 12', (t) async {
    await t.pumpWidget(_wrap(const ServiceAreasGrid(areas: _twelve)));
    expect(find.text('A1'), findsOneWidget);
    expect(find.text('B2'), findsOneWidget);
    expect(find.text('C3'), findsNothing);
    expect(find.text('+10'), findsOneWidget);
    await t.tap(find.text('+10'));
    await t.pumpAndSettle();
    for (final a in _twelve) {
      expect(find.text(a), findsOneWidget);
    }
    expect(find.text('+10'), findsNothing);
  });
}
