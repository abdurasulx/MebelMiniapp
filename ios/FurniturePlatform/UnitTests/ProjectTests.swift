import XCTest
@testable import VidaMarket

@MainActor
final class ProjectTests: XCTestCase {
    private let wall = [P2(x: -2000, y: -1400), P2(x: 2000, y: -1400), P2(x: 2000, y: 1400), P2(x: -2000, y: 1400)]
    private let frame = SurfaceFrame(origin: .zero, right: SIMD3(1, 0, 0), up: SIMD3(0, 1, 0), normal: SIMD3(0, 0, 1))

    private func placedModel() -> TileStudioModel {
        let m = TileStudioModel()
        m.confirmSurface(frame: frame, polygon: wall, hit: P2(x: 0, y: 0), planeID: UUID())
        m.tileW = 600; m.tileH = 1200
        XCTAssertTrue(m.setStart(P2(x: 0, y: 0)))
        XCTAssertTrue(m.canCommit)
        m.commit()
        return m
    }

    func testCommitUndoAndEstimateLines() {
        let m = placedModel()
        XCTAssertEqual(m.layers.count, 1)
        XCTAssertNil(m.start)
        let e = m.projectEstimate()
        XCTAssertEqual(e.lines.count, 1)
        XCTAssertEqual(e.lines[0].unit, "pcs")
        XCTAssertGreaterThan(e.lines[0].qty, 0)
        XCTAssertNil(e.totalCost)                    // narx belgilanmagan
        m.undoLayer()
        XCTAssertTrue(m.layers.isEmpty)
    }

    func testProjectJSONRoundTripSnakeCase() throws {
        let data = placedModel().projectData()
        let enc = JSONEncoder(); enc.keyEncodingStrategy = .convertToSnakeCase
        let json = try enc.encode(data)
        let text = String(decoding: json, as: UTF8.self)
        XCTAssertTrue(text.contains("\"tile_w\""), text)         // Android bilan bir xil kalit
        XCTAssertTrue(text.contains("\"start_x\""))
        let dec = JSONDecoder(); dec.keyDecodingStrategy = .convertFromSnakeCase
        XCTAssertEqual(try dec.decode(ProjectData.self, from: json), data)
    }

    func testReopenedProjectReplaysLayersAfterRescan() {
        let saved = placedModel().projectData()
        let m = TileStudioModel()
        m.openProject(saved)
        XCTAssertTrue(m.layers.isEmpty)                           // yuza hali skanerlanmagan
        m.confirmSurface(frame: frame, polygon: wall, hit: P2(x: 0, y: 0), planeID: UUID())
        XCTAssertEqual(m.layers.count, 1)                         // qatlam tiklandi
        XCTAssertEqual(m.layers[0].saved.tileW, 600)
    }

    func testStartRejectedInsideHoleAndOutsideWall() {
        let m = TileStudioModel()
        m.confirmSurface(frame: frame, polygon: wall, hit: P2(x: 0, y: 0), planeID: UUID())
        m.addHole(door: false)
        let hole = m.holes[0].rect
        XCTAssertFalse(m.setStart(P2(x: (hole.x0 + hole.x1) / 2, y: (hole.y0 + hole.y1) / 2)))
        XCTAssertFalse(m.setStart(P2(x: 5000, y: 0)))
        XCTAssertNil(m.start)
    }
}
