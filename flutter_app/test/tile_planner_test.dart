import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/ar_studio_store.dart';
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
