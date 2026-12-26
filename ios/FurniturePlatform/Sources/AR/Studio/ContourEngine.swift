import Foundation

/// VIDA AR Studio — devor konturi (nuqtalar bilan belgilangan ko'pburchak): tekshiruv, triangulyatsiya va kesish.
/// Kontur botiq (masalan L-shaklli devor) bo'lishi mumkin. Android `contour_engine.dart` bilan bir xil algoritm
/// (`docs/ar_contour_fixtures.json`). Birlik: mm.

enum ContourIssue: Equatable {
    case tooFew                   // 3 tadan kam nuqta
    case duplicate(Int, Int)      // ikki nuqta ustma-ust
    case zeroLength(Int)          // nol uzunlikdagi qirra (i -> i+1)
    case collinear                // barcha nuqtalar bir chiziqda (maydon ~0)
    case selfIntersecting(Int, Int)   // qirra i va j kesishadi
}

extension SurfaceEngine {
    static let contourEps = 1.0   // mm — ikki nuqta shundan yaqin bo'lsa "takroriy"

    static func cross(_ o: P2, _ a: P2, _ b: P2) -> Double { (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x) }

    /// Ikki kesma (a-b, c-d) o'zaro (uchlaridan tashqari) kesishadimi.
    static func segmentsCross(_ a: P2, _ b: P2, _ c: P2, _ d: P2) -> Bool {
        let d1 = cross(a, b, c), d2 = cross(a, b, d), d3 = cross(c, d, a), d4 = cross(c, d, b)
        return ((d1 > 1e-9 && d2 < -1e-9) || (d1 < -1e-9 && d2 > 1e-9)) && ((d3 > 1e-9 && d4 < -1e-9) || (d3 < -1e-9 && d4 > 1e-9))
    }

    /// Kontur holatini tekshiradi: birinchi topilgan xatoni qaytaradi (nil = to'g'ri).
    static func validateContour(_ pts: [P2]) -> ContourIssue? {
        guard pts.count >= 3 else { return .tooFew }
        for i in 0..<pts.count {
            for j in (i + 1)..<pts.count where hypot(pts[i].x - pts[j].x, pts[i].y - pts[j].y) < contourEps {
                return (j == i + 1 || (i == 0 && j == pts.count - 1)) ? .zeroLength(i) : .duplicate(i, j)
            }
        }
        let n = pts.count
        for i in 0..<n {
            for j in (i + 1)..<n {
                if j == i + 1 || (i == 0 && j == n - 1) { continue }   // qo'shni qirralar
                if segmentsCross(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]) { return .selfIntersecting(i, j) }
            }
        }
        if area(pts) < 1 { return .collinear }
        return nil
    }

    static func isConvex(_ poly: [P2]) -> Bool {
        let c = ccw(poly)
        guard c.count >= 3 else { return false }
        for i in 0..<c.count where cross(c[i], c[(i + 1) % c.count], c[(i + 2) % c.count]) < -1e-9 { return false }
        return true
    }

    /// Quloq kesish (ear clipping): oddiy (o'zini kesmaydigan) ko'pburchakni uchburchaklarga ajratadi.
    static func triangulate(_ polygon: [P2]) -> [[P2]] {
        var v = ccw(polygon)
        guard v.count >= 3 else { return [] }
        var tris: [[P2]] = []
        var guardCount = v.count * v.count + 10
        func inTri(_ p: P2, _ a: P2, _ b: P2, _ c: P2) -> Bool {
            cross(a, b, p) >= -1e-9 && cross(b, c, p) >= -1e-9 && cross(c, a, p) >= -1e-9
        }
        while v.count > 3 && guardCount > 0 {
            guardCount -= 1
            var clipped = false
            for i in 0..<v.count {
                let a = v[(i + v.count - 1) % v.count], b = v[i], c = v[(i + 1) % v.count]
                if cross(a, b, c) <= 1e-9 { continue }                       // botiq uch — quloq emas
                let blocked = v.contains { p in
                    p != a && p != b && p != c && inTri(p, a, b, c)
                }
                if blocked { continue }
                tris.append([a, b, c])
                v.remove(at: i)
                clipped = true
                break
            }
            if !clipped { break }                                           // yo'qolgan geometriya (kollinear) — to'xtatamiz
        }
        if v.count == 3 { tris.append(v) }
        return tris.filter { area($0) > 1e-6 }
    }

    /// Ustma-ust tushgan istisnolarni oldin birlashtirib (bir-biriga kesishmaydigan bo'laklar), keyin bir marta ayirish uchun.
    static func disjointHoles(_ holes: [Rect2]) -> [Rect2] {
        var out: [Rect2] = []
        for h in holes {
            var parts = [h]
            for d in out { parts = parts.flatMap { subtract($0, hole: d) } }
            out += parts.filter { $0.width > 1e-9 && $0.height > 1e-9 }
        }
        return out
    }
}

/// Qoplanadigan hudud = devor konturi (botiq bo'lishi mumkin) ∩ ixtiyoriy qavariq zona. Qavariq kontur — bitta poligon;
/// botiq kontur — uchburchaklar. To'liq ichida qolgan to'rtburchak bo'linmaydi (to'liq plitka to'liq hisoblanadi).
struct AreaClipper {
    let tris: [[P2]]
    let bounds: (minX: Double, minY: Double, maxX: Double, maxY: Double)?

    init(surface: [P2], region: [P2]?) {
        let surf = SurfaceEngine.ccw(surface)
        var parts: [[P2]] = SurfaceEngine.isConvex(surf) ? [surf] : SurfaceEngine.triangulate(surf)
        if let r = region { parts = parts.map { SurfaceEngine.clip($0, by: r) } }
        tris = parts.filter { $0.count >= 3 && SurfaceEngine.area($0) > 1e-6 }
        let pts = tris.flatMap { $0 }
        if pts.isEmpty { bounds = nil } else {
            bounds = (pts.map(\.x).min()!, pts.map(\.y).min()!, pts.map(\.x).max()!, pts.map(\.y).max()!)
        }
    }

    var isEmpty: Bool { tris.isEmpty }
    var area: Double { tris.reduce(0) { $0 + SurfaceEngine.area($1) } }

    /// To'rtburchakning hudud ichidagi ko'rinadigan bo'laklari.
    func pieces(of rect: Rect2) -> [[P2]] {
        let rp = rect.polygon
        let parts = tris.map { SurfaceEngine.clip(rp, by: $0) }.filter { SurfaceEngine.area($0) > 1 }
        if parts.count > 1, abs(parts.reduce(0) { $0 + SurfaceEngine.area($1) } - rect.width * rect.height) < 0.5 { return [rp] }
        return parts
    }

    func covered(by rects: [Rect2]) -> Double {
        rects.reduce(0) { $0 + pieces(of: $1).reduce(0) { $0 + SurfaceEngine.area($1) } }
    }
}
