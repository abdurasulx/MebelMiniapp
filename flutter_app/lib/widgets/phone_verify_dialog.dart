import 'dart:async';

import 'package:flutter/foundation.dart' show kDebugMode;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import '../api_client.dart';
import '../countries.dart';
import '../locale_store.dart';
import '../theme.dart';
import 'auth_dialogs.dart';
import 'otp_box_input.dart';
import 'otp_flow.dart';

/// Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
/// foydalanuvchi buyurtma berishga urinsa backend 403 qaytaradi (qarang
/// OrderViewSet.perform_create) — shu modal ochilib, SMS-kod bilan
/// tasdiqlangach `true` bilan yopiladi (chaqiruvchi buyurtmani qayta yuboradi).
///
/// OTP orqali kirish ekrani (auth_screen.dart) bilan bir xil naqsh: davlat
/// tanlagich + kod prefiksli/uzunlik-cheklangan raqam maydoni, 6-katakli
/// SMS-kod kiritish (OtpBoxInput), qayta yuborish countdown'i.
Future<bool?> showPhoneVerifyDialog(
  BuildContext context, {
  String? initialPhone,
}) {
  return showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    // Surib yopish PopScope'ni chetlab o'tadi — faqat orqaga/tashqariga bosish
    // (ikkalasi ham tanlov oynasidan o'tadi).
    enableDrag: false,
    builder: (_) => _PhoneVerifySheet(initialPhone: initialPhone),
  );
}

class _PhoneVerifySheet extends StatefulWidget {
  final String? initialPhone;
  const _PhoneVerifySheet({this.initialPhone});

  @override
  State<_PhoneVerifySheet> createState() => _PhoneVerifySheetState();
}

class _PhoneVerifySheetState extends State<_PhoneVerifySheet> {
  static const _otpLength = 6;

  CountryInfo _country = cisCountries.first;
  final _phoneController = TextEditingController();
  final _codeController = TextEditingController();
  bool _codeSent = false;
  bool _busy = false;
  String? _error;
  String? _debugCode;
  final _flow = OtpFlow();
  final _codeFocus = FocusNode();
  Timer? _ticker;
  bool _dialogOpen = false;
  String _initialDigits = '';

  bool get _editing => !_codeSent && _flow.hasSent;

  @override
  void initState() {
    super.initState();
    // Backend'dan qaytgan `phone` odatda davlat kodi bilan birga keladi
    // (masalan "+998901234567") — shuni mos davlat/mahalliy raqamga
    // ajratamiz, aks holda oddiy mahalliy raqam sifatida qoldiramiz.
    final initial = widget.initialPhone ?? '';
    for (final c in cisCountries) {
      if (initial.startsWith(c.dialCode)) {
        _country = c;
        _phoneController.text = initial.substring(c.dialCode.length);
        break;
      }
    }
    _initialDigits = _phoneController.text;
    _phoneController.addListener(_onTextChanged);
  }

  void _onTextChanged() => setState(() {});

  @override
  void dispose() {
    _phoneController.removeListener(_onTextChanged);
    _ticker?.cancel();
    _codeFocus.dispose();
    _phoneController.dispose();
    _codeController.dispose();
    super.dispose();
  }

  bool get _phoneValid => _country.isValid(_phoneController.text.trim());
  String get _fullPhone => '${_country.dialCode}${_phoneController.text.trim()}';

