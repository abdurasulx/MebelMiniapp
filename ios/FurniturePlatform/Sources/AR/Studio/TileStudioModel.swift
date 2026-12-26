import SwiftUI
import simd

/// Tanlangan yuzaning fazodagi koordinata tizimi: `right` (u), `up` (v), `normal` (kameraga qaragan).
/// right × up = normal. Plitka 2D koordinatalari (mm) shu tizimda, markaz = `origin` (metrda, dunyo).
struct SurfaceFrame {
    var origin: SIMD3<Float>
    var right: SIMD3<Float>
    var up: SIMD3<Float>
    var normal: SIMD3<Float>

    /// Entity bazisi: X = right, Y = normal, Z = right × normal (= −up), shuning uchun (u, v) -> mahalliy (u, 0, −v).
    var orientation: simd_quatf {
        let z = simd_cross(right, normal)
        return simd_quatf(simd_float3x3(columns: (right, normal, z)))
    }
}

/// AR Studio PRO — plitka rejimi holati va hisob-kitobi. UI va AR ko'rinish shu modelga qaraydi.
@MainActor
final class TileStudioModel: ObservableObject {
    enum Phase { case scanning, confirmed }
    enum CoverageChoice: String, CaseIterable { case full, rowH, rowV, rows }
    struct Hole: Identifiable, Equatable {
        let id = UUID()
        var name: String
        var rect: Rect2
    }
    struct Swatch: Identifiable, Equatable {
        let id: String
        let color: UIColor
    }

    static let presets: [(w: Double, h: Double)] = [(300, 600), (600, 600), (300, 300), (200, 200), (100, 300), (600, 1200)]
    static let tileColors: [Swatch] = [
        Swatch(id: "white", color: UIColor(red: 0.95, green: 0.95, blue: 0.93, alpha: 1)),
        Swatch(id: "beige", color: UIColor(red: 0.86, green: 0.80, blue: 0.68, alpha: 1)),
        Swatch(id: "grey", color: UIColor(red: 0.62, green: 0.63, blue: 0.64, alpha: 1)),
        Swatch(id: "wood", color: UIColor(red: 0.55, green: 0.38, blue: 0.24, alpha: 1)),
        Swatch(id: "green", color: UIColor(red: 0.18, green: 0.42, blue: 0.32, alpha: 1)),
    ]
    static let groutColors: [Swatch] = [
        Swatch(id: "white", color: UIColor(white: 0.96, alpha: 1)),
        Swatch(id: "light", color: UIColor(white: 0.78, alpha: 1)),
        Swatch(id: "graphite", color: UIColor(white: 0.22, alpha: 1)),
        Swatch(id: "beige", color: UIColor(red: 0.80, green: 0.74, blue: 0.62, alpha: 1)),
    ]

    enum Mode: String { case tile, wallpaper }
    @Published var mode: Mode = .tile { didSet { recompute() } }
    /// Katalogdan tanlangan material (tekstura/ko'rinish uchun). nil = oddiy rang rejimi.
    @Published var tileMaterial: ARCatalogMaterial?
    @Published var wallMaterial: ARCatalogMaterial?
    @Published var rollW: Double = 1060 { didSet { recompute() } }
    @Published var rollLen: Double = 10050 { didSet { recompute() } }
    @Published var repeatMM: Double = 0 { didSet { recompute() } }
    @Published var match: WallpaperMatch = .free { didSet { recompute() } }
    @Published private(set) var wallLayout: WallpaperLayout?

    @Published var phase: Phase = .scanning
    @Published var trackingLimited = false

    // Material
    @Published var tileW: Double = 300 { didSet { recompute() } }
    @Published var tileH: Double = 600 { didSet { recompute() } }
    @Published var rotation: Int = 0 { didSet { recompute() } }
    @Published var groutMM: Double = 3 { didSet { recompute() } }
    @Published var tileColorID = "white" { didSet { bump() } }
    @Published var groutColorID = "light" { didSet { bump() } }
    @Published var glossy = false { didSet { bump() } }
    @Published var packQty = 1
    @Published var wastePercent: Double = 10

    // Qoplash
    @Published var coverage: CoverageChoice = .full { didSet { recompute() } }
    @Published var rowCount = 2 { didSet { recompute() } }
    @Published var zoneManual = false { didSet { recompute() } }
    @Published var zoneW: Double = 2000 { didSet { recompute() } }
    @Published var zoneH: Double = 1500 { didSet { recompute() } }

    // Boshlanish nuqtasi
    @Published var centered = true { didSet { recompute() } }
    @Published var shiftX: Double = 0 { didSet { recompute() } }
    @Published var shiftY: Double = 0 { didSet { recompute() } }

    @Published var holes: [Hole] = [] { didSet { recompute() } }

    // Yuza (tasdiqlangandan keyin)
    @Published private(set) var surface: [P2] = []
    @Published private(set) var frame: SurfaceFrame?
    private(set) var hitPoint = P2(x: 0, y: 0)

    /// AR ko'rinish qayta qurilishi kerakligini bildiradi.
    @Published private(set) var renderToken = 0
    @Published private(set) var layout = TileLayout(pieces: [], fullTiles: 0, cutTiles: 0, netAreaMM2: 0, tileAreaMM2: 0)
    @Published private(set) var estimate: TileEstimate?

