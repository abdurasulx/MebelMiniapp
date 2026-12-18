import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../api_client.dart';
import '../../delivery_location_service.dart';
import '../../locale_store.dart';
import '../../theme.dart';
import '../notifications_screen.dart';

/// Yetkazib beruvchi (`haydovchi`) paneli: faqat o'ziga biriktirilgan
/// topshiriqlar (backend `/deliveries/` boshqa haydovchiniki uchun 404 qaytaradi).
class CourierDeliveriesScreen extends StatefulWidget {
  const CourierDeliveriesScreen({super.key});
  @override
  State<CourierDeliveriesScreen> createState() => _CourierDeliveriesScreenState();
}

class _CourierDeliveriesScreenState extends State<CourierDeliveriesScreen> {
  List<Map<String, dynamic>> _items = [];
  bool _loading = true;
  Object? _error;
  bool _onlyActive = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final path = _onlyActive ? '/deliveries/?status=active' : '/deliveries/';
      final data = await ApiClient.instance.get(path, (j) => j, auth: true);
      final list = (data is Map ? data['results'] : data) as List? ?? [];
      setState(() => _items = list.cast<Map<String, dynamic>>());
      // Ilova qayta ochilgan bo'lsa ham "yo'lda" topshiriq uchun yuborish davom etadi.
      final transit = _items.where((d) => d['status'] == 'in_transit').toList();
      if (transit.isNotEmpty) {
        DeliveryLocationService.instance.start(
          deliveryId: transit.first['id'] as String,
          orderId: transit.first['order_id'] as String,
        );
      } else if (_onlyActive) {
        DeliveryLocationService.instance.stop();
      }
    } catch (e) {
      setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    return Scaffold(
      appBar: AppBar(
        title: Text(loc.t('courier_title')),
        actions: [
          const NotificationBellButton(),
          IconButton(
            tooltip: loc.t(_onlyActive ? 'courier_show_all' : 'courier_show_active'),
            icon: Icon(_onlyActive ? Icons.history : Icons.local_shipping_outlined),
            onPressed: () {
              _onlyActive = !_onlyActive;
              _load();
            },
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading && _items.isEmpty
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  if (_error != null)
                    Text(friendlyError(_error!), style: const TextStyle(color: AppColors.error)),
                  if (!_loading && _items.isEmpty && _error == null)
                    Padding(
                      padding: const EdgeInsets.only(top: 48),
                      child: Center(child: Text(loc.t('courier_empty'))),
                    ),
                  for (final d in _items)
                    Card(
                      child: ListTile(
                        leading: const Icon(Icons.local_shipping_rounded),
                        title: Text('#${(d['order_id'] as String).substring(0, 8)} · ${d['status_display']}'),
                        subtitle: Text(
                          [d['address'], d['company_name']]
                              .where((e) => e != null && e.toString().isNotEmpty)
                              .join(' · '),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () async {
                          await Navigator.of(context).push(MaterialPageRoute(
                            builder: (_) => DeliveryDetailScreen(delivery: d),
                          ));
                          _load();
                        },
                      ),
                    ),
                ],
              ),
      ),
    );
  }
}

class DeliveryDetailScreen extends StatefulWidget {
  final Map<String, dynamic> delivery;
  const DeliveryDetailScreen({super.key, required this.delivery});
  @override
  State<DeliveryDetailScreen> createState() => _DeliveryDetailScreenState();
}

