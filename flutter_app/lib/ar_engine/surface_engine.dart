import 'dart:math' as math;

/// VIDA AR Studio — Surface Rendering Engine, 1-qism: plitka grid/clipping/hisob (sof geometriya).
/// iOS `SurfaceEngine.swift` bilan BIR XIL algoritm; ikkalasi `docs/ar_engine_fixtures.json` dagi umumiy
/// testlardan o'tadi (parity). Birlik: mm / mm².

class P2 {
  final double x, y;
  const P2(this.x, this.y);
}

class Rect2 {
  final double x0, y0, x1, y1;
  const Rect2(this.x0, this.y0, this.x1, this.y1);
  double get width => x1 - x0;
  double get height => y1 - y0;
  double get area => math.max(width, 0) * math.max(height, 0);
  List<P2> get polygon => [P2(x0, y0), P2(x1, y0), P2(x1, y1), P2(x0, y1)];
}

/// Barcha sirt materiallari uchun umumiy tur (keyin wallpaper, laminate, parquet, paint, decorative_panel).
enum SurfaceKind { tile, wallpaper, laminate, parquet, paint, decorativePanel }

class TileSpec {
  final double widthMM, heightMM;
  final int rotation; // 0 yoki 90 — qator yo'nalishidan MUSTAQIL
  final double groutMM; // metrik chok (1–10 mm)
  const TileSpec(this.widthMM, this.heightMM,
      {this.rotation = 0, this.groutMM = 2});

  SurfaceKind get kind => SurfaceKind.tile;
  double get footprintW => rotation == 90 ? heightMM : widthMM;
  double get footprintH => rotation == 90 ? widthMM : heightMM;
  double get pitchX => footprintW + groutMM;
  double get pitchY => footprintH + groutMM;
  double get areaMM2 => widthMM * heightMM;
}

enum CoverageMode { full, rowsHorizontal, rowsVertical, region }

class TileCoverage {
  final CoverageMode mode;
  final int count;
  final List<P2> region;
  const TileCoverage.full()
      : mode = CoverageMode.full,
        count = 0,
        region = const [];
  const TileCoverage.rowsHorizontal(this.count)
      : mode = CoverageMode.rowsHorizontal,
        region = const [];
  const TileCoverage.rowsVertical(this.count)
      : mode = CoverageMode.rowsVertical,
        region = const [];
  const TileCoverage.region(this.region)
      : mode = CoverageMode.region,
        count = 0;
}

class TilePiece {
  final int col, row;
  final List<P2> polygon;
  final double areaMM2;
  const TilePiece(this.col, this.row, this.polygon, this.areaMM2);
}

class TileLayout {
  final List<TilePiece> pieces;
  final int fullTiles, cutTiles;
  final double netAreaMM2, tileAreaMM2;

  /// Chok qatlami: har plitka "katagi" (plitka + chok qadami) kesilgan; plitkalar ostida chiziladi.
  final List<List<P2>> groutPolygons;
  const TileLayout(this.pieces, this.fullTiles, this.cutTiles, this.netAreaMM2,
      this.tileAreaMM2,
      {this.groutPolygons = const [], this.origin = const P2(0, 0)});

  /// Grid boshlanish nuqtasi (tekstura koordinatalari uchun).
  final P2 origin;
  int get totalTiles => fullTiles + cutTiles;
}

class TileEstimate {
  final int baseTiles, withWaste, packs, orderTiles, reuseEstimate;
  final double netAreaM2;
  const TileEstimate(this.baseTiles, this.withWaste, this.packs,
      this.orderTiles, this.reuseEstimate, this.netAreaM2);
}

class SurfaceEngine {
  /// Nuqta ko'pburchak ichidami (ray casting).
  static bool contains(List<P2> poly, P2 p) {
    if (poly.length < 3) return false;
    var inside = false;
    var j = poly.length - 1;
    for (var i = 0; i < poly.length; i++) {
      final a = poly[i], b = poly[j];
      if ((a.y > p.y) != (b.y > p.y) &&
          p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) inside = !inside;
      j = i;
    }
    return inside;
  }

  static double area(List<P2> poly) {
    if (poly.length < 3) return 0;
    var s = 0.0;
    for (var i = 0; i < poly.length; i++) {
      final a = poly[i], b = poly[(i + 1) % poly.length];
      s += a.x * b.y - b.x * a.y;
    }
    return s.abs() / 2;
  }

  static List<P2> ccw(List<P2> poly) {
    var s = 0.0;
    for (var i = 0; i < poly.length; i++) {
      final a = poly[i], b = poly[(i + 1) % poly.length];
      s += a.x * b.y - b.x * a.y;
    }
    return s < 0 ? poly.reversed.toList() : poly;
  }

  /// Sutherland–Hodgman: `subject` ni QAVARIQ `clipPoly` bilan kesadi.
  static List<P2> clip(List<P2> subject, List<P2> clipPoly) {
    final c = ccw(clipPoly);
    var output = List<P2>.from(subject);
    for (var i = 0; i < c.length; i++) {
      if (output.isEmpty) return [];
      final a = c[i], b = c[(i + 1) % c.length];
      final input = output;
      output = [];
      bool inside(P2 p) =>
          (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) >= -1e-9;
      P2 intersect(P2 p, P2 q) {
        final a1 = q.y - p.y, b1 = p.x - q.x, c1 = a1 * p.x + b1 * p.y;
        final a2 = b.y - a.y, b2 = a.x - b.x, c2 = a2 * a.x + b2 * a.y;
        final det = a1 * b2 - a2 * b1;
        if (det.abs() < 1e-12) return q;
        return P2((b2 * c1 - b1 * c2) / det, (a1 * c2 - a2 * c1) / det);
      }

      for (var j = 0; j < input.length; j++) {
        final cur = input[j],
            prev = input[(j + input.length - 1) % input.length];
        if (inside(cur)) {
          if (!inside(prev)) output.add(intersect(prev, cur));
          output.add(cur);
        } else if (inside(prev)) {
          output.add(intersect(prev, cur));
        }
      }
    }
    return output;
  }

