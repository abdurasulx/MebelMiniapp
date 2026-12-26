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

/// Bitta chizish "kesimi": qatlam shu qiymatlar bilan chiziladi (ghost ham, tasdiqlangan qatlam ham — bir xil geometriya).
struct LayerRender {
    var mode: TileStudioModel.Mode
    var tile: TileSpec
    var layout: TileLayout
    var wall: WallpaperLayout?
    var material: ARCatalogMaterial?
    var tileColor: UIColor
    var groutColor: UIColor
    var glossy: Bool
    var rollW: Double
    var repeatMM: Double
    var originX: Double
}

struct PlacedLayer: Identifiable {
    let id = UUID()
    let render: LayerRender
    let title: String
    let netAreaM2: Double
    let summary: String
    let saved: SavedLayer
    let orderQty: Int
    let unit: String          // "pcs" | "rolls"
    let unitPrice: Int?
}

/// AR Studio PRO — plitka rejimi holati va hisob-kitobi. UI va AR ko'rinish shu modelga qaraydi.
@MainActor
final class TileStudioModel: ObservableObject {
    enum Phase { case scanning, marking, confirmed }
    enum BlockReason { case tracking, parallel, behind, noPlane }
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
    enum Direction: String, CaseIterable { case vertical, horizontal, full }
    @Published var mode: Mode = .tile { didSet { start = nil; recompute() } }
    @Published var direction: Direction = .vertical { didSet { recompute() } }
    /// Foydalanuvchi devorda belgilagan nuqta = birinchi plitka markazi (mm, yuza koordinatalarida). nil = hali belgilanmagan.
    @Published private(set) var start: P2?
    @Published private(set) var layers: [PlacedLayer] = []
    @Published private(set) var planeID: UUID?
    /// Tap rad etilganda oshadi (UI qisqa ogohlantirish ko'rsatadi).
    @Published private(set) var rejectToken = 0
    /// Katalogdan tanlangan material (tekstura/ko'rinish uchun). nil = oddiy rang rejimi.
    @Published var tileMaterial: ARCatalogMaterial?
    @Published var wallMaterial: ARCatalogMaterial?
    @Published var rollW: Double = 1060 { didSet { recompute() } }
    @Published var rollLen: Double = 10050 { didSet { recompute() } }
    @Published var repeatMM: Double = 0 { didSet { recompute() } }
    @Published var match: WallpaperMatch = .free { didSet { recompute() } }
    @Published private(set) var wallLayout: WallpaperLayout?

    @Published var phase: Phase = .scanning

    // MARK: Devor konturini nuqtalar bilan belgilash (docs/VIDA_AR_Surface_Mapping.md)
    @Published private(set) var points: [P2] = []            // devorning lokal mm koordinatalari (x o'ngga, y yuqoriga)
    @Published private(set) var closed = false
    @Published var selectedPoint: Int?
    @Published private(set) var markFrame: SurfaceFrame?
    @Published var reticleReady = false                        // markazdagi nishon ishonchli tekislikda
    @Published var blockReason: BlockReason?
    @Published var screenPoints: [CGPoint?] = []               // ekrandagi joylashuvi (overlay uchun)
    @Published private(set) var markToken = 0

    var contourIssue: ContourIssue? { points.count >= 3 ? SurfaceEngine.validateContour(points) : nil }
    var badEdges: Set<Int> {
        switch contourIssue {
        case .selfIntersecting(let a, let b): return [a, b]
        case .zeroLength(let i): return [i]
        default: return []
        }
    }
    var canClose: Bool { !closed && points.count >= 3 }
    var canConfirm: Bool { closed && SurfaceEngine.validateContour(points) == nil }

    func edgeLength(_ i: Int) -> Double {
        guard points.count > 1 else { return 0 }
        let a = points[i], b = points[(i + 1) % points.count]
        return hypot(b.x - a.x, b.y - a.y)
    }

