import 'package:flutter/material.dart';
import '../api_client.dart';

/// AR Studio materiallar katalogi (plitka/oboy). Backend `GET /ar/materials/` (faqat PRO). iOS `ARCatalogMaterial` bilan bir xil maydonlar.
class ARCatalogMaterial {
  final String id, kind, name, source;
  final String? brand, pattern, matchType, finish, texture, uv;
  bool get uvFull => uv == 'full';
  final Color base, accent;
  final double width, height, rollLength, repeat, groutDefault;
  final int packQty, priceUnit;
  ARCatalogMaterial.fromJson(Map<String, dynamic> j)
      : id = j['id'].toString(),
        kind = j['kind'] as String,
        name = j['name'] as String,
        source = (j['source'] ?? 'test') as String,
        brand = j['brand'] as String?,
        pattern = (j['style'] as Map?)?['pattern'] as String?,
        texture = (j['style'] as Map?)?['texture'] as String?,
        uv = (j['style'] as Map?)?['uv'] as String?,
        base = _hex(
            (j['style'] as Map?)?['base'] as String?, Colors.grey.shade300),
        accent = _hex((j['style'] as Map?)?['accent'] as String?, Colors.grey),
        matchType = j['match_type'] as String?,
        finish = j['finish'] as String?,
        width = _d(j['width_mm']),
        height = _d(j['height_mm']),
        rollLength = _d(j['roll_length_mm']),
        repeat = _d(j['pattern_repeat_mm']),
        groutDefault = _d(j['grout_default_mm']),
        packQty = (j['pack_qty'] as num?)?.toInt() ?? 1,
        priceUnit = (j['price_unit'] as num?)?.toInt() ?? 0;

  bool get isTile => kind == 'tile';
  bool get isWallpaper => kind == 'wallpaper';
  String get sizeLabel => isWallpaper
      ? '${width.round()}×${(rollLength / 10).round()} cm'
      : '${width.round()}×${height.round()} mm';

  static double _d(Object? v) => (v as num?)?.toDouble() ?? 0;
  static Color _hex(String? h, Color fallback) {
    if (h == null) return fallback;
    final s = h.replaceFirst('#', '');
    if (s.length != 6) return fallback;
    final v = int.tryParse(s, radix: 16);
    return v == null ? fallback : Color(0xFF000000 | v);
  }
}

class ARCatalogStore extends ChangeNotifier {
  List<ARCatalogMaterial> materials = [];
  bool loading = false, failed = false;

  List<ARCatalogMaterial> get tiles =>
      materials.where((m) => m.isTile).toList();
  List<ARCatalogMaterial> get wallpapers =>
      materials.where((m) => m.isWallpaper).toList();

  Future<void> load() async {
    if (loading) return;
    loading = true;
    notifyListeners();
    try {
      final data = await ApiClient.instance
          .get('/ar/materials/', (j) => j as List, auth: true);
      materials = data
          .map((e) =>
              ARCatalogMaterial.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList();
      failed = false;
    } catch (_) {
      failed = materials.isEmpty;
    } finally {
      loading = false;
      notifyListeners();
    }
  }
}
