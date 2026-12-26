import UIKit

/// Tekstura fayli yo'q materiallar uchun protsedurali tekstura (deterministik, `seed` bo'yicha). Sinov katalogi uchun.
/// Android `procedural_texture.dart` bilan bir xil naqsh nomlari (ko'rinish piksel-aniq bir xil bo'lishi shart emas).
enum ProceduralTexture {
    private struct RNG {
        var s: UInt64
        mutating func next() -> Double {
            s = s &* 6364136223846793005 &+ 1442695040888963407
            return Double((s >> 33) & 0xFFFFFF) / Double(0x1000000)
        }
    }

    private static var cache: [String: CGImage] = [:]

    static func image(for m: ARCatalogMaterial, size: Int = 512) -> CGImage? {
        let key = "\(m.id)-\(size)"
        if let c = cache[key] { return c }
        if let name = m.style?.texture, let path = Bundle.main.path(forResource: name, ofType: "jpg"),
           let img = UIImage(contentsOfFile: path)?.cgImage {
            cache[key] = img
            return img
        }
        let img = render(pattern: m.style?.pattern ?? "solid", base: m.baseColor, accent: m.accentColor,
                         seed: UInt64(max(m.style?.seed ?? 1, 1)), size: size)
        if let img { cache[key] = img }
        return img
    }

    static func render(pattern: String, base: UIColor, accent: UIColor, seed: UInt64, size: Int) -> CGImage? {
        let s = CGFloat(size)
        let fmt = UIGraphicsImageRendererFormat(); fmt.scale = 1; fmt.opaque = true
        let r = UIGraphicsImageRenderer(size: CGSize(width: s, height: s), format: fmt)
        var rng = RNG(s: seed &* 2654435761)
        let img = r.image { ctx in
            let c = ctx.cgContext
            base.setFill(); c.fill(CGRect(x: 0, y: 0, width: s, height: s))
            switch pattern {
            case "marble":
                for _ in 0..<7 {
                    var x = CGFloat(rng.next()) * s, y: CGFloat = 0
                    c.setStrokeColor(accent.withAlphaComponent(0.25 + CGFloat(rng.next()) * 0.3).cgColor)
                    c.setLineWidth(1 + CGFloat(rng.next()) * 2.5)
                    c.move(to: CGPoint(x: x, y: y))
                    while y < s { x += CGFloat(rng.next() - 0.5) * 60; y += 24 + CGFloat(rng.next()) * 30; c.addLine(to: CGPoint(x: x, y: y)) }
                    c.strokePath()
                }
            case "wood":
                for i in 0..<48 {
                    let y = CGFloat(i) * s / 48
                    c.setStrokeColor(accent.withAlphaComponent(0.10 + CGFloat(rng.next()) * 0.25).cgColor)
                    c.setLineWidth(1 + CGFloat(rng.next()) * 3)
                    c.move(to: CGPoint(x: 0, y: y))
                    var x: CGFloat = 0
                    while x < s { x += 40; c.addLine(to: CGPoint(x: x, y: y + CGFloat(rng.next() - 0.5) * 6)) }
                    c.strokePath()
                }
            case "concrete", "speckle":
                let n = pattern == "speckle" ? 2600 : 1800
                for _ in 0..<n {
                    let x = CGFloat(rng.next()) * s, y = CGFloat(rng.next()) * s, d = 1 + CGFloat(rng.next()) * (pattern == "speckle" ? 3 : 7)
                    accent.withAlphaComponent(0.08 + CGFloat(rng.next()) * 0.25).setFill()
                    c.fillEllipse(in: CGRect(x: x, y: y, width: d, height: d))
                }
            case "geometric":
                let n = 4, cell = s / CGFloat(n)
                for i in 0..<n { for j in 0..<n where (i + j) % 2 == 0 {
                    accent.setFill()
                    c.move(to: CGPoint(x: CGFloat(i) * cell + cell / 2, y: CGFloat(j) * cell + 8))
                    c.addLine(to: CGPoint(x: CGFloat(i + 1) * cell - 8, y: CGFloat(j) * cell + cell / 2))
                    c.addLine(to: CGPoint(x: CGFloat(i) * cell + cell / 2, y: CGFloat(j + 1) * cell - 8))
                    c.addLine(to: CGPoint(x: CGFloat(i) * cell + 8, y: CGFloat(j) * cell + cell / 2))
                    c.closePath(); c.fillPath()
                } }
            case "stripes":
                let n = 8
                for i in 0..<n where i % 2 == 0 { accent.setFill(); c.fill(CGRect(x: CGFloat(i) * s / CGFloat(n), y: 0, width: s / CGFloat(n), height: s)) }
            case "diamond":
                c.setStrokeColor(accent.cgColor); c.setLineWidth(3)
                let step = s / 4
                for i in 0...8 { let o = CGFloat(i) * step - s
                    c.move(to: CGPoint(x: o, y: 0)); c.addLine(to: CGPoint(x: o + s, y: s))
                    c.move(to: CGPoint(x: o + s, y: 0)); c.addLine(to: CGPoint(x: o, y: s)) }
                c.strokePath()
            case "clouds":
                for _ in 0..<10 {
                    let x = CGFloat(rng.next()) * s, y = CGFloat(rng.next()) * s, w = 60 + CGFloat(rng.next()) * 70
                    accent.withAlphaComponent(0.85).setFill()
                    for k in 0..<3 { c.fillEllipse(in: CGRect(x: x + CGFloat(k) * w * 0.35, y: y - CGFloat(k % 2) * w * 0.15, width: w * 0.6, height: w * 0.45)) }
                }
            case "leaves":
                for _ in 0..<26 {
                    let x = CGFloat(rng.next()) * s, y = CGFloat(rng.next()) * s, a = CGFloat(rng.next()) * .pi
                    c.saveGState(); c.translateBy(x: x, y: y); c.rotate(by: a)
                    accent.withAlphaComponent(0.6).setFill()
                    c.fillEllipse(in: CGRect(x: -6, y: -22, width: 12, height: 44)); c.restoreGState()
                }
            case "damask":
                accent.withAlphaComponent(0.55).setFill()
                for (cx, cy) in [(s * 0.25, s * 0.25), (s * 0.75, s * 0.75), (s * 0.75, s * 0.25), (s * 0.25, s * 0.75)] {
                    c.fillEllipse(in: CGRect(x: cx - 18, y: cy - 34, width: 36, height: 68))
                    c.fillEllipse(in: CGRect(x: cx - 34, y: cy - 18, width: 68, height: 36))
                }
            default: break    // solid
            }
        }
        return img.cgImage
    }
}
