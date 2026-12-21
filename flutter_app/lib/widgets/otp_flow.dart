import '../countries.dart';

/// SMS yuborilgan urinishning holati: qaysi raqamga, qachon qayta yuborish
/// mumkin, kod qachon eskiradi. Vaqt **muddat (deadline)** sifatida saqlanadi —
/// dialog ochilishi, qayta chizilish yoki boshqa ilovaga o'tish hisobni
/// qaytadan boshlamaydi.
class OtpFlow {
  /// Backend `apps/users/views.py::_consume_otp` — kod 5 daqiqa amal qiladi.
  static const codeLifetime = Duration(minutes: 5);

  final DateTime Function() _now;
  OtpFlow({DateTime Function()? now}) : _now = now ?? DateTime.now;

  CountryInfo? sentCountry;
  String? sentDigits;
  DateTime? _resendAt;
  DateTime? _expiresAt;

  /// Har yangi yuborish yoki chiqishda oshadi: eski urinishga kechikib kelgan
  /// javob e'tiborga olinmaydi.
  int attempt = 0;

  bool get hasSent => sentDigits != null;
  String? get sentPhone => hasSent ? '${sentCountry!.dialCode}$sentDigits' : null;

  int bump() => ++attempt;

  void markSent(CountryInfo country, String digits, int resendAfterSeconds) {
    sentCountry = country;
    sentDigits = digits;
    final now = _now();
    _resendAt = now.add(Duration(seconds: resendAfterSeconds));
    _expiresAt = now.add(codeLifetime);
  }

  int get resendSecondsLeft {
    final at = _resendAt;
    if (at == null) return 0;
    final ms = at.difference(_now()).inMilliseconds;
    return ms <= 0 ? 0 : (ms / 1000).ceil();
  }

  bool get codeExpired => _expiresAt != null && !_now().isBefore(_expiresAt!);

  /// Chiqish: vaqtinchalik raqam va taymerlar tozalanadi.
  void reset() {
    sentCountry = null;
    sentDigits = null;
    _resendAt = null;
    _expiresAt = null;
    attempt++;
  }
}

/// "+998901234567" ko'rinishidagi raqamni o'qilishi qulay shaklga keltiradi.
String formatPhone(CountryInfo country, String digits) {
  final groups = digits.length == 9
      ? [2, 3, 2, 2]
      : digits.length == 10
          ? [3, 3, 2, 2]
          : [digits.length];
  final parts = <String>[];
  var i = 0;
  for (final g in groups) {
    if (i >= digits.length) break;
    final end = (i + g) > digits.length ? digits.length : i + g;
    parts.add(digits.substring(i, end));
    i = end;
  }
  return '${country.dialCode} ${parts.join(' ')}';
}
