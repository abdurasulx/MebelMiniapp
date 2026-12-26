import Foundation

/// VIDA AR Studio — Surface Rendering Engine, 1-qism: plitka grid/clipping/hisob (sof geometriya, AR'dan mustaqil).
///
/// Birliklar: BARCHA uzunliklar millimetrda (mm), maydon mm². Yuza tekisligining 2D koordinatalarida ishlaydi
/// (x — gorizontal, y — vertikal/chuqurlik). Android (Dart) dagi `surface_engine.dart` bilan BIR XIL algoritm —
/// ikkalasi `docs/ar_engine_fixtures.json` dagi umumiy testlardan o'tadi (parity).
///
/// Material turlari kengaytiriladi (`SurfaceMaterial`): hozir `tile`; keyin wallpaper, laminate, parquet, paint,
/// decorative_panel shu interfeysga qo'shiladi.

struct P2: Equatable {
    var x: Double
    var y: Double
}

struct Rect2: Equatable {
    var x0: Double, y0: Double, x1: Double, y1: Double
    var width: Double { x1 - x0 }
    var height: Double { y1 - y0 }
    var area: Double { max(width, 0) * max(height, 0) }
    var polygon: [P2] { [P2(x: x0, y: y0), P2(x: x1, y: y0), P2(x: x1, y: y1), P2(x: x0, y: y1)] }
}

enum SurfaceKind: String { case tile, wallpaper, laminate, parquet, paint, decorativePanel = "decorative_panel" }

/// Barcha sirt materiallari uchun umumiy interfeys (keyingi materiallar shuni amalga oshiradi).
protocol SurfaceMaterial {
    var kind: SurfaceKind { get }
}

struct TileSpec: SurfaceMaterial {
    var kind: SurfaceKind { .tile }
    var widthMM: Double          // plitkaning 1-o'lchami (masalan 300)
    var heightMM: Double         // plitkaning 2-o'lchami (masalan 600)
    var rotation: Int = 0        // 0 yoki 90 — qator yo'nalishidan MUSTAQIL (gorizontal qatorda vertikal plitka ham)
    var groutMM: Double = 2      // chok (1–10 mm); metrik, UV masshtabiga bog'liq emas

    /// Aylantirishdan keyingi haqiqiy kenglik/balandlik.
    var footprintW: Double { rotation == 90 ? heightMM : widthMM }
    var footprintH: Double { rotation == 90 ? widthMM : heightMM }
    var pitchX: Double { footprintW + groutMM }   // grid qadami = plitka + chok
    var pitchY: Double { footprintH + groutMM }
    var areaMM2: Double { widthMM * heightMM }
}

enum TileCoverage: Equatable {
    case full
    case rowsHorizontal(count: Int)  // 1 = bitta gorizontal qator
    case rowsVertical(count: Int)    // 1 = bitta vertikal qator
    case region([P2])                // qo'lda tanlangan (qavariq) poligon
}

struct TilePiece {
    let col: Int
    let row: Int
    let polygon: [P2]
    let areaMM2: Double
}

struct TileLayout {
    let pieces: [TilePiece]
    /// Chok qatlami: har plitka "katagi" (plitka + chok qadami) shu tartibda kesilgan; plitkalar ostida chiziladi.
    var groutPolygons: [[P2]] = []
    /// Grid boshlanish nuqtasi (tekstura koordinatalari uchun).
    var origin: P2 = P2(x: 0, y: 0)
    let fullTiles: Int
    let cutTiles: Int
    var totalTiles: Int { fullTiles + cutTiles }
    /// Sof maydon = qoplangan poligon maydoni − haqiqiy teshiklar maydoni (mm²).
    let netAreaMM2: Double
    /// Plitka o'zi egallagan maydon (chok hisobga olinmagan), mm².
    let tileAreaMM2: Double
}

struct TileEstimate {
    let baseTiles: Int       // to'liq + qirqilgan plitkalar (qirqim qayta ishlatilmaydi — konservativ)
    let withWaste: Int       // zaxira bilan
    let packs: Int           // qadoqlar (yuqoriga yaxlitlangan)
    let orderTiles: Int      // packs * packQty
    let reuseEstimate: Int   // qirqimlar qisman qayta ishlatilsa — TAXMINIY pastki baho
    let netAreaM2: Double
}

enum SurfaceEngine {
    // MARK: - Geometriya yordamchilari

