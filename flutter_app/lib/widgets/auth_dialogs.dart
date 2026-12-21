import 'package:flutter/material.dart';
import '../locale_store.dart';
import '../theme.dart';

/// Kirish/tasdiqlash oqimidagi tanlov oynalari. Oyna tashqarisini bosish yoki
/// orqaga qaytish `null` qaytaradi — bu har doim "davom etish" (hech narsa
/// bekor qilinmaydi) deb talqin qilinadi.

enum CodeExitChoice { keep, edit, exit }

class _Option<T> {
  final String label;
  final T value;
  final bool primary;
  final bool danger;
  const _Option(this.label, this.value, {this.primary = false, this.danger = false});
}

Future<T?> _choice<T>(
  BuildContext context, {
  required String title,
  required String message,
  String? highlight,
  required List<_Option<T>> options,
}) {
  return showDialog<T>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (highlight != null) ...[
              Text(highlight, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
              const SizedBox(height: 8),
            ],
            Text(message),
            const SizedBox(height: 16),
            for (final o in options)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: o.primary
                    ? FilledButton(onPressed: () => Navigator.pop(ctx, o.value), child: Text(o.label))
                    : TextButton(
                        onPressed: () => Navigator.pop(ctx, o.value),
                        style: o.danger ? TextButton.styleFrom(foregroundColor: AppColors.error) : null,
                        child: Text(o.label),
                      ),
              ),
          ],
        ),
      ),
    ),
  );
}

Future<CodeExitChoice> askCodeExit(BuildContext context, LocaleStore loc, String phone) async {
  final r = await _choice<CodeExitChoice>(
    context,
    title: loc.t('auth_exit_verify_title'),
    message: loc.t('auth_exit_code_body').replaceAll('%s', phone),
    options: [
      _Option(loc.t('auth_keep_typing'), CodeExitChoice.keep, primary: true),
      _Option(loc.t('auth_edit_number'), CodeExitChoice.edit),
      _Option(loc.t('auth_exit_verify'), CodeExitChoice.exit, danger: true),
    ],
  );
  return r ?? CodeExitChoice.keep;
}

/// `verification: true` — profil/buyurtma ichidagi raqam tasdig'i (kirish emas).
Future<bool> askPhoneExit(BuildContext context, LocaleStore loc, {required bool verification}) async {
  final r = await _choice<bool>(
    context,
    title: loc.t(verification ? 'auth_exit_verify_title' : 'auth_exit_login_title'),
    message: loc.t('auth_exit_phone_body'),
    options: [
      _Option(loc.t('auth_continue'), false, primary: true),
      _Option(loc.t(verification ? 'auth_exit_verify' : 'auth_exit_login'), true, danger: true),
    ],
  );
  return r ?? false;
}

Future<bool> askConfirmPhone(BuildContext context, LocaleStore loc, String phone) async {
  final r = await _choice<bool>(
    context,
    title: loc.t('auth_confirm_phone_title'),
    highlight: phone,
    message: loc.t('auth_confirm_phone_body'),
    options: [
      _Option(loc.t('auth_yes_send'), true, primary: true),
      _Option(loc.t('auth_edit_number'), false),
    ],
  );
  return r ?? false;
}

/// `true` — o'zgarish bekor qilinib, avvalgi raqamning kod oynasiga qaytiladi.
Future<bool> askDiscardNewNumber(BuildContext context, LocaleStore loc) async {
  final r = await _choice<bool>(
    context,
    title: loc.t('auth_discard_title'),
    message: '',
    options: [
      _Option(loc.t('auth_keep_editing'), false, primary: true),
      _Option(loc.t('auth_revert_number'), true),
    ],
  );
  return r ?? false;
}
