import Foundation

/// VIDA AR Studio — Surface Rendering Engine, 2-qism: OBOY (rulon polosalari, naqsh moslashtirish, rulon hisobi).
/// Plitkadagi kabi sun'iy chok chizig'i YO'Q: polosalar tutash, naqsh qo'shni polosalar bo'yicha moslashadi.
/// Android `wallpaper_engine.dart` bilan bir xil algoritm (`docs/ar_wallpaper_fixtures.json`). Birlik: mm.

enum WallpaperMatch: String { case straight, offset, free }

struct WallpaperSpec: SurfaceMaterial {
    var kind: SurfaceKind { .wallpaper }
    var rollWidthMM: Double
    var rollLengthMM: Double
    var repeatMM: Double = 0            // naqshning vertikal takrorlanish balandligi (0 = naqshsiz/free)
    var match: WallpaperMatch = .free
    var trimMM: Double = 50             // kesish zaxirasi (har polosaga)
}

struct WallpaperPiece {
    let strip: Int
    let polygon: [P2]
    /// Naqshning polosa pastki chetidagi fazasi (mm, 0..<repeat) — tekstura vertikal siljishi uchun.
    let phaseMM: Double
}

struct WallpaperLayout {
    let pieces: [WallpaperPiece]
    let stripCount: Int
    let stripLengthsMM: [Double]        // har polosa uchun rulondan kesiladigan uzunlik
    let rolls: Int
    let rollPlan: [[Double]]            // har rulondan qaysi uzunliklar kesiladi
    let netAreaMM2: Double
    let oversize: Bool                  // polosa rulondan uzun (ulash kerak)
}

extension SurfaceEngine {
    static func wallpaperLayout(surface: [P2], holes: [Rect2] = [], spec: WallpaperSpec, originX: Double = 0,
                                phaseMM: Double = 0, region: [P2]? = nil) -> WallpaperLayout {
        let empty = WallpaperLayout(pieces: [], stripCount: 0, stripLengthsMM: [], rolls: 0, rollPlan: [], netAreaMM2: 0, oversize: false)
        let surf = ccw(surface)
        guard surf.count >= 3, spec.rollWidthMM > 0, spec.rollLengthMM > 0 else { return empty }
        var area = surf
        if let r = region { area = clip(surf, by: r) }
        guard area.count >= 3 else { return empty }
        let xs = area.map(\.x), ys = area.map(\.y)
        let minX = xs.min()!, maxX = xs.max()!, minY = ys.min()!, maxY = ys.max()!
        let w = spec.rollWidthMM
        let first = Int(floor((minX - originX) / w)), last = Int(ceil((maxX - originX) / w)) - 1

        var pieces: [WallpaperPiece] = []
        var lengths: [Double] = []
        var count = 0
        for k in first...max(last, first) {
            let x0 = originX + Double(k) * w
            let stripRect = Rect2(x0: x0, y0: minY, x1: x0 + w, y1: maxY)
            let full = clip(stripRect.polygon, by: area)
            guard self.area(full) > 1 else { continue }
            let idx = k - first
            let odd = idx % 2 == 1
            // Polosa balandligi (teshiklarni hisobga olmasdan — teshik ustidagi/ostidagi bo'laklar ham shu polosadan olinadi)
            let h = (full.map(\.y).max() ?? 0) - (full.map(\.y).min() ?? 0)
            var len = h + spec.trimMM
            var phase = phaseMM
            if spec.match != .free && spec.repeatMM > 0 {
                len = ceil(len / spec.repeatMM - 1e-9) * spec.repeatMM
                if spec.match == .offset && odd {
                    len += spec.repeatMM / 2
                    phase += spec.repeatMM / 2
                }
                phase = phase.truncatingRemainder(dividingBy: spec.repeatMM)
            }
            lengths.append(len)
            var rects = [stripRect]
            for hole in holes { rects = rects.flatMap { subtract($0, hole: hole) } }
            for r in rects {
                let poly = clip(r.polygon, by: area)
                if self.area(poly) > 1 { pieces.append(WallpaperPiece(strip: idx, polygon: poly, phaseMM: phase)) }
            }
            count += 1
        }

        // Rulonlarga joylash: first-fit decreasing
        var bins: [[Double]] = []
        var oversize = false
        for len in lengths.sorted(by: >) {
            if len > spec.rollLengthMM {            // polosa rulondan uzun — ulash kerak
                oversize = true
                let n = Int(ceil(len / spec.rollLengthMM))
                for _ in 0..<n { bins.append([min(len, spec.rollLengthMM)]) }
                continue
            }
            if let i = bins.firstIndex(where: { $0.reduce(0, +) + len <= spec.rollLengthMM + 1e-9 }) {
                bins[i].append(len)
            } else {
                bins.append([len])
            }
        }
        let holesArea = holes.reduce(0.0) { $0 + self.area(clip($1.polygon, by: area)) }
        return WallpaperLayout(pieces: pieces, stripCount: count, stripLengthsMM: lengths, rolls: bins.count, rollPlan: bins,
                               netAreaMM2: max(self.area(area) - holesArea, 0), oversize: oversize)
    }
}
