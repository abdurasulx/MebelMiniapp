import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/ar_studio_store.dart';
import 'package:furniture_platform_mobile/ar_engine/catalog.dart';
import 'package:furniture_platform_mobile/auth_store.dart';
import 'package:furniture_platform_mobile/locale_store.dart';
import 'package:furniture_platform_mobile/screens/ar_studio/tile_planner_screen.dart';
import 'package:furniture_platform_mobile/screens/ar_studio_screen.dart';
import 'package:provider/provider.dart';

Widget _host(Widget child, {ARStudioStore? studio}) => MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => LocaleStore()),
        // Kirgan foydalanuvchi: sahifa ochilganda huquq serverdan yangilanadi (testda tarmoq yo'q — eski holat qoladi).
        ChangeNotifierProvider(create: (_) => AuthStore()..isAuthenticated = true),
        ChangeNotifierProvider<ARStudioStore>.value(value: studio ?? ARStudioStore()),
      ],
      child: MaterialApp(home: child),
    );

void main() {
  catalogTests();
  testWidgets('PRO bo\'lmagan hisobda plitka vositasi UMUMAN ko\'rinmaydi', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 2400);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_host(const ARStudioScreen()));
    await tester.pump();
    expect(find.byIcon(Icons.straighten_rounded), findsNothing);
  });

  testWidgets('PRO (tile) bor hisobda vosita ko\'rinadi', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 2400);
    addTearDown(tester.view.reset);
    final studio = ARStudioStore()
      ..entitlement = {'active': true, 'features': ['tile', 'wallpaper'], 'expires_at': '2099-01-01T00:00:00+00:00'};
    await tester.pumpWidget(_host(const ARStudioScreen(), studio: studio));
    await tester.pump();
    expect(find.byIcon(Icons.straighten_rounded), findsOneWidget);
  });

  testWidgets('PRO bor, lekin tarifda "tile" yo\'q — vosita ko\'rinmaydi', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 2400);
    addTearDown(tester.view.reset);
    final studio = ARStudioStore()..entitlement = {'active': true, 'features': ['wallpaper']};
    await tester.pumpWidget(_host(const ARStudioScreen(), studio: studio));
    await tester.pump();
    expect(find.byIcon(Icons.straighten_rounded), findsNothing);
  });

  testWidgets('planner: 3000x2400 devor, 300x600 plitka, chok 3 -> 40 plitka (27 to\'liq + 13 qirqilgan), 8 qadoq', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 3200);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_host(const TilePlannerScreen()));
    await tester.pump();
    // Standart: markazlangan boshlanish. Markazlash o'chirilsa — fixture bilan bir xil (origin 0,0).
    await tester.scrollUntilVisible(find.byType(SwitchListTile), 300, scrollable: find.byType(Scrollable).first);
    await tester.tap(find.byType(SwitchListTile));
    await tester.pump();
    expect(find.text('40'), findsWidgets); // jami plitka
    expect(find.text('13'), findsWidgets); // qirqilgan
    expect(find.text('27'), findsWidgets); // to'liq
  });
}

void catalogTests() {
  test('katalog JSON: plitka va oboy o\'lchamlari/ranglari to\'g\'ri o\'qiladi', () {
    final t = ARCatalogMaterial.fromJson({
      'id': '1', 'kind': 'tile', 'name': 'Marmar', 'source': 'test', 'width_mm': 600, 'height_mm': 1200,
      'pack_qty': 2, 'grout_default_mm': 2, 'style': {'pattern': 'marble', 'base': '#F2F2EE', 'accent': '#A9A9A4'},
    });
    expect(t.isTile, true);
    expect(t.sizeLabel, '600×1200 mm');
    expect(t.base.toARGB32(), 0xFFF2F2EE);
    final w = ARCatalogMaterial.fromJson({
      'id': '2', 'kind': 'wallpaper', 'name': 'Damask', 'width_mm': 1060, 'roll_length_mm': 10050,
      'pattern_repeat_mm': 640, 'match_type': 'offset', 'style': {},
    });
    expect(w.isWallpaper, true);
    expect(w.sizeLabel, '1060×1005 cm');
    expect(w.repeat, 640);
  });
}
