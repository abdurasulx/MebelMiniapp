import XCTest
@testable import VidaMarket

/// Oboy engine — `docs/ar_wallpaper_fixtures.json` (Android Dart bilan UMUMIY).
final class WallpaperEngineTests: XCTestCase {
    private struct Case: Decodable {
        struct Roll: Decodable { let w: Double; let len: Double; let repeat_: Double; let match: String; let trim: Double
            enum CodingKeys: String, CodingKey { case w, len, repeat_ = "repeat", match, trim } }
        struct Expect: Decodable { let strips: Int; let rolls: Int; let stripLengths: [Double]?; let netAreaMM2: Double?; let oversize: Bool? }
        let name: String; let surface: [[Double]]; let holes: [[Double]]; let roll: Roll; let originX: Double; let expect: Expect
    }
    private struct File: Decodable { let cases: [Case] }

    private func load() throws -> [Case] {
        let url = try XCTUnwrap(Bundle(for: WallpaperEngineTests.self).url(forResource: "ar_wallpaper_fixtures", withExtension: "json"))
        return try JSONDecoder().decode(File.self, from: Data(contentsOf: url)).cases
    }

    private func run(_ c: Case) -> WallpaperLayout {
        let spec = WallpaperSpec(rollWidthMM: c.roll.w, rollLengthMM: c.roll.len, repeatMM: c.roll.repeat_,
                                 match: WallpaperMatch(rawValue: c.roll.match) ?? .free, trimMM: c.roll.trim)
        return SurfaceEngine.wallpaperLayout(
            surface: c.surface.map { P2(x: $0[0], y: $0[1]) },
            holes: c.holes.map { Rect2(x0: $0[0], y0: $0[1], x1: $0[2], y1: $0[3]) },
            spec: spec, originX: c.originX)
    }

    func testSharedWallpaperFixtures() throws {
        for c in try load() {
            let l = run(c)
            XCTAssertEqual(l.stripCount, c.expect.strips, "\(c.name): polosalar")
            XCTAssertEqual(l.rolls, c.expect.rolls, "\(c.name): rulonlar")
            if let lens = c.expect.stripLengths { XCTAssertEqual(l.stripLengthsMM, lens, "\(c.name): uzunliklar") }
            if let net = c.expect.netAreaMM2 { XCTAssertEqual(l.netAreaMM2, net, accuracy: 1, "\(c.name): sof maydon") }
            if let o = c.expect.oversize { XCTAssertEqual(l.oversize, o, "\(c.name): oversize") }
        }
    }

    func testPiecesStayInsideSurfaceAndOutOfHoles() throws {
        for c in try load() {
            let l = run(c)
            let holes = c.holes.map { Rect2(x0: $0[0], y0: $0[1], x1: $0[2], y1: $0[3]) }
            for p in l.pieces {
                for h in holes { XCTAssertLessThan(SurfaceEngine.area(SurfaceEngine.clip(p.polygon, by: h.polygon)), 1, c.name) }
            }
            let covered = l.pieces.reduce(0.0) { $0 + SurfaceEngine.area($1.polygon) }
            XCTAssertEqual(covered, l.netAreaMM2, accuracy: 2, "\(c.name): polosalar yuzani to'liq va ustma-ust tushmasdan qoplaydi")
        }
    }
}