    /// Birinchi nuqta devor tekisligi va lokal koordinata tizimini belgilaydi.
    func beginMarking(frame: SurfaceFrame) {
        markFrame = frame
        points = [P2(x: 0, y: 0)]
        closed = false
        selectedPoint = nil
        phase = .marking
        markToken &+= 1
    }

    func addPoint(_ p: P2) {
        guard phase == .marking, !closed else { return }
        if let sel = selectedPoint {              // "Nuqtani surish": tanlangan nuqta yangi joyga ko'chadi
            points[sel] = p
            selectedPoint = nil
        } else {
            points.append(p)
        }
        markToken &+= 1
    }

    func undoPoint() {
        guard phase == .marking else { return }
        closed = false
        selectedPoint = nil
        if points.count > 1 { points.removeLast() } else { resetSurface() }
        markToken &+= 1
    }

    func closeContour() {
        guard canClose else { return }
        closed = true
        selectedPoint = nil
        markToken &+= 1
    }

    func selectPoint(_ i: Int?) { selectedPoint = i; markToken &+= 1 }

    /// "Qirraga nuqta qo'shish": tanlangan nuqtadan keyingi qirra o'rtasiga (tanlanmagan bo'lsa oxirgi qirraga).
    func insertMidpoint() {
        guard phase == .marking, points.count >= 2 else { return }
        let i = selectedPoint ?? points.count - 1
        let a = points[i], b = points[(i + 1) % points.count]
        points.insert(P2(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2), at: i + 1)
        selectedPoint = i + 1
        markToken &+= 1
    }

    /// Ruletka bilan o'lchangan eni/bo'yi (faqat to'g'ri to'rtburchak kontur). Chap pastki nuqta tayanch bo'lib qoladi.
    @discardableResult
    func applyRectDimensions(width: Double, height: Double) -> Bool {
        guard points.count == 4, width > 0, height > 0 else { return false }
        let xs = points.map(\.x), ys = points.map(\.y)
        let minX = xs.min()!, minY = ys.min()!, w0 = xs.max()! - minX, h0 = ys.max()! - minY
        guard w0 > 0, h0 > 0 else { return false }
        let tol = 0.15 * max(w0, h0)
        let corners = [P2(x: minX, y: minY), P2(x: minX + w0, y: minY), P2(x: minX + w0, y: minY + h0), P2(x: minX, y: minY + h0)]
        // har nuqta bbox burchaklaridan biriga yaqin bo'lishi kerak
        guard points.allSatisfy({ p in corners.contains { hypot($0.x - p.x, $0.y - p.y) < tol } }) else { return false }
        points = points.map { p in
            let c = corners.min { hypot($0.x - p.x, $0.y - p.y) < hypot($1.x - p.x, $1.y - p.y) }!
            return P2(x: c.x == minX ? minX : minX + width, y: c.y == minY ? minY : minY + height)
        }
        markToken &+= 1
        return true
    }

    /// "Maydonni tasdiqlash": chegara saqlanadi, AR sessiya qayta boshlanmaydi.
    func confirmArea() {
        guard canConfirm, let f = markFrame else { return }
        let cx = points.map(\.x).reduce(0, +) / Double(points.count), cy = points.map(\.y).reduce(0, +) / Double(points.count)
        confirmSurface(frame: f, polygon: points, hit: P2(x: cx, y: cy), planeID: nil)
    }

    /// "Chegarani tahrirlash": nuqtalar qayta ochiladi; qatlamlar va istisnolar yangi chegarada qayta quriladi.
    func editBoundary() {
        guard phase == .confirmed else { return }
        pendingReplay = layers.map(\.saved)
        pendingHoles = holes.map { [$0.rect.x0, $0.rect.y0, $0.rect.x1, $0.rect.y1, $0.name == "door" ? 1 : 0] }
        layers = []
        start = nil
        phase = .marking
        selectedPoint = nil
        markToken &+= 1
    }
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

