import 'dart:async';
import 'package:flutter/foundation.dart' show kDebugMode;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:provider/provider.dart';
import '../auth_store.dart';
import '../countries.dart';
import '../locale_store.dart';
import '../theme.dart';
import '../widgets/auth_dialogs.dart';
import '../widgets/otp_flow.dart';
import '../widgets/otp_box_input.dart';
import 'profile_screen.dart';

enum _Step { phone, code, profile }

/// Kod/ism bosqichida pastki menyu yashirilsin (qarang root_screen.dart).
final ValueNotifier<bool> authFlowActive = ValueNotifier<bool>(false);

// Har bir tugma faqat O'ZI bosilganda spinner ko'rsatishi uchun — bitta
// umumiy `_busy` bo'lsa, masalan Google bosilganda "Kod yuborish" tugmasi
// ham (aslida bosilmagan bo'lsa-da) spinner'ga aylanib qolardi (barcha
// tugmalar bitta flagga qarab spinner chizardi).
enum _BusyAction { otp, verify, google, telegram, profile }

/// Faqat telefon+SMS-OTP orqali kirish (email/parol olib tashlandi — bitta,
/// oddiy oqim). Bosqichlar: davlat+raqam → 6-xonali kod (qayta yuborish
/// countdown bilan) → (agar birinchi marta kirsa) ism/familiya so'raladi.
class AuthScreen extends StatefulWidget {
  final bool isTab;
  const AuthScreen({super.key, this.isTab = false});
  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  static const _otpLength = 6; // backend OTPRequestView: 6 xonali kod

  CountryInfo _country = cisCountries.first;
  final _phoneController = TextEditingController();
  final _codeController = TextEditingController();
  final _firstNameController = TextEditingController();
  final _lastNameController = TextEditingController();
  String? _debugCode;
  _Step _step = _Step.phone;
  _BusyAction? _busyAction;
  bool get _busy => _busyAction != null;
  final _flow = OtpFlow();
  final _codeFocus = FocusNode();
  Timer? _ticker;
  bool _dialogOpen = false;
  bool _sendFailed = false;

  /// Kod oynasidan raqamni tahrirlashga qaytilgan holat.
  bool get _editing => _step == _Step.phone && _flow.hasSent;

  @override
  void initState() {
    super.initState();
    _phoneController.addListener(_onTextChanged);
    _firstNameController.addListener(_onTextChanged);
  }

  void _onTextChanged() => setState(() {});

  @override
  void dispose() {
    _phoneController.removeListener(_onTextChanged);
    _firstNameController.removeListener(_onTextChanged);
    _ticker?.cancel();
    _codeFocus.dispose();
    authFlowActive.value = false;
    _phoneController.dispose();
    _codeController.dispose();
    _firstNameController.dispose();
    _lastNameController.dispose();
    super.dispose();
  }

  String get _fullPhone =>
      '${_country.dialCode}${_phoneController.text.trim()}';

  bool get _phoneValid => _country.isValid(_phoneController.text.trim());