  static List<Rect2> subtract(Rect2 rect, Rect2 hole) {
    final ix0 = math.max(rect.x0, hole.x0), iy0 = math.max(rect.y0, hole.y0);
    final ix1 = math.min(rect.x1, hole.x1), iy1 = math.min(rect.y1, hole.y1);
    if (ix0 >= ix1 || iy0 >= iy1) return [rect];
    final out = <Rect2>[];
    if (rect.y0 < iy0) out.add(Rect2(rect.x0, rect.y0, rect.x1, iy0));
    if (iy1 < rect.y1) out.add(Rect2(rect.x0, iy1, rect.x1, rect.y1));
    if (rect.x0 < ix0) out.add(Rect2(rect.x0, iy0, ix0, iy1));
    if (ix1 < rect.x1) out.add(Rect2(ix1, iy0, rect.x1, iy1));
    return out;
  }

  static TileLayout layout({
    required List<P2> surface,
    List<Rect2> holes = const [],
    required TileSpec tile,
    P2 origin = const P2(0, 0),
    TileCoverage coverage = const TileCoverage.full(),
  }) {
    const empty = TileLayout([], 0, 0, 0, 0);
    final surf = ccw(surface);
    if (surf.length < 3 || tile.pitchX <= 0 || tile.pitchY <= 0) return empty;
    var region = surf;
    if (coverage.mode == CoverageMode.region)
      region = clip(surf, coverage.region);
    if (region.length < 3) return empty;
    final xs = region.map((p) => p.x), ys = region.map((p) => p.y);
    final minX = xs.reduce(math.min), maxX = xs.reduce(math.max);
    final minY = ys.reduce(math.min), maxY = ys.reduce(math.max);

    var iLo = ((minX - origin.x) / tile.pitchX).floor(),
        iHi = ((maxX - origin.x) / tile.pitchX).ceil();
    var jLo = ((minY - origin.y) / tile.pitchY).floor(),
        jHi = ((maxY - origin.y) / tile.pitchY).ceil();
    if (coverage.mode == CoverageMode.rowsHorizontal) {
      jLo = 0;
      jHi = math.max(coverage.count - 1, 0);
    } else if (coverage.mode == CoverageMode.rowsVertical) {
      iLo = 0;
      iHi = math.max(coverage.count - 1, 0);
    }

    final fullArea = tile.footprintW * tile.footprintH;
    final pieces = <TilePiece>[];
    final grout = <List<P2>>[];
    final cutKeys = <String>{}, fullKeys = <String>{};
    for (var j = jLo; j <= jHi; j++) {
      for (var i = iLo; i <= iHi; i++) {
        final x0 = origin.x + i * tile.pitchX, y0 = origin.y + j * tile.pitchY;
        final tileRect =
            Rect2(x0, y0, x0 + tile.footprintW, y0 + tile.footprintH);
        if (tileRect.x1 <= minX ||
            tileRect.x0 >= maxX ||
            tileRect.y1 <= minY ||
            tileRect.y0 >= maxY) continue;
        var rects = [tileRect];
        for (final h in holes) {
          rects = rects.expand((r) => subtract(r, h)).toList();
        }
        final tilePieces = <TilePiece>[];
        for (final r in rects) {
          final poly = clip(r.polygon, region);
          final a = area(poly);
          if (a > 1) tilePieces.add(TilePiece(i, j, poly, a));
        }
        if (tilePieces.isEmpty) continue;
        pieces.addAll(tilePieces);
        var cells = [Rect2(x0, y0, x0 + tile.pitchX, y0 + tile.pitchY)];
        for (final h in holes) {
          cells = cells.expand((r) => subtract(r, h)).toList();
        }
        for (final c in cells) {
          final cp = clip(c.polygon, region);
          if (area(cp) > 1) grout.add(cp);
        }
        final total = tilePieces.fold<double>(0, (s, p) => s + p.areaMM2);
        final key = '$i,$j';
        if (tilePieces.length == 1 && (total - fullArea).abs() < 0.5) {
          fullKeys.add(key);
        } else {
          cutKeys.add(key);
        }
      }
    }
    final holesArea =
        holes.fold<double>(0, (s, h) => s + area(clip(h.polygon, region)));
    final net = math.max(area(region) - holesArea, 0).toDouble();
    return TileLayout(pieces, fullKeys.length, cutKeys.length, net,
        pieces.fold<double>(0, (s, p) => s + p.areaMM2),
        groutPolygons: grout, origin: origin);
  }

  /// Zaxira standart 10%, qadoq bo'yicha YUQORIGA yaxlitlanadi.
  static TileEstimate estimate(TileLayout layout, TileSpec tile,
      {double wastePercent = 10, int packQty = 1}) {
    final base = layout.totalTiles;
    final withWaste = (base * (100 + wastePercent) / 100 - 1e-9).ceil();
    final pack = math.max(packQty, 1);
    final packs = (withWaste / pack).ceil();
    final cutArea = layout.pieces.fold<double>(0, (s, p) => s + p.areaMM2) -
        layout.fullTiles * tile.areaMM2;
    final reuse = layout.fullTiles +
        (math.max(cutArea, 0) / (tile.areaMM2 * 0.85)).ceil();
    return TileEstimate(base, withWaste, packs, packs * pack,
        math.min(reuse, base), layout.netAreaMM2 / 1000000);
  }
}