    /// Nuqta ko'pburchak ichidami (ray casting). Chegaradagi nuqta ham ichida hisoblanadi.
    static func contains(_ poly: [P2], _ p: P2) -> Bool {
        guard poly.count >= 3 else { return false }
        var inside = false
        var j = poly.count - 1
        for i in 0..<poly.count {
            let a = poly[i], b = poly[j]
            if (a.y > p.y) != (b.y > p.y), p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x { inside.toggle() }
            j = i
        }
        return inside
    }

    static func area(_ poly: [P2]) -> Double {
        guard poly.count >= 3 else { return 0 }
        var s = 0.0
        for i in 0..<poly.count {
            let a = poly[i], b = poly[(i + 1) % poly.count]
            s += a.x * b.y - b.x * a.y
        }
        return abs(s) / 2
    }

    /// Soat strelkasiga TESKARI (CCW) tartibga keltiradi.
    static func ccw(_ poly: [P2]) -> [P2] {
        var s = 0.0
        for i in 0..<poly.count {
            let a = poly[i], b = poly[(i + 1) % poly.count]
            s += a.x * b.y - b.x * a.y
        }
        return s < 0 ? poly.reversed() : poly
    }

    /// Sutherland–Hodgman: `subject` ni QAVARIQ `clip` poligoni bilan kesadi.
    static func clip(_ subject: [P2], by clipPoly: [P2]) -> [P2] {
        let c = ccw(clipPoly)
        var output = subject
        for i in 0..<c.count {
            if output.isEmpty { return [] }
            let a = c[i], b = c[(i + 1) % c.count]
            let input = output
            output = []
            func inside(_ p: P2) -> Bool { (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) >= -1e-9 }
            func intersect(_ p: P2, _ q: P2) -> P2 {
                let a1 = q.y - p.y, b1 = p.x - q.x, c1 = a1 * p.x + b1 * p.y
                let a2 = b.y - a.y, b2 = a.x - b.x, c2 = a2 * a.x + b2 * a.y
                let det = a1 * b2 - a2 * b1
                if abs(det) < 1e-12 { return q }
                return P2(x: (b2 * c1 - b1 * c2) / det, y: (a1 * c2 - a2 * c1) / det)
            }
            for j in 0..<input.count {
                let cur = input[j], prev = input[(j + input.count - 1) % input.count]
                if inside(cur) {
                    if !inside(prev) { output.append(intersect(prev, cur)) }
                    output.append(cur)
                } else if inside(prev) {
                    output.append(intersect(prev, cur))
                }
            }
        }
        return output
    }

    /// `rect` dan `hole` ni ayiradi (0–4 ta to'g'ri to'rtburchak).
    static func subtract(_ rect: Rect2, hole: Rect2) -> [Rect2] {
        let ix0 = max(rect.x0, hole.x0), iy0 = max(rect.y0, hole.y0)
        let ix1 = min(rect.x1, hole.x1), iy1 = min(rect.y1, hole.y1)
        if ix0 >= ix1 || iy0 >= iy1 { return [rect] }   // kesishmaydi
        var out: [Rect2] = []
        if rect.y0 < iy0 { out.append(Rect2(x0: rect.x0, y0: rect.y0, x1: rect.x1, y1: iy0)) }       // past
        if iy1 < rect.y1 { out.append(Rect2(x0: rect.x0, y0: iy1, x1: rect.x1, y1: rect.y1)) }       // tepa
        if rect.x0 < ix0 { out.append(Rect2(x0: rect.x0, y0: iy0, x1: ix0, y1: iy1)) }               // chap
        if ix1 < rect.x1 { out.append(Rect2(x0: ix1, y0: iy0, x1: rect.x1, y1: iy1)) }               // o'ng
        return out
    }

    // MARK: - Grid