    var tile: TileSpec { TileSpec(widthMM: tileW, heightMM: tileH, rotation: rotation, groutMM: groutMM) }
    var tileColor: UIColor { Self.tileColors.first { $0.id == tileColorID }?.color ?? .white }
    var groutColor: UIColor { Self.groutColors.first { $0.id == groutColorID }?.color ?? .lightGray }

    private var bounds: (minX: Double, minY: Double, maxX: Double, maxY: Double)? {
        guard !surface.isEmpty else { return nil }
        return (surface.map(\.x).min()!, surface.map(\.y).min()!, surface.map(\.x).max()!, surface.map(\.y).max()!)
    }

    func confirmSurface(frame: SurfaceFrame, polygon: [P2], hit: P2) {
        self.frame = frame
        surface = polygon
        hitPoint = hit
        holes = []
        shiftX = 0; shiftY = 0
        phase = .confirmed
        recompute()
    }

    func resetSurface() {
        phase = .scanning
        frame = nil
        surface = []
        holes = []
        layout = TileLayout(pieces: [], fullTiles: 0, cutTiles: 0, netAreaMM2: 0, tileAreaMM2: 0)
        estimate = nil
        bump()
    }

    func addHole(door: Bool) {
        guard let b = bounds else { return }
        let cx = (b.minX + b.maxX) / 2
        let rect = door
            ? Rect2(x0: cx - 450, y0: b.minY, x1: cx + 450, y1: min(b.minY + 2100, b.maxY))
            : Rect2(x0: cx - 600, y0: b.minY + 900, x1: cx + 600, y1: min(b.minY + 2100, b.maxY))
        holes.append(Hole(name: door ? "door" : "window", rect: rect))
    }

    func moveHole(_ id: UUID, dx: Double, dy: Double) {
        guard let i = holes.firstIndex(where: { $0.id == id }) else { return }
        var r = holes[i].rect
        r.x0 += dx; r.x1 += dx; r.y0 += dy; r.y1 += dy
        holes[i].rect = r
    }

    func removeHole(_ id: UUID) { holes.removeAll { $0.id == id } }

    func selectPreset(_ w: Double, _ h: Double) { tileW = w; tileH = h }

    func apply(_ m: ARCatalogMaterial) {
        if m.isTile {
            tileMaterial = m
            tileW = m.widthMm ?? tileW; tileH = m.heightMm ?? tileH
            if let g = m.groutDefaultMm, g > 0 { groutMM = g }
            if let q = m.packQty, q > 0 { packQty = q }
            glossy = (m.finish == "glossy")
            mode = .tile
        } else if m.isWallpaper {
            wallMaterial = m
            rollW = m.widthMm ?? rollW; rollLen = m.rollLengthMm ?? rollLen
            repeatMM = m.patternRepeatMm ?? 0
            match = WallpaperMatch(rawValue: m.matchType ?? "free") ?? .free
            mode = .wallpaper
        }
        bump()
    }

    private func bump() { renderToken &+= 1 }

    private func regionPolygon() -> [P2]? {
        guard zoneManual else { return nil }
        let r = Rect2(x0: hitPoint.x, y0: hitPoint.y, x1: hitPoint.x + zoneW, y1: hitPoint.y + zoneH)
        return r.polygon
    }

    func recompute() {
        guard phase == .confirmed, let b = bounds else { bump(); return }
        if mode == .wallpaper {
            let spec = WallpaperSpec(rollWidthMM: rollW, rollLengthMM: rollLen, repeatMM: repeatMM, match: match)
            let originX = centered ? (b.minX + b.maxX) / 2 - rollW / 2 : b.minX
            let wl = SurfaceEngine.wallpaperLayout(surface: surface, holes: holes.map(\.rect), spec: spec, originX: originX + shiftX)
            wallLayout = wl
            bump()
            return
        }
        wallLayout = nil
        let t = tile
        let cov: TileCoverage
        switch coverage {
        case .full: cov = regionPolygon().map { .region($0) } ?? .full
        case .rowH: cov = .rowsHorizontal(count: 1)
        case .rowV: cov = .rowsVertical(count: 1)
        case .rows: cov = .rowsHorizontal(count: max(rowCount, 1))
        }
        var origin: P2
        if let region = regionPolygon(), coverage == .full {
            origin = P2(x: region.map(\.x).min() ?? b.minX, y: region.map(\.y).min() ?? b.minY)
        } else if centered {
            origin = P2(x: (b.minX + b.maxX) / 2 - t.footprintW / 2, y: b.minY)
        } else {
            origin = P2(x: b.minX, y: b.minY)
        }
        origin.x += shiftX; origin.y += shiftY
        let l = SurfaceEngine.layout(surface: surface, holes: holes.map(\.rect), tile: t, origin: origin, coverage: cov)
        layout = l
        estimate = SurfaceEngine.estimate(l, tile: t, wastePercent: wastePercent, packQty: packQty)
        bump()
    }

    func recomputeEstimate() {
        estimate = SurfaceEngine.estimate(layout, tile: tile, wastePercent: wastePercent, packQty: packQty)
    }
}
