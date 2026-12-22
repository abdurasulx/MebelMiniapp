import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../locale_store.dart';

/// PRO / AI Generated o'lcham belgisi. Belgini SERVER hisoblaydi; bosilganda izoh
/// oynasi ochiladi (kartani/mahsulotni ochmaydi).
class DimensionBadge extends StatelessWidget {
  final String? badge;
  final double? accuracy;
  final bool modelIsAi;
  final bool compact;
  const DimensionBadge({
    super.key,
    required this.badge,
    this.accuracy,
    this.modelIsAi = false,
    this.compact = true,
  });

  static const _pro = Color(0xFF206743);
  static const _proBg = Color(0xFFDFF1E4);
  static const _ai = Color(0xFF644098);
  static const _aiBg = Color(0xFFEDE7FC);

  bool get _isPro => badge == 'pro';

  @override
  Widget build(BuildContext context) {
    if (badge != 'pro' && badge != 'ai_generated') {
      return const SizedBox.shrink();
    }
    final loc = context.watch<LocaleStore>();
    final fg = _isPro ? _pro : _ai;
    final label = _isPro ? 'PRO' : 'AI Generated';
    return Semantics(
      button: true,
      label: loc.t(_isPro ? 'dim_pro_title' : 'dim_ai_title'),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: () => showDimensionInfo(context, badge!, accuracy, modelIsAi),
        child: ConstrainedBox(
          constraints: BoxConstraints(minHeight: compact ? 24 : 44),
          child: Container(
            alignment: Alignment.center,
            padding: EdgeInsets.symmetric(horizontal: compact ? 8 : 12),
            decoration: BoxDecoration(
              color: _isPro ? _proBg : _aiBg,
              borderRadius: BorderRadius.circular(20),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(_isPro ? Icons.check_rounded : Icons.auto_awesome,
                    size: 12, color: fg),
                const SizedBox(width: 3),
                Text(label,
                    style: TextStyle(
                        fontSize: 11, fontWeight: FontWeight.w800, color: fg)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

Future<void> showDimensionInfo(
    BuildContext context, String badge, double? accuracy, bool modelIsAi) {
  final loc = context.read<LocaleStore>();
  final isPro = badge == 'pro';
  final paragraphs = <String>[];
  if (isPro) {
    paragraphs.add(loc.t('dim_pro_text'));
    if (modelIsAi) paragraphs.add(loc.t('dim_pro_ai_note'));
    paragraphs.add(loc.t('dim_pro_ar_note'));
  } else if (accuracy != null) {
    final p = accuracy.round();
    paragraphs.add(loc
        .t('dim_ai_text_verified')
        .replaceAll('{p}', '$p')
        .replaceAll('{d}', '${100 - p}'));
  } else {
    paragraphs.add(loc.t('dim_ai_text'));
  }
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (ctx) => SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(loc.t(isPro ? 'dim_pro_title' : 'dim_ai_title'),
                style:
                    const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
            const SizedBox(height: 10),
            for (final t in paragraphs)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(t, style: const TextStyle(fontSize: 15)),
              ),
            const SizedBox(height: 8),
            ElevatedButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: Text(loc.t('shop_understood')),
            ),
          ],
        ),
      ),
    ),
  );
}