class _DeliveryDetailScreenState extends State<DeliveryDetailScreen> {
  late Map<String, dynamic> _d;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _d = widget.delivery;
  }

  /// Joriy holatdan keyin haydovchi bajaradigan amallar: (endpoint, matn kaliti, sabab kerakmi).
  List<(String, String, bool)> get _actions {
    switch (_d['status']) {
      case 'assigned':
        return [('accept', 'courier_act_accept', false), ('decline', 'courier_act_decline', true)];
      case 'accepted':
        return [('pickup', 'courier_act_pickup', false), ('decline', 'courier_act_decline', true)];
      case 'picked_up':
        return [('depart', 'courier_act_depart', false)];
      case 'in_transit':
        return [('arrive', 'courier_act_arrive', false), ('fail', 'courier_act_fail', true)];
      case 'arrived':
        return [('deliver', 'courier_act_deliver', false), ('fail', 'courier_act_fail', true)];
      default:
        return [];
    }
  }

  Future<String?> _askReason(LocaleStore loc) {
    final ctrl = TextEditingController();
    return showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(loc.t('courier_reason_title')),
        content: TextField(controller: ctrl, autofocus: true, maxLength: 200),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(loc.t('courier_cancel'))),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, ctrl.text.trim()),
            child: Text(loc.t('courier_reason_send')),
          ),
        ],
      ),
    );
  }

  Future<void> _run(String action, bool needsReason) async {
    final loc = context.read<LocaleStore>();
    String? reason;
    if (needsReason) {
      reason = await _askReason(loc);
      if (reason == null || reason.isEmpty) return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = await ApiClient.instance.post(
        '/deliveries/${_d['id']}/$action/',
        (j) => j as Map<String, dynamic>,
        body: reason == null ? {} : {'reason': reason},
      );
      if (!mounted) return;
      if (action == 'decline') {
        await DeliveryLocationService.instance.stop();
        if (!mounted) return;
        Navigator.of(context).pop();
        return;
      }
      setState(() => _d = updated);
      if (updated['status'] == 'in_transit') {
        final ok = await DeliveryLocationService.instance.start(
          deliveryId: updated['id'] as String,
          orderId: updated['order_id'] as String,
        );
        if (!ok && mounted) setState(() => _error = loc.t('courier_location_denied'));
      } else {
        await DeliveryLocationService.instance.stop();
      }
    } catch (e) {
      setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _open(String url) async {
    final uri = Uri.parse(url);
    // Xarita ilovasi bo'lmasa — brauzerda ochiladi (https havola).
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication)) {
      await launchUrl(uri, mode: LaunchMode.platformDefault);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final lat = _d['latitude'];
    final lng = _d['longitude'];
    final hasPoint = lat != null && lng != null;
    final items = (_d['items'] as List? ?? []).cast<Map<String, dynamic>>();
    final events = (_d['events'] as List? ?? []).cast<Map<String, dynamic>>();
    final phone = (_d['customer_phone'] ?? '').toString();
    return Scaffold(
      appBar: AppBar(title: Text('#${(_d['order_id'] as String).substring(0, 8)}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Chip(label: Text('${_d['status_display']}')),
          const SizedBox(height: 8),
          _row(loc.t('courier_pickup_from'), '${_d['company_name']} · ${_d['pickup_address'] ?? ''}'),
          _row(loc.t('courier_deliver_to'), '${_d['address'] ?? ''}'),
          if (_d['note'] != null && '${_d['note']}'.isNotEmpty) _row(loc.t('courier_note'), '${_d['note']}'),
          const SizedBox(height: 8),
          for (final i in items)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.chair_alt_outlined),
              title: Text('${i['product_name']} ${i['variant_name'] ?? ''}'),
              subtitle: Text('${i['width']}×${i['height']}×${i['depth']} m · x${i['quantity']}'),
            ),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            if (phone.isNotEmpty)
              OutlinedButton.icon(
                icon: const Icon(Icons.call),
                label: Text(phone),
                onPressed: () => _open('tel:$phone'),
              ),
            if (hasPoint)
              OutlinedButton.icon(
                icon: const Icon(Icons.map_outlined),
                label: Text(loc.t('courier_open_yandex')),
                onPressed: () => _open('https://yandex.com/maps/?pt=$lng,$lat&z=16&l=map'),
              ),
            if (hasPoint)
              OutlinedButton.icon(
                icon: const Icon(Icons.navigation_outlined),
                label: Text(loc.t('courier_open_google')),
                onPressed: () => _open('https://www.google.com/maps/dir/?api=1&destination=$lat,$lng'),
              ),
          ]),
          if (!hasPoint)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(loc.t('courier_no_point'), style: const TextStyle(color: AppColors.error)),
            ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(_error!, style: const TextStyle(color: AppColors.error)),
            ),
          const SizedBox(height: 16),
          for (final a in _actions)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: a.$1 == 'decline' || a.$1 == 'fail'
                  ? OutlinedButton(
                      onPressed: _busy ? null : () => _run(a.$1, a.$3),
                      child: Text(loc.t(a.$2)),
                    )
                  : FilledButton(
                      onPressed: _busy ? null : () => _run(a.$1, a.$3),
                      child: _busy
                          ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
                          : Text(loc.t(a.$2)),
                    ),
            ),
          if (events.isNotEmpty) ...[
            const Divider(height: 32),
            Text(loc.t('courier_history'), style: Theme.of(context).textTheme.titleSmall),
            for (final e in events.reversed)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text('${e['status_display']}'),
                subtitle: Text('${e['note'] ?? ''}'),
                trailing: Text(loc.timeAgo('${e['created_at']}'), style: const TextStyle(fontSize: 11)),
              ),
          ],
        ],
      ),
    );
  }

  Widget _row(String label, String value) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
          Text(value),
        ]),
      );
}
