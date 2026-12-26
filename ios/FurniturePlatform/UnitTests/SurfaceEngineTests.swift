import XCTest
@testable import VidaMarket

/// Surface Rendering Engine — `docs/ar_engine_fixtures.json` dagi UMUMIY fixture'lar (Android Dart bilan bir xil natija).
final class SurfaceEngineTests: XCTestCase {
    private struct Fixture: Decodable {
        struct Tile: Decodable { let w: Double; let h: Double; let rotation: Int; let grout: Double }
        struct Coverage: Decodable { let mode: String; let count: Int?; let polygon: [[Double]]? }
        struct Expect: Decodable { let fullTiles: Int; let cutTiles: Int; let totalTiles: Int; let netAreaMM2: Double? }
        struct Est: Decodable {
            struct E: Decodable { let baseTiles: Int; let withWaste: Int; let packs: Int; let orderTiles: Int }
            let waste: Double; let packQty: Int; let expect: E
        }
        let name: String
        let surface: [[Double]]
        let holes: [[Double]]
        let tile: Tile
        let origin: [Double]
        let coverage: Coverage
        let expect: Expect
        let estimate: Est?
    }
    private struct File: Decodable { let cases: [Fixture] }

    private func loadFixtures() throws -> [Fixture] {
        let bundle = Bundle(for: SurfaceEngineTests.self)
        let url = try XCTUnwrap(bundle.url(forResource: "ar_engine_fixtures", withExtension: "json"), "fixture topilmadi")
        return try JSONDecoder().decode(File.self, from: Data(contentsOf: url)).cases
    }

    private func pts(_ a: [[Double]]) -> [P2] { a.map { P2(x: $0[0], y: $0[1]) } }

    private func run(_ f: Fixture) -> (TileLayout, TileSpec) {
        let tile = TileSpec(widthMM: f.tile.w, heightMM: f.tile.h, rotation: f.tile.rotation, groutMM: f.tile.grout)
        let holes = f.holes.map { Rect2(x0: $0[0], y0: $0[1], x1: $0[2], y1: $0[3]) }
        let coverage: TileCoverage
        switch f.coverage.mode {
        case "rowsH": coverage = .rowsHorizontal(count: f.coverage.count ?? 1)
        case "rowsV": coverage = .rowsVertical(count: f.coverage.count ?? 1)
        case "region": coverage = .region(pts(f.coverage.polygon ?? []))
        default: coverage = .full
        }
        let layout = SurfaceEngine.layout(surface: pts(f.surface), holes: holes, tile: tile,
                                          origin: P2(x: f.origin[0], y: f.origin[1]), coverage: coverage)
        return (layout, tile)
    }

    func testSharedFixtures() throws {
        let cases = try loadFixtures()
        XCTAssertGreaterThanOrEqual(cases.count, 10)
        for f in cases {
            let (layout, tile) = run(f)
            XCTAssertEqual(layout.fullTiles, f.expect.fullTiles, "\(f.name): to'liq")
            XCTAssertEqual(layout.cutTiles, f.expect.cutTiles, "\(f.name): qirqilgan")
            XCTAssertEqual(layout.totalTiles, f.expect.totalTiles, "\(f.name): jami")
            if let net = f.expect.netAreaMM2 {
                XCTAssertEqual(layout.netAreaMM2, net, accuracy: 1, "\(f.name): sof maydon")
            }
            if let e = f.estimate {
                let est = SurfaceEngine.estimate(layout, tile: tile, wastePercent: e.waste, packQty: e.packQty)
                XCTAssertEqual(est.baseTiles, e.expect.baseTiles, "\(f.name): base")
                XCTAssertEqual(est.withWaste, e.expect.withWaste, "\(f.name): zaxira")
                XCTAssertEqual(est.packs, e.expect.packs, "\(f.name): qadoq")
                XCTAssertEqual(est.orderTiles, e.expect.orderTiles, "\(f.name): buyurtma")
            }
        }
    }

    /// Invariantlar: hech bir bo'lak teshikka kirmaydi va yuzadan chiqmaydi; chok metrik (qadam = plitka + chok).
    func testPiecesNeverOverlapHolesOrLeaveSurface() {
        let surface = [P2(x: 0, y: 0), P2(x: 3000, y: 0), P2(x: 3000, y: 2400), P2(x: 0, y: 2400)]
        let door = Rect2(x0: 1000, y0: 0, x1: 1900, y1: 2100)
        let window = Rect2(x0: 2200, y0: 900, x1: 2800, y1: 1800)
        let tile = TileSpec(widthMM: 300, heightMM: 600, rotation: 90, groutMM: 4)
        let layout = SurfaceEngine.layout(surface: surface, holes: [door, window], tile: tile, origin: P2(x: 37, y: 11))
        XCTAssertEqual(tile.pitchX, 604)   // 600 + 4
        XCTAssertEqual(tile.pitchY, 304)   // 300 + 4
        for piece in layout.pieces {
            for h in [door, window] {
                let overlap = SurfaceEngine.clip(piece.polygon, by: h.polygon)
                XCTAssertLessThan(SurfaceEngine.area(overlap), 1, "bo'lak teshikka kirgan")
            }
            for p in piece.polygon {
                XCTAssertTrue(p.x >= -1e-6 && p.x <= 3000 + 1e-6 && p.y >= -1e-6 && p.y <= 2400 + 1e-6, "yuzadan chiqqan")
            }
        }
        let expectedNet = 3000.0 * 2400 - door.area - window.area
        XCTAssertEqual(layout.netAreaMM2, expectedNet, accuracy: 1)
        XCTAssertLessThan(layout.tileAreaMM2, layout.netAreaMM2)   // chok yuzasi hisobga olingan
    }

    func testReuseEstimateNeverExceedsBase() throws {
        for f in try loadFixtures() {
            let (layout, tile) = run(f)
            let est = SurfaceEngine.estimate(layout, tile: tile)
            XCTAssertLessThanOrEqual(est.reuseEstimate, est.baseTiles, f.name)
        }
    }

    func testGroutLayerCoversTilesAndAvoidsHoles() {
        let tile = TileSpec(widthMM: 300, heightMM: 600, rotation: 0, groutMM: 5)
        let hole = Rect2(x0: 600, y0: 600, x1: 1200, y1: 1500)
        let layout = SurfaceEngine.layout(
            surface: [P2(x: 0, y: 0), P2(x: 2400, y: 0), P2(x: 2400, y: 2400), P2(x: 0, y: 2400)],
            holes: [hole], tile: tile)
        let groutArea = layout.groutPolygons.reduce(0.0) { $0 + SurfaceEngine.area($1) }
        XCTAssertGreaterThanOrEqual(groutArea, layout.tileAreaMM2)
        for g in layout.groutPolygons {
            XCTAssertLessThan(SurfaceEngine.area(SurfaceEngine.clip(g, by: hole.polygon)), 1)
        }
    }
}
