import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';
import '../locale_store.dart';
import '../theme.dart';

/// Xizmat hududi: bir tekis 3 ustunli katak. 3 tagacha — hammasi; ko'p bo'lsa dastlabki 2 ta + "+N";
/// "+N" bosilsa hammasi 3 ustunli setkada ochiladi (12 ta — 3 × 4).
class ServiceAreasGrid extends StatefulWidget {
  final List<String> areas;
  const ServiceAreasGrid({super.key, required this.areas});

  @override
  State<ServiceAreasGrid> createState() => _ServiceAreasGridState();
}

class _ServiceAreasGridState extends State<ServiceAreasGrid> {
  bool _open = false;

  Widget _cell(String text, {bool strong = false, VoidCallback? onTap, String? semantics}) {
    final child = Container(
      constraints: const BoxConstraints(minHeight: 44),
      alignment: Alignment.center,
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
      decoration: BoxDecoration(
        color: strong ? AppColors.brand : AppColors.backgroundAlt,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Text(
        text,
        textAlign: TextAlign.center,
        style: TextStyle(
          fontSize: 13.5,
          fontWeight: strong ? FontWeight.w800 : FontWeight.w600,
          color: strong ? Colors.white : AppColors.brand,
        ),
      ),
    );
    return Semantics(
      button: onTap != null,
      label: semantics,
      child: onTap == null ? child : InkWell(borderRadius: BorderRadius.circular(16), onTap: onTap, child: child),
    );
  }

  @override
  Widget build(BuildContext context) {
    final areas = widget.areas;
    if (areas.isEmpty) return const SizedBox.shrink();
    final loc = context.watch<LocaleStore>();
    final collapsible = areas.length > 3;
    final shown = (!collapsible || _open) ? areas : areas.sublist(0, 2);
    final cells = <Widget>[for (final a in shown) _cell(a)];
    if (collapsible && !_open) {
      cells.add(_cell('+${areas.length - 2}',
          strong: true, onTap: () => setState(() => _open = true), semantics: loc.t('shop_stat_region')));
    }
    // Teng kenglikdagi 3 ustun (oxirgi qator to'lmasa ham katak kengligi bir xil).
    final rows = <Widget>[];
    for (var i = 0; i < cells.length; i += 3) {
      final slice = cells.sublist(i, (i + 3).clamp(0, cells.length));
      rows.add(Padding(
        padding: EdgeInsets.only(top: i == 0 ? 0 : 8),
        // Bir qatordagi kataklar bir xil balandlikda (ikki qatorli nom qo'shnisini cho'zadi).
        child: IntrinsicHeight(
          child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (var j = 0; j < 3; j++) ...[
            if (j > 0) const SizedBox(width: 8),
            Expanded(child: j < slice.length ? slice[j] : const SizedBox.shrink()),
          ],
        ]),
        ),
      ));
    }
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(loc.t('shop_stat_region'), style: AppText.caption),
        const SizedBox(height: 4),
        ...rows,
        if (collapsible && _open)
          TextButton(
            style: TextButton.styleFrom(padding: EdgeInsets.zero, minimumSize: const Size(48, 36)),
            onPressed: () => setState(() => _open = false),
            child: Text(loc.t('shop_less')),
          ),
      ]),
    );
  }
}

/// Do'kon joylashuvi: kenglik ekranga moslashadi, balandlik ≤ 500 m (250, zoom 16 ≈ 1,8 m/px; minZoom 16).
/// Koordinata serverda ~110 m ga yaxlitlangan va faqat firma ruxsat bergandagina keladi.
class ShopMap extends StatelessWidget {
  final double lat;
  final double lng;
  const ShopMap({super.key, required this.lat, required this.lng});

  @override
  Widget build(BuildContext context) {
    final point = LatLng(lat, lng);
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(16),
          child: SizedBox(
            height: 250,
            width: double.infinity,
            child: FlutterMap(
              options: MapOptions(
                initialCenter: point,
                initialZoom: 16,
                minZoom: 16,
                maxZoom: 18,
                interactionOptions: const InteractionOptions(
                  flags: InteractiveFlag.drag | InteractiveFlag.pinchZoom | InteractiveFlag.doubleTapZoom,
                ),
              ),
              children: [
                TileLayer(
                  urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                  userAgentPackageName: 'uz.vidamarket.app',
                ),
                MarkerLayer(markers: [
                  Marker(
                    point: point,
                    width: 44,
                    height: 44,
                    alignment: Alignment.topCenter,
                    child: const Icon(Icons.location_on, color: AppColors.brand, size: 44),
                  ),
                ]),
                const RichAttributionWidget(
                  alignment: AttributionAlignment.bottomLeft,
                  attributions: [TextSourceAttribution('© OpenStreetMap')],
                ),
              ],
            ),
          ),
        ),
        InkWell(
          onTap: () => launchUrl(Uri.parse('https://www.google.com/maps?q=$lat,$lng'), mode: LaunchMode.externalApplication),
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 44),
            child: Align(
              alignment: Alignment.centerLeft,
              child: Text(
                context.read<LocaleStore>().t('shop_view_on_map'),
                style: const TextStyle(fontSize: 12.5, color: AppColors.info, decoration: TextDecoration.underline),
              ),
            ),
          ),
        ),
      ]),
    );
  }
}
