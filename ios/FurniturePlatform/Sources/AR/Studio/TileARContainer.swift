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
        guard model.phase == .scanning else { return }
        let point = gr.location(in: arView)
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
        model.confirmSurface(frame: frame, polygon: polygon, hit: hitUV)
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

    // MARK: - Plitka geometriyasini chizish

    private func render() {
        content?.removeFromParent()
        content = nil
        guard model.phase == .confirmed, let frame = model.frame else { return }

        let world = AnchorEntity(world: frame.origin)
        world.orientation = frame.orientation

        // Chok qatlami (plitkalar ostida)
        if let grout = buildMesh(model.layout.groutPolygons.map { ($0, nil as (Double, Double)?, 0) }, y: 0.0003, uv: false) {
            var m = SimpleMaterial(color: model.groutColor, roughness: 0.9, isMetallic: false)
            m.faceCulling = .none
            world.addChild(ModelEntity(mesh: grout, materials: [m]))
        }

        // Plitka bo'laklari — 3 xil nozik ohang (deterministik: (ustun, qator) hash)
        var groups: [[(polygon: [P2], origin: (Double, Double)?, shade: Int)]] = [[], [], []]
        let t = model.tile
        for p in model.layout.pieces {
            let shade = abs((p.col &* 73856093) ^ (p.row &* 19349663)) % 3
            let ox = Double(p.col) * t.pitchX, oy = Double(p.row) * t.pitchY
            groups[shade].append((p.polygon, (ox, oy), shade))
        }
        let base = model.tileColor
        let factors: [CGFloat] = [1.0, 0.965, 1.03]
        for (i, g) in groups.enumerated() where !g.isEmpty {
            guard let mesh = buildMesh(g.map { ($0.polygon, $0.origin, $0.shade) }, y: 0.0012, uv: false) else { continue }
            var mat = SimpleMaterial(color: shaded(base, factors[i]), roughness: model.glossy ? 0.12 : 0.65, isMetallic: false)
            mat.faceCulling = .none
            world.addChild(ModelEntity(mesh: mesh, materials: [mat]))
        }
        arView.scene.addAnchor(world)
        content = world
    }

    private func shaded(_ c: UIColor, _ f: CGFloat) -> UIColor {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        c.getRed(&r, green: &g, blue: &b, alpha: &a)
        return UIColor(red: min(r * f, 1), green: min(g * f, 1), blue: min(b * f, 1), alpha: a)
    }

    /// (u, v) mm -> mahalliy (u, y, -v) metr. Barcha poligonlar qavariq: fan triangulyatsiya.
    private func buildMesh(_ polys: [([P2], (Double, Double)?, Int)], y: Float, uv: Bool) -> MeshResource? {
        var positions: [SIMD3<Float>] = []
        var normals: [SIMD3<Float>] = []
        var indices: [UInt32] = []
        for (poly, _, _) in polys where poly.count >= 3 {
            let base = UInt32(positions.count)
            for p in poly {
                positions.append(SIMD3<Float>(Float(p.x) * 0.001, y, -Float(p.y) * 0.001))
                normals.append(SIMD3<Float>(0, 1, 0))
            }
            for k in 1..<(poly.count - 1) { indices += [base, base + UInt32(k), base + UInt32(k + 1)] }
        }
        guard !positions.isEmpty else { return nil }
        var d = MeshDescriptor(name: "tiles")
        d.positions = MeshBuffer(positions)
        d.normals = MeshBuffer(normals)
        d.primitives = .triangles(indices)
        return try? MeshResource.generate(from: [d])
    }
}
