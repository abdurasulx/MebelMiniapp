import ARKit
import Combine
import RealityKit
import SwiftUI

/// AR Studio PRO — plitka rejimi: ARKit (devor + pol tekisligi), yuzani tasdiqlash va plitka gridini
/// metrik geometriya sifatida chizish. Mavjud mebel AR (`ARContainerView`) ga umuman tegmaydi.
struct TileARContainer: UIViewControllerRepresentable {
    @ObservedObject var model: TileStudioModel

    func makeUIViewController(context: Context) -> TileARViewController {
        TileARViewController(model: model)
    }

    func updateUIViewController(_ controller: TileARViewController, context: Context) {}
}

final class TileARViewController: UIViewController, ARSessionDelegate {
    private let model: TileStudioModel
    private var arView: ARView!
    private var planeVisuals: [UUID: AnchorEntity] = [:]
    private var content: AnchorEntity?
    private var markContent: AnchorEntity?
    private var lastProjectionTime: TimeInterval = 0
    private var bag = Set<AnyCancellable>()

    init(model: TileStudioModel) {
        self.model = model
        super.init(nibName: nil, bundle: nil)
    }

    @available(*, unavailable) required init?(coder: NSCoder) { fatalError() }

    override func viewDidLoad() {
        super.viewDidLoad()
        arView = ARView(frame: view.bounds)
        arView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        arView.automaticallyConfigureSession = false
        view.addSubview(arView)
        arView.session.delegate = self
        arView.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(handleTap(_:))))

        // Occlusion: LiDAR bo'lsa sahna mesh'i, aks holda odam segmentatsiyasi (oldindagi obyekt/odam plitkani yopadi).
        // Occlusion faqat devor TASDIQLANGANDAN keyin yoqiladi (nuqta belgilashda kerak emas — Metal render xatosini oldini oladi).

        model.$renderToken
            .receive(on: DispatchQueue.main)
            .debounce(for: .milliseconds(80), scheduler: DispatchQueue.main)
            .sink { [weak self] _ in self?.render() }
            .store(in: &bag)
        model.$markToken
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _ in self?.renderMarking() }
            .store(in: &bag)
        model.addAtReticle = { [weak self] in self?.addPointAtReticle() }
        model.$phase
            .receive(on: DispatchQueue.main)
            .sink { [weak self] phase in self?.phaseChanged(phase) }
            .store(in: &bag)
    }

    override func viewWillAppear(_ animated: Bool) {
        super.viewWillAppear(animated)
        runSession()
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        arView.session.pause()
    }

    private func runSession(reset: Bool = false, occlusion: Bool = false) {
        let config = ARWorldTrackingConfiguration()
        // Devorni avtomatik aniqlash KERAK EMAS: usta burchaklarni o'zi nuqta bilan belgilaydi.
        if !occlusion {
            // belgilash rejimi: faqat kamera tracking
        } else if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) {
            config.sceneReconstruction = .mesh
        } else if ARWorldTrackingConfiguration.supportsFrameSemantics(.personSegmentationWithDepth) {
            config.frameSemantics.insert(.personSegmentationWithDepth)
        }
        arView.session.run(config, options: reset ? [.resetTracking, .removeExistingAnchors] : [])
    }

    private func phaseChanged(_ phase: TileStudioModel.Phase) {
        switch phase {
        case .scanning:
            content?.removeFromParent()
            content = nil
            markContent?.removeFromParent()
            markContent = nil
            for v in planeVisuals.values { v.isEnabled = true }
        case .marking:
            content?.removeFromParent()
            content = nil
            for v in planeVisuals.values { v.isEnabled = false }
            renderMarking()
        case .confirmed:
            markContent?.removeFromParent()
            markContent = nil
            for v in planeVisuals.values { v.isEnabled = false }
            // Devor tasdiqlandi: endi occlusion (LiDAR mesh yoki odam segmentatsiyasi). Sessiya qayta boshlanmaydi (anchor/tracking saqlanadi).
            if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) {
                arView.environment.sceneUnderstanding.options.insert(.occlusion)
            }
            runSession(occlusion: true)
        }
    }

    // MARK: - Nuqta belgilash (docs/VIDA_AR_Surface_Mapping.md)

    private var screenCenter: CGPoint { CGPoint(x: arView.bounds.midX, y: arView.bounds.midY) }

    /// Tekislikka nur: nur devor tekisligi bilan kesishadi (boshqa devorga o'tib ketmaydi). Parallel/orqada/tracking yo'q — bloklanadi.
    private func intersect(screen: CGPoint, frame: SurfaceFrame) -> (P2?, TileStudioModel.BlockReason?) {
        if model.trackingLimited { return (nil, .tracking) }
        guard let ray = arView.ray(through: screen) else { return (nil, .noPlane) }
        let denom = simd_dot(ray.direction, frame.normal)
        if abs(denom) < 0.12 { return (nil, .parallel) }                           // ~7° dan kam
        let t = simd_dot(frame.origin - ray.origin, frame.normal) / denom
        if t <= 0 { return (nil, .behind) }
        if t > 15 { return (nil, .noPlane) }
        let p = ray.origin + ray.direction * t
        guard let uv = model.uv(forWorld: p, in: frame) else { return (nil, .noPlane) }
        return (uv, nil)
    }

    /// Birinchi nuqta: devor tekisligi tekislik aniqlashsiz olinadi — kameradan nur (mavjud bo'lsa taxminiy vertikal sirt,
    /// aks holda ~2 m masofadagi gravitatsiyaga tik, kameraga qaragan tekislik). Qolgan nuqtalar shu tekislik bilan kesiladi.
    private func beginMarking(at point: CGPoint) {
        guard !model.trackingLimited, let ray = arView.ray(through: point) else { model.blockReason = .tracking; return }
        let cam = arView.cameraTransform.translation
        var origin = ray.origin + ray.direction * 2
        var normal: SIMD3<Float>
        var horizontalLook = SIMD3<Float>(-ray.direction.x, 0, -ray.direction.z)
        if simd_length(horizontalLook) < 0.1 { model.blockReason = .parallel; return }   // pol/shiftga qarayapti
        horizontalLook = simd_normalize(horizontalLook)
        normal = horizontalLook
        if let hit = arView.raycast(from: point, allowing: .estimatedPlane, alignment: .vertical).first {
            let c = hit.worldTransform.columns.3
            origin = SIMD3<Float>(c.x, c.y, c.z)
            let n = simd_normalize(SIMD3<Float>(hit.worldTransform.columns.1.x, hit.worldTransform.columns.1.y, hit.worldTransform.columns.1.z))
            if abs(n.y) < 0.3 { normal = simd_normalize(SIMD3<Float>(n.x, 0, n.z)) }
        }
        if simd_dot(normal, cam - origin) < 0 { normal = -normal }          // kameraga qaragan tomon
        let right = simd_normalize(simd_cross(SIMD3<Float>(0, 1, 0), normal))  // gorizontal o'ng, gravitatsiyaga mos
        let up = simd_cross(normal, right)
        model.blockReason = nil
        model.beginMarking(frame: SurfaceFrame(origin: origin, right: right, up: up, normal: normal))
    }

    /// Nuqta qo'shish (yoki tanlangan nuqtani surish) — ekrandagi `point` (markaz yoki tegilgan joy) bo'yicha.
    func addPoint(at point: CGPoint) {
        switch model.phase {
        case .scanning:
            beginMarking(at: point)
        case .marking:
            guard let f = model.markFrame else { return }
            let (uv, block) = intersect(screen: point, frame: f)
            model.blockReason = block
            if let uv { model.addPoint(uv) }
        case .confirmed:
            guard let f = model.frame else { return }
            let (uv, block) = intersect(screen: point, frame: f)
            if let uv { model.setStart(uv) } else { model.blockReason = block; model.rejectTap() }
        }
    }

    @objc private func handleTap(_ gr: UITapGestureRecognizer) {
        let point = gr.location(in: arView)
        if model.phase == .marking, !model.closed {
            // Mavjud nuqta yaqiniga tegish: birinchi nuqta -> kontur yopish, boshqasi -> tanlash (surish uchun).
            if let i = nearestPoint(to: point) {
                if i == 0 && model.canClose { model.closeContour() } else { model.selectPoint(i) }
                return
            }
        } else if model.phase == .marking, let i = nearestPoint(to: point) {
            model.selectPoint(i)                                  // yopilgan konturda nuqtani surish
            return
        } else if model.phase == .marking, model.closed, let sel = model.selectedPoint, let f = model.markFrame {
            let (uv, block) = intersect(screen: point, frame: f)
            model.blockReason = block
            if let uv { model.moveSelected(to: uv) }
            return
        }
        addPoint(at: point)
    }

    private func nearestPoint(to p: CGPoint) -> Int? {
        var best: (Int, CGFloat)?
        for (i, sp) in model.screenPoints.enumerated() {
            guard let sp else { continue }
            let d = hypot(sp.x - p.x, sp.y - p.y)
            if d < 30, d < (best?.1 ?? .infinity) { best = (i, d) }
        }
        return best?.0
    }

    func addPointAtReticle() { addPoint(at: screenCenter) }

    private func worldPosition(_ p: P2, frame f: SurfaceFrame) -> SIMD3<Float> {
        f.origin + f.right * Float(p.x / 1000) + f.up * Float(p.y / 1000)
    }

    /// Kadr bo'yicha: nishon tekislikda ekanligi (nuqta qo'yish ruxsati) va nuqtalarning ekran joylari.
    func session(_ session: ARSession, didUpdate frame: ARFrame) {
        let now = frame.timestamp
        guard now - lastProjectionTime > 0.08 else { return }
        lastProjectionTime = now
        switch model.phase {
        case .scanning:
            let ready = !model.trackingLimited
            if model.reticleReady != ready { model.reticleReady = ready }
        case .marking:
            guard let f = model.markFrame else { return }
            model.screenPoints = model.points.map { arView.project(worldPosition($0, frame: f)) }
            if model.reticleReady != !model.trackingLimited { model.reticleReady = !model.trackingLimited }
        case .confirmed:
            break
        }
    }

    private func renderMarking() {
        markContent?.removeFromParent()
        markContent = nil
        guard model.phase == .marking, let f = model.markFrame else { return }
        let world = AnchorEntity(world: f.origin)
        world.orientation = f.orientation
        let pts = model.points
        let bad = model.badEdges
        func edge(_ i: Int) -> [P2] {
            let a = pts[i], b = pts[(i + 1) % pts.count]
            return edgeQuads([a, b, b, a], width: 14).prefix(1).map { $0 }.first ?? []
        }
        // Chegara: yashil uzluksiz; xato qirralar qizil
        var good: [[P2]] = [], badQ: [[P2]] = []
        let n = pts.count
        let edgeCount = model.closed ? n : n - 1
        if edgeCount >= 1 {
            for i in 0..<edgeCount {
                let q = edge(i)
                if q.isEmpty { continue }
                if bad.contains(i) { badQ.append(q) } else { good.append(q) }
            }
        }
        if let m = buildMesh(good.map { ($0, nil, 0) }, y: 0.004, uv: false) {
            world.addChild(ModelEntity(mesh: m, materials: [UnlitMaterial(color: UIColor(red: 0.18, green: 0.75, blue: 0.42, alpha: 1))]))
        }
        if let m = buildMesh(badQ.map { ($0, nil, 0) }, y: 0.0045, uv: false) {
            world.addChild(ModelEntity(mesh: m, materials: [UnlitMaterial(color: UIColor(red: 0.9, green: 0.2, blue: 0.2, alpha: 1))]))
        }
        func disc(_ c: P2, _ r: Double) -> [P2] { (0..<20).map { k in
            let a = Double(k) / 20 * 2 * .pi
            return P2(x: c.x + r * cos(a), y: c.y + r * sin(a))
        } }
        if let m = buildMesh(pts.enumerated().filter { $0.offset != model.selectedPoint }.map { (disc($0.element, 28), nil, 0) }, y: 0.005, uv: false) {
            world.addChild(ModelEntity(mesh: m, materials: [UnlitMaterial(color: UIColor(red: 0.83, green: 0.94, blue: 0.42, alpha: 1))]))
        }
        if let sel = model.selectedPoint, sel < pts.count, let m = buildMesh([(disc(pts[sel], 46), nil, 0)], y: 0.0055, uv: false) {
            world.addChild(ModelEntity(mesh: m, materials: [UnlitMaterial(color: UIColor(red: 1, green: 0.84, blue: 0.04, alpha: 1))]))
        }
        arView.scene.addAnchor(world)
        markContent = world
    }

    // MARK: - Tekislik vizualizatsiyasi

    private func planeMesh(_ plane: ARPlaneAnchor) -> MeshResource? {
        let v = plane.geometry.boundaryVertices
        guard v.count >= 3 else { return nil }
        var d = MeshDescriptor(name: "plane")
        d.positions = MeshBuffer(v.map { SIMD3<Float>($0.x, $0.y + 0.001, $0.z) })
        var idx: [UInt32] = []
        for i in 1..<(v.count - 1) { idx += [0, UInt32(i), UInt32(i + 1)] }
        // Ikki tomonlama ko'rinsin
        idx += idx.reversed()
        d.primitives = .triangles(idx)
        return try? MeshResource.generate(from: [d])
    }

    private func visual(for plane: ARPlaneAnchor) {
        guard let mesh = planeMesh(plane) else { return }
        var mat = UnlitMaterial(color: UIColor(red: 0.83, green: 0.94, blue: 0.42, alpha: 1))
        mat.blending = .transparent(opacity: .init(floatLiteral: 0.35))
        let entity = ModelEntity(mesh: mesh, materials: [mat])
        if let existing = planeVisuals[plane.identifier] {
            existing.children.removeAll()
            existing.addChild(entity)
        } else {
            let anchor = AnchorEntity(anchor: plane)
            anchor.addChild(entity)
            anchor.isEnabled = model.phase == .scanning
            arView.scene.addAnchor(anchor)
            planeVisuals[plane.identifier] = anchor
        }
    }

    func session(_ session: ARSession, didAdd anchors: [ARAnchor]) {
        for a in anchors { if let p = a as? ARPlaneAnchor { visual(for: p) } }
    }

    func session(_ session: ARSession, didUpdate anchors: [ARAnchor]) {
        for a in anchors { if let p = a as? ARPlaneAnchor { visual(for: p) } }
    }

    func session(_ session: ARSession, didRemove anchors: [ARAnchor]) {
        for a in anchors {
            if let v = planeVisuals.removeValue(forKey: a.identifier) { arView.scene.removeAnchor(v) }
        }
    }

    func session(_ session: ARSession, cameraDidChangeTrackingState camera: ARCamera) {
        let limited: Bool
        switch camera.trackingState {
        case .normal: limited = false
        default: limited = true
        }
        DispatchQueue.main.async { self.model.trackingLimited = limited }
    }

    func sessionWasInterrupted(_ session: ARSession) { DispatchQueue.main.async { self.model.trackingLimited = true } }
    func sessionInterruptionEnded(_ session: ARSession) { runSession(occlusion: model.phase == .confirmed) }

    // MARK: - Chizish (tasdiqlangan qatlamlar + ghost)

    private func render() {
        content?.removeFromParent()
        content = nil
        guard model.phase == .confirmed, let frame = model.frame else { return }

        let world = AnchorEntity(world: frame.origin)
        world.orientation = frame.orientation
        for (i, layer) in model.layers.enumerated() {
            renderLayer(layer.render, into: world, lift: Float(i) * 0.0003)
        }
        if model.start != nil { renderGhost(into: world) }
        arView.scene.addAnchor(world)
        content = world
    }

    private func renderLayer(_ r: LayerRender, into world: AnchorEntity, lift: Float) {
        if r.mode == .wallpaper, let wl = r.wall {
            renderWallpaper(wl, r, into: world, lift: lift)
            return
        }
        let t = r.tile
        if let grout = buildMesh(r.layout.groutPolygons.map { ($0, nil as (Double, Double)?, 0) }, y: 0.0003 + lift, uv: false) {
            var m = SimpleMaterial(color: r.groutColor, roughness: 0.9, isMetallic: false)
            m.faceCulling = .none
            world.addChild(ModelEntity(mesh: grout, materials: [m]))
        }
        var groups: [[(polygon: [P2], origin: (Double, Double)?, shade: Int)]] = [[], [], []]
        for p in r.layout.pieces {
            let shade = abs((p.col &* 73856093) ^ (p.row &* 19349663)) % 3
            let ox = r.layout.origin.x + Double(p.col) * t.pitchX, oy = r.layout.origin.y + Double(p.row) * t.pitchY
            groups[shade].append((p.polygon, (ox, oy), shade))
        }
        let factors: [CGFloat] = [1.0, 0.965, 1.03]
        let texture = r.material.flatMap { textureResource(for: $0) }
        let photo = r.material?.style?.texture != nil
        // Kvadrat foto tekstura: plitka nisbatiga (masalan 1:2) mos UV bo'lagi olinadi — cho'zilmaydi.
        let fullUV = r.material?.style?.uv == "full"
        let crop: (Double, Double) = (photo && !fullUV) ? (t.footprintW < t.footprintH ? t.footprintW / t.footprintH : 1,
                                              t.footprintH < t.footprintW ? t.footprintH / t.footprintW : 1) : (1, 1)
        for (i, g) in groups.enumerated() where !g.isEmpty {
            guard let mesh = buildMesh(g.map { ($0.polygon, $0.origin, $0.shade) }, y: 0.0012 + lift, uv: texture != nil,
                                       cell: (t.footprintW, t.footprintH), crop: crop) else { continue }
            let rough: Float = r.glossy ? 0.12 : 0.65
            if let texture {
                var mat = PhysicallyBasedMaterial()
                mat.baseColor = .init(tint: shaded(.white, photo ? 1 : factors[i]), texture: .init(texture))
                mat.roughness = .init(floatLiteral: rough)
                mat.faceCulling = .none
                world.addChild(ModelEntity(mesh: mesh, materials: [mat]))
            } else {
                var mat = SimpleMaterial(color: shaded(r.tileColor, factors[i]), roughness: .init(floatLiteral: rough), isMetallic: false)
                mat.faceCulling = .none
                world.addChild(ModelEntity(mesh: mesh, materials: [mat]))
            }
        }
    }

    private static let ghostLine = UIColor(red: 0, green: 0.435, blue: 0.384, alpha: 1)      // #006F62
    private static let ghostFill = UIColor(red: 0.525, green: 1, blue: 0.835, alpha: 1)      // #86FFD5

    /// Ghost: yarim shaffof kontur + markaz chizig'i + chok belgilari + aniq ajratilgan boshlang'ich katak.
    /// Mahsulot tasviri CHIZILMAYDI; geometriya yakuniy render bilan bir xil (`model.layout`/`wallLayout`).
    private func renderGhost(into world: AnchorEntity) {
        guard let st = model.start else { return }
        var cells: [[P2]] = []
        var startCell: [P2]?
        if model.mode == .wallpaper, let w = model.wallLayout {
            cells = w.pieces.map(\.polygon)
            startCell = cells.first { SurfaceEngine.contains($0, st) }
        } else {
            cells = model.layout.pieces.map(\.polygon)
            // Boshlang'ich katak: (col,row) = (0,0) bo'lagi (teshik bilan bo'lingan bo'lsa nuqtani o'z ichiga olgani).
            let zero = model.layout.pieces.filter { $0.col == 0 && $0.row == 0 }
            startCell = zero.first { SurfaceEngine.contains($0.polygon, st) }?.polygon ?? zero.first?.polygon
        }
        let y: Float = 0.0035
        if let m = buildMesh(cells.map { ($0, nil as (Double, Double)?, 0) }, y: y, uv: false) {
            var mat = UnlitMaterial(color: Self.ghostFill)
            mat.blending = .transparent(opacity: .init(floatLiteral: 0.34))
            world.addChild(ModelEntity(mesh: m, materials: [mat]))
        }
        if let sc = startCell, let m = buildMesh([(sc, nil, 0)], y: y + 0.0004, uv: false) {
            var mat = UnlitMaterial(color: UIColor(red: 0.83, green: 0.94, blue: 0.42, alpha: 1))   // lime
            mat.blending = .transparent(opacity: .init(floatLiteral: 0.55))
            world.addChild(ModelEntity(mesh: m, materials: [mat]))
        }
        // Kontur (chok belgilari = katak chetlari) va markaz chizig'i
        var lines: [[P2]] = []
        for c in cells { lines += edgeQuads(c, width: 4) }
        if let sc = startCell { lines += edgeQuads(sc, width: 9) }
        let xs = model.surface.map(\.x), ys = model.surface.map(\.y)
        if let x0 = xs.min(), let x1 = xs.max(), let y0 = ys.min(), let y1 = ys.max() {
            if model.direction != .horizontal {
                lines.append(Rect2(x0: st.x - 3, y0: y0, x1: st.x + 3, y1: y1).polygon)
            }
            if model.direction != .vertical {
                lines.append(Rect2(x0: x0, y0: st.y - 3, x1: x1, y1: st.y + 3).polygon)
            }
        }
        if let m = buildMesh(lines.map { ($0, nil, 0) }, y: y + 0.0008, uv: false) {
            world.addChild(ModelEntity(mesh: m, materials: [UnlitMaterial(color: Self.ghostLine)]))
        }
        // Nuqta belgisi
        let dot = (0..<20).map { k -> P2 in
            let a = Double(k) / 20 * 2 * .pi
            return P2(x: st.x + 22 * cos(a), y: st.y + 22 * sin(a))
        }
        if let m = buildMesh([(dot, nil, 0)], y: y + 0.0012, uv: false) {
            world.addChild(ModelEntity(mesh: m, materials: [UnlitMaterial(color: Self.ghostLine)]))
        }
    }

    /// Ko'pburchak chetlari bo'ylab ingichka to'rtburchaklar (qavariq — fan triangulyatsiya mos).
    private func edgeQuads(_ poly: [P2], width: Double) -> [[P2]] {
        var out: [[P2]] = []
        for i in 0..<poly.count {
            let a = poly[i], b = poly[(i + 1) % poly.count]
            let dx = b.x - a.x, dy = b.y - a.y, len = (dx * dx + dy * dy).squareRoot()
            guard len > 0.5 else { continue }
            let nx = -dy / len * width / 2, ny = dx / len * width / 2
            out.append([P2(x: a.x + nx, y: a.y + ny), P2(x: b.x + nx, y: b.y + ny), P2(x: b.x - nx, y: b.y - ny), P2(x: a.x - nx, y: a.y - ny)])
        }
        return out
    }

    private func shaded(_ c: UIColor, _ f: CGFloat) -> UIColor {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        c.getRed(&r, green: &g, blue: &b, alpha: &a)
        return UIColor(red: min(r * f, 1), green: min(g * f, 1), blue: min(b * f, 1), alpha: a)
    }

    /// (u, v) mm -> mahalliy (u, y, -v) metr. Barcha poligonlar qavariq: fan triangulyatsiya.
    /// `uv` yoqilsa: tekstura koordinatalari = (nuqta − bo'lak katak boshi) / katak o'lchami, `crop` — tekstura bo'lagi nisbati.
    private func buildMesh(_ polys: [([P2], (Double, Double)?, Int)], y: Float, uv: Bool,
                           cell: (Double, Double) = (1, 1), crop: (Double, Double) = (1, 1)) -> MeshResource? {
        var positions: [SIMD3<Float>] = []
        var normals: [SIMD3<Float>] = []
        var uvs: [SIMD2<Float>] = []
        var indices: [UInt32] = []
        for (poly, origin, _) in polys where poly.count >= 3 {
            let base = UInt32(positions.count)
            for p in poly {
                positions.append(SIMD3<Float>(Float(p.x) * 0.001, y, -Float(p.y) * 0.001))
                normals.append(SIMD3<Float>(0, 1, 0))
                if uv {
                    let ox = origin?.0 ?? 0, oy = origin?.1 ?? 0
                    uvs.append(SIMD2<Float>(Float((p.x - ox) / cell.0 * crop.0), Float(1 - (p.y - oy) / cell.1 * crop.1)))
                }
            }
            for k in 1..<(poly.count - 1) { indices += [base, base + UInt32(k), base + UInt32(k + 1)] }
        }
        guard !positions.isEmpty else { return nil }
        var d = MeshDescriptor(name: "tiles")
        d.positions = MeshBuffer(positions)
        d.normals = MeshBuffer(normals)
        if uv { d.textureCoordinates = MeshBuffer(uvs) }
        d.primitives = .triangles(indices)
        return try? MeshResource.generate(from: [d])
    }

    private var textureCache: [String: TextureResource] = [:]
    private func textureResource(for m: ARCatalogMaterial) -> TextureResource? {
        if let t = textureCache[m.id] { return t }
        guard let img = ProceduralTexture.image(for: m),
              let t = try? TextureResource.generate(from: img, withName: nil, options: .init(semantic: .color)) else { return nil }
        textureCache[m.id] = t
        return t
    }

    /// Oboy: har polosa o'z katagida (eni = rulon eni, balandligi = naqsh qadami yoki rulon eni). Sun'iy chok yo'q.
    private func renderWallpaper(_ wl: WallpaperLayout, _ r: LayerRender, into world: AnchorEntity, lift: Float) {
        let texture = r.material.flatMap { textureResource(for: $0) }
        let w = r.rollW
        let rep = r.repeatMM > 0 ? r.repeatMM : r.rollW
        var items: [([P2], (Double, Double)?, Int)] = []
        for p in wl.pieces {
            let minX = p.polygon.map(\.x).min() ?? 0
            let stripX = floor((minX + 1e-6 - r.originX) / w) * w + r.originX
            items.append((p.polygon, (stripX, -p.phaseMM), p.strip))
        }
        guard let mesh = buildMesh(items, y: 0.0012 + lift, uv: texture != nil, cell: (w, rep)) else { return }
        if let texture {
            var mat = PhysicallyBasedMaterial()
            mat.baseColor = .init(texture: .init(texture))
            mat.roughness = .init(floatLiteral: 0.85)
            mat.faceCulling = .none
            world.addChild(ModelEntity(mesh: mesh, materials: [mat]))
        } else {
            var mat = SimpleMaterial(color: r.material?.baseColor ?? .lightGray, roughness: 0.85, isMetallic: false)
            mat.faceCulling = .none
            world.addChild(ModelEntity(mesh: mesh, materials: [mat]))
        }
    }
}
