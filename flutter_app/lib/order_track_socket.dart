import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

import 'api_client.dart';

/// `/ws/orders/<id>/track/` — yetkazishni jonli kuzatish (mijoz/firma) va
/// haydovchi joylashuvini yuborish. Uzilsa eksponensial orqaga chekinish bilan
/// qayta ulanadi; token har safar yangilanib olinadi (qarang notification_ws.dart).
class OrderTrackSocket {
  final String orderId;
  final void Function(Map<String, dynamic> msg) onMessage;
  WebSocketChannel? _channel;
  StreamSubscription? _sub;
  bool _stopped = false;
  bool _open = false;
  Duration _retryDelay = const Duration(seconds: 1);
  Timer? _retryTimer;

  OrderTrackSocket({required this.orderId, required this.onMessage});

  bool get isOpen => _open;

  static String _wsUrl(String orderId, String token) {
    final httpBase = ApiConfig.baseUrl.replaceFirst(RegExp(r'/api/v1/?$'), '');
    final wsBase = httpBase
        .replaceFirst(RegExp(r'^https'), 'wss')
        .replaceFirst(RegExp(r'^http'), 'ws');
    return '$wsBase/ws/orders/$orderId/track/?token=${Uri.encodeComponent(token)}';
  }

  void start() {
    _stopped = false;
    _connect();
  }

  Future<void> _connect() async {
    if (_stopped) return;
    final token = await ApiClient.instance.ensureFreshAccessToken();
    if (_stopped || token == null) return;
    try {
      _channel = WebSocketChannel.connect(Uri.parse(_wsUrl(orderId, token)));
    } catch (_) {
      _scheduleRetry();
      return;
    }
    _sub = _channel!.stream.listen(
      (raw) {
        _open = true;
        _retryDelay = const Duration(seconds: 1);
        try {
          final data = jsonDecode(raw as String);
          if (data is Map<String, dynamic>) onMessage(data);
        } catch (_) {}
      },
      onDone: _scheduleRetry,
      onError: (_) => _scheduleRetry(),
      cancelOnError: true,
    );
  }

  /// Haydovchi nuqtasini yuboradi. Socket ochiq bo'lmasa `false` (chaqiruvchi
  /// HTTP zaxira yo'liga o'tadi).
  bool sendLocation(double lat, double lng, double? accuracyM) {
    if (!_open || _channel == null) return false;
    try {
      _channel!.sink.add(jsonEncode({
        'type': 'location',
        'lat': lat,
        'lng': lng,
        if (accuracyM != null) 'accuracy_m': accuracyM,
      }));
      return true;
    } catch (_) {
      return false;
    }
  }

  void _scheduleRetry() {
    _open = false;
    if (_stopped) return;
    _retryTimer?.cancel();
    _retryTimer = Timer(_retryDelay, _connect);
    final nextMs = (_retryDelay.inMilliseconds * 2).clamp(1000, 30000);
    _retryDelay = Duration(milliseconds: nextMs);
  }

  void stop() {
    _stopped = true;
    _open = false;
    _retryTimer?.cancel();
    _sub?.cancel();
    _channel?.sink.close();
  }
}
