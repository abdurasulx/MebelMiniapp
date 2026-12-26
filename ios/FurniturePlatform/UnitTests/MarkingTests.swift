import XCTest
@testable import VidaMarket

/// Devorni nuqtalar bilan belgilash (docs/VIDA_AR_Surface_Mapping.md) — model mantig'i (AR'siz).
@MainActor
final class MarkingTests: XCTestCase {
    private let frame = SurfaceFrame(origin: .zero, right: SIMD3(1, 0, 0), up: SIMD3(0, 1, 0), normal: SIMD3(0, 0, 1))

    private func marked(_ pts: [[Double]], close: Bool = true) -> TileStudioModel {
        let m = TileStudioModel()
        m.beginMarking(frame: frame)                        // birinchi nuqta (0,0)
        for p in pts.dropFirst() { m.addPoint(P2(x: p[0], y: p[1])) }
        if close { m.closeContour() }
        return m
    }
    private let wall = [[0.0, 0], [4500, 0], [4500, 2800], [0, 2800]]

    func testFourPointsDoNotAutoCloseAndCloseNeedsThree() {
        let m = marked(wall, close: false)
        XCTAssertFalse(m.closed)                            // to'rtinchi nuqtadan so'ng avtomatik yopilmaydi
        XCTAssertEqual(m.points.count, 4)
        let two = marked([[0, 0], [1000, 0]], close: false)
        XCTAssertFalse(two.canClose)
        m.closeContour()
        XCTAssertTrue(m.closed)
        XCTAssertTrue(m.canConfirm)
    }

    func testSelfIntersectingContourBlocksConfirmAndMarksBadEdges() {
        let m = marked([[0, 0], [1000, 1000], [1000, 0], [0, 1000]])
        XCTAssertFalse(m.canConfirm)
        XCTAssertFalse(m.badEdges.isEmpty)
        // nuqtani surish orqali tuzatiladi
        m.selectPoint(1); m.moveSelected(to: P2(x: 1000, y: 1000)); m.selectPoint(2); m.moveSelected(to: P2(x: 1000, y: 0))
        m.selectPoint(3); m.moveSelected(to: P2(x: 0, y: 1000))
        XCTAssertNotNil(SurfaceEngine.validateContour(m.points)) // hali (0,0),(1000,1000),(1000,0),(0,1000) — kapalak
    }

    func testAcceptanceNetArea450x280WithWindow() {
        let m = marked(wall)
        m.confirmArea()
        XCTAssertEqual(m.phase, .confirmed)
        m.addHole(door: false)
        m.moveHole(m.holes[0].id, dx: 0, dy: 0)
        m.holes[0].rect = Rect2(x0: 1500, y0: 900, x1: 3000, y1: 2300)          // 1,50 x 1,40
        m.tileW = 300; m.tileH = 600
        XCTAssertTrue(m.setStart(P2(x: 400, y: 400)))
        m.direction = .full
        XCTAssertEqual(m.layout.netAreaMM2, 10_500_000, accuracy: 1)             // 12,60 − 2,10 = 10,50 m²
    }

    func testRectDimensionsKeepLowerLeftAnchor() {
        let m = marked([[0, 0], [4480, 0], [4510, 2790], [10, 2810]])
        XCTAssertTrue(m.applyRectDimensions(width: 4500, height: 2800))
        XCTAssertEqual(Set(m.points.map { [$0.x, $0.y] }), Set([[0, 0], [4500, 0], [4500, 2800], [0, 2800]]))
        XCTAssertEqual(m.points[0], P2(x: 0, y: 0))                              // chap-past tayanch
        let tri = marked([[0, 0], [1000, 0], [0, 1000]])
        XCTAssertFalse(tri.applyRectDimensions(width: 1, height: 1))             // to'rtburchak emas
    }

    func testInsertMidpointAndUndoPoint() {
        let m = marked(wall, close: false)
        m.selectPoint(0)
        m.insertMidpoint()
        XCTAssertEqual(m.points.count, 5)
        XCTAssertEqual(m.points[1], P2(x: 2250, y: 0))
        m.undoPoint()
        XCTAssertEqual(m.points.count, 4)
    }

    func testEditBoundaryReplaysLayersOnNewContour() {
        let m = marked(wall)
        m.confirmArea()
        m.tileW = 600; m.tileH = 1200
        XCTAssertTrue(m.setStart(P2(x: 2250, y: 1400)))
        m.commit()
        XCTAssertEqual(m.layers.count, 1)
        m.editBoundary()
        XCTAssertEqual(m.phase, .marking)
        XCTAssertTrue(m.layers.isEmpty)
        m.selectPoint(1); m.moveSelected(to: P2(x: 5000, y: 0))
        m.selectPoint(2); m.moveSelected(to: P2(x: 5000, y: 2800))
        m.confirmArea()
        XCTAssertEqual(m.layers.count, 1)                                        // qatlam yangi chegarada qayta qurildi
    }

    func testLShapedWallConfirmsAndKeepsConcaveArea() {
        let m = marked([[0, 0], [4000, 0], [4000, 1500], [2000, 1500], [2000, 3000], [0, 3000]])
        XCTAssertTrue(m.canConfirm)
        m.confirmArea()
        m.tileW = 500; m.tileH = 500; m.groutMM = 1
        XCTAssertTrue(m.setStart(P2(x: 250, y: 250)))
        m.direction = .full
        XCTAssertEqual(m.layout.netAreaMM2, 9_000_000, accuracy: 1)
    }
}
