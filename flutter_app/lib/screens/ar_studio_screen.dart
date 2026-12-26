import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';
import 'ar_studio/tile_planner_screen.dart';
import '../ar_studio_store.dart';
import '../auth_store.dart';
import '../locale_store.dart';
import '../models.dart';
import '../theme.dart';

/// Profil -> AR Studio PRO: nima bepul, nima PRO, tariflar va joriy obuna holati.
/// PRO vositalari AR interfeysida faqat obuna faol bo'lsa chiqadi (bu sahifa hammaga ochiq).
class ARStudioScreen extends StatefulWidget {
  const ARStudioScreen({super.key});
  @override
  State<ARStudioScreen> createState() => _ARStudioScreenState();
}

class _ARStudioScreenState extends State<ARStudioScreen> {
  static const _features = <(String, IconData)>[
    ('tile', Icons.grid_view_rounded),
    ('wallpaper', Icons.view_week_rounded),
    ('grout', Icons.tune_rounded),
    ('projects', Icons.folder_copy_rounded),
    ('calculator', Icons.calculate_rounded),
    ('estimate', Icons.description_rounded),
  ];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _reload());
  }

  Future<void> _reload() async {
    final studio = context.read<ARStudioStore>();
    await studio.refresh(context.read<AuthStore>().isAuthenticated);
    await studio.loadPlans();
  }

  String _title(LocaleStore loc, String key) => loc.t(switch (key) {
        'tile' => 'ars_f_tile',
        'wallpaper' => 'ars_f_wallpaper',
        'grout' => 'ars_f_grout',
        'projects' => 'ars_f_projects',
        'calculator' => 'ars_f_calculator',
        _ => 'ars_f_estimate',
      });

  String _money(num n, String cur, LocaleStore loc) =>
      '${formatSom(n.round().toString())} ${cur == 'UZS' ? loc.t('currency_som') : cur}';

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final studio = context.watch<ARStudioStore>();
    final d = studio.expiry;
    return Scaffold(
      appBar: AppBar(title: Text(loc.t('ars_title'))),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          Text(loc.t('ars_title'), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
          const SizedBox(height: 4),
          Text(loc.t('ars_subtitle'), style: const TextStyle(color: AppColors.textSecondary)),
          const SizedBox(height: 16),
          Card(
            child: ListTile(
              leading: Icon(studio.isPro ? Icons.verified_rounded : Icons.lock_rounded,
                  color: studio.isPro ? AppColors.success : AppColors.textSecondary),
              title: Text(studio.isPro ? loc.t('ars_active') : loc.t('ars_inactive'),
                  style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: studio.isPro && d != null
                  ? Text(loc.t('ars_active_until').replaceAll(
                          '%s', '${d.day.toString().padLeft(2, '0')}.${d.month.toString().padLeft(2, '0')}.${d.year}') +
                      (studio.canceled ? '\n${loc.t('ars_canceled_note')}' : ''))
                  : null,
            ),
          ),
          const SizedBox(height: 12),
          // PRO vositalari FAQAT obuna faol (va tarifda "tile" bor) bo'lsa chiziladi — aks holda umuman ko'rinmaydi.
          if (studio.has('tile')) ...[
            Card(
              child: Column(children: [
                ListTile(
                  leading: const Icon(Icons.straighten_rounded, color: AppColors.brand),
                  title: Text(loc.t('tls_open')),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => Navigator.of(context)
                      .push(MaterialPageRoute(builder: (_) => const TilePlannerScreen())),
                ),
                ListTile(
                  leading: const Icon(Icons.view_week_rounded, color: AppColors.textSecondary),
                  title: Text(loc.t('tls_wallpaper_soon'), style: const TextStyle(color: AppColors.textSecondary)),
                ),
              ]),
            ),
            const SizedBox(height: 12),
          ],
          Text(loc.t('ars_free_title'), style: const TextStyle(fontWeight: FontWeight.w800)),
          Card(child: ListTile(leading: const Icon(Icons.chair_rounded), title: Text(loc.t('ars_free_item')))),
          const SizedBox(height: 12),
          Text(loc.t('ars_pro_title'), style: const TextStyle(fontWeight: FontWeight.w800)),
          Card(
            child: Column(children: [
              for (final f in _features)
                ListTile(dense: true, leading: Icon(f.$2, color: AppColors.brand), title: Text(_title(loc, f.$1))),
            ]),
          ),
          const SizedBox(height: 12),
          Text(loc.t('ars_plans'), style: const TextStyle(fontWeight: FontWeight.w800)),
          if (studio.plans.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Text(loc.t('ars_no_plans'), style: const TextStyle(color: AppColors.textSecondary)),
            ),
          for (final p in studio.plans)
            Card(
              child: ListTile(
                title: Text('${p['name']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text(p['billing_period'] == 'year' ? loc.t('ars_per_year') : loc.t('ars_per_month')),
                trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                  Text(_money(p['effective_price'] as num, '${p['currency']}', loc),
                      style: const TextStyle(fontWeight: FontWeight.w800)),
                  if (p['discount_active'] == true)
                    Text(_money(p['price'] as num, '${p['currency']}', loc),
                        style: const TextStyle(
                            fontSize: 12, color: AppColors.textSecondary, decoration: TextDecoration.lineThrough)),
                ]),
              ),
            ),
          if (!studio.isPro) ...[
            const SizedBox(height: 8),
            Text(loc.t('ars_how_to'), style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () => launchUrl(Uri.parse('https://t.me/Vida_robot'), mode: LaunchMode.externalApplication),
              icon: const Icon(Icons.send_rounded),
              label: Text(loc.t('ars_contact')),
            ),
          ],
        ]),
      ),
    );
  }
}