    func confirmSurface(frame: SurfaceFrame, polygon: [P2], hit: P2, planeID: UUID? = nil) {
        self.planeID = planeID
        start = nil
        layers = []
        self.frame = frame
        surface = polygon
        hitPoint = hit
        holes = []
        shiftX = 0; shiftY = 0
        phase = .confirmed
        recompute()
        replayPendingIfNeeded()
    }

    func resetSurface() {
        points = []; closed = false; selectedPoint = nil; markFrame = nil; screenPoints = []
        start = nil
        layers = []
        planeID = nil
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

    // MARK: - Boshlanish nuqtasi (ghost)

    /// Nuqta devor poligoni ichida va hech bir eshik/deraza teshigida emasmi.
    func isValidStart(_ p: P2) -> Bool {
        guard SurfaceEngine.contains(surface, p) else { return false }
        return !holes.contains { $0.rect.x0 <= p.x && p.x <= $0.rect.x1 && $0.rect.y0 <= p.y && p.y <= $0.rect.y1 }
    }

    /// Nuqta qo'shish tugmasi (markaz nishoni) — AR konteyner o'rnatadi.
    var addAtReticle: (() -> Void)?

    func moveSelected(to p: P2) {
        guard let i = selectedPoint, i < points.count else { return }
        points[i] = p
        selectedPoint = nil
        markToken &+= 1
    }

    func uv(forWorld w: SIMD3<Float>, in f: SurfaceFrame) -> P2? {
        let rel = w - f.origin
        return P2(x: Double(simd_dot(rel, f.right)) * 1000, y: Double(simd_dot(rel, f.up)) * 1000)
    }

    func uv(forWorld w: SIMD3<Float>) -> P2? {
        guard let f = frame else { return nil }
        let rel = w - f.origin
        return P2(x: Double(simd_dot(rel, f.right)) * 1000, y: Double(simd_dot(rel, f.up)) * 1000)
    }

    /// Tap: yangi/ko'chirilgan vaqtinchalik belgi. Tracking uzilgan yoki noto'g'ri nuqta qabul qilinmaydi.
    @discardableResult
    func setStart(_ p: P2) -> Bool {
        guard phase == .confirmed, !trackingLimited, isValidStart(p) else { rejectToken &+= 1; return false }
        start = p
        recompute()
        return true
    }

    func rejectTap() { rejectToken &+= 1 }

    /// Strelkalar: devor bo'ylab 10 mm (kamera burilsa ham yuza o'qlariga bog'liq).
    func nudge(dx: Double, dy: Double) {
        guard let s = start else { return }
        let n = P2(x: s.x + dx, y: s.y + dy)
        guard isValidStart(n) else { return }
        start = n
        recompute()
    }

    func cancelPending() { start = nil; recompute() }

    var canCommit: Bool {
        guard start != nil, !trackingLimited else { return false }
        return mode == .wallpaper ? (wallLayout?.pieces.isEmpty == false) : !layout.pieces.isEmpty
    }

    /// "Qo'yish": ghost aynan shu geometriya bilan qatlamga aylanadi.
    func commit() {
        guard canCommit, let r = currentRender() else { return }
        let name = (mode == .wallpaper ? wallMaterial?.name : tileMaterial?.name) ?? (mode == .wallpaper ? "Oboy" : "Plitka")
        let saved = snapshotLayer()
        if mode == .wallpaper, let w = wallLayout {
            layers.append(PlacedLayer(render: r, title: name, netAreaM2: w.netAreaMM2 / 1_000_000,
                                      summary: "\(w.stripCount) / \(w.rolls)", saved: saved, orderQty: w.rolls, unit: "rolls",
                                      unitPrice: wallMaterial?.priceUnit))
        } else {
            let e = SurfaceEngine.estimate(layout, tile: tile, wastePercent: wastePercent, packQty: packQty)
            layers.append(PlacedLayer(render: r, title: name, netAreaM2: e.netAreaM2,
                                      summary: "\(layout.totalTiles) / \(e.orderTiles)", saved: saved, orderQty: e.orderTiles,
                                      unit: "pcs", unitPrice: tileMaterial?.priceUnit))
        }
        start = nil
        recompute()
    }

    /// "Ortga": oxirgi TASDIQLANGAN qatlamni olib tashlaydi.
    func undoLayer() {
        guard !layers.isEmpty else { return }
        layers.removeLast()
        bump()
    }

    // MARK: - Loyiha: saqlash / tiklash / smeta

    private func snapshotLayer() -> SavedLayer {
        SavedLayer(mode: mode.rawValue, materialId: (mode == .wallpaper ? wallMaterial : tileMaterial)?.id,
                   tileW: tileW, tileH: tileH, rotation: rotation, groutMm: groutMM, direction: direction.rawValue,
                   startX: start?.x ?? 0, startY: start?.y ?? 0, rollW: rollW, rollLen: rollLen, repeatMm: repeatMM,
                   match: match.rawValue, glossy: glossy, tileColorId: tileColorID, groutColorId: groutColorID,
                   waste: wastePercent, packQty: packQty)
    }

    func projectData() -> ProjectData {
        ProjectData(layers: layers.map(\.saved), surface: surface.map { [$0.x, $0.y] },
                    holes: holes.map { [$0.rect.x0, $0.rect.y0, $0.rect.x1, $0.rect.y1, $0.name == "door" ? 1 : 0] })
    }

    /// Smeta: har qatlam uchun sof maydon, buyurtma miqdori va (narx belgilangan bo'lsa) taxminiy narx.
    func projectEstimate() -> ProjectEstimate {
        let lines = layers.map { l -> ProjectEstimate.Line in
            ProjectEstimate.Line(title: l.title, areaM2: (l.netAreaM2 * 100).rounded() / 100, qty: l.orderQty, unit: l.unit,
                                 cost: (l.unitPrice ?? 0) > 0 ? l.orderQty * (l.unitPrice ?? 0) : nil)
        }
        let costs = lines.compactMap(\.cost)
        return ProjectEstimate(netAreaM2: (layers.reduce(0) { $0 + $1.netAreaM2 } * 100).rounded() / 100, lines: lines,
                               totalCost: costs.isEmpty ? nil : costs.reduce(0, +))
    }

    /// Loyihani ochish: katalog materiallari + teshiklar tiklanadi; qatlamlar yangi tasdiqlangan yuzada qayta quriladi
    /// (AR yuzasi saqlanmaydi — xona qayta skanerlanadi).
    @Published private(set) var pendingReplay: [SavedLayer] = []
    var catalogLookup: [String: ARCatalogMaterial] = [:]

    func openProject(_ d: ProjectData) {
        resetSurface()
        pendingReplay = d.layers
        pendingHoles = d.holes
    }
    private var pendingHoles: [[Double]] = []

    func replayPendingIfNeeded() {
        guard phase == .confirmed, !pendingReplay.isEmpty || !pendingHoles.isEmpty else { return }
        let saved = pendingReplay
        let holeSets = pendingHoles
        pendingReplay = []; pendingHoles = []
        holes = holeSets.compactMap { h in
            h.count >= 5 ? Hole(name: h[4] == 1 ? "door" : "window", rect: Rect2(x0: h[0], y0: h[1], x1: h[2], y1: h[3])) : nil
        }
        for sl in saved {
            if let id = sl.materialId, let m = catalogLookup[id] { apply(m) }
            mode = Mode(rawValue: sl.mode) ?? .tile
            tileW = sl.tileW; tileH = sl.tileH; rotation = sl.rotation; groutMM = sl.groutMm
            direction = Direction(rawValue: sl.direction) ?? .vertical
            rollW = sl.rollW; rollLen = sl.rollLen; repeatMM = sl.repeatMm; match = WallpaperMatch(rawValue: sl.match) ?? .free
            glossy = sl.glossy; tileColorID = sl.tileColorId; groutColorID = sl.groutColorId
            wastePercent = sl.waste; packQty = sl.packQty
            _ = setStartForReplay(P2(x: sl.startX, y: sl.startY))
            commit()
        }
    }

    private func setStartForReplay(_ p: P2) -> Bool {
        guard isValidStart(p) else { return false }
        start = p
        recompute()
        return true
    }

    /// Ulashish uchun matnli smeta (tilga mos sarlavhalar `locale` orqali tashqarida beriladi).
    func shareText(title: String, areaLabel: String, costLabel: String, pcs: String, rolls: String) -> String {
        let e = projectEstimate()
        var out = "\(title)\n"
        for l in e.lines {
            out += "• \(l.title): \(String(format: "%.2f", l.areaM2)) m² — \(l.qty) \(l.unit == "rolls" ? rolls : pcs)"
            if let c = l.cost { out += " (≈ \(c) UZS)" }
            out += "\n"
        }
        out += "\(areaLabel): \(String(format: "%.2f", e.netAreaM2)) m²"
        if let t = e.totalCost { out += "\n\(costLabel): \(t) UZS" }
        return out
    }

    func currentRender() -> LayerRender? {
        guard phase == .confirmed, start != nil else { return nil }
        return LayerRender(mode: mode, tile: tile, layout: layout, wall: wallLayout,
                           material: mode == .wallpaper ? wallMaterial : tileMaterial,
                           tileColor: tileColor, groutColor: groutColor, glossy: glossy,
                           rollW: rollW, repeatMM: repeatMM, originX: wallOriginX)
    }

    private var wallOriginX: Double { (start?.x ?? 0) - rollW / 2 }

    func recompute() {
        let empty = TileLayout(pieces: [], fullTiles: 0, cutTiles: 0, netAreaMM2: 0, tileAreaMM2: 0)
        guard phase == .confirmed, let b = bounds, let st = start else {
            layout = empty; wallLayout = nil; estimate = nil
            bump(); return
        }
        if mode == .wallpaper {
            let spec = WallpaperSpec(rollWidthMM: rollW, rollLengthMM: rollLen, repeatMM: repeatMM, match: match)
            // Vertikal: faqat bitta polosa (nuqta markazida); gorizontal/to'liq: butun devor.
            let region: [P2]? = direction == .vertical
                ? Rect2(x0: wallOriginX, y0: b.minY - 1, x1: wallOriginX + rollW, y1: b.maxY + 1).polygon : nil
            wallLayout = SurfaceEngine.wallpaperLayout(surface: surface, holes: holes.map(\.rect), spec: spec,
                                                       originX: wallOriginX, region: region)
            layout = empty; estimate = nil
            bump(); return
        }
        wallLayout = nil
        let t = tile
        let cov: TileCoverage
        switch direction {
        case .vertical: cov = .rowsVertical(count: 1)      // i = 0, barcha j (manfiylar ham)
        case .horizontal: cov = .rowsHorizontal(count: 1)  // j = 0, barcha i (manfiylar ham)
        case .full: cov = .full
        }
        // Katak markazi (x0 + i*(W+chok), y0 + j*(H+chok)): nuqta = (0,0) katak markazi.
        let origin = P2(x: st.x - t.footprintW / 2, y: st.y - t.footprintH / 2)
        let l = SurfaceEngine.layout(surface: surface, holes: holes.map(\.rect), tile: t, origin: origin, coverage: cov)
        layout = l
        estimate = SurfaceEngine.estimate(l, tile: t, wastePercent: wastePercent, packQty: packQty)
        bump()
    }

    func recomputeEstimate() {
        estimate = SurfaceEngine.estimate(layout, tile: tile, wastePercent: wastePercent, packQty: packQty)
    }
}
