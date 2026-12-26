import 'package:flutter/foundation.dart';
import 'api_client.dart';

/// VIDA AR Studio PRO huquqi (entitlement) — backend `GET /ar/entitlements/` yagona manba.
/// PRO vositalari faqat `has(feature)` true bo'lsa interfeysda chiziladi; backend PRO API'larni
/// baribir alohida tekshiradi.
class ARStudioStore extends ChangeNotifier {
  Map<String, dynamic>? entitlement;
  List<Map<String, dynamic>> plans = [];
  bool loading = false;

  bool get isPro => entitlement?['active'] == true;
  bool get canceled => entitlement?['canceled'] == true;

  bool has(String feature) =>
      isPro && ((entitlement?['features'] as List?)?.contains(feature) ?? false);

  DateTime? get expiry {
    final s = entitlement?['expires_at'] as String?;
    return s == null ? null : DateTime.tryParse(s)?.toLocal();
  }

  /// Kirish/chiqishda va ilova oldinga qaytganda chaqiriladi; chiqqan foydalanuvchida huquq tozalanadi.
  Future<void> refresh(bool authenticated) async {
    if (!authenticated) {
      if (entitlement != null) {
        entitlement = null;
        notifyListeners();
      }
      return;
    }
    loading = true;
    notifyListeners();
    try {
      entitlement = await ApiClient.instance
          .get('/ar/entitlements/', (j) => Map<String, dynamic>.from(j as Map), auth: true);
    } catch (_) {
      // Tarmoq xatosida eski holat saqlanadi.
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> loadPlans() async {
    try {
      final data = await ApiClient.instance.get('/ar/plans/', (j) => j as List);
      plans = data.map((e) => Map<String, dynamic>.from(e as Map)).toList();
      notifyListeners();
    } catch (_) {}
  }
}
