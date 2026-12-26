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
  markingTests();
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

  testWidgets('ghost: devorda tap -> vertikal ustun (manfiy qatorlar bilan), strelka 10 mm, Qo\'yish va Ortga', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 3200);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_host(const TilePlannerScreen()));
    await tester.pump();
    // Tap'dan oldin devor bo'sh: Qo'yish yo'q.
    expect(find.byKey(const Key('put')), findsNothing);
    // 3000x2400 devor markazi (1500,1200); plitka 300x600, chok 3 -> vertikal ustun: j = -2..2 (3 to'liq + 2 qirqilgan = 5).
    await tester.tapAt(tester.getCenter(find.byKey(const Key('ghost-canvas'))));
    await tester.pump();
    expect(find.byKey(const Key('put')), findsOneWidget);
    expect(find.text('5'), findsWidgets);
    expect(find.text('3'), findsWidgets); // to'liq
    // Devor tashqarisiga strelka bilan chiqib bo'lmaydi: chetga qadar bosilsa nuqta qoladi (validatsiya).
    await tester.tap(find.byKey(const Key('arrow-up')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('put')));
    await tester.pump();
    expect(find.byKey(const Key('put')), findsNothing); // ghost yo'qoldi
    await tester.scrollUntilVisible(find.byKey(const Key('project-save')), 300, scrollable: find.byType(Scrollable).first);
    expect(find.byKey(const Key('project-save')), findsOneWidget); // qatlam bor — saqlash/ulashish ochiladi
    expect(find.byKey(const Key('project-share')), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('ghost-canvas')), -300, scrollable: find.byType(Scrollable).first);
    expect(find.byKey(const Key('undo')), findsOneWidget);
    await tester.tap(find.byKey(const Key('undo')));
    await tester.pump();
    expect(find.byKey(const Key('undo')), findsNothing);
  });

  testWidgets('ghost: eshik ustiga tap qabul qilinmaydi', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 3200);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_host(const TilePlannerScreen()));
    await tester.pump();
    await tester.scrollUntilVisible(find.byType(FilledButton).last, 300, scrollable: find.byType(Scrollable).first);
    await tester.tap(find.byType(FilledButton).first); // + Eshik (markaz)
    await tester.pump();
    await tester.scrollUntilVisible(find.byKey(const Key('ghost-canvas')), -300, scrollable: find.byType(Scrollable).first);
    await tester.tapAt(tester.getCenter(find.byKey(const Key('ghost-canvas')))); // eshik markazi
    await tester.pump();
    expect(find.byKey(const Key('put')), findsNothing);
  });
}

void markingTests() {
  Future<void> setup(WidgetTester tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 3200);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_host(const TilePlannerScreen()));
    await tester.pump();
  }

  Future<void> tapFrac(WidgetTester tester, double fx, double fy) async {
    final f = find.byKey(const Key('ghost-canvas'));
    final tl = tester.getTopLeft(f), sz = tester.getSize(f);
    await tester.tapAt(tl + Offset(sz.width * fx, sz.height * fy));
    await tester.pump();
  }

  testWidgets('nuqtalar bilan devor: 4 ta nuqta avtomatik yopilmaydi, yopish -> tasdiq -> ghost ishlaydi', (tester) async {
    await setup(tester);
    await tester.tap(find.byKey(const Key('mark-toggle')));
    await tester.pump();
    for (final p in [(0.1, 0.9), (0.9, 0.9), (0.9, 0.1), (0.1, 0.1)]) {
      await tapFrac(tester, p.$1, p.$2);
    }
    expect(find.byKey(const Key('mark-confirm')), findsNothing); // to'rtinchi nuqtadan so'ng avtomatik yopilmadi
    await tester.tap(find.byKey(const Key('mark-close')));
    await tester.pump();
    final confirm = find.byKey(const Key('mark-confirm'));
    expect(tester.widget<FilledButton>(confirm).onPressed, isNotNull);
    await tester.tap(confirm);
    await tester.pump();
    expect(find.byKey(const Key('mark-reset')), findsOneWidget);
    await tapFrac(tester, 0.5, 0.5);                              // ghost: devor ichida
    expect(find.byKey(const Key('put')), findsOneWidget);
    await tapFrac(tester, 0.02, 0.02);                            // konturdan tashqarida — rad etiladi, avvalgi belgi qoladi
    expect(find.byKey(const Key('put')), findsOneWidget);
  });

  testWidgets("o'zini kesuvchi kontur tasdiqlanmaydi", (tester) async {
    await setup(tester);
    await tester.tap(find.byKey(const Key('mark-toggle')));
    await tester.pump();
    for (final p in [(0.1, 0.1), (0.9, 0.9), (0.9, 0.1), (0.1, 0.9)]) {
      await tapFrac(tester, p.$1, p.$2);
    }
    await tester.tap(find.byKey(const Key('mark-close')));
    await tester.pump();
    expect(tester.widget<FilledButton>(find.byKey(const Key('mark-confirm'))).onPressed, isNull);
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
