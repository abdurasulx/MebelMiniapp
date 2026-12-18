import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../api_client.dart';
import '../location_store.dart';
import '../locale_store.dart';
import '../models.dart';
import '../theme.dart';
import 'order_tracking_screen.dart';
import '../net_image.dart';

/// Mijoz tomonidagi buyurtma tafsiloti — ishlab chiqarish bosqichlarini
/// (workflow_steps) FAQAT O'QISH uchun ko'rsatadi (rasm/izoh bilan birga),
/// web'dagi read-only WorkflowPanel bilan bir xil g'oyada. Bosqichni
/// boshlash/yakunlash faqat ustaning o'z ekranida (worker_orders_screen.dart).
class OrderDetailScreen extends StatelessWidget {
  final Order order;
  const OrderDetailScreen({super.key, required this.order});

  Color _statusColor(String status) {
    switch (status) {
      case 'completed':
        return AppColors.success;
      case 'approved':
        return const Color(0xFF2563EB);
      case 'cancelled':
        return AppColors.error;
      case 'in_progress':
        return const Color(0xFFB8860B);
      default:
        return AppColors.textSecondary;
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final steps = order.workflowSteps;
    return Scaffold(
      appBar: AppBar(title: Text(order.companyName)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (!order.customerConfirmed && order.status == 'new') _ConfirmCard(order: order),
          if (order.status == 'delivering' && !order.isPickup)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: FilledButton.icon(
                icon: const Icon(Icons.local_shipping_rounded),
                label: Text(loc.t('track_open')),
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => OrderTrackingScreen(orderId: order.id)),
                ),
              ),
            ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${formatSom(order.totalPrice)} ${loc.t('currency_som')}',
                    style: const TextStyle(
                        fontSize: 18, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 6),
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: AppColors.backgroundAlt.withValues(alpha: 0.4),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(order.statusDisplay,
                        style: const TextStyle(fontSize: 12)),
                  ),
                  if (order.progressPercent != null) ...[
                    const SizedBox(height: 12),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(6),
                      child: LinearProgressIndicator(
                        value: (order.progressPercent ?? 0) / 100,
                        minHeight: 8,
                        backgroundColor:
                            AppColors.backgroundAlt.withValues(alpha: 0.25),
                        valueColor: const AlwaysStoppedAnimation(
                            AppColors.brandSecondary),
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '${loc.t('order_detail_production_prefix')}${order.progressPercent}%',
                      style: const TextStyle(
                          fontSize: 12, color: AppColors.textSecondary),
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),
          if (steps.isNotEmpty) ...[
            Text(
              loc.t('order_detail_process_title'),
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
            ),
            const SizedBox(height: 10),
            ...steps.map((step) => _StepTile(
                step: step, color: _statusColor(step.status), loc: loc)),
          ],
        ],
      ),
    );
  }
}

class _StepTile extends StatelessWidget {
  final WorkflowStepInstance step;
  final Color color;
  final LocaleStore loc;
  const _StepTile({required this.step, required this.color, required this.loc});

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 10,
                  height: 10,
                  decoration:
                      BoxDecoration(color: color, shape: BoxShape.circle),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(step.name,
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    step.statusDisplay,
                    style: TextStyle(
                        fontSize: 11,
                        color: color,
                        fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
            if (step.cuttingInstruction != null) ...[
              const SizedBox(height: 6),
              Text(
                step.cuttingInstruction!,
                style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: Color(0xFF00695C)),
              ),
            ],
            if (step.employeeName != null && step.employeeName!.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                '${loc.t('order_detail_executor_prefix')}${step.employeeName}',
                style: const TextStyle(
                    fontSize: 12, color: AppColors.textSecondary),
              ),
            ],
            if (step.updates.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                '${step.updates.length}${loc.t('order_detail_updates_suffix')}',
                style: const TextStyle(
                    fontSize: 11, color: AppColors.textSecondary),
              ),
              const SizedBox(height: 8),
              // Web'dagi WorkflowPanel bilan bir xil — faqat oxirgisi emas,
              // bosqichning BARCHA yangilanishlari (rasm+izoh+ijrochi+vaqt)
              // ko'rsatiladi, chunki mijoz to'liq jarayonni kuzatishi kerak.
              ...step.updates.map((u) => _UpdateTile(update: u)),
            ],
          ],
        ),
      ),
    );
  }
}

class _UpdateTile extends StatelessWidget {
  final WorkflowProgressUpdate update;
  const _UpdateTile({required this.update});

  String _formatTime(String raw) {
    final d = DateTime.tryParse(raw);
    if (d == null) return '';
    final local = d.toLocal();
    String two(int n) => n.toString().padLeft(2, '0');
    return '${two(local.day)}.${two(local.month)} ${two(local.hour)}:${two(local.minute)}';
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (update.imageUrl != null)
            ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: netImage(
                update.imageUrl!,
                height: 140,
                width: double.infinity,
                fit: BoxFit.cover,
              ),
            ),
          const SizedBox(height: 4),
          Row(
            children: [
              if (update.isCompletion)
                const Padding(
                  padding: EdgeInsets.only(right: 4),
                  child: Icon(Icons.check_circle,
                      size: 14, color: AppColors.success),
                ),
              if (update.employeeName != null &&
                  update.employeeName!.isNotEmpty)
                Text(
                  update.employeeName!,
                  style: const TextStyle(
                      fontSize: 11, fontWeight: FontWeight.w600),
                ),
              const SizedBox(width: 6),
              Text(
                _formatTime(update.createdAt),
                style: const TextStyle(
                    fontSize: 11, color: AppColors.textSecondary),
              ),
            ],
          ),
          if (update.comment.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(update.comment, style: const TextStyle(fontSize: 12)),
          ],
        ],
      ),
    );
  }
}


/// Sotuvchi sizning nomingizdan kiritgan buyurtmani tasdiqlash: yetkazish
/// bo'lsa joriy joylashuvingiz manzil sifatida yuboriladi, yoki olib ketish.
class _ConfirmCard extends StatefulWidget {
  final Order order;
  const _ConfirmCard({required this.order});
  @override
  State<_ConfirmCard> createState() => _ConfirmCardState();
}

class _ConfirmCardState extends State<_ConfirmCard> {
  bool _busy = false;
  String? _error;

  Future<void> _confirm({required bool pickup}) async {
    final location = context.read<LocationStore>();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final body = <String, dynamic>{'pickup': pickup};
      if (!pickup) {
        if (location.lat == null) await location.detectFromGps();
        body['latitude'] = location.lat;
        body['longitude'] = location.lng;
      }
      await ApiClient.instance.post(
        '/orders/${widget.order.id}/confirm/',
        (j) => j,
        body: body,
      );
      if (mounted) Navigator.of(context).pop();
    } catch (e) {
      setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    return Card(
      color: const Color(0xFFFFF7E0),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(loc.t('confirm_order_title'), style: const TextStyle(fontWeight: FontWeight.bold)),
          const SizedBox(height: 4),
          Text(loc.t('confirm_order_body')),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(_error!, style: const TextStyle(color: AppColors.error)),
            ),
          const SizedBox(height: 10),
          Wrap(spacing: 8, runSpacing: 8, children: [
            FilledButton(
              onPressed: _busy ? null : () => _confirm(pickup: false),
              child: Text(loc.t('confirm_order_delivery')),
            ),
            OutlinedButton(
              onPressed: _busy ? null : () => _confirm(pickup: true),
              child: Text(loc.t('confirm_order_pickup')),
            ),
          ]),
        ]),
      ),
    );
  }
}
