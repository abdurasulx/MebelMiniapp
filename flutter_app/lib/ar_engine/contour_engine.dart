import 'dart:math' as math;
import 'surface_engine.dart';

/// VIDA AR Studio — devor konturi (nuqtalar bilan belgilangan, botiq bo'lishi mumkin): tekshiruv, triangulyatsiya, kesish.
/// iOS `ContourEngine.swift` bilan bir xil algoritm (`docs/ar_contour_fixtures.json`). Birlik: mm.
enum ContourIssueKind {
  tooFew,
  duplicate,
  zeroLength,
  collinear,
  selfIntersecting
}

class ContourIssue {
  final ContourIssueKind kind;
  final int a, b;
  const ContourIssue(this.kind, [this.a = 0, this.b = 0]);
}

class ContourEngine {
  static const eps = 1.0;

  static double cross(P2 o, P2 a, P2 b) =>
      (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);

  static bool segmentsCross(P2 a, P2 b, P2 c, P2 d) {
    final d1 = cross(a, b, c),
        d2 = cross(a, b, d),
        d3 = cross(c, d, a),
        d4 = cross(c, d, b);
    return ((d1 > 1e-9 && d2 < -1e-9) || (d1 < -1e-9 && d2 > 1e-9)) &&
        ((d3 > 1e-9 && d4 < -1e-9) || (d3 < -1e-9 && d4 > 1e-9));
  }

  static ContourIssue? validate(List<P2> pts) {
    if (pts.length < 3) return const ContourIssue(ContourIssueKind.tooFew);
    for (var i = 0; i < pts.length; i++) {
      for (var j = i + 1; j < pts.length; j++) {
        if (math.sqrt(math.pow(pts[i].x - pts[j].x, 2) +
                math.pow(pts[i].y - pts[j].y, 2)) <
            eps) {
          final adjacent = j == i + 1 || (i == 0 && j == pts.length - 1);
          return ContourIssue(
              adjacent
                  ? ContourIssueKind.zeroLength
                  : ContourIssueKind.duplicate,
              i,
              j);
        }
      }
    }
    final n = pts.length;
    for (var i = 0; i < n; i++) {
      for (var j = i + 1; j < n; j++) {
        if (j == i + 1 || (i == 0 && j == n - 1)) continue;
        if (segmentsCross(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n])) {
          return ContourIssue(ContourIssueKind.selfIntersecting, i, j);
        }
      }
    }
    if (SurfaceEngine.area(pts) < 1)
      return const ContourIssue(ContourIssueKind.collinear);
    return null;
  }

  static bool isConvex(List<P2> poly) {
    final c = SurfaceEngine.ccw(poly);
    if (c.length < 3) return false;
    for (var i = 0; i < c.length; i++) {
      if (cross(c[i], c[(i + 1) % c.length], c[(i + 2) % c.length]) < -1e-9)
        return false;
    }
    return true;
  }

  /// Quloq kesish (ear clipping).
  static List<List<P2>> triangulate(List<P2> polygon) {
    final v = List<P2>.of(SurfaceEngine.ccw(polygon));
    if (v.length < 3) return [];
    final tris = <List<P2>>[];
    var guard = v.length * v.length + 10;
    bool inTri(P2 p, P2 a, P2 b, P2 c) =>
        cross(a, b, p) >= -1e-9 &&
        cross(b, c, p) >= -1e-9 &&
        cross(c, a, p) >= -1e-9;
    while (v.length > 3 && guard > 0) {
      guard--;
      var clipped = false;
      for (var i = 0; i < v.length; i++) {
        final a = v[(i + v.length - 1) % v.length],
            b = v[i],
            c = v[(i + 1) % v.length];
        if (cross(a, b, c) <= 1e-9) continue;
        final blocked = v.any((p) =>
            !identical(p, a) &&
            !identical(p, b) &&
            !identical(p, c) &&
            !_same(p, a) &&
            !_same(p, b) &&
            !_same(p, c) &&
            inTri(p, a, b, c));
        if (blocked) continue;
        tris.add([a, b, c]);
        v.removeAt(i);
        clipped = true;
        break;
      }
      if (!clipped) break;
    }
    if (v.length == 3) tris.add(List.of(v));
    return tris.where((t) => SurfaceEngine.area(t) > 1e-6).toList();
  }

  static bool _same(P2 a, P2 b) => a.x == b.x && a.y == b.y;

  /// Ustma-ust istisnolar birlashtiriladi: bir-biriga kesishmaydigan bo'laklar.
  static List<Rect2> disjointHoles(List<Rect2> holes) {
    final out = <Rect2>[];
    for (final h in holes) {
      var parts = [h];
      for (final d in out) {
        parts = parts.expand((r) => SurfaceEngine.subtract(r, d)).toList();
      }
      out.addAll(parts.where((r) => r.width > 1e-9 && r.height > 1e-9));
    }
    return out;
  }
}

/// Qoplanadigan hudud = devor konturi ∩ ixtiyoriy qavariq zona (qavariq — bitta poligon, botiq — uchburchaklar).
class AreaClipper {
  late final List<List<P2>> tris;
  double? minX, minY, maxX, maxY;

  AreaClipper(List<P2> surface, List<P2>? region) {
    final surf = SurfaceEngine.ccw(surface);
    var parts =
        ContourEngine.isConvex(surf) ? [surf] : ContourEngine.triangulate(surf);
    if (region != null)
      parts = parts.map((p) => SurfaceEngine.clip(p, region)).toList();
    tris = parts
        .where((p) => p.length >= 3 && SurfaceEngine.area(p) > 1e-6)
        .toList();
    final pts = tris.expand((t) => t);
    if (pts.isNotEmpty) {
      minX = pts.map((p) => p.x).reduce(math.min);
      maxX = pts.map((p) => p.x).reduce(math.max);
      minY = pts.map((p) => p.y).reduce(math.min);
      maxY = pts.map((p) => p.y).reduce(math.max);
    }
  }

  bool get isEmpty => tris.isEmpty;
  double get area => tris.fold(0.0, (s, t) => s + SurfaceEngine.area(t));

  List<List<P2>> pieces(Rect2 rect) {
    final rp = rect.polygon;
    final parts = tris
        .map((t) => SurfaceEngine.clip(rp, t))
        .where((p) => SurfaceEngine.area(p) > 1)
        .toList();
    if (parts.length > 1 &&
        (parts.fold<double>(0, (s, p) => s + SurfaceEngine.area(p)) -
                    rect.width * rect.height)
                .abs() <
            0.5) {
      return [rp];
    }
    return parts;
  }

  double covered(List<Rect2> rects) => rects.fold(
      0.0,
      (s, r) =>
          s + pieces(r).fold<double>(0, (a, p) => a + SurfaceEngine.area(p)));
}
