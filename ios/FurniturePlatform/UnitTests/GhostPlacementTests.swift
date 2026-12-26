import XCTest
@testable import VidaMarket

/// "Qatorni oldindan ko'rish" geometriyasi (docs/VIDA_Ghost.md): nuqta = birinchi plitka markazi; vertikalda i=0, gorizontalda j=0,
/// manfiy indekslar ham hisoblanadi; chet kataklar devor bilan kesiladi.
final class GhostPlacementTests: XCTestCase {
    private let wall = [P2(x: 0, y: 0), P2(x: 4000, y: 0), P2(x: 4000, y: 2800), P2(x: 0, y: 2800)]
    private let tile = TileSpec(widthMM: 600, heightMM: 1200, rotation: 0, groutMM: 3)
    private let tap = P2(x: 1500, y: 1400)

    private func layout(_ cov: TileCoverage, holes: [Rect2] = []) -> TileLayout {
        let origin = P2(x: tap.x - tile.footprintW / 2, y: tap.y - tile.footprintH / 2)
        return SurfaceEngine.layout(surface: wall, holes: holes, tile: tile, origin: origin, coverage: cov)
    }

    func testVerticalColumnIncludesNegativeRowsAndCenteredStartCell() {
        let l = layout(.rowsVertical(count: 1))
        XCTAssertTrue(l.pieces.allSatisfy { $0.col == 0 })
        XCTAssertEqual(Set(l.pieces.map(\.row)), [-1, 0, 1])           // manfiy indeks ham bor
        XCTAssertEqual(l.fullTiles, 1); XCTAssertEqual(l.cutTiles, 2)   // markaz katak to'liq, pol/shift tomon kesilgan
        let start = l.pieces.first { $0.row == 0 }!
        XCTAssertEqual(start.polygon.map(\.x).min()!, 1200, accuracy: 1e-6)   // markaz = nuqta
        XCTAssertEqual(start.polygon.map(\.y).max()! - start.polygon.map(\.y).min()!, 1200, accuracy: 1e-6)
        XCTAssertEqual((start.polygon.map(\.y).min()! + start.polygon.map(\.y).max()!) / 2, tap.y, accuracy: 1e-6)
    }

    func testHorizontalRowUsesJZeroAndNegativeColumns() {
        let l = layout(.rowsHorizontal(count: 1))
        XCTAssertTrue(l.pieces.allSatisfy { $0.row == 0 })
        XCTAssertTrue(l.pieces.contains { $0.col < 0 })
        XCTAssertEqual(l.fullTiles, 5); XCTAssertEqual(l.cutTiles, 2)
    }

    func testPiecesStayInsideWallAndOutOfHoles() {
        let window = Rect2(x0: 1700, y0: 900, x1: 2600, y1: 2000)
        for cov in [TileCoverage.rowsVertical(count: 1), .rowsHorizontal(count: 1), .full] {
            for p in layout(cov, holes: [window]).pieces {
                XCTAssertLessThan(SurfaceEngine.area(SurfaceEngine.clip(p.polygon, by: window.polygon)), 1)
                XCTAssertTrue(p.polygon.allSatisfy { $0.x >= -1e-6 && $0.x <= 4000 + 1e-6 && $0.y >= -1e-6 && $0.y <= 2800 + 1e-6 })
            }
        }
    }

    func testCutPieceUVKeepsOriginalCell() {
        // 600 mm enidan 120 mm sig'sa — teksturaning 20 foizi: katak uzunligiga nisbat (p.x - ox)/cell.
        let ox = 3612.0, cellW = tile.footprintW      // 3612..4212, devor 4000 da tugaydi
        let l = layout(.rowsHorizontal(count: 1))
        let p = l.pieces.first { $0.col == 4 }!
        let maxX = p.polygon.map(\.x).max()!
        XCTAssertEqual((maxX - ox) / cellW, 388.0 / 600.0, accuracy: 1e-6)
    }

    func testContainsAndValidStart() {
        XCTAssertTrue(SurfaceEngine.contains(wall, tap))
        XCTAssertFalse(SurfaceEngine.contains(wall, P2(x: 4100, y: 100)))
        XCTAssertFalse(SurfaceEngine.contains(wall, P2(x: -1, y: 100)))
    }
}
