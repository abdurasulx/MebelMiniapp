import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';
import '../api_client.dart';
import '../locale_store.dart';
import '../order_track_socket.dart';
import '../theme.dart';

/// Yetkazishni xaritada jonli kuzatish (mijoz): haydovchi "yo'lda" bo'lganda
/// mashina nuqtasi WebSocket orqali yangilanib turadi, manzil — qizil nuqta.
class OrderTrackingScreen extends StatefulWidget {
  final String orderId;
  const OrderTrackingScreen({super.key, required this.orderId});
  @override
  State<OrderTrackingScreen> createState() => _OrderTrackingScreenState();
}

class _OrderTrackingScreenState extends State<OrderTrackingScreen> {
  final _map = MapController();
  OrderTrackSocket? _socket;
  LatLng? _truck;
  LatLng? _dest;
  String? _statusText;
  DateTime? _at;
  bool _fitted = false;
  bool _mapReady = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadSnapshot();
    _socket = OrderTrackSocket(orderId: widget.orderId, onMessage: _onMsg)..start();
  }

  @override
  void dispose() {
    _socket?.stop();
    super.dispose();
  }

  Future<void> _loadSnapshot() async {
    try {
      final d = await ApiClient.instance.get(
        '/orders/${widget.orderId}/tracking/',
        (j) => j as Map<String, dynamic>,
        auth: true,
      );
      _onMsg({...d, 'type': 'snapshot'});
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    }
  }

  void _onMsg(Map<String, dynamic> m) {
    if (!mounted) return;
    setState(() {
      if (m['type'] == 'snapshot') {
        _statusText = m['delivery_status_display'] as String?;
        final dest = m['destination'];
        if (dest != null) _dest = LatLng((dest['lat'] as num).toDouble(), (dest['lng'] as num).toDouble());
        final loc = m['location'];
        if (loc == null) {
          _truck = null;
        } else {
          _setTruck(loc);
        }
      } else if (m['type'] == 'location') {
        _setTruck(m);
      }
    });
    _fit();
  }

  void _setTruck(Map<dynamic, dynamic> loc) {
    _truck = LatLng((loc['lat'] as num).toDouble(), (loc['lng'] as num).toDouble());
    _at = DateTime.tryParse('${loc['at'] ?? ''}')?.toLocal() ?? DateTime.now();
  }

  void _fit() {
    if (!_mapReady) return;
    final pts = [if (_truck != null) _truck!, if (_dest != null) _dest!];
    if (pts.isEmpty) return;
    if (!_fitted && pts.length > 1) {
      _map.fitCamera(CameraFit.coordinates(
        coordinates: pts,
        padding: const EdgeInsets.all(60),
        maxZoom: 16,
      ));
      _fitted = true;
    } else if (!_fitted) {
      _map.move(pts.first, 14);
      _fitted = _truck != null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final loc = context.watch<LocaleStore>();
    final live = _truck != null;
    return Scaffold(
      appBar: AppBar(title: Text(loc.t('track_title'))),
      body: Column(children: [
        Expanded(
          child: FlutterMap(
            mapController: _map,
            options: MapOptions(
              initialCenter: _dest ?? const LatLng(41.311081, 69.240562),
              initialZoom: 12,
              onMapReady: () {
                _mapReady = true;
                _fit();
              },
            ),
            children: [
              TileLayer(
                urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                userAgentPackageName: 'uz.vidamarket.app',
              ),
              MarkerLayer(markers: [
                if (_dest != null)
                  Marker(
                    point: _dest!,
                    width: 40,
                    height: 40,
                    child: const Icon(Icons.location_on, color: Color(0xFFD94F3D), size: 40),
                  ),
                if (_truck != null)
                  Marker(
                    point: _truck!,
                    width: 44,
                    height: 44,
                    child: Container(
                      decoration: BoxDecoration(
                        color: const Color(0xFF16A085),
                        shape: BoxShape.circle,
                        border: Border.all(color: Colors.white, width: 3),
                        boxShadow: const [BoxShadow(blurRadius: 6, color: Colors.black38)],
                      ),
                      child: const Icon(Icons.local_shipping, color: Colors.white, size: 22),
                    ),
                  ),
              ]),
              const RichAttributionWidget(
                attributions: [TextSourceAttribution('© OpenStreetMap')],
              ),
            ],
          ),
        ),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(_statusText ?? '…', style: const TextStyle(fontWeight: FontWeight.bold)),
            if (live && _at != null)
              Text(
                '${loc.t('track_updated')}: ${_at!.hour.toString().padLeft(2, '0')}:${_at!.minute.toString().padLeft(2, '0')}:${_at!.second.toString().padLeft(2, '0')}',
                style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
              ),
            if (!live)
              Text(loc.t('track_not_moving'), style: const TextStyle(fontSize: 12, color: AppColors.textSecondary)),
            if (_error != null) Text(_error!, style: const TextStyle(color: AppColors.error)),
          ]),
        ),
      ]),
    );
  }
}
