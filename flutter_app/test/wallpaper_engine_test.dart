import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/ar_engine/surface_engine.dart';
import 'package:furniture_platform_mobile/ar_engine/wallpaper_engine.dart';

/// `docs/ar_wallpaper_fixtures.json` — iOS (Swift) bilan UMUMIY fixture'lar.
void main() {
  final cases = (jsonDecode(File('../docs/ar_wallpaper_fixtures.json').readAsStringSync())['cases'] as List).cast<Map<String, dynamic>>();
  double d(x) => (x as num).toDouble();

  WallpaperLayout run(Map<String, dynamic> c) {
    final r = c['roll'] as Map<String, dynamic>;
    final match = {'straight': WallpaperMatch.straight, 'offset': WallpaperMatch.offset}[r['match']] ?? WallpaperMatch.free;
    return WallpaperEngine.layout(
      surface: [for (final p in c['surface'] as List) P2(d(p[0]), d(p[1]))],
      holes: [for (final h in c['holes'] as List) Rect2(d(h[0]), d(h[1]), d(h[2]), d(h[3]))],
      spec: WallpaperSpec(d(r['w']), d(r['len']), repeatMM: d(r['repeat']), match: match, trimMM: d(r['trim'])),
      originX: d(c['originX']),
    );
  }

  test('umumiy oboy fixture\'lari (iOS bilan bir xil)', () {
    for (final c in cases) {
      final l = run(c);
      final e = c['expect'] as Map<String, dynamic>;
      expect(l.stripCount, e['strips'], reason: '${c['name']}: polosalar');
      expect(l.rolls, e['rolls'], reason: '${c['name']}: rulonlar');
      if (e['stripLengths'] != null) {
        expect(l.stripLengthsMM, [for (final x in e['stripLengths'] as List) d(x)], reason: '${c['name']}: uzunliklar');
      }
      if (e['netAreaMM2'] != null) expect(l.netAreaMM2, closeTo(d(e['netAreaMM2']), 1), reason: '${c['name']}: sof maydon');
      if (e['oversize'] != null) expect(l.oversize, e['oversize'], reason: '${c['name']}: oversize');
    }
  });

  test('polosalar yuzani teshiksiz va ustma-ust tushmasdan qoplaydi', () {
    for (final c in cases) {
      final l = run(c);
      final covered = l.pieces.fold<double>(0, (s, p) => s + SurfaceEngine.area(p.polygon));
      expect(covered, closeTo(l.netAreaMM2, 2), reason: c['name'] as String);
    }
  });
}