  /// Faqat ekranni yangilab turadi; vaqt hisobi `_flow`dagi muddatlarda.
  void _startTicker() {
    _ticker?.cancel();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted && _step == _Step.code) setState(() {});
    });
  }

  Future<void> _sendCode(CountryInfo country, String digits) async {
    if (_busy) return;
    final attempt = _flow.bump();
    setState(() {
      _busyAction = _BusyAction.otp;
      _sendFailed = false;
    });
    final auth = context.read<AuthStore>();
    final result = await auth.requestOTP('${country.dialCode}$digits');
    // Chiqilgan yoki almashtirilgan urinishning kechikkan javobi — e'tiborsiz.
    if (!mounted || attempt != _flow.attempt) return;
    setState(() {
      _busyAction = null;
      if (result == null) {
        _sendFailed = true;
        return;
      }
      _flow.markSent(country, digits, result.resendAfter);
      _debugCode = result.debugCode;
      _codeController.clear();
      _step = _Step.code;
      _startTicker();
    });
  }

  /// "Davom etish": raqam o'zgarmagan bo'lsa yangi SMS yuborilmaydi; aks holda
  /// yuborishdan oldin raqam tasdiqlatiladi.
  Future<void> _onContinue() async {
    if (_busy || _dialogOpen) return;
    final digits = _phoneController.text.trim();
    if (_flow.hasSent && _fullPhone == _flow.sentPhone) {
      setState(() => _step = _Step.code);
      return;
    }
    final loc = context.read<LocaleStore>();
    final ok = await _ask(() => askConfirmPhone(context, loc, formatPhone(_country, digits)));
    if (ok == true && mounted) await _sendCode(_country, digits);
  }

  Future<T?> _ask<T>(Future<T> Function() open) async {
    if (_dialogOpen) return null;
    setState(() => _dialogOpen = true);
    try {
      return await open();
    } finally {
      if (mounted) setState(() => _dialogOpen = false);
    }
  }

  Future<void> _verify(String code) async {
    final phone = _flow.sentPhone;
    if (phone == null || _busy) return;
    final attempt = _flow.attempt;
    setState(() => _busyAction = _BusyAction.verify);
    final auth = context.read<AuthStore>();
    final ok = await auth.verifyOTP(phone, code);
    if (!mounted) return;
    setState(() => _busyAction = null);
    if (!ok || attempt != _flow.attempt) return;
    if (_dialogOpen) Navigator.of(context, rootNavigator: true).pop();
    _ticker?.cancel();
    if (auth.isNewUser) {
      setState(() => _step = _Step.profile);
    } else {
      _leave();
    }
  }

  /// Jarayon boshlangan sahifaga qaytish (tab rejimida yopiladigan sahifa yo'q).
  /// `pop` — `PopScope` himoyasini ataylab chetlab o'tadi (tasdiqlangan chiqish).
  void _leave() {
    if (!widget.isTab && mounted) Navigator.of(context).pop();
  }

  void _exitFlow() {
    _ticker?.cancel();
    _flow.reset();
    setState(() {
      _phoneController.clear();
      _codeController.clear();
      _busyAction = null;
      _sendFailed = false;
      _step = _Step.phone;
    });
    _leave();
  }

  void _startEditing() {
    setState(() {
      _country = _flow.sentCountry!;
      _phoneController.text = _flow.sentDigits!;
      _phoneController.selection = TextSelection.collapsed(offset: _phoneController.text.length);
      _sendFailed = false;
      _step = _Step.phone;
    });
  }

  void _returnToCode() {
    setState(() {
      _country = _flow.sentCountry!;
      _phoneController.text = _flow.sentDigits!;
      _step = _Step.code;
    });
  }

  /// Yuqoridagi strelka, Android tizim tugmasi/ishorasi va iOS chetdan surish —
  /// hammasi shu bitta joyga keladi.
  Future<void> handleBack() async {
    if (_dialogOpen) return;
    FocusManager.instance.primaryFocus?.unfocus();
    final loc = context.read<LocaleStore>();
    if (_step == _Step.code) {
      final phone = formatPhone(_flow.sentCountry!, _flow.sentDigits!);
      final choice = await _ask(() => askCodeExit(context, loc, phone));
      if (!mounted || _step != _Step.code) return;
      if (choice == CodeExitChoice.edit) {
        _startEditing();
      } else if (choice == CodeExitChoice.exit) {
        _exitFlow();
      } else {
        _codeFocus.requestFocus();
      }
    } else if (_editing) {
      if (_fullPhone == _flow.sentPhone) {
        _returnToCode();
      } else {
        final revert = await _ask(() => askDiscardNewNumber(context, loc));
        if (mounted && revert == true) _returnToCode();
      }
    } else if (_step == _Step.phone && _phoneController.text.isNotEmpty) {
      final exit = await _ask(() => askPhoneExit(context, loc, verification: false));
      if (mounted && exit == true) _exitFlow();
    }
  }

  Future<void> _saveProfile() async {
    setState(() => _busyAction = _BusyAction.profile);
    final auth = context.read<AuthStore>();
    final ok = await auth.completeProfile(
      firstName: _firstNameController.text.trim(),
      lastName: _lastNameController.text.trim(),
    );
    setState(() => _busyAction = null);
    if (ok && mounted && !widget.isTab) Navigator.of(context).maybePop();
  }

  Future<void> _pickCountry() async {
    final selected = await showModalBottomSheet<CountryInfo>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          children: cisCountries
              .map(
                (c) => ListTile(
                  leading: Text(c.flag, style: const TextStyle(fontSize: 22)),
                  title: Text(c.name),
                  trailing: Text(c.dialCode),
                  onTap: () => Navigator.pop(ctx, c),
                ),
              )
              .toList(),
        ),
      ),
    );
    if (selected == null) return;
    setState(() {
      _country = selected;
      if (_phoneController.text.length > selected.phoneLength) {
        _phoneController.text = _phoneController.text.substring(
          0,
          selected.phoneLength,
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthStore>();
    final loc = context.watch<LocaleStore>();
    final flowActive = _step != _Step.phone;
    if (authFlowActive.value != flowActive) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) authFlowActive.value = flowActive;
      });
    }
    // Tab yashirin turganda (boshqa tab ochiq) orqaga tugmasini ushlab qolmaydi.
    final visible = TickerMode.valuesOf(context).enabled;
    final guarded = visible &&
        (_step == _Step.code || _editing || (_step == _Step.phone && _phoneController.text.isNotEmpty));
    final scaffold = Scaffold(
      appBar: AppBar(
        title:
            Text(widget.isTab ? loc.t('profile_title') : loc.t('auth_title')),
        automaticallyImplyLeading: !widget.isTab,
        leading: widget.isTab && (_step == _Step.code || _editing)
            ? BackButton(onPressed: handleBack)
            : null,
        actions: [
          IconButton(
            icon: const Icon(Icons.language_rounded, color: AppColors.deep),
            tooltip: 'Language',
            onPressed: () => pickLanguage(context),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_step == _Step.phone) _phoneStep(loc),
            if (_step == _Step.phone) _privacyLink(loc),
            if (_step == _Step.code) _codeStep(loc),
            if (_step == _Step.profile) _profileStep(loc),
            if (auth.errorMessage != null) ...[
              const SizedBox(height: 16),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.cardBorder),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.info_outline_rounded,
                        color: AppColors.textSecondary, size: 20),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            loc.t(auth.errorMessage!),
                            style: const TextStyle(
                              color: AppColors.textPrimary,
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              height: 1.35,
                            ),
                          ),
                          if (kDebugMode && auth.errorDetails != null) ...[
                            const SizedBox(height: 4),
                            Text(
                              auth.errorDetails!,
                              style: TextStyle(
                                color: AppColors.textSecondary,
                                fontSize: 11,
                                fontFamily: 'monospace',
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
    return PopScope(
      canPop: !guarded,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) handleBack();
      },
      // iOS: chetdan surish sahifani yopmaydi — o'rniga shu tanlov oynasi chiqadi.
      child: guarded && Theme.of(context).platform == TargetPlatform.iOS
          ? Stack(children: [
              scaffold,
              Positioned(
                left: 0,
                top: kToolbarHeight + MediaQuery.of(context).padding.top,
                bottom: 0,
                width: 20,
                child: GestureDetector(
                  behavior: HitTestBehavior.translucent,
                  onHorizontalDragEnd: (d) {
                    if ((d.primaryVelocity ?? 0) > 0) handleBack();
                  },
                ),
              ),
            ])
          : scaffold,
    );
  }

  Widget _privacyLink(LocaleStore loc) {
    return Center(
      child: TextButton(
        onPressed: () => launchUrl(
          Uri.parse('https://vidamarket.uz/privacy?lang=${loc.code}'),
          mode: LaunchMode.externalApplication,
        ),
        child: Text(loc.t('privacy_policy')),
      ),
    );
  }

  Widget _phoneStep(LocaleStore loc) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 16),
        // Branded VIDA Badge / Logo
        Center(
          child: Container(
            width: 68,
            height: 68,
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [AppColors.brandPressed, AppColors.deep],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              shape: BoxShape.circle,
              boxShadow: [
                BoxShadow(
                  color: AppColors.deep.withValues(alpha: 0.18),
                  blurRadius: 16,
                  offset: const Offset(0, 6),
                ),
              ],
            ),
            child: const Center(
              child: Text(
                'V',
                style: TextStyle(
                  color: AppColors.primary,
                  fontSize: 34,
                  fontWeight: FontWeight.w900,
                  letterSpacing: -1,
                ),
              ),
            ),
          ),
        ),
        const SizedBox(height: 16),
        Text(
          loc.t('auth_welcome_title'),
          textAlign: TextAlign.center,
          style: const TextStyle(
            fontSize: 22,
            fontWeight: FontWeight.w800,
            color: AppColors.deep,
            letterSpacing: -0.3,
          ),
        ),
        const SizedBox(height: 6),
        Text(
          loc.t('auth_subtitle'),
          textAlign: TextAlign.center,
          style: const TextStyle(
            fontSize: 14,
            color: AppColors.textSecondary,
            fontWeight: FontWeight.w500,
          ),
        ),
        const SizedBox(height: 28),
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(18),
            border:
                Border.all(color: AppColors.cardBorder.withValues(alpha: 0.8)),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: 0.03),
                blurRadius: 10,
                offset: const Offset(0, 4),
              ),
            ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              OutlinedButton(
                onPressed: _busy ? null : _loginWithGoogle,
                style: OutlinedButton.styleFrom(
                  backgroundColor: Colors.white,
                  foregroundColor: const Color(0xFF3C4043),
                  side: const BorderSide(color: Color(0xFFDADCE0), width: 1.2),
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                child: _busyAction == _BusyAction.google
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: AppColors.deep,
                        ),
                      )
                    : Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Image.asset('assets/icons/google_logo.png',
                              width: 20, height: 20),
                          const SizedBox(width: 12),
                          Text(
                            loc.t('auth_google'),
                            style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w600,
                              color: Color(0xFF3C4043),
                            ),
                          ),
                        ],
                      ),
              ),
              const SizedBox(height: 12),
              OutlinedButton(
                onPressed: _busy ? null : _loginWithTelegram,
                style: OutlinedButton.styleFrom(
                  backgroundColor: const Color(0xFFF2F9FD),
                  foregroundColor: const Color(0xFF26A5E4),
                  side: const BorderSide(color: Color(0xFF26A5E4), width: 1.2),
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                child: _busyAction == _BusyAction.telegram
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Color(0xFF26A5E4),
                        ),
                      )
                    : Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Image.asset('assets/icons/telegram_logo.png',
                              width: 20, height: 20),
                          const SizedBox(width: 12),
                          Text(
                            loc.t('auth_telegram'),
                            style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w600,
                              color: Color(0xFF26A5E4),
                            ),
                          ),
                        ],
                      ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.shield_outlined,
                size: 15, color: AppColors.deep.withValues(alpha: 0.45)),
            const SizedBox(width: 6),
            Text(
              loc.t('auth_secure_note'),
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.textSecondary,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ),
        const SizedBox(height: 20),
        Text(
          loc.t('auth_select_country'),
          style: const TextStyle(
            fontWeight: FontWeight.w700,
            fontSize: 12.5,
            color: AppColors.textSecondary,
          ),
        ),
        const SizedBox(height: 8),
        InkWell(
          onTap: _pickCountry,
          borderRadius: BorderRadius.circular(12),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppColors.cardBorder),
            ),
            child: Row(
              children: [
                Text(_country.flag, style: const TextStyle(fontSize: 20)),
                const SizedBox(width: 10),
                Expanded(
                  child: Text('${_country.name} (${_country.dialCode})'),
                ),
                const Icon(Icons.expand_more_rounded),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _phoneController,
          keyboardType: TextInputType.phone,
          inputFormatters: [
            FilteringTextInputFormatter.digitsOnly,
            LengthLimitingTextInputFormatter(_country.phoneLength),
          ],
          decoration: InputDecoration(
            labelText: loc.t('auth_phone_hint'),
            prefixText: '${_country.dialCode} ',
            border: const OutlineInputBorder(),
            helperText:
                '${_phoneController.text.length}/${_country.phoneLength}',
          ),
        ),
        if (!_country.smsSupported) ...[
          const SizedBox(height: 10),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Icon(Icons.info_outline_rounded,
                  size: 18, color: AppColors.textSecondary),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  loc.t('otp_country_note'),
                  style: const TextStyle(
                      fontSize: 12.5, color: AppColors.textSecondary),
                ),
              ),
            ],
          ),
        ],
        if (_sendFailed) ...[
          const SizedBox(height: 8),
          Text(loc.t('auth_code_send_failed'), style: const TextStyle(color: AppColors.error, fontSize: 13)),
        ],
        const SizedBox(height: 16),
        ElevatedButton(
          onPressed: _busy || !_phoneValid || !_country.smsSupported ? null : _onContinue,
          child: _busyAction == _BusyAction.otp
              ? const CircularProgressIndicator()
              : Text(loc.t('auth_continue')),
        ),
      ],
    );
  }

  Future<void> _loginWithGoogle() async {
    setState(() => _busyAction = _BusyAction.google);
    final auth = context.read<AuthStore>();
    final ok = await auth.loginWithGoogle();
    setState(() => _busyAction = null);
    if (!ok || !mounted) return;
    if (auth.isNewUser) {
      // Google berilgan ism/familiya bo'lsa oldindan to'ldiramiz — foydalanuvchi
      // qayta yozib o'tirmasin.
      _firstNameController.text = auth.user?.firstName ?? '';
      _lastNameController.text = auth.user?.lastName ?? '';
      setState(() => _step = _Step.profile);
    } else {
      if (!widget.isTab) {
        Navigator.of(context).maybePop();
      }
    }
  }

  Future<void> _loginWithTelegram() async {
    setState(() => _busyAction = _BusyAction.telegram);
    final auth = context.read<AuthStore>();
    final ok = await auth.loginWithTelegram();
    if (!mounted) return;
    setState(() => _busyAction = null);
    if (!ok) return;
    if (auth.isNewUser) {
      _firstNameController.text = auth.user?.firstName ?? '';
      _lastNameController.text = auth.user?.lastName ?? '';
      setState(() => _step = _Step.profile);
    } else {
      if (!widget.isTab) {
        Navigator.of(context).maybePop();
      }
    }
  }

  Widget _codeStep(LocaleStore loc) {
    final resendIn = _flow.resendSecondsLeft;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Kod ekranda HECH QACHON ko'rsatilmaydi (faqat SMS orqali keladi).
        Semantics(
          // Debug build'da UI-testlar uchun ko'rinmas qiymat sifatida beriladi.
          value: kDebugMode ? (_debugCode ?? '') : '',
          identifier: 'authDebugCodeLabel',
          child: Text(
            loc.t('auth_sms_sent'),
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ),
        const SizedBox(height: 8),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Flexible(
              child: Text(
                formatPhone(_flow.sentCountry!, _flow.sentDigits!),
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
              ),
            ),
            TextButton(onPressed: _busy ? null : _startEditing, child: Text(loc.t('auth_edit_link'))),
          ],
        ),
        const SizedBox(height: 8),
        OtpBoxInput(
          controller: _codeController,
          focusNode: _codeFocus,
          length: _otpLength,
          onCompleted: _verify,
        ),
        if (_flow.codeExpired) ...[
          const SizedBox(height: 8),
          Text(
            loc.t('auth_code_expired'),
            textAlign: TextAlign.center,
            style: const TextStyle(color: AppColors.error),
          ),
        ],
        const SizedBox(height: 16),
        if (_busy) const Center(child: CircularProgressIndicator()),
        const SizedBox(height: 8),
        Center(
          child: TextButton(
            onPressed: resendIn > 0 || _busy
                ? null
                : () => _sendCode(_flow.sentCountry!, _flow.sentDigits!),
            child: Text(
              resendIn > 0 ? loc.t('otp_resend_in').replaceAll('%d', '$resendIn') : loc.t('auth_resend'),
            ),
          ),
        ),
      ],
    );
  }

  Widget _profileStep(LocaleStore loc) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          loc.t('auth_profile_title'),
          style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: _firstNameController,
          decoration: InputDecoration(
            labelText: loc.t('auth_first_name'),
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _lastNameController,
          decoration: InputDecoration(
            labelText: loc.t('auth_last_name'),
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 16),
        ElevatedButton(
          onPressed: _busy || _firstNameController.text.trim().isEmpty
              ? null
              : _saveProfile,
          child: _busy
              ? const CircularProgressIndicator()
              : Text(loc.t('auth_save')),
        ),
      ],
    );
  }
}
