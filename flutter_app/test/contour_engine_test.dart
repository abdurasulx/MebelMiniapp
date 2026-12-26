import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/ar_engine/contour_engine.dart';
import 'package:furniture_platform_mobile/ar_engine/surface_engine.dart';

/// `docs/ar_contour_fixtures.json` — iOS (Swift) bilan UMUMIY fixture'lar.
void main() {
  final data = jsonDecode(File('../docs/ar_contour_fixtures.json').readAsStringSync()) as Map<String, dynamic>;
  List<P2> pts(List l) => [for (final p in l) P2((p[0] as num).toDouble(), (p[1] as num).toDouble())];

  test('kontur tekshiruvi va triangulyatsiya (iOS bilan bir xil)', () {
    for (final c in (data['contours'] as List).cast<Map<String, dynamic>>()) {
      final p = pts(c['pts']);
      final issue = ContourEngine.validate(p);
      expect(issue?.kind.name, c['issue'], reason: c['name'] as String);
      if (c['issue'] == null) {
        expect(SurfaceEngine.area(p), closeTo((c['area'] as num).toDouble(), 1), reason: c['name'] as String);
        expect(ContourEngine.isConvex(p), c['convex'], reason: c['name'] as String);
        final tris = ContourEngine.triangulate(p);
        expect(tris.length, c['tris'] == 1 ? 2 : c['tris'], reason: c['name'] as String);
        expect(tris.fold<double>(0, (s, t) => s + SurfaceEngine.area(t)), closeTo((c['area'] as num).toDouble(), 1));
      }
    }
  });

  test('sof yuza: ustma-ust istisnolar bir marta ayiriladi, botiq devor', () {
    for (final l in (data['layouts'] as List).cast<Map<String, dynamic>>()) {
      final t = l['tile'] as Map<String, dynamic>;
      final o = l['origin'] as List;
      final lay = SurfaceEngine.layout(
        surface: pts(l['surface']),
        holes: [for (final h in l['holes'] as List) Rect2((h[0] as num).toDouble(), (h[1] as num).toDouble(), (h[2] as num).toDouble(), (h[3] as num).toDouble())],
        tile: TileSpec((t['w'] as num).toDouble(), (t['h'] as num).toDouble(), rotation: t['rotation'], groutMM: (t['grout'] as num).toDouble()),
        origin: P2((o[0] as num).toDouble(), (o[1] as num).toDouble()),
      );
      expect(lay.netAreaMM2, closeTo((l['expectNetAreaMM2'] as num).toDouble(), 1), reason: l['name'] as String);
    }
  });

  test('L-devorda butun kataklar bo\'linmaydi', () {
    final l = [P2(0, 0), P2(4000, 0), P2(4000, 1500), P2(2000, 1500), P2(2000, 3000), P2(0, 3000)];
    final lay = SurfaceEngine.layout(surface: l, tile: TileSpec(500, 500, rotation: 0, groutMM: 0));
    expect(lay.fullTiles, 36);
    expect(lay.cutTiles, 0);
  });
}
