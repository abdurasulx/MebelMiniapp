import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/auth_store.dart';
import 'package:furniture_platform_mobile/countries.dart';
import 'package:furniture_platform_mobile/locale_store.dart';
import 'package:furniture_platform_mobile/screens/auth_screen.dart';
import 'package:furniture_platform_mobile/theme.dart';
import 'package:furniture_platform_mobile/widgets/otp_flow.dart';
import 'package:provider/provider.dart';

/// Telefon orqali kirish: orqaga bosish, raqamni tasdiqlash/tahrirlash,
/// kechikkan javob (VIDA_Phone_Auth_UX.md qabul mezonlari).
class _FakeAuth extends AuthStore {
  final requested = <String>[];
  Completer<OTPRequestResult?>? pending;

  @override
  Future<OTPRequestResult?> requestOTP(String phone) async {
    requested.add(phone);
    if (pending != null) return pending!.future;
    return OTPRequestResult(resendAfter: 30);
  }

  @override
  Future<bool> verifyOTP(String phone, String code) async => false;
}

late _FakeAuth auth;

Future<void> _open(WidgetTester tester) async {
  tester.view.physicalSize = const Size(800, 2200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  auth = _FakeAuth();
  await tester.pumpWidget(MultiProvider(
    providers: [
      ChangeNotifierProvider(create: (_) => LocaleStore()),
      ChangeNotifierProvider<AuthStore>.value(value: auth),
    ],
    child: MaterialApp(
      theme: buildAppTheme(),
      home: Builder(
        builder: (context) => Scaffold(
          body: TextButton(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const AuthScreen())),
            child: const Text('SAVAT'),
          ),
        ),
      ),
    ),
  ));
  await tester.tap(find.text('SAVAT'));
  await tester.pumpAndSettle();
}

Future<void> _back(WidgetTester tester) async {
  await tester.binding.handlePopRoute();
  await tester.pumpAndSettle();
}

Future<void> _type(WidgetTester tester, String text) async {
  await tester.enterText(find.byType(TextField).first, text);
  await tester.pump();
}

Future<void> _tap(WidgetTester tester, String label) async {
  await tester.tap(find.text(label).last);
  await tester.pumpAndSettle();
}

Future<void> _toCodeStep(WidgetTester tester) async {
  await _type(tester, '901234567');
  await _tap(tester, 'Davom etish');
  await _tap(tester, 'Ha, kodni yuborish');
}

String _phoneText(WidgetTester tester) => tester.widget<TextField>(find.byType(TextField).first).controller!.text;

void main() {
  testWidgets('bo\'sh maydonda orqaga — darhol oldingi sahifa', (tester) async {
    await _open(tester);
    await _back(tester);
    expect(find.text('SAVAT'), findsOneWidget);
  });

  testWidgets('qisman raqam tasdiqsiz yo\'qolmaydi', (tester) async {
    await _open(tester);
    await _type(tester, '9012');
    await _back(tester);
    expect(find.text('Kirishdan chiqasizmi?'), findsOneWidget);
    await _tap(tester, 'Davom etish');
    expect(_phoneText(tester), '9012');
    expect(find.text('Kirishdan chiqasizmi?'), findsNothing);
  });

  testWidgets('tasdiqlash oynasida tahrirlash tanlansa SMS ketmaydi', (tester) async {
    await _open(tester);
    await _type(tester, '901234567');
    await _tap(tester, 'Davom etish');
    expect(find.text('+998 90 123 45 67'), findsOneWidget);
    await _tap(tester, 'Raqamni tahrirlash');
    expect(auth.requested, isEmpty);
  });

  testWidgets('kod oynasida orqaga uchta tanlov; davom etishda yozilgan kod saqlanadi', (tester) async {
    await _open(tester);
    await _toCodeStep(tester);
    expect(auth.requested, ['+998901234567']);
    await _type(tester, '12');
    await _back(tester);
    expect(find.text('Kodni kiritishda davom etish'), findsOneWidget);
    expect(find.text('Raqamni tahrirlash'), findsOneWidget);
    expect(find.text('Tasdiqlashdan chiqish'), findsOneWidget);
    // yana orqaga — faqat oyna yopiladi (davom etish bilan bir xil)
    await _back(tester);
    expect(find.text('Kodni kiritishda davom etish'), findsNothing);
    expect(_phoneText(tester), '12');
  });

  testWidgets('raqam o\'zgarmasa qaytishda yangi SMS yo\'q', (tester) async {
    await _open(tester);
    await _toCodeStep(tester);
    await _tap(tester, 'Tahrirlash');
    expect(_phoneText(tester), '901234567');
    await _tap(tester, 'Davom etish');
    expect(auth.requested.length, 1);
    expect(find.text('Tahrirlash'), findsOneWidget); // yana kod oynasi
  });

  testWidgets('o\'zgartirib orqaga: saqlamasdan qaytish so\'raladi', (tester) async {
    await _open(tester);
    await _toCodeStep(tester);
    await _tap(tester, 'Tahrirlash');
    await _type(tester, '901111111');
    await _back(tester);
    expect(find.text('Yangi raqamni saqlamasdan qaytasizmi?'), findsOneWidget);
    await _tap(tester, 'Avvalgi raqamga qaytish');
    expect(find.text('+998 90 123 45 67'), findsOneWidget);
    expect(auth.requested.length, 1);
  });

  testWidgets('yangi raqam tasdiqlansa yangi SMS va toza kod maydoni', (tester) async {
    await _open(tester);
    await _toCodeStep(tester);
    await _type(tester, '12');
    await _tap(tester, 'Tahrirlash');
    await _type(tester, '901111111');
    await _tap(tester, 'Davom etish');
    await _tap(tester, 'Ha, kodni yuborish');
    expect(auth.requested, ['+998901234567', '+998901111111']);
    expect(_phoneText(tester), isEmpty);
  });

  testWidgets('chiqishda savatga qaytadi', (tester) async {
    await _open(tester);
    await _toCodeStep(tester);
    await _back(tester);
    await _tap(tester, 'Tasdiqlashdan chiqish');
    expect(find.text('SAVAT'), findsOneWidget);
  });

  testWidgets('chiqilgach kechikkan SMS javobi sahifani ochmaydi', (tester) async {
    await _open(tester);
    auth.pending = Completer<OTPRequestResult?>();
    await _type(tester, '901234567');
    await tester.tap(find.text('Davom etish').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ha, kodni yuborish'));
    await tester.pump(const Duration(milliseconds: 500));
    await tester.binding.handlePopRoute();
    await tester.pump(const Duration(milliseconds: 500));
    await tester.tap(find.text('Kirishdan chiqish'));
    await tester.pump(const Duration(seconds: 1));
    auth.pending!.complete(OTPRequestResult(resendAfter: 30));
    await tester.pumpAndSettle();
    expect(find.text('SAVAT'), findsOneWidget);
    expect(find.byType(AuthScreen), findsNothing);
  });

  test('qayta yuborish va kod muddati vaqt bo\'yicha hisoblanadi', () {
    var now = DateTime(2026, 1, 1, 12);
    final flow = OtpFlow(now: () => now);
    flow.markSent(cisCountries.first, '901234567', 24);
    now = now.add(const Duration(seconds: 5));
    expect(flow.resendSecondsLeft, 19); // dialog ochilishi hisobni qayta boshlamaydi
    expect(flow.codeExpired, isFalse);
    now = now.add(const Duration(minutes: 5));
    expect(flow.resendSecondsLeft, 0);
    expect(flow.codeExpired, isTrue);
    expect(formatPhone(cisCountries.first, '901234567'), '+998 90 123 45 67');
  });
}