  void _startTicker() {
    _ticker?.cancel();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted && _codeSent) setState(() {});
    });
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

  void _close(bool? result) {
    _ticker?.cancel();
    Navigator.of(context).pop(result); // pop: tasdiqlangan chiqish, himoya chetlab o'tiladi
  }

  void _startEditing() {
    setState(() {
      _country = _flow.sentCountry!;
      _phoneController.text = _flow.sentDigits!;
      _phoneController.selection = TextSelection.collapsed(offset: _phoneController.text.length);
      _error = null;
      _codeSent = false;
    });
  }

  void _returnToCode() {
    setState(() {
      _country = _flow.sentCountry!;
      _phoneController.text = _flow.sentDigits!;
      _error = null;
      _codeSent = true;
    });
  }

  bool get _guarded => _codeSent || _editing || _phoneController.text != _initialDigits && _phoneController.text.isNotEmpty;

  /// Orqaga, tashqariga bosish va yopish tugmasi shu joyga keladi.
  Future<void> _handleBack() async {
    if (_dialogOpen) return;
    FocusManager.instance.primaryFocus?.unfocus();
    final loc = context.read<LocaleStore>();
    if (_codeSent) {
      final phone = formatPhone(_flow.sentCountry!, _flow.sentDigits!);
      final choice = await _ask(() => askCodeExit(context, loc, phone));
      if (!mounted || !_codeSent) return;
      if (choice == CodeExitChoice.edit) {
        _startEditing();
      } else if (choice == CodeExitChoice.exit) {
        _flow.reset();
        _close(null);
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
    } else if (_guarded) {
      final exit = await _ask(() => askPhoneExit(context, loc, verification: true));
      if (mounted && exit == true) {
        _flow.reset();
        _close(null);
      }
    } else {
      _close(null);
    }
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
        _phoneController.text = _phoneController.text.substring(0, selected.phoneLength);
      }
    });
  }

  Future<void> _onContinue() async {
    if (_busy || _dialogOpen) return;
    if (_flow.hasSent && _fullPhone == _flow.sentPhone) {
      _returnToCode();
      return;
    }
    final loc = context.read<LocaleStore>();
    final country = _country;
    final digits = _phoneController.text.trim();
    final ok = await _ask(() => askConfirmPhone(context, loc, formatPhone(country, digits)));
    if (ok == true && mounted) await _requestCode(country, digits);
  }

  Future<void> _requestCode(CountryInfo country, String digits) async {
    if (_busy) return;
    final attempt = _flow.bump();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final resp = await ApiClient.instance.post(
        '/users/me/phone/request-otp/',
        (j) => j as Map<String, dynamic>,
        body: {'phone': '${country.dialCode}$digits'},
      );
      if (!mounted || attempt != _flow.attempt) return;
      setState(() {
        _flow.markSent(country, digits, (resp['resend_after'] as int?) ?? 60);
        _codeSent = true;
        _codeController.clear();
        _debugCode = resp['debug_code'] as String?;
      });
      _startTicker();
    } catch (e) {
      if (mounted && attempt == _flow.attempt) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _confirmCode(String code) async {
    final phone = _flow.sentPhone;
    if (phone == null || _busy) return;
    final attempt = _flow.attempt;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ApiClient.instance.post(
        '/users/me/phone/verify-otp/',
        (j) => j as Map<String, dynamic>,
        body: {'phone': phone, 'code': code},
      );
      if (!mounted || attempt != _flow.attempt) return;
      if (_dialogOpen) Navigator.of(context, rootNavigator: true).pop();
      _close(true);
    } catch (e) {
      if (mounted && attempt == _flow.attempt) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final resendIn = _flow.resendSecondsLeft;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _handleBack();
      },
      child: Padding(
      padding: EdgeInsets.only(
        left: 20,
        right: 20,
        top: 20,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  loc.t('phone_verify_title'),
                  style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16),
                ),
              ),
              IconButton(icon: const Icon(Icons.close), onPressed: _handleBack),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            loc.t('phone_verify_desc'),
            style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 16),
          if (!_codeSent) ...[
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
                    Expanded(child: Text('${_country.name} (${_country.dialCode})')),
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
                helperText: '${_phoneController.text.length}/${_country.phoneLength}',
              ),
            ),
            if (!_country.smsSupported) ...[
              const SizedBox(height: 10),
              Text(
                loc.t('otp_country_note'),
                style: const TextStyle(fontSize: 12.5, color: AppColors.textSecondary),
              ),
            ],
            const SizedBox(height: 14),
            if (_error != null) ...[
              Text(_error!, style: const TextStyle(color: AppColors.textSecondary)),
              const SizedBox(height: 8),
            ],
            ElevatedButton(
              onPressed: _busy || !_phoneValid || !_country.smsSupported ? null : _onContinue,
              child: _busy ? const CircularProgressIndicator() : Text(loc.t('auth_continue')),
            ),
          ] else ...[
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Semantics(
                value: kDebugMode ? (_debugCode ?? '') : '',
                identifier: 'authDebugCodeLabel',
                child: Text(
                  loc.t('auth_sms_sent'),
                  style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
                ),
              ),
            ),
            Row(
              children: [
                Expanded(
                  child: Text(
                    formatPhone(_flow.sentCountry!, _flow.sentDigits!),
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
                  ),
                ),
                TextButton(onPressed: _busy ? null : _startEditing, child: Text(loc.t('auth_edit_link'))),
              ],
            ),
            OtpBoxInput(
              controller: _codeController,
              focusNode: _codeFocus,
              length: _otpLength,
              onCompleted: _confirmCode,
            ),
            if (_flow.codeExpired) ...[
              const SizedBox(height: 8),
              Text(loc.t('auth_code_expired'), style: const TextStyle(color: AppColors.error)),
            ],
            const SizedBox(height: 12),
            if (_busy) const Center(child: CircularProgressIndicator()),
            const SizedBox(height: 4),
            Center(
              child: TextButton(
                onPressed: resendIn > 0 || _busy
                    ? null
                    : () => _requestCode(_flow.sentCountry!, _flow.sentDigits!),
                child: Text(
                  resendIn > 0 ? loc.t('otp_resend_in').replaceAll('%d', '$resendIn') : loc.t('auth_resend'),
                ),
              ),
            ),
            if (_error != null) ...[
              Text(_error!, style: const TextStyle(color: AppColors.textSecondary)),
              const SizedBox(height: 8),
            ],
          ],
        ],
      ),
      ),
    );
  }
}
