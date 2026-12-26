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
        if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) {
            arView.environment.sceneUnderstanding.options.insert(.occlusion)
        }

        model.$renderToken
            .receive(on: DispatchQueue.main)
            .debounce(for: .milliseconds(80), scheduler: DispatchQueue.main)
            .sink { [weak self] _ in self?.render() }
            .store(in: &bag)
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

    private func runSession(reset: Bool = false) {
        let config = ARWorldTrackingConfiguration()
        config.planeDetection = [.horizontal, .vertical]
        if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) {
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
            for v in planeVisuals.values { v.isEnabled = true }
        case .confirmed:
            for v in planeVisuals.values { v.isEnabled = false }
        }
    }

    // MARK: - Yuzani tasdiqlash

    @objc private func handleTap(_ gr: UITapGestureRecognizer) {
        let point = gr.location(in: arView)
        if model.phase == .confirmed {
            // Boshlanish nuqtasi: faqat TASDIQLANGAN yuzada; boshqa yuza yoki tracking yo'q bo'lsa rad etiladi.
            guard !model.trackingLimited,
                  let hit = arView.raycast(from: point, allowing: .existingPlaneGeometry, alignment: .any).first,
                  let plane = hit.anchor as? ARPlaneAnchor, plane.identifier == model.planeID else { model.rejectTap(); return }
            let c = hit.worldTransform.columns.3
            if let uv = model.uv(forWorld: SIMD3<Float>(c.x, c.y, c.z)) { model.setStart(uv) } else { model.rejectTap() }
            return
        }
        guard model.phase == .scanning else { return }
        guard let hit = arView.raycast(from: point, allowing: .existingPlaneGeometry, alignment: .any).first,
              let plane = hit.anchor as? ARPlaneAnchor else { return }

        let t = plane.transform
        let verts = plane.geometry.boundaryVertices
        guard verts.count >= 3 else { return }
        let world = verts.map { v -> SIMD3<Float> in
            let w = t * SIMD4<Float>(v.x, v.y, v.z, 1)
            return SIMD3<Float>(w.x, w.y, w.z)
        }
        let center = world.reduce(SIMD3<Float>(repeating: 0), +) / Float(world.count)

        var normal = simd_normalize(SIMD3<Float>(t.columns.1.x, t.columns.1.y, t.columns.1.z))
        let cam = arView.cameraTransform.translation
        if simd_dot(normal, cam - center) < 0 { normal = -normal }   // kameraga qaragan tomon

        let worldUp = SIMD3<Float>(0, 1, 0)
        var right: SIMD3<Float>
        if abs(simd_dot(normal, worldUp)) > 0.9 {
            // Pol/shift: anchor X o'qini yuzaga proyeksiyalaymiz
            let ax = SIMD3<Float>(t.columns.0.x, t.columns.0.y, t.columns.0.z)
            right = simd_normalize(ax - simd_dot(ax, normal) * normal)
        } else {
            // Devor: gorizontal o'ng yo'nalish (gravitatsiyaga mos)
            right = simd_normalize(simd_cross(worldUp, normal))
        }
        let up = simd_cross(normal, right)
        let frame = SurfaceFrame(origin: center, right: right, up: up, normal: normal)

        func uv(_ p: SIMD3<Float>) -> P2 {
            let rel = p - center
            return P2(x: Double(simd_dot(rel, right)) * 1000, y: Double(simd_dot(rel, up)) * 1000)
        }
        let polygon = world.map(uv)
        let hp = hit.worldTransform.columns.3
        let hitUV = uv(SIMD3<Float>(hp.x, hp.y, hp.z))
        model.confirmSurface(frame: frame, polygon: polygon, hit: hitUV, planeID: plane.identifier)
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
    func sessionInterruptionEnded(_ session: ARSession) { runSession() }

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
        let crop: (Double, Double) = photo ? (t.footprintW < t.footprintH ? t.footprintW / t.footprintH : 1,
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
