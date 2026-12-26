import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:furniture_platform_mobile/ar_engine/surface_engine.dart';

/// `docs/ar_engine_fixtures.json` — iOS (Swift) bilan UMUMIY fixture'lar: ikkala platforma bir xil natija berishi shart.
void main() {
  final file = File('../docs/ar_engine_fixtures.json');
  final cases = (jsonDecode(file.readAsStringSync())['cases'] as List).cast<Map<String, dynamic>>();

  List<P2> pts(List l) => [for (final p in l) P2((p[0] as num).toDouble(), (p[1] as num).toDouble())];

  TileLayout run(Map<String, dynamic> f, TileSpec tile) {
    final cov = f['coverage'] as Map<String, dynamic>;
    final coverage = switch (cov['mode']) {
      'rowsH' => TileCoverage.rowsHorizontal(cov['count'] ?? 1),
      'rowsV' => TileCoverage.rowsVertical(cov['count'] ?? 1),
      'region' => TileCoverage.region(pts(cov['polygon'])),
      _ => const TileCoverage.full(),
    };
    final o = f['origin'] as List;
    return SurfaceEngine.layout(
      surface: pts(f['surface']),
      holes: [for (final h in f['holes'] as List) Rect2((h[0] as num).toDouble(), (h[1] as num).toDouble(), (h[2] as num).toDouble(), (h[3] as num).toDouble())],
      tile: tile,
      origin: P2((o[0] as num).toDouble(), (o[1] as num).toDouble()),
      coverage: coverage,
    );
  }

  TileSpec specOf(Map<String, dynamic> f) {
    final t = f['tile'] as Map<String, dynamic>;
    return TileSpec((t['w'] as num).toDouble(), (t['h'] as num).toDouble(),
        rotation: t['rotation'] as int, groutMM: (t['grout'] as num).toDouble());
  }

  test('fixture fayli topildi', () => expect(cases.length, greaterThanOrEqualTo(10)));

  for (final f in cases) {
    test('fixture: ${f['name']}', () {
      final tile = specOf(f);
      final layout = run(f, tile);
      final e = f['expect'] as Map<String, dynamic>;
      expect(layout.fullTiles, e['fullTiles'], reason: 'to\'liq');
      expect(layout.cutTiles, e['cutTiles'], reason: 'qirqilgan');
      expect(layout.totalTiles, e['totalTiles'], reason: 'jami');
      if (e['netAreaMM2'] != null) expect(layout.netAreaMM2, closeTo((e['netAreaMM2'] as num).toDouble(), 1));
      final est = f['estimate'] as Map<String, dynamic>?;
      if (est != null) {
        final r = SurfaceEngine.estimate(layout, tile,
            wastePercent: (est['waste'] as num).toDouble(), packQty: est['packQty'] as int);
        final x = est['expect'] as Map<String, dynamic>;
        expect(r.baseTiles, x['baseTiles']);
        expect(r.withWaste, x['withWaste']);
        expect(r.packs, x['packs']);
        expect(r.orderTiles, x['orderTiles']);
      }
    });
  }

  test('metrik chok: qadam = plitka + chok; bo\'laklar teshikka kirmaydi va yuzadan chiqmaydi', () {
    const tile = TileSpec(300, 600, rotation: 90, groutMM: 4);
    expect(tile.pitchX, 604);
    expect(tile.pitchY, 304);
    const door = Rect2(1000, 0, 1900, 2100), window = Rect2(2200, 900, 2800, 1800);
    final layout = SurfaceEngine.layout(
      surface: const [P2(0, 0), P2(3000, 0), P2(3000, 2400), P2(0, 2400)],
      holes: const [door, window],
      tile: tile,
      origin: const P2(37, 11),
    );
    for (final p in layout.pieces) {
      for (final h in [door, window]) {
        expect(SurfaceEngine.area(SurfaceEngine.clip(p.polygon, h.polygon)), lessThan(1));
      }
      for (final q in p.polygon) {
        expect(q.x, inInclusiveRange(-1e-6, 3000 + 1e-6));
        expect(q.y, inInclusiveRange(-1e-6, 2400 + 1e-6));
      }
    }
    expect(layout.netAreaMM2, closeTo(3000.0 * 2400 - door.area - window.area, 1));
  });

  test('chok qatlami plitka bo\'laklaridan kam emas va teshikka kirmaydi', () {
    const tile = TileSpec(300, 600, groutMM: 5);
    const hole = Rect2(600, 600, 1200, 1500);
    final layout = SurfaceEngine.layout(
      surface: const [P2(0, 0), P2(2400, 0), P2(2400, 2400), P2(0, 2400)],
      holes: const [hole],
      tile: tile,
    );
    final groutArea = layout.groutPolygons.fold<double>(0, (s, p) => s + SurfaceEngine.area(p));
    expect(groutArea, greaterThanOrEqualTo(layout.tileAreaMM2));
    for (final g in layout.groutPolygons) {
      expect(SurfaceEngine.area(SurfaceEngine.clip(g, hole.polygon)), lessThan(1));
    }
  });
}
