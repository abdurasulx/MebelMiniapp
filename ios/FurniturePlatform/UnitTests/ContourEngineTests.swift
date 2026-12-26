import XCTest
@testable import VidaMarket

/// Devor konturi: `docs/ar_contour_fixtures.json` (Android Dart bilan umumiy).
final class ContourEngineTests: XCTestCase {
    private struct Contour: Decodable { let name: String; let pts: [[Double]]; let issue: String?; let area: Double?; let convex: Bool?; let tris: Int? }
    private struct Layout: Decodable {
        struct T: Decodable { let w: Double; let h: Double; let rotation: Int; let grout: Double }
        let name: String; let surface: [[Double]]; let holes: [[Double]]; let tile: T; let origin: [Double]; let expectNetAreaMM2: Double
    }
    private struct File: Decodable { let contours: [Contour]; let layouts: [Layout] }

    private func load() throws -> File {
        let url = try XCTUnwrap(Bundle(for: ContourEngineTests.self).url(forResource: "ar_contour_fixtures", withExtension: "json"))
        return try JSONDecoder().decode(File.self, from: Data(contentsOf: url))
    }
    private func pts(_ a: [[Double]]) -> [P2] { a.map { P2(x: $0[0], y: $0[1]) } }

    private func name(_ i: ContourIssue?) -> String? {
        switch i {
        case .none: return nil
        case .tooFew: return "tooFew"
        case .duplicate: return "duplicate"
        case .zeroLength: return "zeroLength"
        case .collinear: return "collinear"
        case .selfIntersecting: return "selfIntersecting"
        }
    }

    func testContourValidationAndTriangulation() throws {
        for c in try load().contours {
            let p = pts(c.pts)
            XCTAssertEqual(name(SurfaceEngine.validateContour(p)), c.issue, c.name)
            if c.issue == nil {
                XCTAssertEqual(SurfaceEngine.area(p), c.area!, accuracy: 1, c.name)
                XCTAssertEqual(SurfaceEngine.isConvex(p), c.convex!, c.name)
                let tris = SurfaceEngine.triangulate(p)
                XCTAssertEqual(tris.count, c.tris! == 1 ? 2 : c.tris!, c.name)   // qavariq ham triangulyatsiya qilinsa n-2
                XCTAssertEqual(tris.reduce(0) { $0 + SurfaceEngine.area($1) }, c.area!, accuracy: 1, "\(c.name): uchburchaklar yig'indisi")
            }
        }
    }

    func testNetAreaWithUnionOfOverlappingHolesAndConcaveWall() throws {
        for l in try load().layouts {
            let tile = TileSpec(widthMM: l.tile.w, heightMM: l.tile.h, rotation: l.tile.rotation, groutMM: l.tile.grout)
            let holes = l.holes.map { Rect2(x0: $0[0], y0: $0[1], x1: $0[2], y1: $0[3]) }
            let lay = SurfaceEngine.layout(surface: pts(l.surface), holes: holes, tile: tile, origin: P2(x: l.origin[0], y: l.origin[1]))
            XCTAssertEqual(lay.netAreaMM2, l.expectNetAreaMM2, accuracy: 1, l.name)
            // hech bir bo'lak botiq devordan (yoki teshikdan) tashqarida emas
            let tris = SurfaceEngine.triangulate(pts(l.surface))
            for p in lay.pieces {
                let c = P2(x: p.polygon.map(\.x).reduce(0, +) / Double(p.polygon.count), y: p.polygon.map(\.y).reduce(0, +) / Double(p.polygon.count))
                XCTAssertTrue(tris.contains { SurfaceEngine.contains($0, c) } || SurfaceEngine.contains(pts(l.surface), c), l.name)
                XCTAssertFalse(holes.contains { $0.x0 < c.x && c.x < $0.x1 && $0.y0 < c.y && c.y < $0.y1 }, "\(l.name): bo'lak teshikda")
            }
        }
    }

    func testLShapeFullTilesAreNotSplit() {
        // 4000x3000 dan 2000x1500 burchak olingan; 500x500 plitkalar butun katakka tushadi: har katak to'liq (bo'linmagan) hisoblanishi shart.
        let l = [P2(x: 0, y: 0), P2(x: 4000, y: 0), P2(x: 4000, y: 1500), P2(x: 2000, y: 1500), P2(x: 2000, y: 3000), P2(x: 0, y: 3000)]
        let lay = SurfaceEngine.layout(surface: l, tile: TileSpec(widthMM: 500, heightMM: 500, rotation: 0, groutMM: 0))
        XCTAssertEqual(lay.fullTiles, 36)          // 9000000 / 250000
        XCTAssertEqual(lay.cutTiles, 0)
    }
}
