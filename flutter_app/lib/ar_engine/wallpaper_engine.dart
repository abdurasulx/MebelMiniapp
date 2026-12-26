import 'dart:math' as math;
import 'contour_engine.dart';
import 'surface_engine.dart';

/// VIDA AR Studio — Surface Rendering Engine, 2-qism: OBOY. iOS `WallpaperEngine.swift` bilan bir xil algoritm
/// (`docs/ar_wallpaper_fixtures.json`). Birlik: mm.
enum WallpaperMatch { straight, offset, free }

class WallpaperSpec {
  final double rollWidthMM, rollLengthMM, repeatMM, trimMM;
  final WallpaperMatch match;
  const WallpaperSpec(this.rollWidthMM, this.rollLengthMM,
      {this.repeatMM = 0, this.match = WallpaperMatch.free, this.trimMM = 50});
  SurfaceKind get kind => SurfaceKind.wallpaper;
}

class WallpaperPiece {
  final int strip;
  final List<P2> polygon;
  final double phaseMM;
  const WallpaperPiece(this.strip, this.polygon, this.phaseMM);
}

class WallpaperLayout {
  final List<WallpaperPiece> pieces;
  final int stripCount, rolls;
  final List<double> stripLengthsMM;
  final List<List<double>> rollPlan;
  final double netAreaMM2;
  final bool oversize;
  const WallpaperLayout(this.pieces, this.stripCount, this.stripLengthsMM,
      this.rolls, this.rollPlan, this.netAreaMM2, this.oversize);
}

class WallpaperEngine {
  static WallpaperLayout layout({
    required List<P2> surface,
    List<Rect2> holes = const [],
    required WallpaperSpec spec,
    double originX = 0,
    double phaseMM = 0,
    List<P2>? region,
  }) {
    const empty = WallpaperLayout([], 0, [], 0, [], 0, false);
    final surf = SurfaceEngine.ccw(surface);
    if (surf.length < 3 || spec.rollWidthMM <= 0 || spec.rollLengthMM <= 0)
      return empty;
    final clipper = AreaClipper(surf, region);
    if (clipper.isEmpty) return empty;
    final minX = clipper.minX!, maxX = clipper.maxX!;
    final minY = clipper.minY!, maxY = clipper.maxY!;
    final w = spec.rollWidthMM;
    final first = ((minX - originX) / w).floor();
    final last = ((maxX - originX) / w).ceil() - 1;

    final pieces = <WallpaperPiece>[];
    final lengths = <double>[];
    var count = 0;
    for (var k = first; k <= math.max(last, first); k++) {
      final x0 = originX + k * w;
      final stripRect = Rect2(x0, minY, x0 + w, maxY);
      final stripPieces = clipper.pieces(stripRect);
      final full = stripPieces.expand((p) => p).toList();
      if (stripPieces.fold<double>(0, (s, p) => s + SurfaceEngine.area(p)) <= 1)
        continue;
      final idx = k - first;
      final odd = idx % 2 == 1;
      final h = full.map((p) => p.y).reduce(math.max) -
          full.map((p) => p.y).reduce(math.min);
      var len = h + spec.trimMM;
      var phase = phaseMM;
      if (spec.match != WallpaperMatch.free && spec.repeatMM > 0) {
        len = ((len / spec.repeatMM) - 1e-9).ceil() * spec.repeatMM;
        if (spec.match == WallpaperMatch.offset && odd) {
          len += spec.repeatMM / 2;
          phase += spec.repeatMM / 2;
        }
        phase = phase % spec.repeatMM;
      }
      lengths.add(len);
      var rects = [stripRect];
      for (final hole in holes) {
        rects = rects.expand((r) => SurfaceEngine.subtract(r, hole)).toList();
      }
      for (final r in rects) {
        for (final poly in clipper.pieces(r)) {
          if (SurfaceEngine.area(poly) > 1) {
            pieces.add(WallpaperPiece(idx, poly, phase));
          }
        }
      }
      count++;
    }

    final bins = <List<double>>[];
    var oversize = false;
    final sorted = [...lengths]..sort((a, b) => b.compareTo(a));
    for (final len in sorted) {
      if (len > spec.rollLengthMM) {
        oversize = true;
        final n = (len / spec.rollLengthMM).ceil();
        for (var i = 0; i < n; i++) {
          bins.add([math.min(len, spec.rollLengthMM)]);
        }
        continue;
      }
      final i = bins.indexWhere((b) =>
          b.fold<double>(0, (s, x) => s + x) + len <= spec.rollLengthMM + 1e-9);
      if (i >= 0) {
        bins[i].add(len);
      } else {
        bins.add([len]);
      }
    }
    final net = math
        .max(clipper.area - clipper.covered(ContourEngine.disjointHoles(holes)),
            0)
        .toDouble();
    return WallpaperLayout(
        pieces, count, lengths, bins.length, bins, net, oversize);
  }
}
