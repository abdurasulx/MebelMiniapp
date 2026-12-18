import 'dart:async';

import 'package:geolocator/geolocator.dart';

import 'api_client.dart';
import 'order_track_socket.dart';

/// Haydovchi "yo'lda" (in_transit) bo'lganda joylashuvini serverga yuboradi —
/// faqat shu paytda. Birinchi navbatda WebSocket, uzilgan bo'lsa HTTP zaxira
/// (`/deliveries/<id>/location/`). Android'da ilova fonda bo'lsa ham ishlashi
/// uchun foreground service bildirishnomasi ko'rsatiladi. Tarix qurilmada
/// saqlanmaydi; yetib kelgach/topshirgach/ketgach to'xtatiladi.
class DeliveryLocationService {
  DeliveryLocationService._();
  static final instance = DeliveryLocationService._();

  static const _minInterval = Duration(seconds: 10);

  String? _deliveryId;
  OrderTrackSocket? _socket;
  StreamSubscription<Position>? _sub;
  DateTime _lastSent = DateTime.fromMillisecondsSinceEpoch(0);

  String? get activeDeliveryId => _deliveryId;

  /// Ruxsat berilmasa `false` qaytaradi (chaqiruvchi xabar ko'rsatadi).
  Future<bool> start({required String deliveryId, required String orderId}) async {
    if (_deliveryId == deliveryId && _sub != null) return true;
    await stop();
    if (!await Geolocator.isLocationServiceEnabled()) return false;
    var perm = await Geolocator.checkPermission();
    if (perm == LocationPermission.denied) {
      perm = await Geolocator.requestPermission();
    }
    if (perm == LocationPermission.denied || perm == LocationPermission.deniedForever) {
      return false;
    }
    _deliveryId = deliveryId;
    _socket = OrderTrackSocket(orderId: orderId, onMessage: (_) {})..start();
    _sub = Geolocator.getPositionStream(
      locationSettings: AndroidSettings(
        accuracy: LocationAccuracy.high,
        distanceFilter: 15,
        intervalDuration: _minInterval,
        foregroundNotificationConfig: const ForegroundNotificationConfig(
          notificationTitle: 'Vida Market: yetkazish',
          notificationText: 'Yetkazish davomida joylashuvingiz mijozga ko\'rsatiladi',
          enableWakeLock: true,
        ),
      ),
    ).listen(_onPosition, onError: (_) {});
    return true;
  }

  Future<void> _onPosition(Position p) async {
    final now = DateTime.now();
    if (now.difference(_lastSent) < _minInterval) return;
    _lastSent = now;
    final sent = _socket?.sendLocation(p.latitude, p.longitude, p.accuracy) ?? false;
    if (sent) return;
    final id = _deliveryId;
    if (id == null) return;
    try {
      await ApiClient.instance.post(
        '/deliveries/$id/location/',
        (j) => j,
        body: {'lat': p.latitude, 'lng': p.longitude, 'accuracy_m': p.accuracy},
      );
    } catch (_) {
      // Keyingi nuqtada qayta uriniladi.
    }
  }

  Future<void> stop() async {
    await _sub?.cancel();
    _sub = null;
    _socket?.stop();
    _socket = null;
    _deliveryId = null;
  }
}