    /// Plitka grid'ini yaratadi. `origin` — (0,0) plitkaning chap-past burchagi (mm).
    /// - Teshiklar (eshik/deraza) yuzadan ayiriladi; plitka yuza chegarasida poligon bo'yicha kesiladi (cho'zilmaydi).
    static func layout(surface: [P2], holes: [Rect2] = [], tile: TileSpec, origin: P2 = P2(x: 0, y: 0),
                       coverage: TileCoverage = .full) -> TileLayout {
        let surf = ccw(surface)
        guard surf.count >= 3, tile.pitchX > 0, tile.pitchY > 0 else {
            return TileLayout(pieces: [], fullTiles: 0, cutTiles: 0, netAreaMM2: 0, tileAreaMM2: 0)
        }
        // Qoplanadigan hudud = yuza (botiq bo'lishi mumkin) ∩ (region bo'lsa)
        var regionPoly: [P2]?
        if case .region(let r) = coverage { regionPoly = r }
        let clipper = AreaClipper(surface: surf, region: regionPoly)
        guard let bb = clipper.bounds else {
            return TileLayout(pieces: [], fullTiles: 0, cutTiles: 0, netAreaMM2: 0, tileAreaMM2: 0)
        }
        let minX = bb.minX, maxX = bb.maxX, minY = bb.minY, maxY = bb.maxY

        var iRange = Int(floor((minX - origin.x) / tile.pitchX))...Int(ceil((maxX - origin.x) / tile.pitchX))
        var jRange = Int(floor((minY - origin.y) / tile.pitchY))...Int(ceil((maxY - origin.y) / tile.pitchY))
        switch coverage {
        case .rowsHorizontal(let n): jRange = 0...max(n - 1, 0)
        case .rowsVertical(let n): iRange = 0...max(n - 1, 0)
        default: break
        }

        let fullArea = tile.footprintW * tile.footprintH
        var pieces: [TilePiece] = []
        var grout: [[P2]] = []
        var cutKeys = Set<[Int]>(), fullKeys = Set<[Int]>()
        for j in jRange {
            for i in iRange {
                let x0 = origin.x + Double(i) * tile.pitchX, y0 = origin.y + Double(j) * tile.pitchY
                let tileRect = Rect2(x0: x0, y0: y0, x1: x0 + tile.footprintW, y1: y0 + tile.footprintH)
                // Plitka hudud chegarasidan umuman o'tmaydigan bo'lsa tashlab ketamiz (tezlik).
                if tileRect.x1 <= minX || tileRect.x0 >= maxX || tileRect.y1 <= minY || tileRect.y0 >= maxY { continue }
                var rects = [tileRect]
                for h in holes { rects = rects.flatMap { subtract($0, hole: h) } }
                var tilePieces: [TilePiece] = []
                for r in rects {
                    for poly in clipper.pieces(of: r) {
                        let a = self.area(poly)
                        if a > 1 { tilePieces.append(TilePiece(col: i, row: j, polygon: poly, areaMM2: a)) }
                    }
                }
                if tilePieces.isEmpty { continue }
                pieces.append(contentsOf: tilePieces)
                // Chok katagi: plitka + o'ng/yuqori chok (teshiklar ayiriladi, hudud bo'yicha kesiladi)
                var cells = [Rect2(x0: x0, y0: y0, x1: x0 + tile.pitchX, y1: y0 + tile.pitchY)]
                for h in holes { cells = cells.flatMap { subtract($0, hole: h) } }
                for c in cells {
                    for cp in clipper.pieces(of: c) where self.area(cp) > 1 { grout.append(cp) }
                }
                let total = tilePieces.reduce(0) { $0 + $1.areaMM2 }
                let key = [i, j]
                if tilePieces.count == 1 && abs(total - fullArea) < 0.5 { fullKeys.insert(key) } else { cutKeys.insert(key) }
            }
        }
        // Ustma-ust istisnolar avval birlashtiriladi (bir joy ikki marta ayirilmaydi), so'ng bir marta ayiriladi.
        let net = max(clipper.area - clipper.covered(by: disjointHoles(holes)), 0)
        return TileLayout(pieces: pieces, groutPolygons: grout, origin: origin, fullTiles: fullKeys.count, cutTiles: cutKeys.count,
                          netAreaMM2: net, tileAreaMM2: pieces.reduce(0) { $0 + $1.areaMM2 })
    }

    // MARK: - Material kalkulyatori

    /// Zaxira standart 10%, qadoq bo'yicha YUQORIGA yaxlitlanadi.
    static func estimate(_ layout: TileLayout, tile: TileSpec, wastePercent: Double = 10, packQty: Int = 1) -> TileEstimate {
        let base = layout.totalTiles
        let withWaste = Int(ceil(Double(base) * (100 + wastePercent) / 100 - 1e-9))
        let pack = max(packQty, 1)
        let packs = Int(ceil(Double(withWaste) / Double(pack)))
        // Qirqimlar yuzasini bir plitka yuzasiga bo'lib (85% chiqim) — qayta ishlatish bo'yicha pastki TAXMINIY baho.
        let cutArea = layout.pieces.reduce(0.0) { $0 + $1.areaMM2 } - Double(layout.fullTiles) * tile.areaMM2
        let reuse = layout.fullTiles + Int(ceil(max(cutArea, 0) / (tile.areaMM2 * 0.85)))
        return TileEstimate(baseTiles: base, withWaste: withWaste, packs: packs, orderTiles: packs * pack,
                            reuseEstimate: min(reuse, base), netAreaM2: layout.netAreaMM2 / 1_000_000)
    }
}
